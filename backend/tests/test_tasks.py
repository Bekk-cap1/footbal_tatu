from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from django.db import transaction
from django.test import override_settings
from django.utils import timezone
from redis.exceptions import RedisError

from config.celery import app
from football import tasks
from football.models import MatchEvent

pytestmark = pytest.mark.django_db


def test_api_writes_do_not_contact_the_broker(staff, game, monkeypatch):
    match, _ = game
    connect = MagicMock(side_effect=AssertionError("API must not contact Redis"))
    monkeypatch.setattr(tasks.Redis, "from_url", connect)
    response = staff.patch(f"/api/v1/matches/{match.pk}/", {"home_score": 3})
    assert response.status_code == 200
    assert MatchEvent.objects.filter(match_id=match.pk, operation="match.updated").exists()
    connect.assert_not_called()


def test_outbox_rolls_back_with_result(game):
    match, _ = game
    before = MatchEvent.objects.count()
    with pytest.raises(RuntimeError), transaction.atomic():
        match.home_score = 4
        match.save()
        raise RuntimeError("Abort result")
    assert MatchEvent.objects.count() == before
    match.refresh_from_db()
    assert match.home_score == 2


def test_publisher_marks_only_delivered_batch(game, monkeypatch):
    match, _ = game
    match.home_score = 3
    match.save()
    publish = AsyncMock()
    monkeypatch.setattr(tasks, "broadcast_events", publish)
    assert tasks.publish_match_events.run(limit=1) == {"published": 1}
    assert MatchEvent.objects.filter(published_at__isnull=True).count() == 1
    assert publish.await_count == 1


def test_publisher_failure_keeps_events_pending(game, monkeypatch):
    monkeypatch.setattr(tasks, "broadcast_events", AsyncMock(side_effect=RedisError("offline")))
    with pytest.raises(RedisError):
        tasks.publish_match_events.run()
    assert not MatchEvent.objects.filter(published_at__isnull=False).exists()


def test_retention_never_deletes_pending_events(game):
    event = MatchEvent.objects.get()
    MatchEvent.objects.create(
        season_id=event.season_id,
        operation="match.updated",
        published_at=timezone.now() - timedelta(days=8),
    )
    assert tasks.prune_match_events.run() == {"removed": 1}
    assert MatchEvent.objects.filter(pk=event.pk).exists()


def test_sync_lease_prevents_duplicate_fetch(monkeypatch):
    redis = MagicMock()
    redis.lock.return_value.acquire.return_value = False
    monkeypatch.setattr(tasks.Redis, "from_url", MagicMock(return_value=redis))
    redis.__enter__.return_value = redis
    fetch = MagicMock()
    monkeypatch.setattr(tasks, "UffClient", fetch)
    result = tasks.sync_tournament.run(str(uuid4()))
    assert result["status"] == "already_running"
    fetch.assert_not_called()


def test_sync_fetches_before_atomic_import_and_releases_lease(monkeypatch):
    redis = MagicMock()
    redis.__enter__.return_value = redis
    redis.lock.return_value.acquire.return_value = True
    monkeypatch.setattr(tasks.Redis, "from_url", MagicMock(return_value=redis))
    client = MagicMock()
    client.__enter__.return_value = client
    client.bundle.return_value = {"source": "fixture"}
    monkeypatch.setattr(tasks, "UffClient", MagicMock(return_value=client))
    apply = MagicMock(return_value={"matches": 63})
    monkeypatch.setattr(tasks, "import_bundle", apply)
    assert tasks.sync_tournament.run(str(uuid4())) == {"matches": 63}
    apply.assert_called_once_with({"source": "fixture"})
    redis.lock.return_value.release.assert_called_once()


def test_beat_dispatches_only_explicit_unique_ids(monkeypatch):
    first, second = str(uuid4()), str(uuid4())
    enqueue = MagicMock()
    monkeypatch.setattr(tasks.sync_tournament, "apply_async", enqueue)
    with override_settings(UFF_SYNC_TOURNAMENTS=[first, second, first]):
        assert tasks.sync_configured_tournaments.run() == {"queued": 2}
    assert enqueue.call_count == 2
    with override_settings(UFF_SYNC_TOURNAMENTS=[]):
        assert tasks.sync_configured_tournaments.run() == {"queued": 0}


def test_celery_security_and_retry_limits():
    assert app.conf.accept_content == ["json"]
    assert app.conf.task_serializer == app.conf.result_serializer == "json"
    assert app.conf.worker_prefetch_multiplier == 1
    assert tasks.sync_tournament.max_retries == 3
    assert set(app.conf.beat_schedule) == {
        "publish-match-events",
        "sync-selected-tournaments",
        "prune-published-events",
    }


def test_match_move_notifies_old_and_new_seasons(staff, game):
    from football.models import Season

    match, _ = game
    moved = Season.objects.create(
        league=match.season.league,
        name="Moved",
        starts_on=match.season.starts_on,
        ends_on=match.season.ends_on,
    )
    MatchEvent.objects.all().delete()
    response = staff.patch(f"/api/v1/matches/{match.pk}/", {"season": str(moved.pk)})
    assert response.status_code == 200
    assert set(MatchEvent.objects.values_list("season_id", flat=True)) == {
        match.season_id,
        moved.pk,
    }
