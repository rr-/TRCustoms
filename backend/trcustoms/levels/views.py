import random
from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpResponseRedirect
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from storages.utils import clean_name

from trcustoms.common.serializers import EmptySerializer
from trcustoms.levels.downloads import is_level_file_download_token_valid
from trcustoms.levels.filters import filter_levels_queryset
from trcustoms.levels.logic import (
    approve_level,
    get_category_ratings,
    increment_download_counter,
    reject_level,
)
from trcustoms.levels.models import Level, LevelFile
from trcustoms.levels.preferences import filter_creative_ai, hides_creative_ai
from trcustoms.levels.serializers import (
    LevelDetailsSerializer,
    LevelListingSerializer,
    LevelNestedSerializer,
    LevelRatingStatsSerializer,
    LevelRejectionSerializer,
)
from trcustoms.mixins import (
    AuditLogModelWatcherMixin,
    MultiSerializerMixin,
    PermissionsMixin,
)
from trcustoms.permissions import (
    AllowNone,
    HasPermission,
    IsAccessingOwnResource,
    has_permission,
)
from trcustoms.ratings.consts import RatingType
from trcustoms.uploads.storage import get_s3_client
from trcustoms.users.models import UserPermission
from trcustoms.utils import slugify, stream_file_field


@extend_schema_view(
    approve=extend_schema(
        request=EmptySerializer,
        responses={status.HTTP_200_OK: EmptySerializer},
    ),
    reject=extend_schema(
        request=LevelRejectionSerializer,
        responses={status.HTTP_200_OK: EmptySerializer},
    ),
)
class LevelViewSet(
    AuditLogModelWatcherMixin,
    PermissionsMixin,
    MultiSerializerMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [AllowNone]
    permission_classes_by_action = {
        "retrieve": [AllowAny],
        "list": [AllowAny],
        "random": [AllowAny],
        "create": [HasPermission(UserPermission.UPLOAD_LEVELS)],
        "update": [
            HasPermission(UserPermission.EDIT_LEVELS) | IsAccessingOwnResource
        ],
        "partial_update": [
            HasPermission(UserPermission.EDIT_LEVELS) | IsAccessingOwnResource
        ],
        "destroy": [HasPermission(UserPermission.DELETE_LEVELS)],
        "approve": [HasPermission(UserPermission.EDIT_LEVELS)],
        "reject": [HasPermission(UserPermission.EDIT_LEVELS)],
        "rating_stats": [AllowAny],
    }
    audit_log_review_create = True

    queryset = Level.objects.prefetch_related(
        "engine",
        "authors",
        "authors__picture",
        "uploader",
        "uploader__picture",
        "genres",
        "tags",
        "duration",
        "difficulty",
        "last_file",
        "last_file__file",
        "screenshots",
        "screenshots__file",
        "external_links",
        "cover",
        "rating_class",
    )

    serializer_class = LevelListingSerializer
    serializer_class_by_action = {
        "retrieve": LevelDetailsSerializer,
        "update": LevelDetailsSerializer,
        "partial_update": LevelDetailsSerializer,
        "create": LevelDetailsSerializer,
    }

    ordering_fields = []
    search_fields = [
        "name",
        "authors__username",
        "authors__first_name",
        "authors__last_name",
        "^genres__name",
        "^tags__name",
        "=engine__name",
    ]

    def get_object(self):
        auth_user = self.request.user
        obj = get_object_or_404(
            filter_creative_ai(self.queryset, self.request),
            pk=self.kwargs["pk"],
        )
        self.check_object_permissions(self.request, obj)

        is_author = auth_user and obj.authors.filter(pk=auth_user.pk).exists()
        if (
            not has_permission(auth_user, UserPermission.VIEW_PENDING_LEVELS)
            and not obj.is_public
            and (not is_author)
        ):
            raise PermissionDenied

        return obj

    def get_queryset(self):
        auth_user = self.request.user
        queryset = super().get_queryset()
        queryset = filter_levels_queryset(
            queryset,
            self.request.query_params,
            auth_user,
        )
        return filter_creative_ai(queryset.visible_to(auth_user), self.request)

    @extend_schema(responses=LevelNestedSerializer)
    @action(
        detail=False,
        methods=["get"],
        pagination_class=None,
        filter_backends=[],
    )
    def random(self, request: Request) -> Response:
        # Return a concrete public level; clients put its URL in history.
        levels = filter_creative_ai(Level.objects.public(), request).order_by(
            "pk"
        )
        count = levels.count()
        if count == 0:
            raise NotFound("No public levels are available.")
        level = levels.select_related("cover")[random.randrange(count)]
        return Response(LevelNestedSerializer(level).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk: int) -> Response:
        level = self.get_object()
        approve_level(level, request)
        return Response({}, status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk: int) -> Response:
        serializer = LevelRejectionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status.HTTP_400_BAD_REQUEST)
        level = self.get_object()
        reason = serializer.validated_data["reason"]
        reject_level(level, request, reason)
        return Response({})

    @extend_schema(responses=LevelRatingStatsSerializer)
    @action(detail=True, methods=["get"])
    def rating_stats(self, request, pk: int) -> Response:
        level = self.get_object()

        data = {
            "trc_rating_count": level.ratings.filter(
                rating_type=RatingType.TRC
            ).count(),
            "trle_rating_count": level.ratings.filter(
                rating_type=RatingType.TRLE
            ).count(),
            "categories": get_category_ratings(level),
        }

        serializer = LevelRatingStatsSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.data)


class LevelFileViewSet(viewsets.GenericViewSet):
    permission_classes = [AllowAny]
    queryset = LevelFile.objects.filter(level__is_deleted=False)
    lookup_value_regex = r"\d+"
    serializer_class = EmptySerializer
    pagination_class = None

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    @action(detail=True)
    def download(self, request, pk: int) -> Response:
        file = LevelFile.objects.filter(pk=pk).select_related("level").first()
        if file is not None and (
            file.level.is_deleted
            or (
                hides_creative_ai(request)
                and file.level.has_creative_ai
                and not filter_creative_ai(
                    Level.objects.filter(pk=file.level_id), request
                ).exists()
            )
        ):
            raise Http404
        if (
            file is None
            or not file.file
            or not (
                file.level.is_public
                or is_level_file_download_token_valid(
                    file.pk, request.query_params.get("token", "")
                )
                or Level.objects.visible_to(request.user)
                .filter(pk=file.level_id)
                .exists()
            )
        ):
            return HttpResponseRedirect(
                redirect_to=settings.HOST_SITE + "/404"
            )

        parts = [f"{pk}", file.level.name]
        if file.version > 1:
            parts.append(f"V{file.version}")
        parts.extend(file.level.authors.values_list("username", flat=True))

        increment_download_counter(file, request)

        if not settings.USE_AWS_STORAGE:
            return stream_file_field(
                file.file.content, parts, as_attachment=True
            )

        file_field = file.file.content

        path = Path(file_field.name)
        filename = "-".join(map(slugify, parts)) + path.suffix

        parameters = {
            "ResponseContentDisposition": (f"attachment; filename={filename}"),
        }

        client = get_s3_client()

        url = client.generate_presigned_url(
            ClientMethod="get_object",
            ExpiresIn=60,
            Params={
                "Bucket": file_field.storage.bucket_name,
                "Key": file_field.storage._normalize_name(
                    clean_name(file_field.name)
                ),
                **parameters,
            },
        )

        return HttpResponseRedirect(redirect_to=url)
