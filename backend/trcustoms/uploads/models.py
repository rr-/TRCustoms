import uuid
from pathlib import Path

from django.db import models

from trcustoms.common.models import DatesInfo
from trcustoms.uploads.consts import UploadStatus, UploadType
from trcustoms.uploads.storage import get_user_upload_storage

user_upload_storage = get_user_upload_storage()


class UploadedFile(DatesInfo):
    class Meta:
        default_permissions = []

    def get_upload_directory(self) -> str:
        match self.upload_type:
            case UploadType.USER_PICTURE:
                return "avatars"
            case UploadType.LEVEL_COVER:
                return "level_images"
            case UploadType.LEVEL_SCREENSHOT:
                return "level_images"
            case UploadType.LEVEL_FILE:
                return "levels"
            case UploadType.ATTACHMENT:
                return "attachments"
            case UploadType.EVENT_COVER:
                return "event_covers"
            case _:
                raise ValueError("unknown upload type")

    def upload_to(self, filename):
        extension = Path(filename).suffix
        return str(
            Path(self.get_upload_directory()) / f"{uuid.uuid4()}{extension}"
        )

    uploader = models.ForeignKey(
        "users.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_files",
    )
    upload_type = models.CharField(
        choices=UploadType.choices,
        max_length=2,
    )
    content = models.FileField(
        blank=True, null=True, upload_to=upload_to, storage=user_upload_storage
    )
    md5sum = models.CharField(max_length=36, blank=True, null=True)
    size = models.BigIntegerField()
    status = models.CharField(
        choices=UploadStatus.choices,
        max_length=2,
        default=UploadStatus.COMPLETE,
    )

    pending_key = models.CharField(max_length=255, blank=True, null=True)

    skip_checksum_recompute = False

    def __str__(self) -> str:
        return f"Uploaded file (id={self.pk}, upload_type={self.upload_type})"


class UploadSession(DatesInfo):
    uploaded_file = models.OneToOneField(
        UploadedFile, on_delete=models.CASCADE, related_name="resume_session"
    )
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=255)
    total_size = models.PositiveBigIntegerField()
    offset = models.PositiveBigIntegerField(default=0)
    multipart_id = models.TextField(null=True, blank=True)

    class Meta:
        default_permissions = []
