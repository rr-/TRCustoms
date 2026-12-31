import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from trcustoms.config.views import CONFIG_CACHE_KEY
from trcustoms.news.models import GlobalMessage


@pytest.mark.django_db
def test_global_message_revisions_follow_updates_and_replacements(
    api_client: APIClient,
) -> None:
    empty = api_client.get("/api/config/").json()
    assert empty["global_message"] is None
    assert empty["global_message_revision"] is None
    message = GlobalMessage.objects.create(message="Maintenance tonight")
    first = api_client.get("/api/config/").json()
    assert first["global_message"] == "Maintenance tonight"
    assert first["global_message_revision"]
    assert (
        api_client.get("/api/config/").json()["global_message_revision"]
        == first["global_message_revision"]
    )
    message.message = "Maintenance tomorrow"
    message.save()
    updated = api_client.get("/api/config/").json()
    assert updated["global_message"] == "Maintenance tomorrow"
    assert (
        updated["global_message_revision"] != first["global_message_revision"]
    )
    message.delete()
    GlobalMessage.objects.create(message="Maintenance tomorrow")
    replacement = api_client.get("/api/config/").json()
    assert replacement["global_message"] == updated["global_message"]
    assert (
        replacement["global_message_revision"]
        != updated["global_message_revision"]
    )


@pytest.mark.django_db
def test_removing_global_message_clears_its_revision(
    api_client: APIClient,
) -> None:
    message = GlobalMessage.objects.create(message="A notice")
    assert (
        api_client.get("/api/config/").json()["global_message"] == "A notice"
    )
    message.delete()
    data = api_client.get("/api/config/").json()
    assert data["global_message"] is None
    assert data["global_message_revision"] is None


@pytest.mark.django_db
def test_legacy_config_cache_is_refreshed_with_a_message_revision(
    api_client: APIClient,
) -> None:
    GlobalMessage.objects.create(message="A notice")
    current = api_client.get("/api/config/").json()
    legacy = {
        key: value
        for key, value in current.items()
        if key != "global_message_revision"
    }
    cache.set(CONFIG_CACHE_KEY, legacy, 60)
    assert (
        api_client.get("/api/config/").json()["global_message_revision"]
        == current["global_message_revision"]
    )
