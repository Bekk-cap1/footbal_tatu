from datetime import timedelta
from uuid import UUID

from asgiref.sync import async_to_sync
from celery import shared_task
from django.conf import settings
from django.db import OperationalError, transaction
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerOperationalError
from redis import Redis
from redis.exceptions import RedisError

from .events import broadcast_events
from .importing.service import import_bundle
from .importing.uff import ProviderError, UffClient
from .models import MatchEvent


@shared_task(
    bind=True,
    autoretry_for=(ProviderError, RedisError, OperationalError),
    retry_backoff=10,
    retry_backoff_max=120,
    retry_jitter=True,
    max_retries=3,
)
def sync_tournament(self, tournament_id):
    tournament_id = str(UUID(str(tournament_id)))
    # A lease prevents duplicate fetches; domain row locks also protect API edits.
    with Redis.from_url(
        settings.CELERY_BROKER_URL, socket_connect_timeout=2, socket_timeout=2
    ) as redis:
        lock = redis.lock(
            f"tatu:sync:uff:{tournament_id}", timeout=180, blocking=False, thread_local=False
        )
        if not lock.acquire(blocking=False):
            return {"status": "already_running", "tournament": tournament_id}
        try:
            with UffClient() as client:
                payload = client.bundle(tournament_id)
            return import_bundle(payload)
        finally:
            lock.release()


@shared_task(
    autoretry_for=(RedisError, BrokerOperationalError),
    retry_backoff=10,
    retry_jitter=True,
    max_retries=3,
)
def sync_configured_tournaments():
    # Empty configuration intentionally imports no unrelated competition.
    identifiers = sorted({str(UUID(str(value))) for value in settings.UFF_SYNC_TOURNAMENTS})
    for tournament_id in identifiers:
        sync_tournament.apply_async(args=[tournament_id], expires=3600)
    return {"queued": len(identifiers)}


@shared_task(
    autoretry_for=(RedisError, OSError, OperationalError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
    soft_time_limit=20,
    time_limit=30,
)
def publish_match_events(limit=100):
    limit = max(1, min(int(limit), 500))
    with transaction.atomic():
        events = list(
            MatchEvent.objects.filter(published_at__isnull=True).select_for_update(
                skip_locked=True
            )[:limit]
        )
        async_to_sync(broadcast_events)(events)
        ids = [event.pk for event in events]
        MatchEvent.objects.filter(pk__in=ids).update(published_at=timezone.now())
    return {"published": len(ids)}


@shared_task
def prune_match_events():
    cutoff = timezone.now() - timedelta(days=7)
    ids = list(
        MatchEvent.objects.filter(published_at__lt=cutoff).values_list("pk", flat=True)[:5000]
    )
    removed, _ = MatchEvent.objects.filter(pk__in=ids).delete()
    return {"removed": removed}
