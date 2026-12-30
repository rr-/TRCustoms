from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from trcustoms.levels.tests.factories import LevelFactory, LevelFileFactory
from trcustoms.uploads.consts import UploadType
from trcustoms.uploads.tests.factories import UploadedFileFactory


@pytest.mark.django_db
@pytest.mark.parametrize("rejected", [False, True])
@override_settings(MIN_SCREENSHOTS=0, MIN_GENRES=0, MIN_TAGS=0, MIN_AUTHORS=0)
def test_updates_before_approval_replace_version_one(
    auth_api_client: APIClient, rejected: bool
) -> None:
    level = LevelFactory(
        authors=[auth_api_client.user],
        is_approved=False,
        rejection_reason="Please fix this" if rejected else None,
    )
    first = LevelFileFactory(level=level, version=1)
    for _ in range(2):
        file = UploadedFileFactory(upload_type=UploadType.LEVEL_FILE)
        response = auth_api_client.patch(
            f"/api/levels/{level.pk}/", {"file_id": file.pk}, format="json"
        )
        assert response.status_code == 200, response.content
        assert [
            (row["id"], row["version"]) for row in response.json()["files"]
        ] == [(first.pk, 1)]
        first.refresh_from_db()
        assert first.file_id == file.pk
        level.refresh_from_db()
        assert level.last_file_id == first.pk
        assert level.last_user_content_updated is None


@pytest.mark.django_db
def test_first_approval_releases_version_hold_even_if_rejected_later() -> None:
    level = LevelFactory(
        is_approved=False,
        release_date=timezone.localdate() + timedelta(days=1),
    )
    first = UploadedFileFactory(upload_type=UploadType.LEVEL_FILE)
    level.add_file(first)
    level.is_approved = True
    level.save(update_fields=["is_approved"])
    level.refresh_from_db()
    assert level.has_been_approved
    level.is_approved = False
    level.save()
    level.add_file(UploadedFileFactory(upload_type=UploadType.LEVEL_FILE))
    assert list(level.files.values_list("version", flat=True)) == [1, 2]
    level.add_file(first)
    assert list(level.files.values_list("version", flat=True)) == [1, 2, 3]


@pytest.mark.django_db
def test_existing_preapproval_versions_collapse_on_replacement() -> None:
    level = LevelFactory(is_approved=False)
    first = LevelFileFactory(level=level, version=1)
    LevelFileFactory(level=level, version=2)
    file = UploadedFileFactory(upload_type=UploadType.LEVEL_FILE)
    level.add_file(file)
    assert list(level.files.values_list("pk", "version", "file_id")) == [
        (first.pk, 1, file.pk)
    ]


@pytest.mark.django_db
def test_resubmitting_same_file_does_not_create_version() -> None:
    level = LevelFactory()
    first = LevelFileFactory(level=level, version=1)
    level.add_file(first.file)
    assert level.files.count() == 1
