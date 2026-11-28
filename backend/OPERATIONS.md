# Async backend operations

## Full local stack

Copy `.env.example` to `.env`, set a unique URL-safe POSTGRES_PASSWORD and secret,
then run from backend:

```sh
docker compose up -d db redis
docker compose build api
docker compose run --rm api python manage.py migrate
docker compose run --rm api python manage.py import_futsal_snapshot
docker compose run --rm api python manage.py createsuperuser
docker compose up -d api worker beat
```

The API uses Gunicorn with a maintained Uvicorn ASGI worker, Celery has two worker
processes consuming `events` and `imports`, and Beat has a persistent schedule
volume. Run exactly one Beat per environment. PostgreSQL, Redis AOF data and the
Beat schedule have separate volumes. Database and Redis are private; only API
port 8000 is published to localhost. Migrations are explicit, never run by every
worker on startup. All application processes use a non-root container user.

`/health/live/` is an async, process-only HTTP probe. Compose uses a TCP API probe;
worker and Beat containers are supervised processes, not dependency readiness
probes. Monitor their logs, task failures, oldest pending outbox event, Redis
memory and database connections. Deploying a release must apply its migrations
before starting the associated API/worker image.

For native HTTP development use `uv run uvicorn config.asgi:application --reload`.
Use PostgreSQL and Redis for worker/concurrency development. Production workers
run on Linux; the Docker path avoids Celery's Windows multiprocessing limitations.
Existing transactional DRF endpoints remain synchronous ORM code under ASGI;
WebSocket consumers and liveness are asynchronous. CONN_MAX_AGE is zero under
ASGI; use an external PostgreSQL connection pool when needed.

## Redis and task scheduling

| Setting | Compose logical DB | Role |
| --- | --- | --- |
| REDIS_URL | 0 | Shared Django throttle/cache state |
| CELERY_BROKER_URL | 1 | JSON task messages |
| CELERY_RESULT_BACKEND | 2 | JSON task results, expires after one hour |
| CHANNEL_REDIS_URL | 3 | Expiring Channels groups/messages |

Logical Redis DBs separate names, not security boundaries. Keep Redis private,
require authentication/TLS for remote infrastructure, and size/monitor it. Compose
uses AOF persistence and `noeviction` so queue messages are not evicted as cache
entries. Use separate Redis services when cache/queue capacity needs diverge.
Never expose the broker or accept arbitrary public task submissions.

Native Celery Beat runs:

| Task | Interval | Behavior |
| --- | --- | --- |
| publish_match_events | 5 seconds | Lock up to 100 pending rows, publish hints, then mark them published |
| sync_configured_tournaments | 6 hours | Enqueue explicitly selected tournament UUIDs |
| prune_match_events | 24 hours | Delete up to 5,000 published events older than seven days |

Set UFF_SYNC_TOURNAMENTS to a comma-separated list of verified federation UUIDs.
For an immediate dispatch after configuration, run
`celery -A config call football.tasks.sync_configured_tournaments` from the app environment.
Empty means no external import. It does not replace the unavailable historical
feed or invent a tournament selection. Tasks use the existing validated importer.
Transient network/Redis/database failures retry with bounded exponential backoff;
local editorial conflicts are not blindly retried or overwritten. A per-tournament
Redis lease prevents duplicate fetches, and PostgreSQL locks preserve API edits.
Only JSON serialization is enabled; workers prefetch one task per process and
acknowledge late. Source jobs have a 90-second soft/120-second hard limit, a
180-second lease and 300-second broker visibility timeout.

Maintained django-celery-beat releases currently exclude Django 6.1. This project
uses Celery's supported native persistent scheduler, avoiding an incompatible
legacy dependency. No database-backed admin scheduler is installed.

## WebSocket protocol

Connect to `ws://localhost:8000/ws/seasons/<season-uuid>/matches/` during local
HTTP development (use `wss://` behind production HTTPS). Include an Origin that
exactly matches WEBSOCKET_ALLOWED_ORIGINS. The default application allowlist is
empty; the example env file permits explicit localhost origins. Cross-site and
missing-origin connections are rejected. Unknown seasons close with 4404.

The socket sends a `subscribed` message and then public hints such as:

```json
{
  "type": "matches.changed",
  "event_id": "<uuid>",
  "season": "<uuid>",
  "match": "<uuid>",
  "operation": "match.updated"
}
```

Refetch the REST match/statistics endpoints after subscribing or receiving a hint.
Deduplicate event_id values. Delivery can repeat or arrive out of order, and a
missed live message is not a replayable changefeed. On reconnect, refetch current
REST state. Client-supplied socket messages close with 1008; writes still require
staff REST sessions and CSRF. Frames are bounded to 16 KiB and connections recycle
after an hour with 1012. Configure proxy WebSocket upgrades, origin policy and
connection limits at the ingress. Public sockets expose no draft news or accounts.

Result and event rows commit together. Redis publication runs outside the result
request, so a broker failure cannot roll back a successful score update or lose a
pending outbox entry. Normal API throttling may still depend on Redis cache
availability. A publication failure leaves rows pending for retry; partial
publication can produce duplicates. Unchanged imports create no result events.
Pending events are never pruned as published history.

## Integration tests

From the repository root:

```sh
docker compose -f backend/compose.test.yaml -p tatu-backend-tests up -d --wait
```

Then from backend set these process variables (PowerShell uses `$env:NAME = 'value'`):

```text
TEST_DATABASE_URL=postgres://tatu_test:isolated-test-password@127.0.0.1:55440/tatu_test
TEST_REDIS_URL=redis://127.0.0.1:56379/15
TEST_CELERY_BROKER_URL=redis://127.0.0.1:56379/14
TEST_CELERY_RESULT_BACKEND=redis://127.0.0.1:56379/13
```

Run `uv run pytest --cov=football`. pytest creates/drops a separate test database;
Redis tests use unique queues/prefixes. Never substitute an application/customer
Redis or database URL. Without these variables the real-Redis test skips; without
PostgreSQL the row-lock and threaded-worker tests skip. Root CI supplies all four
variables so these checks run there. Shut down disposable services using the same
Compose file/project with `down`. The test services use temporary filesystem data.

See [CI_CD.md](../CI_CD.md), [SOURCES.md](SOURCES.md),
[QUERY_OPTIMIZATION.md](QUERY_OPTIMIZATION.md) and [VERIFICATION.md](VERIFICATION.md).
