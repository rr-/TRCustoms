"""Request-scoped browsing preferences, independent of access permissions."""

from collections.abc import Callable
from typing import TypeVar

from django.db.models import Model, QuerySet
from django.http import HttpRequest, HttpResponse
from django.utils.cache import patch_vary_headers
from rest_framework.request import Request

from trcustoms.levels.visibility import creative_ai_visibility

PREFERENCE_HEADER = "X-Hide-Creative-AI"
TModel = TypeVar("TModel", bound=Model)


def hides_creative_ai(request: Request | HttpRequest | None) -> bool:
    return bool(
        request is not None
        and request.method in ("GET", "HEAD")
        and request.headers.get(PREFERENCE_HEADER) == "1"
        and not (request.user.is_staff or request.user.is_superuser)
    )


def creative_ai_author_id(request: Request | HttpRequest | None) -> int | None:
    if request is not None and request.user.is_authenticated:
        return request.user.pk
    return None


def filter_creative_ai(
    queryset: QuerySet[TModel],
    request: Request | HttpRequest | None,
    prefix: str = "",
) -> QuerySet[TModel]:
    if hides_creative_ai(request):
        return queryset.filter(
            creative_ai_visibility(creative_ai_author_id(request), prefix)
        )
    return queryset


class CreativeAIPreferenceMiddleware:
    def __init__(
        self, get_response: Callable[[HttpRequest], HttpResponse]
    ) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            patch_vary_headers(
                response, [PREFERENCE_HEADER, "X-Access-Token", "Cookie"]
            )
        return response
