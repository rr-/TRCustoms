from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from trcustoms.common.consts import RatingClassSubject
from trcustoms.common.tests.factories import RatingClassFactory
from trcustoms.community_events.tests.factories import EventFactory
from trcustoms.levels.models import Level
from trcustoms.levels.serializers import LevelListingSerializer
from trcustoms.levels.tests.factories import LevelFactory
from trcustoms.tags.tests.factories import TagFactory
from trcustoms.users.tests.factories import UserFactory


def labels_for(level: Level) -> list[str]:
    return LevelListingSerializer().get_labels(level)


@pytest.mark.django_db
def test_debut_uses_first_public_release_not_import_order() -> None:
    author = UserFactory()
    today = timezone.localdate()
    newer = LevelFactory(authors=[author], release_date=today)
    oldest = LevelFactory(
        authors=[author], release_date=today - timedelta(days=2)
    )
    LevelFactory(
        authors=[author],
        release_date=today - timedelta(days=3),
        is_approved=False,
    )
    LevelFactory(authors=[author], release_date=today + timedelta(days=1))

    assert "debut" in labels_for(oldest)
    assert "debut" not in labels_for(newer)


@pytest.mark.django_db
def test_debut_breaks_release_date_ties_stably() -> None:
    author = UserFactory()
    first = LevelFactory(authors=[author])
    second = LevelFactory(authors=[author])
    Level.objects.filter(pk__in=[first.pk, second.pk]).update(
        created=timezone.now()
    )
    assert "debut" in labels_for(first)
    assert "debut" not in labels_for(second)


@pytest.mark.django_db
def test_labels_can_qualify_for_any_coauthor() -> None:
    experienced = UserFactory(username="experienced")
    newcomer = UserFactory(username="newcomer")
    LevelFactory(
        authors=[experienced],
        release_date=timezone.localdate() - timedelta(days=1),
    )
    collaboration = LevelFactory(authors=[experienced, newcomer])
    assert "debut" in labels_for(collaboration)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "Christmas",
        "Easter",
        "Halloween",
        "New years",
        "Samhain",
        "Holiday",
        "hALLoWeeN",
    ],
)
def test_holiday_tags_are_case_insensitive(name: str) -> None:
    level = LevelFactory(tags=[TagFactory(name=name)])
    assert "holiday" in labels_for(level)


@pytest.mark.django_db
def test_unrelated_tags_do_not_qualify() -> None:
    level = LevelFactory(tags=[TagFactory(name="Christmas decorations")])
    assert "holiday" not in labels_for(level)


@pytest.mark.django_db
def test_event_and_ai_labels_follow_current_data() -> None:
    level = LevelFactory(has_creative_ai=True)
    event = EventFactory(levels=[level])
    assert labels_for(level) == ["event", "creative-ai-use"]
    event.levels.remove(level)
    Level.objects.filter(pk=level.pk).update(has_creative_ai=False)
    assert labels_for(level) == []


@pytest.mark.django_db
def test_best_work_selects_one_winner_and_ignores_hidden_competitors() -> None:
    author = UserFactory()
    positive = RatingClassFactory(target=RatingClassSubject.LEVEL, position=1)
    best = RatingClassFactory(target=RatingClassSubject.LEVEL, position=2)
    higher = RatingClassFactory(target=RatingClassSubject.LEVEL, position=3)
    lower = LevelFactory(
        authors=[author], rating_class=positive, rating_count=100
    )
    tied = [
        LevelFactory(authors=[author], rating_class=best) for _ in range(2)
    ]
    hidden = LevelFactory(
        authors=[author], rating_class=higher, is_approved=False
    )
    future = LevelFactory(
        authors=[author],
        rating_class=higher,
        release_date=timezone.localdate() + timedelta(days=1),
    )
    LevelFactory(authors=[author], rating_class=higher, is_deleted=True)
    assert "best-work" not in labels_for(lower)
    assert "best-work" in labels_for(tied[0])
    assert "best-work" not in labels_for(tied[1])
    assert "best-work" not in labels_for(hidden)
    assert "best-work" not in labels_for(future)
    Level.objects.filter(pk=lower.pk).update(rating_class=higher)
    assert "best-work" in labels_for(lower)
    assert "best-work" not in labels_for(tied[0])


@pytest.mark.django_db
def test_best_work_breaks_rating_class_ties_by_rating_count() -> None:
    author = UserFactory()
    best = RatingClassFactory(target=RatingClassSubject.LEVEL, position=4)
    popular = LevelFactory(
        authors=[author], rating_class=best, rating_count=28
    )
    newer = LevelFactory(authors=[author], rating_class=best, rating_count=12)

    assert "best-work" in labels_for(popular)
    assert "best-work" not in labels_for(newer)

    Level.objects.filter(pk=newer.pk).update(rating_count=29)
    assert "best-work" not in labels_for(popular)
    assert "best-work" in labels_for(newer)


@pytest.mark.django_db
def test_best_work_breaks_equal_rating_counts_by_release_date_then_id() -> (
    None
):
    author = UserFactory()
    best = RatingClassFactory(target=RatingClassSubject.LEVEL, position=4)
    newer = LevelFactory(authors=[author], rating_class=best, rating_count=12)
    older = LevelFactory(
        authors=[author],
        rating_class=best,
        rating_count=12,
        release_date=timezone.localdate() - timedelta(days=1),
    )
    same_date = LevelFactory(
        authors=[author],
        rating_class=best,
        rating_count=12,
        release_date=older.release_date,
    )

    assert "best-work" in labels_for(older)
    assert "best-work" not in labels_for(newer)
    assert "best-work" not in labels_for(same_date)


@pytest.mark.django_db
def test_best_work_is_unique_per_author_across_filtered_lists_and_details(
    api_client: APIClient,
) -> None:
    author = UserFactory()
    best = RatingClassFactory(target=RatingClassSubject.LEVEL, position=4)
    winner = LevelFactory(
        name="Winning solo release",
        authors=[author],
        rating_class=best,
        rating_count=28,
    )
    loser = LevelFactory(
        name="Lower count solo release",
        authors=[author],
        rating_class=best,
        rating_count=12,
    )
    other_author_winner = LevelFactory(
        name="Another author's solo release",
        authors=[UserFactory(username="other_author")],
        rating_class=best,
        rating_count=1,
    )

    for level in [winner, loser, other_author_winner]:
        expected = level != loser
        assert ("best-work" in labels_for(level)) == expected
        response = api_client.get("/api/levels/", {"search": level.name})
        assert response.status_code == 200
        results = response.json()["results"]
        assert [item["id"] for item in results] == [level.pk]
        assert ("best-work" in results[0]["labels"]) == expected

        response = api_client.get(f"/api/levels/{level.pk}/")
        assert response.status_code == 200
        assert ("best-work" in response.json()["labels"]) == expected


@pytest.mark.django_db
@pytest.mark.parametrize("position", [-1, 0, None])
def test_nonpositive_and_unrated_levels_are_not_best_work(
    position: int | None,
) -> None:
    rating_class = (
        RatingClassFactory(target=RatingClassSubject.LEVEL, position=position)
        if position is not None
        else None
    )
    level = LevelFactory(authors=[UserFactory()], rating_class=rating_class)
    assert "best-work" not in labels_for(level)


@pytest.mark.django_db
def test_list_and_details_expose_labels_without_listing_filter_bias(
    api_client: APIClient,
) -> None:
    author = UserFactory()
    LevelFactory(
        authors=[author], release_date=timezone.localdate() - timedelta(days=1)
    )
    level = LevelFactory(
        name="A unique filter match", authors=[author], has_creative_ai=True
    )
    response = api_client.get(
        "/api/levels/", {"search": "A unique filter match"}
    )
    assert response.status_code == 200
    assert [item["labels"] for item in response.json()["results"]] == [
        ["creative-ai-use"]
    ]
    response = api_client.get(f"/api/levels/{level.pk}/")
    assert response.json()["labels"] == ["creative-ai-use"]


@pytest.mark.django_db
def test_labels_use_one_query_without_duplicate_levels(
    django_assert_num_queries: Callable[[int], AbstractContextManager[None]],
) -> None:
    authors = [
        UserFactory(username="author1"),
        UserFactory(username="author2"),
    ]
    level = LevelFactory(
        authors=authors,
        tags=[TagFactory(name="Holiday"), TagFactory(name="Easter")],
    )
    EventFactory(levels=[level])
    EventFactory(levels=[level])
    with django_assert_num_queries(1):
        levels = list(Level.objects.with_labels())
        assert len(levels) == 1
        assert labels_for(levels[0]) == ["debut", "event", "holiday"]


@pytest.mark.django_db
def test_best_work_uses_only_solo_releases() -> None:
    author = UserFactory()
    coauthor = UserFactory(username="coauthor")
    positive = RatingClassFactory(target=RatingClassSubject.LEVEL, position=1)
    highest = RatingClassFactory(target=RatingClassSubject.LEVEL, position=3)
    solo = LevelFactory(authors=[author], rating_class=positive)
    collaboration = LevelFactory(
        authors=[author, coauthor], rating_class=highest
    )
    assert "best-work" in labels_for(solo)
    assert "best-work" not in labels_for(collaboration)
    assert "debut" in labels_for(collaboration)
