from unittest.mock import patch

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from trcustoms.community_events.tests.factories import EventFactory
from trcustoms.config.views import clear_config_cache
from trcustoms.genres.tests.factories import GenreFactory
from trcustoms.levels.consts import FeatureType
from trcustoms.levels.models import FeaturedLevel, Level
from trcustoms.levels.tests.factories import LevelFactory, LevelFileFactory
from trcustoms.playlists.tests.factories import PlaylistItemFactory
from trcustoms.ratings.tests.factories import RatingFactory
from trcustoms.reviews.tests.factories import ReviewFactory
from trcustoms.tags.tests.factories import TagFactory
from trcustoms.users.tests.factories import UserFactory
from trcustoms.walkthroughs.consts import WalkthroughStatus
from trcustoms.walkthroughs.tests.factories import WalkthroughFactory

HIDDEN = {"HTTP_X_HIDE_CREATIVE_AI": "1"}


@pytest.mark.django_db
@pytest.mark.parametrize("client_name", ["api_client", "auth_api_client"])
def test_preference_filters_before_pagination_and_does_not_change_permissions(
    request: pytest.FixtureRequest,
    client_name: str,
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    visible = LevelFactory()
    hidden = LevelFactory(has_creative_ai=True)
    response = client.get("/api/levels/", {"page_size": 1}, **HIDDEN)
    assert response.status_code == 200
    assert response.json()["total_count"] == 1
    assert [row["id"] for row in response.json()["results"]] == [visible.pk]
    assert client.get(f"/api/levels/{hidden.pk}/", **HIDDEN).status_code == 404
    assert client.get(f"/api/levels/{hidden.pk}/").status_code == 200
    assert client.get("/api/levels/").json()["total_count"] == 2
    assert "X-Hide-Creative-AI" in response["Vary"]
    with patch(
        "trcustoms.levels.views.random.randrange", return_value=0
    ) as choose:
        random = client.get("/api/levels/random/", **HIDDEN)
    assert random.json()["id"] == visible.pk
    choose.assert_called_once_with(1)
    visible.delete()
    assert client.get("/api/levels/random/", **HIDDEN).status_code == 404


@pytest.mark.django_db
def test_related_content_and_event_counts_respect_preference(
    auth_api_client: APIClient,
) -> None:
    visible = LevelFactory()
    hidden = LevelFactory(has_creative_ai=True)
    event = EventFactory(levels=[visible, hidden])
    for level in (visible, hidden):
        ReviewFactory(level=level)
        RatingFactory(level=level)
        WalkthroughFactory(level=level, status=WalkthroughStatus.APPROVED)
        PlaylistItemFactory(level=level, user=auth_api_client.user)
    for path in (
        "reviews",
        "ratings",
        "walkthroughs",
        f"users/{auth_api_client.user.pk}/playlist",
    ):
        response = auth_api_client.get(f"/api/{path}/", **HIDDEN)
        assert response.status_code == 200, response.content
        assert response.json()["total_count"] == 1
        assert response.json()["results"][0]["level"]["id"] == visible.pk
    response = auth_api_client.get(f"/api/events/{event.pk}/", **HIDDEN)
    assert response.json()["level_count"] == 1
    assert [row["id"] for row in response.json()["levels"]] == [visible.pk]
    assert (
        auth_api_client.get(f"/api/events/{event.pk}/").json()["level_count"]
        == 2
    )


@pytest.mark.django_db
def test_config_counts_and_caches_are_separate(api_client: APIClient) -> None:
    genre = GenreFactory()
    tag = TagFactory()
    visible = LevelFactory(genres=[genre], tags=[tag])
    hidden = LevelFactory(
        has_creative_ai=True, genres=[genre], tags=[tag], engine=visible.engine
    )
    for level in (visible, hidden):
        ReviewFactory(level=level)
        RatingFactory(level=level)
    clear_config_cache()
    ordinary = api_client.get("/api/config/").json()
    filtered = api_client.get("/api/config/", **HIDDEN).json()
    for key in ("total_levels", "total_reviews", "total_ratings"):
        assert ordinary["stats"][key] == 2
        assert filtered["stats"][key] == 1
    for key in ("genres", "tags", "engines"):
        assert filtered[key][0]["level_count"] == 1
        assert ordinary[key][0]["level_count"] == 2
    for path in ("level_genres", "level_tags", "level_engines"):
        response = api_client.get(f"/api/{path}/", **HIDDEN)
        assert response.status_code == 200, response.content
        assert response.json()["results"][0]["level_count"] == 1
    assert api_client.get("/api/config/").json() == ordinary
    LevelFactory()
    clear_config_cache()
    assert api_client.get("/api/config/").json()["stats"]["total_levels"] == 3
    assert (
        api_client.get("/api/config/", **HIDDEN).json()["stats"][
            "total_levels"
        ]
        == 2
    )


@pytest.mark.django_db
def test_homepage_features_choose_eligible_releases(
    api_client: APIClient,
) -> None:
    visible = LevelFactory()
    hidden = LevelFactory(has_creative_ai=True)
    LevelFileFactory(level=visible, version=1)
    LevelFileFactory(level=hidden, version=1)
    for level in (visible, hidden):
        FeaturedLevel.objects.create(
            level=level, feature_type=FeatureType.LEVEL_OF_THE_DAY
        )
    response = api_client.get("/api/config/featured_levels/", **HIDDEN)
    assert response.status_code == 200, response.content
    assert response.json()["level_of_the_day"]["level"]["id"] == visible.pk
    assert response.json()["new_release"]["level"]["id"] == visible.pk


@pytest.mark.django_db
@override_settings(MIN_SCREENSHOTS=0, MIN_AUTHORS=0, MIN_GENRES=0, MIN_TAGS=0)
def test_browsing_preference_does_not_hide_levels_from_writes(
    auth_api_client: APIClient,
) -> None:
    level = LevelFactory(has_creative_ai=True, authors=[auth_api_client.user])
    response = auth_api_client.patch(
        f"/api/levels/{level.pk}/",
        {"name": "Updated"},
        format="json",
        **HIDDEN,
    )
    assert response.status_code == 200, response.content
    level.refresh_from_db()
    assert level.name == "Updated"
    assert level.has_creative_ai
    assert Level.objects.filter(pk=level.pk).exists()


@pytest.mark.django_db
def test_staff_ignore_ai_hiding_across_site(
    staff_api_client: APIClient,
) -> None:
    level = LevelFactory(has_creative_ai=True)
    event = EventFactory(levels=[level])
    LevelFileFactory(level=level, version=1)
    assert (
        staff_api_client.get("/api/levels/", **HIDDEN).json()["total_count"]
        == 1
    )
    assert (
        staff_api_client.get(f"/api/levels/{level.pk}/", **HIDDEN).status_code
        == 200
    )
    assert (
        staff_api_client.get("/api/levels/random/", **HIDDEN).json()["id"]
        == level.pk
    )
    assert (
        staff_api_client.get(f"/api/events/{event.pk}/", **HIDDEN).json()[
            "level_count"
        ]
        == 1
    )
    assert (
        staff_api_client.get("/api/config/", **HIDDEN).json()["stats"][
            "total_levels"
        ]
        == 1
    )
    featured = staff_api_client.get(
        "/api/config/featured_levels/", **HIDDEN
    ).json()
    assert featured["new_release"]["level"]["id"] == level.pk


@pytest.mark.django_db
def test_authors_keep_their_own_ai_releases_and_related_content(
    auth_api_client: APIClient,
) -> None:
    coauthor = UserFactory(username="coauthor")
    own = LevelFactory(
        has_creative_ai=True, authors=[auth_api_client.user, coauthor]
    )
    other = LevelFactory(has_creative_ai=True, authors=[coauthor])
    event = EventFactory(levels=[own, other])
    genre = GenreFactory()
    tag = TagFactory()
    for level in (own, other):
        level.genres.add(genre)
        level.tags.add(tag)
        ReviewFactory(level=level)
        RatingFactory(level=level)
        WalkthroughFactory(level=level, status=WalkthroughStatus.APPROVED)
        PlaylistItemFactory(level=level, user=auth_api_client.user)
        LevelFileFactory(level=level, version=1)
    assert (
        auth_api_client.get(f"/api/levels/{own.pk}/", **HIDDEN).status_code
        == 200
    )
    assert (
        auth_api_client.get(f"/api/levels/{other.pk}/", **HIDDEN).status_code
        == 404
    )
    for path in (
        "levels",
        "reviews",
        "ratings",
        "walkthroughs",
        f"users/{auth_api_client.user.pk}/playlist",
    ):
        data = auth_api_client.get(f"/api/{path}/", **HIDDEN).json()
        assert data["total_count"] == 1
    details = auth_api_client.get(f"/api/events/{event.pk}/", **HIDDEN).json()
    assert details["level_count"] == 1
    assert [row["id"] for row in details["levels"]] == [own.pk]
    featured = auth_api_client.get(
        "/api/config/featured_levels/", **HIDDEN
    ).json()
    assert featured["new_release"]["level"]["id"] == own.pk
    for path in ("level_genres", "level_tags"):
        data = auth_api_client.get(f"/api/{path}/", **HIDDEN).json()
        assert data["results"][0]["level_count"] == 1
    config = auth_api_client.get("/api/config/", **HIDDEN).json()
    assert config["stats"]["total_levels"] == 1
    assert config["genres"][0]["level_count"] == 1
    assert config["tags"][0]["level_count"] == 1


@pytest.mark.django_db
def test_filtered_config_cache_is_isolated_per_author_and_invalidated(
    auth_api_client: APIClient,
) -> None:
    api_client = APIClient()
    own = LevelFactory(has_creative_ai=True, authors=[auth_api_client.user])
    clear_config_cache()
    assert (
        api_client.get("/api/config/", **HIDDEN).json()["stats"][
            "total_levels"
        ]
        == 0
    )
    assert (
        auth_api_client.get("/api/config/", **HIDDEN).json()["stats"][
            "total_levels"
        ]
        == 1
    )
    other_client = APIClient()
    other_client.force_authenticate(UserFactory(username="other"))
    assert (
        other_client.get("/api/config/", **HIDDEN).json()["stats"][
            "total_levels"
        ]
        == 0
    )
    assert (
        api_client.get("/api/config/", **HIDDEN).json()["stats"][
            "total_levels"
        ]
        == 0
    )
    Level.objects.filter(pk=own.pk).update(is_deleted=True)
    clear_config_cache()
    assert (
        auth_api_client.get("/api/config/", **HIDDEN).json()["stats"][
            "total_levels"
        ]
        == 0
    )
