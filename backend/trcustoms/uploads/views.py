from typing import Any, BinaryIO

from django.db import transaction
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import BaseParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from trcustoms.common.serializers import EmptySerializer
from trcustoms.levels.models import Level
from trcustoms.mixins import PermissionsMixin
from trcustoms.tasks.convert_images import RECOMMENDED_SIZE, convert_image
from trcustoms.uploads import presign, resumable
from trcustoms.uploads.consts import UploadStatus, UploadType
from trcustoms.uploads.models import UploadedFile, UploadSession
from trcustoms.uploads.serializers import (
    UploadChunkOffsetSerializer,
    UploadedFileDetailsSerializer,
    UploadPresignRequestSerializer,
    UploadPresignResponseSerializer,
    UploadSessionRequestSerializer,
    UploadSessionResponseSerializer,
)
from trcustoms.utils import stream_file_field


def schedule_image_conversion_if_needed(uploaded_file: UploadedFile) -> None:
    if uploaded_file.upload_type not in {
        UploadType.LEVEL_SCREENSHOT,
        UploadType.LEVEL_COVER,
    }:
        return

    if uploaded_file.size <= RECOMMENDED_SIZE:
        return

    convert_image.apply_async((uploaded_file.id,), countdown=30)


def get_accessible_upload(request: Request, pk: int | str) -> UploadedFile:
    uploaded_file = get_object_or_404(
        UploadedFile, pk=pk, status=UploadStatus.COMPLETE
    )
    if uploaded_file.upload_type != UploadType.LEVEL_FILE:
        return uploaded_file
    user = request.user
    if (
        Level.all_objects.filter(
            is_deleted=True, files__file=uploaded_file
        ).exists()
        and not Level.objects.filter(files__file=uploaded_file).exists()
    ):
        raise NotFound
    if user.is_authenticated and uploaded_file.uploader_id == user.pk:
        return uploaded_file
    if (
        Level.objects.visible_to(user)
        .filter(files__file=uploaded_file)
        .exists()
    ):
        return uploaded_file
    raise NotFound


class UploadChunkParser(BaseParser):
    media_type = "application/octet-stream"

    def parse(
        self,
        stream: BinaryIO,
        media_type: str | None = None,
        parser_context: dict[str, Any] | None = None,
    ) -> bytes:
        return stream.read(resumable.CHUNK_SIZE + 1)


@extend_schema_view(
    file=extend_schema(
        request=EmptySerializer,
        responses={status.HTTP_200_OK: EmptySerializer},
    )
)
class UploadViewSet(PermissionsMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    permission_classes_by_action = {
        "retrieve": [AllowAny],
        "file": [AllowAny],
    }
    serializer_class = UploadedFileDetailsSerializer

    parser_classes = [MultiPartParser, JSONParser]

    def create(self, request) -> Response:
        uploaded_file = UploadedFile(uploader=request.user)
        serializer = UploadedFileDetailsSerializer(
            uploaded_file, data=request.data
        )
        if serializer.is_valid():
            serializer.save()
            schedule_image_conversion_if_needed(uploaded_file)
            return Response(serializer.data, status.HTTP_200_OK)
        return Response(serializer.errors, status.HTTP_400_BAD_REQUEST)

    def retrieve(self, request, pk) -> Response:
        uploaded_file = get_accessible_upload(request, pk)
        return Response(
            UploadedFileDetailsSerializer(uploaded_file).data,
            status.HTTP_200_OK,
        )

    @extend_schema(
        request=UploadSessionRequestSerializer,
        responses=UploadSessionResponseSerializer,
    )
    @action(detail=False, methods=["post"])
    def resumable(self, request: Request) -> Response:
        serializer = UploadSessionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = resumable.reserve(
            user=request.user, **serializer.validated_data
        )
        return Response(
            UploadSessionResponseSerializer(resumable.progress(session)).data
        )

    @extend_schema(responses=UploadSessionResponseSerializer)
    @action(detail=True, methods=["get"])
    def resume(self, request: Request, pk: int | str) -> Response:
        with transaction.atomic():
            session = get_object_or_404(
                UploadSession.objects.select_for_update().select_related(
                    "uploaded_file"
                ),
                uploaded_file_id=pk,
                uploaded_file__uploader=request.user,
            )
            if session.uploaded_file.status == UploadStatus.COMPLETE:
                get_accessible_upload(request, pk)
            return Response(
                UploadSessionResponseSerializer(
                    resumable.progress(session)
                ).data
            )

    @extend_schema(
        parameters=[UploadChunkOffsetSerializer],
        request={
            "application/octet-stream": {"type": "string", "format": "binary"}
        },
        responses=EmptySerializer,
    )
    @action(detail=True, methods=["put"], parser_classes=[UploadChunkParser])
    def chunk(self, request: Request, pk: int | str) -> Response:
        serializer = UploadChunkOffsetSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = request.data
        with transaction.atomic():
            session = get_object_or_404(
                UploadSession.objects.select_for_update().select_related(
                    "uploaded_file"
                ),
                uploaded_file_id=pk,
                uploaded_file__uploader=request.user,
            )
            resumable.append_chunk(
                session, serializer.validated_data["offset"], data
            )
        return Response({})

    @extend_schema(
        request=EmptySerializer, responses=UploadedFileDetailsSerializer
    )
    @action(detail=True, methods=["post"])
    def complete(self, request: Request, pk: int | str) -> Response:
        with transaction.atomic():
            session = get_object_or_404(
                UploadSession.objects.select_for_update().select_related(
                    "uploaded_file"
                ),
                uploaded_file_id=pk,
                uploaded_file__uploader=request.user,
            )
            if session.uploaded_file.status == UploadStatus.COMPLETE:
                get_accessible_upload(request, pk)
            uploaded = resumable.complete(session)
        schedule_image_conversion_if_needed(uploaded)
        return Response(UploadedFileDetailsSerializer(uploaded).data)

    @extend_schema(
        request=UploadPresignRequestSerializer,
        responses={
            status.HTTP_200_OK: UploadPresignResponseSerializer,
            status.HTTP_409_CONFLICT: EmptySerializer,
        },
    )
    @action(detail=False, methods=["post"])
    def presign(self, request) -> Response:
        """Reserve a key and hand back a URL to PUT the file to directly.

        Answers 409 where uploads are stored on the local filesystem and no
        bucket exists to upload to, which tells the client to fall back to
        posting the file to this endpoint instead.
        """
        serializer = UploadPresignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            reserved = presign.reserve(
                user=request.user, **serializer.validated_data
            )
        except presign.PresignUnavailable:
            return Response(
                {"detail": "Presigned uploads are not available."},
                status.HTTP_409_CONFLICT,
            )

        return Response(
            UploadPresignResponseSerializer(
                {
                    "id": reserved.uploaded_file.id,
                    "url": reserved.url,
                    "method": "PUT",
                    "headers": reserved.headers,
                    "expires_in": reserved.expires_in,
                }
            ).data,
            status.HTTP_200_OK,
        )

    @extend_schema(
        request=EmptySerializer,
        responses={status.HTTP_200_OK: UploadedFileDetailsSerializer},
    )
    @action(detail=True, methods=["post"])
    def confirm(self, request, pk) -> Response:
        """Validate a presigned upload and attach it to its row."""
        uploaded_file = get_object_or_404(
            UploadedFile,
            pk=pk,
            uploader=request.user,
            status=UploadStatus.PENDING,
        )
        uploaded_file = presign.confirm(uploaded_file)
        schedule_image_conversion_if_needed(uploaded_file)
        return Response(
            UploadedFileDetailsSerializer(uploaded_file).data,
            status.HTTP_200_OK,
        )

    @action(detail=True)
    def file(self, request, pk) -> Response:
        uploaded_file = get_accessible_upload(request, pk)
        return stream_file_field(
            uploaded_file.content, ["upload"], as_attachment=False
        )
