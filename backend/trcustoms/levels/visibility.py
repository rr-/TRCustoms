"""SQL predicates shared by catalogue queries and aggregate counts."""

from django.apps import apps
from django.db.models import Exists, OuterRef, Q


def creative_ai_visibility(author_id: int | None, prefix: str = "") -> Q:
    visible = Q(**{f"{prefix}has_creative_ai": False})
    if author_id is not None:
        # Resolve lazily: Level imports the genre/tag models that use this
        # predicate for counts, so importing Level here would create a cycle.
        level = apps.get_model("levels", "Level", require_ready=False)
        authored = level.authors.through.objects.filter(
            level_id=OuterRef(f"{prefix}pk"), user_id=author_id
        )
        visible |= Q(Exists(authored))
    return visible
