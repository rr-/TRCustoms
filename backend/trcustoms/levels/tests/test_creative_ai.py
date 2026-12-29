import pytest
from rest_framework import status
from rest_framework.test import APIClient

from trcustoms.genres.tests.factories import GenreFactory
from trcustoms.levels.tests.factories import LevelFactory, ScreenshotFactory


@pytest.mark.django_db
@pytest.mark.parametrize("has_creative_ai", [True, False])
def test_creative_ai_can_be_updated_and_is_public(
    auth_api_client: APIClient,
    api_client: APIClient,
    has_creative_ai: bool,
) -> None:
    level = LevelFactory(
        authors=[auth_api_client.user],
        genres=[GenreFactory()],
        has_creative_ai=not has_creative_ai,
        is_approved=True,
    )
    for _ in range(3):
        ScreenshotFactory(level=level)

    response = auth_api_client.patch(
        f"/api/levels/{level.id}/",
        data={"has_creative_ai": has_creative_ai},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK, response.content
    assert response.json()["has_creative_ai"] is has_creative_ai
    level.refresh_from_db()
    assert level.has_creative_ai is has_creative_ai

    api_client.credentials()
    response = api_client.get(f"/api/levels/{level.id}/")
    assert response.status_code == status.HTTP_200_OK, response.content
    assert response.json()["has_creative_ai"] is has_creative_ai
    response = api_client.get("/api/levels/")
    assert response.json()["results"][0]["has_creative_ai"] is has_creative_ai


@pytest.mark.django_db
def test_existing_levels_default_to_no_creative_ai() -> None:
    assert LevelFactory().has_creative_ai is False
