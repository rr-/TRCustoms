from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from trcustoms.community_events.models import Event, Winner
from trcustoms.levels.preferences import filter_creative_ai
from trcustoms.levels.serializers import LevelListingSerializer
from trcustoms.uploads.serializers import UploadedFileNestedSerializer
from trcustoms.users.serializers import UserNestedSerializer


class WinnerSerializer(serializers.ModelSerializer):
    user = UserNestedSerializer(read_only=True)

    class Meta:
        model = Winner
        fields = ["place", "user"]


class EventListingSerializer(serializers.ModelSerializer):
    cover_image = UploadedFileNestedSerializer(read_only=True)
    level_count = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Event
        fields = [
            "id",
            "name",
            "subtitle",
            "cover_image",
            "year",
            "level_count",
            "created",
            "last_updated",
        ]

    def get_level_count(self, instance: Event) -> int:
        if hasattr(instance, "level_count"):
            return instance.level_count
        return filter_creative_ai(
            instance.levels.public(), self.context.get("request")
        ).count()


class EventDetailsSerializer(EventListingSerializer):
    host = UserNestedSerializer(read_only=True)
    winners = WinnerSerializer(read_only=True, many=True)
    about = serializers.CharField(read_only=True)
    levels = serializers.SerializerMethodField()

    class Meta(EventListingSerializer.Meta):
        fields = EventListingSerializer.Meta.fields + [
            "about",
            "host",
            "winners",
            "levels",
        ]

    @extend_schema_field(LevelListingSerializer(many=True))
    def get_levels(self, instance: Event) -> list[dict]:
        """Only include public levels (exclude pending and scheduled)."""
        qs = filter_creative_ai(
            instance.levels.public(), self.context.get("request")
        )
        return LevelListingSerializer(qs, many=True, context=self.context).data
