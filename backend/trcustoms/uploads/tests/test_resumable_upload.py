import hashlib
import io
import zipfile
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from trcustoms.levels.tests.factories import LevelFactory, LevelFileFactory
from trcustoms.tasks.merge_duplicate_files import merge_duplicate_files
from trcustoms.uploads import presign
from trcustoms.uploads.consts import UploadStatus, UploadType
from trcustoms.uploads.models import UploadedFile, UploadSession
from trcustoms.uploads.resumable import (
    CHUNK_SIZE,
    cleanup_expired,
    compute_checksum,
    staging_path,
)
from trcustoms.uploads.tests.factories import UploadedFileFactory
from trcustoms.uploads.tests.fake_s3 import FakeS3Client
from trcustoms.users.models import User
from trcustoms.users.tests.factories import UserFactory


def archive_bytes(size: int = 0) -> bytes:
    with io.BytesIO() as handle:
        with zipfile.ZipFile(
            handle, "w", compression=zipfile.ZIP_STORED
        ) as archive:
            archive.writestr("level.tr4", b"x" * size)
        return handle.getvalue()


def start(client: APIClient, size: int) -> Any:
    return client.post(
        "/api/uploads/resumable/",
        {
            "filename": "level.zip",
            "upload_type": UploadType.LEVEL_FILE,
            "content_type": "application/zip",
            "size": size,
        },
        format="json",
    )


@pytest.fixture(autouse=True)
def local_storage(tmp_path: Path) -> Iterator[None]:
    with override_settings(
        USE_AWS_STORAGE=False,
        MEDIA_ROOT=tmp_path / "uploads",
        CACHE_DIR=tmp_path / "cache",
    ):
        yield


@pytest.mark.django_db
def test_local_upload_resumes_and_completion_is_idempotent(
    auth_api_client: APIClient,
) -> None:
    data = archive_bytes(CHUNK_SIZE + 10)
    response = start(auth_api_client, len(data))
    assert response.status_code == 200, response.content
    upload_id = response.json()["id"]
    url = f"/api/uploads/{upload_id}"
    assert (
        auth_api_client.put(
            f"{url}/chunk/?offset=0",
            data[:CHUNK_SIZE],
            content_type="application/octet-stream",
        ).status_code
        == 200
    )
    assert auth_api_client.get(f"{url}/resume/").json()["offset"] == CHUNK_SIZE
    assert auth_api_client.get(f"{url}/").status_code == 404
    assert (
        auth_api_client.put(
            f"{url}/chunk/?offset=0",
            data[:CHUNK_SIZE],
            content_type="application/octet-stream",
        ).status_code
        == 409
    )
    assert (
        auth_api_client.post(f"{url}/complete/", {}, format="json").status_code
        == 400
    )
    assert (
        auth_api_client.put(
            f"{url}/chunk/?offset={CHUNK_SIZE}",
            data[CHUNK_SIZE:],
            content_type="application/octet-stream",
        ).status_code
        == 200
    )
    response = auth_api_client.post(f"{url}/complete/", {}, format="json")
    assert response.status_code == 200, response.content
    uploaded = UploadedFile.objects.get(pk=upload_id)
    assert uploaded.status == UploadStatus.COMPLETE
    with uploaded.content.open("rb") as handle:
        assert handle.read() == data
    compute_checksum.run(upload_id)
    uploaded.refresh_from_db()
    assert uploaded.md5sum == hashlib.md5(data).hexdigest()
    assert (
        auth_api_client.post(f"{url}/complete/", {}, format="json").json()[
            "id"
        ]
        == upload_id
    )
    assert (
        auth_api_client.get(f"{url}/resume/").json()["uploaded_file"]["id"]
        == upload_id
    )

    LevelFileFactory(
        level=LevelFactory(is_deleted=True), file=uploaded, version=1
    )
    assert auth_api_client.get(f"{url}/resume/").status_code == 404
    assert (
        auth_api_client.post(f"{url}/complete/", {}, format="json").status_code
        == 404
    )


@pytest.mark.django_db
def test_session_owner_is_enforced(
    auth_api_client: APIClient,
    get_auth_api_client: Callable[[User], APIClient],
) -> None:
    data = archive_bytes()
    upload_id = start(auth_api_client, len(data)).json()["id"]
    other = get_auth_api_client(UserFactory(username="other"))
    for suffix in ["resume", "complete"]:
        response = (
            other.get(f"/api/uploads/{upload_id}/{suffix}/")
            if suffix == "resume"
            else other.post(
                f"/api/uploads/{upload_id}/{suffix}/", {}, format="json"
            )
        )
        assert response.status_code == 404
    assert (
        other.put(
            f"/api/uploads/{upload_id}/chunk/?offset=0",
            data,
            content_type="application/octet-stream",
        ).status_code
        == 404
    )


@pytest.mark.django_db
def test_invalid_content_is_not_published(auth_api_client: APIClient) -> None:
    data = b"<html>not a zip</html>"
    upload_id = start(auth_api_client, len(data)).json()["id"]
    assert (
        auth_api_client.put(
            f"/api/uploads/{upload_id}/chunk/?offset=0",
            data,
            content_type="application/octet-stream",
        ).status_code
        == 200
    )
    assert (
        auth_api_client.post(
            f"/api/uploads/{upload_id}/complete/", {}, format="json"
        ).status_code
        == 400
    )
    assert auth_api_client.get(f"/api/uploads/{upload_id}/").status_code == 404
    assert (
        UploadedFile.objects.get(pk=upload_id).status == UploadStatus.PENDING
    )


@pytest.mark.django_db
def test_invalid_chunk_size_and_declared_limits_are_rejected(
    auth_api_client: APIClient,
) -> None:
    upload_id = start(auth_api_client, 10).json()["id"]
    response = auth_api_client.put(
        f"/api/uploads/{upload_id}/chunk/?offset=0",
        b"x" * 11,
        content_type="application/octet-stream",
    )
    assert response.status_code == 400
    assert (
        auth_api_client.get(f"/api/uploads/{upload_id}/resume/").json()[
            "offset"
        ]
        == 0
    )
    assert start(auth_api_client, 3 * 1024**3).status_code == 400
    assert start(auth_api_client, 0).status_code == 400


@pytest.mark.django_db
def test_expired_uploads_are_cleaned_up(auth_api_client: APIClient) -> None:
    data = archive_bytes()
    upload_id = start(auth_api_client, len(data)).json()["id"]
    auth_api_client.put(
        f"/api/uploads/{upload_id}/chunk/?offset=0",
        data,
        content_type="application/octet-stream",
    )
    session = UploadSession.objects.get(uploaded_file_id=upload_id)
    path = staging_path(session)
    UploadSession.objects.filter(pk=session.pk).update(
        last_updated=timezone.now() - timedelta(days=8)
    )
    assert (
        auth_api_client.get(f"/api/uploads/{upload_id}/resume/").status_code
        == 404
    )
    cleanup_expired()
    assert not UploadedFile.objects.filter(pk=upload_id).exists()
    assert not path.exists()


class MultipartBucket(FakeS3Client):
    def __init__(self) -> None:
        super().__init__()
        self.parts: dict[int, bytes] = {}
        self.completed: set[str] = set()
        self.signed: list[dict[str, Any]] = []

    def create_multipart_upload(self, **kwargs: Any) -> dict[str, str]:
        return {"UploadId": "multipart-1"}

    def generate_presigned_url(
        self, ClientMethod: str, ExpiresIn: int, Params: dict[str, Any]
    ) -> str:
        self.signed.append(Params)
        return "https://bucket.example/part"

    def list_parts(self, **kwargs: Any) -> dict[str, Any]:
        return {
            "Parts": [
                {
                    "PartNumber": number,
                    "Size": len(data),
                    "ETag": f'"etag-{number}"',
                }
                for number, data in sorted(self.parts.items())
            ]
        }

    def complete_multipart_upload(self, **kwargs: Any) -> dict[str, str]:
        key = kwargs["Key"]
        self.objects[key] = b"".join(
            self.parts[number] for number in sorted(self.parts)
        )
        self.completed.add(key)
        return {}

    def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        result = super().head_object(Bucket, Key)
        if Key in self.completed:
            result["ETag"] = '"multipart-etag-2"'
        return result

    def abort_multipart_upload(self, **kwargs: Any) -> dict[str, Any]:
        self.parts.clear()
        return {}


@pytest.mark.django_db
def test_s3_chunks_go_direct_and_checksum_is_deferred(
    auth_api_client: APIClient,
) -> None:
    data = archive_bytes(CHUNK_SIZE + 10)
    bucket = MultipartBucket()
    with (
        override_settings(
            USE_AWS_STORAGE=True,
            USE_PRESIGNED_UPLOADS=True,
            AWS_STORAGE_BUCKET_NAME="test",
        ),
        patch(
            "trcustoms.uploads.resumable.get_s3_client", return_value=bucket
        ),
        patch("trcustoms.uploads.presign.get_s3_client", return_value=bucket),
    ):
        response = start(auth_api_client, len(data))
        assert response.status_code == 200, response.content
        upload_id = response.json()["id"]
        assert response.json()["url"] == "https://bucket.example/part"
        assert bucket.signed[-1]["ContentLength"] == CHUNK_SIZE
        bucket.parts[1] = data[:CHUNK_SIZE]
        state = auth_api_client.get(f"/api/uploads/{upload_id}/resume/").json()
        assert state["offset"] == CHUNK_SIZE
        assert bucket.signed[-1]["PartNumber"] == 2
        bucket.parts[2] = data[CHUNK_SIZE:]
        with patch(
            "trcustoms.uploads.presign._compute_md5",
            wraps=presign._compute_md5,
        ) as checksum:
            response = auth_api_client.post(
                f"/api/uploads/{upload_id}/complete/", {}, format="json"
            )
            assert response.status_code == 200, response.content
            checksum.assert_not_called()
            assert response.json()["md5sum"] is None
            compute_checksum.run(upload_id)
            checksum.assert_called_once()
        assert (
            UploadedFile.objects.get(pk=upload_id).md5sum
            == hashlib.md5(data).hexdigest()
        )


@pytest.mark.django_db
def test_deduplication_preserves_archives_and_live_sessions() -> None:
    files = [
        UploadedFileFactory(
            upload_type=UploadType.LEVEL_COVER,
            content=SimpleUploadedFile("cover.png", b"same cover"),
        )
        for _ in range(3)
    ]
    archived = LevelFactory(is_deleted=True, cover=files[1])
    UploadSession.objects.create(
        uploaded_file=files[2],
        filename="cover.png",
        content_type="image/png",
        total_size=files[2].size,
    )
    merge_duplicate_files.run()
    archived.refresh_from_db()
    assert archived.cover_id == files[0].pk
    assert not UploadedFile.objects.filter(pk=files[1].pk).exists()
    assert UploadedFile.objects.filter(pk=files[2].pk).exists()
    assert UploadSession.objects.filter(uploaded_file=files[2]).exists()
