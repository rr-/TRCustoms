from collections.abc import Iterable

from django.db.models import CharField, Q
from django.db.models.functions import Cast
from rest_framework import mixins, viewsets
from rest_framework.exceptions import ValidationError

from trcustoms.audit_logs.models import AuditLog
from trcustoms.audit_logs.serializers import AuditLogListingSerializer
from trcustoms.levels.models import Level
from trcustoms.mixins import PermissionsMixin
from trcustoms.permissions import AllowNone, HasPermission
from trcustoms.ratings.models import Rating
from trcustoms.reviews.models import Review
from trcustoms.users.models import UserPermission
from trcustoms.utils import parse_bool, parse_int
from trcustoms.walkthroughs.models import Walkthrough


def split_terms(search: str) -> Iterable[str]:
    for term in search.split():
        if term:
            yield term


def filter_queryset_state(qs, states: str | None):
    q_obj = Q(pk=None)
    for state in states.split(","):
        match state:
            case (
                "activated"
                | "approved"
                | "created"
                | "deleted"
                | "hidden"
                | "merged"
                | "rejected"
                | "updated"
                | "published"
            ):
                q_obj |= Q(changes__regex=rf"\y{state.title()}\y")
            case "banned":
                q_obj |= Q(changes__regex=r"\yBanned\y")
                q_obj |= Q(changes__regex=r"\yUnbanned\y")
            case "sent":
                q_obj |= Q(changes__regex=r"\ySent from\y")
            case "confirmed_email":
                q_obj |= Q(changes__iregex=r"\yConfirmed email\y")
            case _:
                raise ValidationError({"detail": f"Unknown state: {state}"})
    return qs.filter(q_obj)


def filter_queryset_search(qs, search: str | None):
    if not search:
        return qs
    for term in split_terms(search):
        if ":" in term:
            model_name, changes = term.split(":", maxsplit=1)
            qs = qs.filter(object_type__model=model_name)
            qs = filter_queryset_state(qs, changes)
        else:
            qs = qs.filter(changes__icontains=term)
    return qs


def filter_queryset_user_search(qs, search: str | None):
    if not search:
        return qs
    for term in split_terms(search):
        qs = qs.filter(
            Q(change_author__username__icontains=term)
            | Q(change_author__first_name__icontains=term)
            | Q(change_author__last_name__icontains=term)
        )
    return qs


def filter_queryset_object_search(qs, search: str | None):
    if not search:
        return qs
    for term in split_terms(search):
        qs = qs.filter(
            Q(object_type__model__icontains=term)
            | Q(object_name__icontains=term)
            | Q(object_id=parse_int(term))
        )
    return qs


class AuditLogViewSet(
    PermissionsMixin, mixins.ListModelMixin, viewsets.GenericViewSet
):
    queryset = AuditLog.objects.all()
    serializer_class = AuditLogListingSerializer
    ordering = ["-created", "-pk"]

    permission_classes = [AllowNone]
    permission_classes_by_action = {
        "list": [HasPermission(UserPermission.REVIEW_AUDIT_LOGS)],
    }

    def get_queryset(self):
        qs = super().get_queryset()
        for model in (Level, Rating, Review, Walkthrough):
            hidden = (
                Level.all_objects.filter(is_deleted=True)
                if model is Level
                else model.objects.filter(level__is_deleted=True)
            )
            hidden_ids = hidden.annotate(
                audit_id=Cast("pk", CharField())
            ).values("audit_id")
            qs = qs.exclude(
                object_type__app_label=model._meta.app_label,
                object_type__model=model._meta.model_name,
                object_id__in=hidden_ids,
            )

        qs = filter_queryset_search(
            qs, self.request.query_params.get("search")
        )
        qs = filter_queryset_user_search(
            qs, self.request.query_params.get("user_search")
        )
        qs = filter_queryset_object_search(
            qs, self.request.query_params.get("object_search")
        )

        if (
            is_action_required := parse_bool(
                self.request.query_params.get("is_action_required")
            )
        ) is not None:
            qs = qs.filter(is_action_required=is_action_required)

        qs = qs.prefetch_related(
            "change_author", "change_author__picture", "object_type"
        )

        return qs
