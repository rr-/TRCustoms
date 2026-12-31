from django.db.models import QuerySet
from rest_framework import mixins, viewsets
from rest_framework.permissions import AllowAny

from trcustoms.engines.models import Engine
from trcustoms.engines.serializers import EngineListingSerializer
from trcustoms.levels.preferences import (
    creative_ai_author_id,
    hides_creative_ai,
)


class EngineViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [AllowAny]
    queryset = Engine.objects.with_counts()
    serializer_class = EngineListingSerializer
    search_fields = ["name"]
    ordering_fields = ["name", "level_count", "created", "last_updated"]

    def get_queryset(self) -> QuerySet[Engine]:
        return Engine.objects.with_counts(
            hide_creative_ai=hides_creative_ai(self.request),
            author_id=creative_ai_author_id(self.request),
        )
