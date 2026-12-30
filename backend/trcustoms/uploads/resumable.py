"""Bounded local chunks and direct-to-S3 multipart upload sessions."""

import hashlib
import shutil
from datetime import timedelta
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound

from trcustoms.celery import app
from trcustoms.uploads import presign
from trcustoms.uploads.consts import MEGABYTE, UploadStatus
from trcustoms.uploads.models import UploadedFile, UploadSession
from trcustoms.uploads.storage import get_object_key, get_s3_client
from trcustoms.uploads.validation import (
    EXTENSION_MAP,
    MAGIC_PREFIX_SIZE,
    canonicalize_content_type,
    sniff_content_type,
    validate_upload,
)
from trcustoms.users.models import User

CHUNK_SIZE = 5 * MEGABYTE
SESSION_LIFETIME = timedelta(days=7)


class ResumableUnavailable(APIException):
    status_code = 409
    default_detail = "Direct bucket uploads are disabled."


class OffsetConflict(APIException):
    status_code = 409
    default_detail = "The upload offset changed. Fetch its current progress."


def staging_path(session: UploadSession) -> Path:
    directory = Path(settings.CACHE_DIR) / "upload_sessions"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{session.uploaded_file_id}.part"


def reserve(
    user: User, upload_type: str, content_type: str, size: int, filename: str
) -> UploadSession:
    if settings.USE_AWS_STORAGE and not presign.is_available():
        raise ResumableUnavailable
    content_type = canonicalize_content_type(content_type)
    validate_upload(upload_type, content_type, size)
    uploaded = UploadedFile(
        uploader=user,
        upload_type=upload_type,
        size=0,
        status=UploadStatus.PENDING,
    )
    name = uploaded.upload_to(f"upload{EXTENSION_MAP[content_type]}")
    uploaded.pending_key = (
        get_object_key(name) if presign.is_available() else name
    )
    multipart_id = None
    if presign.is_available():
        multipart_id = get_s3_client().create_multipart_upload(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=uploaded.pending_key,
            ContentType=content_type,
        )["UploadId"]
    try:
        with transaction.atomic():
            uploaded.save()
            return UploadSession.objects.create(
                uploaded_file=uploaded,
                filename=filename,
                content_type=content_type,
                total_size=size,
                multipart_id=multipart_id,
            )
    except Exception:
        if multipart_id:
            get_s3_client().abort_multipart_upload(
                Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                Key=uploaded.pending_key,
                UploadId=multipart_id,
            )
        raise


def bucket_parts(session: UploadSession) -> list[dict[str, Any]]:
    client = get_s3_client()
    kwargs = {
        "Bucket": settings.AWS_STORAGE_BUCKET_NAME,
        "Key": session.uploaded_file.pending_key,
        "UploadId": session.multipart_id,
    }
    parts = []
    while True:
        response = client.list_parts(**kwargs)
        parts.extend(response.get("Parts", []))
        if not response.get("IsTruncated"):
            break
        kwargs["PartNumberMarker"] = response["NextPartNumberMarker"]
    offset = 0
    for number, part in enumerate(parts, start=1):
        expected = min(CHUNK_SIZE, session.total_size - offset)
        if (
            part["PartNumber"] != number
            or expected <= 0
            or part["Size"] != expected
        ):
            raise serializers.ValidationError(
                {"content": "Stored upload parts are inconsistent."}
            )
        offset += part["Size"]
    session.offset = offset
    return parts


def progress(session: UploadSession) -> dict[str, Any]:
    uploaded = session.uploaded_file
    url = None
    headers = {}
    if uploaded.status == UploadStatus.COMPLETE:
        session.offset = session.total_size
    else:
        if session.last_updated < timezone.now() - SESSION_LIFETIME:
            raise NotFound("This upload session has expired.")
        if session.multipart_id:
            try:
                bucket_parts(session)
            except ClientError as error:
                # A lost completion response may leave the object already
                # assembled, but its database row still awaiting validation.
                if (
                    error.response.get("Error", {}).get("Code")
                    != "NoSuchUpload"
                ):
                    raise
                try:
                    head = get_s3_client().head_object(
                        Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                        Key=uploaded.pending_key,
                    )
                except ClientError as missing:
                    raise NotFound(
                        "The upload session is no longer available."
                    ) from missing
                if head["ContentLength"] != session.total_size:
                    raise serializers.ValidationError(
                        {"content": "Upload size mismatch."}
                    ) from error
                session.offset = session.total_size
        if session.offset < session.total_size:
            if session.multipart_id:
                url = get_s3_client().generate_presigned_url(
                    ClientMethod="upload_part",
                    ExpiresIn=presign.PUT_URL_EXPIRY,
                    Params={
                        "Bucket": settings.AWS_STORAGE_BUCKET_NAME,
                        "Key": uploaded.pending_key,
                        "UploadId": session.multipart_id,
                        "PartNumber": session.offset // CHUNK_SIZE + 1,
                        "ContentLength": min(
                            CHUNK_SIZE, session.total_size - session.offset
                        ),
                    },
                )
            else:
                url = (
                    f"/api/uploads/{uploaded.pk}/chunk/"
                    f"?offset={session.offset}"
                )
                headers = {"Content-Type": "application/octet-stream"}
        session.save(update_fields=["offset", "last_updated"])
    return {
        "id": uploaded.pk,
        "offset": session.offset,
        "size": session.total_size,
        "chunk_size": CHUNK_SIZE,
        "url": url,
        "headers": headers,
        "uploaded_file": (
            uploaded if uploaded.status == UploadStatus.COMPLETE else None
        ),
    }


def append_chunk(session: UploadSession, offset: int, data: bytes) -> None:
    if (
        session.multipart_id
        or session.uploaded_file.status != UploadStatus.PENDING
    ):
        raise serializers.ValidationError(
            {"content": "This upload cannot accept local chunks."}
        )
    if offset != session.offset:
        raise OffsetConflict
    expected = min(CHUNK_SIZE, session.total_size - offset)
    if not data or len(data) != expected:
        raise serializers.ValidationError(
            {"content": f"Expected {expected} bytes for this chunk."}
        )
    path = staging_path(session)
    if offset and (not path.exists() or path.stat().st_size < offset):
        raise serializers.ValidationError(
            {"content": "The staged upload is missing. Start a new upload."}
        )
    with path.open("r+b" if path.exists() else "w+b") as handle:
        # Discard bytes from a write whose DB transaction was interrupted.
        handle.truncate(offset)
        handle.seek(offset)
        handle.write(data)
        handle.flush()
    session.offset += len(data)
    session.save(update_fields=["offset", "last_updated"])


def complete_bucket(session: UploadSession) -> UploadedFile:
    uploaded = session.uploaded_file
    try:
        parts = bucket_parts(session)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") != "NoSuchUpload":
            raise
        parts = None  # The object may already have been assembled.
    if parts is not None:
        if session.offset != session.total_size:
            raise serializers.ValidationError(
                {"content": "The upload is not complete."}
            )
        get_s3_client().complete_multipart_upload(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=uploaded.pending_key,
            UploadId=session.multipart_id,
            MultipartUpload={
                "Parts": [
                    {
                        "ETag": part["ETag"],
                        "PartNumber": part["PartNumber"],
                    }
                    for part in parts
                ]
            },
        )
    size = get_s3_client().head_object(
        Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=uploaded.pending_key
    )["ContentLength"]
    if size != session.total_size:
        raise serializers.ValidationError({"content": "Upload size mismatch."})
    uploaded = presign.confirm(uploaded, defer_checksum=True)
    return uploaded


def complete_local(session: UploadSession) -> UploadedFile:
    uploaded = session.uploaded_file
    if session.offset != session.total_size:
        raise serializers.ValidationError(
            {"content": "The upload is not complete."}
        )
    target = Path(uploaded.content.storage.path(uploaded.pending_key))
    source = staging_path(session)
    path = source if source.exists() else target
    if not path.exists() or path.stat().st_size != session.total_size:
        raise serializers.ValidationError(
            {"content": "The staged upload is missing or incomplete."}
        )
    with path.open("rb") as handle:
        content_type = sniff_content_type(handle.read(MAGIC_PREFIX_SIZE))
    validate_upload(uploaded.upload_type, content_type, session.total_size)
    if EXTENSION_MAP[content_type] != Path(uploaded.pending_key).suffix:
        raise serializers.ValidationError(
            {"content": "File content does not match the declared type."}
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.exists():
        shutil.move(source, target)
    uploaded.content.name = uploaded.pending_key
    uploaded.pending_key = None
    uploaded.size = session.total_size
    uploaded.status = UploadStatus.COMPLETE
    uploaded.skip_checksum_recompute = True
    uploaded.save()
    return uploaded


def complete(session: UploadSession) -> UploadedFile:
    uploaded = session.uploaded_file
    if uploaded.status == UploadStatus.COMPLETE:
        return uploaded
    uploaded = (
        complete_bucket(session)
        if session.multipart_id
        else complete_local(session)
    )
    # Multipart ETags are not file MD5s. Compute the checksum off the request
    # path instead of downloading a multi-gigabyte object through a web worker.
    if uploaded.md5sum is None:
        transaction.on_commit(
            lambda: compute_checksum.delay(uploaded.pk), robust=True
        )
    return uploaded


@app.task
def compute_checksum(upload_id: int) -> None:
    uploaded = UploadedFile.objects.filter(
        pk=upload_id, status=UploadStatus.COMPLETE
    ).first()
    if uploaded is None or not uploaded.content:
        return
    if settings.USE_AWS_STORAGE:
        checksum = presign._compute_md5(
            get_s3_client(), get_object_key(uploaded.content.name)
        )
    else:
        digest = hashlib.md5()
        with uploaded.content.open("rb") as handle:
            for chunk in handle.chunks():
                digest.update(chunk)
        checksum = digest.hexdigest()
    UploadedFile.objects.filter(
        pk=upload_id, content=uploaded.content.name
    ).update(md5sum=checksum)


def discard(session: UploadSession) -> None:
    staging_path(session).unlink(missing_ok=True)
    if session.multipart_id and session.uploaded_file.pending_key:
        try:
            get_s3_client().abort_multipart_upload(
                Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                Key=session.uploaded_file.pending_key,
                UploadId=session.multipart_id,
            )
        except ClientError:
            pass


def cleanup_expired() -> None:
    for session in UploadSession.objects.filter(
        uploaded_file__status=UploadStatus.PENDING,
        last_updated__lt=timezone.now() - SESSION_LIFETIME,
    ).select_related("uploaded_file"):
        session.uploaded_file.delete()
    UploadSession.objects.filter(
        uploaded_file__status=UploadStatus.COMPLETE,
        last_updated__lt=timezone.now() - timedelta(days=1),
    ).delete()
