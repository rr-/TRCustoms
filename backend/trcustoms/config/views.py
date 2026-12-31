from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from trcustoms.common.models import Country
from trcustoms.config.consts import FeatureFlagName
from trcustoms.config.models import FeatureFlag
from trcustoms.config.serializers import ConfigSerializer
from trcustoms.direct_messages.logic import get_administrator
from trcustoms.direct_messages.models import Message
from trcustoms.engines.models import Engine
from trcustoms.genres.models import Genre
from trcustoms.levels.consts import FeatureType
from trcustoms.levels.models import Level, LevelDifficulty, LevelDuration
from trcustoms.levels.preferences import hides_creative_ai
from trcustoms.levels.serializers import FeaturedLevelsSerializer
from trcustoms.news.models import GlobalMessage, News
from trcustoms.ratings.models import Rating, RatingTemplateQuestion
from trcustoms.reviews.models import Review
from trcustoms.tags.models import Tag
from trcustoms.tasks.update_featured_levels import get_featured_level
from trcustoms.users.models import User
from trcustoms.walkthroughs.consts import WalkthroughStatus
from trcustoms.walkthroughs.models import Walkthrough

CONFIG_CACHE_KEY = "config_data"
CONFIG_CACHE_TIMEOUT = 60


def get_model_field_limit(model: type, field_name: str) -> int | None:
    return model._meta.get_field(field_name).max_length


def get_markdown_field_limits() -> dict[str, int | None]:
    return {
        "review_text": get_model_field_limit(Review, "text"),
        "level_description": get_model_field_limit(Level, "description"),
        "user_bio": get_model_field_limit(User, "bio"),
        "news_text": get_model_field_limit(News, "text"),
        "walkthrough_text": get_model_field_limit(Walkthrough, "text"),
        "message_text": get_model_field_limit(Message, "text"),
    }


def get_walkthrough_stats(hide_creative_ai: bool = False) -> dict[str, int]:
    qs = Level.objects.public()
    if hide_creative_ai:
        qs = qs.filter(has_creative_ai=False)
    return dict(
        video_and_text=qs.with_both_walkthroughs().distinct().count(),
        video=qs.with_video_only_walkthroughs().distinct().count(),
        text=qs.with_text_only_walkthroughs().distinct().count(),
        none=qs.with_no_walkthroughs().distinct().count(),
    )


def get_rating_stats(hide_creative_ai: bool = False) -> list[dict[str, Any]]:
    qs = (
        Level.objects.filter(
            **({"has_creative_ai": False} if hide_creative_ai else {})
        )
        .exclude(rating_class=None)
        .values(
            "rating_class__id",
            "rating_class__position",
            "rating_class__name",
        )
        .annotate(level_count=Count("rating_class"))
        .order_by("level_count")
    )

    return [
        dict(
            rating_class=dict(
                id=item["rating_class__id"],
                position=item["rating_class__position"],
                name=item["rating_class__name"],
            ),
            level_count=item["level_count"],
        )
        for item in qs
    ]


def get_features() -> dict[str, bool]:
    return {name: False for name in FeatureFlagName} | dict(
        FeatureFlag.objects.values_list("name", "is_enabled")
    )


def get_config_data(hide_creative_ai: bool = False) -> dict[str, Any]:
    levels = Level.objects.all()
    if hide_creative_ai:
        levels = levels.filter(has_creative_ai=False)
    message_obj = GlobalMessage.objects.first()
    global_message = message_obj.message if message_obj else None
    context = dict(
        countries=Country.objects.order_by("name"),
        tags=Tag.objects.with_counts(hide_creative_ai=hide_creative_ai),
        genres=Genre.objects.with_counts(hide_creative_ai=hide_creative_ai),
        engines=Engine.objects.with_counts(
            hide_creative_ai=hide_creative_ai
        ).order_by("position"),
        difficulties=LevelDifficulty.objects.order_by("position"),
        durations=LevelDuration.objects.order_by("position"),
        rating_questions=RatingTemplateQuestion.objects.all(),
        limits=dict(
            markdown_fields=get_markdown_field_limits(),
            min_genres=settings.MIN_GENRES,
            max_genres=settings.MAX_GENRES,
            min_tags=settings.MIN_TAGS,
            max_tags=settings.MAX_TAGS,
            min_screenshots=settings.MIN_SCREENSHOTS,
            max_screenshots=settings.MAX_SCREENSHOTS,
            min_showcase_links=settings.MIN_SHOWCASE_LINKS,
            max_showcase_links=settings.MAX_SHOWCASE_LINKS,
            min_authors=settings.MIN_AUTHORS,
            max_authors=settings.MAX_AUTHORS,
            max_tag_length=settings.MAX_TAG_LENGTH,
            max_release_delay_days=settings.MAX_RELEASE_DELAY_DAYS,
        ),
        stats=dict(
            total_levels=levels.public().count(),
            total_ratings=Rating.objects.filter(level__in=levels).count(),
            total_reviews=Review.objects.filter(level__in=levels).count(),
            total_walkthroughs=Walkthrough.objects.filter(
                status=WalkthroughStatus.APPROVED,
                level__in=levels.public(),
            ).count(),
            total_downloads=(
                levels.aggregate(
                    total_download_count=Sum("download_count")
                ).get("total_download_count")
            ),
            walkthroughs=get_walkthrough_stats(
                hide_creative_ai=hide_creative_ai
            ),
            ratings=get_rating_stats(hide_creative_ai=hide_creative_ai),
        ),
        global_message=global_message,
        server_date=timezone.localdate(),
        administrator=get_administrator(),
        features=get_features(),
    )
    return ConfigSerializer(instance=context).data


def get_cached_config_data(hide_creative_ai: bool = False) -> dict[str, Any]:
    key = (
        f"{CONFIG_CACHE_KEY}:hide_creative_ai"
        if hide_creative_ai
        else CONFIG_CACHE_KEY
    )
    if (data := cache.get(key)) is None:
        data = (
            get_config_data(hide_creative_ai=True)
            if hide_creative_ai
            else get_config_data()
        )
        cache.set(key, data, CONFIG_CACHE_TIMEOUT)
    return data


def clear_config_cache() -> None:
    cache.delete_many(
        [CONFIG_CACHE_KEY, f"{CONFIG_CACHE_KEY}:hide_creative_ai"]
    )


class ConfigView(APIView):
    # A plain APIView (not a ViewSet list action) so the schema describes a
    # single Config object rather than a list of them.
    permission_classes = [AllowAny]

    @extend_schema(responses=ConfigSerializer)
    def get(self, request) -> Response:
        return Response(
            {
                **get_cached_config_data(
                    hide_creative_ai=hides_creative_ai(request)
                ),
                "server_date": timezone.localdate().isoformat(),
            },
            status.HTTP_200_OK,
        )


class FeaturedLevelsView(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = FeaturedLevelsSerializer

    def get_object(self):
        return {
            "monthly_hidden_gem": get_featured_level(
                FeatureType.MONTHLY_HIDDEN_GEM,
                hide_creative_ai=hides_creative_ai(self.request),
            ),
            "level_of_the_day": get_featured_level(
                FeatureType.LEVEL_OF_THE_DAY,
                hide_creative_ai=hides_creative_ai(self.request),
            ),
            "best_in_genre": get_featured_level(
                FeatureType.BEST_IN_GENRE,
                hide_creative_ai=hides_creative_ai(self.request),
            ),
            "new_release": get_featured_level(
                FeatureType.NEW_RELEASE,
                hide_creative_ai=hides_creative_ai(self.request),
            ),
        }
