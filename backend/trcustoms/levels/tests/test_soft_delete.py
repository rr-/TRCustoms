import pytest
from django.contrib import admin
from django.contrib.contenttypes.models import ContentType
from django.test import RequestFactory
from rest_framework.test import APIClient

from trcustoms.audit_logs.tests.factories import AuditLogFactory
from trcustoms.community_events.tests.factories import EventFactory
from trcustoms.levels.admin import LevelAdmin
from trcustoms.levels.models import Level
from trcustoms.levels.tests.factories import LevelFactory, LevelFileFactory
from trcustoms.ratings.tests.factories import RatingFactory
from trcustoms.reviews.tests.factories import ReviewFactory
from trcustoms.tasks.delete_unreferenced_files import collect_user_links
from trcustoms.walkthroughs.consts import WalkthroughStatus
from trcustoms.walkthroughs.tests.factories import WalkthroughFactory


@pytest.mark.django_db
@pytest.mark.parametrize(
    "client_name", ["api_client", "auth_api_client", "staff_api_client"]
)
def test_deleted_content_is_invisible_to_every_api_user(
    request: pytest.FixtureRequest, client_name: str
) -> None:
    client: APIClient = request.getfixturevalue(client_name)
    level = LevelFactory(is_deleted=True)
    file = LevelFileFactory(level=level, version=1)
    review = ReviewFactory(level=level)
    rating = RatingFactory(level=level)
    walkthrough = WalkthroughFactory(
        level=level, status=WalkthroughStatus.APPROVED
    )
    event = EventFactory(levels=[level])
    for path in [
        f"levels/{level.pk}",
        f"reviews/{review.pk}",
        f"ratings/{rating.pk}",
        f"walkthroughs/{walkthrough.pk}",
        f"level_files/{file.pk}/download",
    ]:
        response = client.get(f"/api/{path}/")
        assert response.status_code == 404, (path, response.content)
    for resource in ["levels", "reviews", "ratings", "walkthroughs"]:
        response = client.get(f"/api/{resource}/")
        assert response.status_code == 200, response.content
        assert response.json()["results"] == []
    assert client.get(f"/api/events/{event.pk}/").json()["levels"] == []
    assert client.get("/api/levels/random/").status_code == 404


@pytest.mark.django_db
def test_authors_and_uploaders_cannot_access_deleted_level(
    auth_api_client: APIClient,
) -> None:
    level = LevelFactory(authors=[auth_api_client.user], is_deleted=True)
    file = LevelFileFactory(level=level, version=1)
    file.file.uploader = auth_api_client.user
    file.file.save()
    assert auth_api_client.get(f"/api/levels/{level.pk}/").status_code == 404
    assert (
        auth_api_client.get(f"/api/uploads/{file.file_id}/").status_code == 404
    )


@pytest.mark.django_db
def test_admin_can_find_and_restore_deleted_level(
    staff_api_client: APIClient,
) -> None:
    level = LevelFactory(is_deleted=True, authors=[staff_api_client.user])
    review = ReviewFactory(level=level)
    model_admin = LevelAdmin(Level, admin.site)
    request = RequestFactory().get("/admin/")
    request.user = staff_api_client.user
    assert not Level.objects.filter(pk=level.pk).exists()
    assert model_admin.get_queryset(request).filter(pk=level.pk).exists()
    level.is_deleted = False
    model_admin.save_model(request, level, None, True)
    assert Level.objects.filter(pk=level.pk).exists()
    assert staff_api_client.get(f"/api/levels/{level.pk}/").status_code == 200
    assert (
        staff_api_client.get(f"/api/reviews/{review.pk}/").status_code == 200
    )


@pytest.mark.django_db
def test_archived_description_attachments_are_kept() -> None:
    LevelFactory(
        is_deleted=True,
        description="[Readme](/uploads/attachments/archive.zip)",
    )
    assert "/uploads/attachments/archive.zip" in list(collect_user_links())


@pytest.mark.django_db
def test_deleted_content_is_hidden_from_moderator_audit_logs(
    superuser_api_client: APIClient,
) -> None:
    level = LevelFactory(is_deleted=True)
    objects = [
        level,
        ReviewFactory(level=level),
        RatingFactory(level=level),
        WalkthroughFactory(level=level),
    ]
    for obj in objects:
        AuditLogFactory(
            object_id=str(obj.pk),
            object_type=ContentType.objects.get_for_model(obj),
        )
    visible = AuditLogFactory()
    response = superuser_api_client.get("/api/auditlogs/")
    assert response.status_code == 200, response.content
    assert [row["id"] for row in response.json()["results"]] == [visible.pk]
    level.is_deleted = False
    level.save()
    assert (
        superuser_api_client.get("/api/auditlogs/").json()["total_count"] == 5
    )
