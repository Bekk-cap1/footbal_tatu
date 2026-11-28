"""Runs against dedicated, disposable services, never external data providers."""

import asyncio
import os
from uuid import uuid4

import pytest
from asgiref.sync import async_to_sync
from celery.beat import PersistentScheduler
from celery.contrib.testing.worker import start_worker
from channels.layers import get_channel_layer
from django.db import connection
from django.test import override_settings

from config.celery import app
from football.events import season_group
from football.models import MatchEvent

pytestmark = [
    pytest.mark.integration,
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        not os.environ.get("TEST_REDIS_URL"), reason="Dedicated Redis is not configured"
    ),
]


def test_beat_redis_worker_delivers_durable_event(game, tmp_path):
    url = os.environ.get("TEST_REDIS_URL")
    if not url or not os.environ.get("TEST_CELERY_BROKER_URL"):
        pytest.skip("Set dedicated TEST_REDIS_URL and TEST_CELERY_BROKER_URL")
    if connection.vendor != "postgresql":
        pytest.skip("Threaded worker integration requires PostgreSQL")
    assert app.conf.broker_url.startswith("redis://")
    match, _ = game
    queue = f"integration-{uuid4().hex}"
    layer_config = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [url], "prefix": queue, "expiry": 10, "group_expiry": 30},
        }
    }
    with override_settings(CHANNEL_LAYERS=layer_config):
        layer = get_channel_layer()
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(season_group(match.season_id), channel)
        scheduler = PersistentScheduler(app=app, schedule_filename=str(tmp_path / "beat"))
        try:
            entry = scheduler.schedule["publish-match-events"]
            entry.options = {"queue": queue}
            with start_worker(
                app,
                perform_ping_check=False,
                pool="solo",
                concurrency=1,
                queues=[queue],
                shutdown_timeout=15,
            ):
                result = scheduler.apply_async(entry, advance=False)
                assert result.get(timeout=15, disable_sync_subtasks=False) == {"published": 1}

            async def receive():
                return await asyncio.wait_for(layer.receive(channel), timeout=5)

            event = async_to_sync(receive)()
            assert event["type"] == "matches.changed"
            assert event["season"] == str(match.season_id)
            assert event["match"] == str(match.pk)
            assert event["event_id"] == str(MatchEvent.objects.get().pk)
            assert MatchEvent.objects.get().published_at is not None
        finally:
            scheduler.close()
            async_to_sync(layer.group_discard)(season_group(match.season_id), channel)
            async_to_sync(layer.flush)()  # Only this test's UUID namespace.
