from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from trcustoms.levels.tests.factories import LevelFactory


@pytest.mark.django_db
def test_random_level_only_selects_public_releases(
    api_client: APIClient,
) -> None:
    LevelFactory(is_approved=False)
    LevelFactory(release_date=timezone.localdate() + timedelta(days=1))
    levels = LevelFactory.create_batch(3)
    for offset, level in enumerate(levels):
        with patch(
            "trcustoms.levels.views.random.randrange", return_value=offset
        ) as choose:
            response = api_client.get("/api/levels/random/")
        assert response.status_code == 200, response.content
        assert response.json()["id"] == level.pk
        choose.assert_called_once_with(3)


@pytest.mark.django_db
def test_random_does_not_expose_pending_levels_to_staff(
    staff_api_client: APIClient,
) -> None:
    LevelFactory(is_approved=False)
    level = LevelFactory()
    response = staff_api_client.get("/api/levels/random/")
    assert response.status_code == 200
    assert response.json()["id"] == level.pk


@pytest.mark.django_db
def test_random_with_no_public_levels_returns_not_found(
    api_client: APIClient,
) -> None:
    LevelFactory(is_approved=False)
    assert api_client.get("/api/levels/random/").status_code == 404
