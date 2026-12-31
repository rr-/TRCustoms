from django.db import models
from django.db.models import Count, Q, UniqueConstraint
from django.db.models.functions import Lower
from django.utils import timezone

from trcustoms.audit_logs import registry
from trcustoms.common.models import DatesInfo
from trcustoms.levels.visibility import creative_ai_visibility


class EngineManager(models.Manager):
    def with_counts(
        self, hide_creative_ai: bool = False, author_id: int | None = None
    ) -> models.QuerySet:
        return self.annotate(
            level_count=Count(
                "level",
                filter=Q(
                    level__is_deleted=False,
                    level__is_approved=True,
                    level__release_date__lte=timezone.localdate(),
                )
                & (
                    creative_ai_visibility(author_id, "level__")
                    if hide_creative_ai
                    else Q()
                ),
            )
        )


@registry.register_model(name_getter=lambda instance: instance.name)
class Engine(DatesInfo):
    objects = EngineManager()
    position = models.IntegerField(default=1)
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["position"]
        constraints = [
            UniqueConstraint(Lower("name"), name="engine_name_unique"),
        ]
        default_permissions = []

    def __str__(self) -> str:
        return f"{self.name} (id={self.pk})"
