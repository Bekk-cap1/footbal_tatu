# TATU football backend

## Project analysis and scope

The React/Vite frontend calls `apiv2.uzllf.uz` directly. Its referee/coach tables
also generate random fallback numbers. The original backend contained settings
and an empty users app, with no domain models or API routes. This implementation
changes only backend files. It imports verified historical futsal records and
supports an explicitly selected live federation tournament. It does **not**
repoint or deploy the frontend or replace those random frontend values. A later frontend task
must switch its API base URL and adopt the documented response format.

## Stack and local setup

Python 3.14, Django, Django REST Framework, PostgreSQL/psycopg, django-filter,
drf-spectacular, django-environ, django-cors-headers, django-axes, Argon2,
WhiteNoise, Gunicorn/Uvicorn ASGI, Celery, native Celery Beat, Redis, Channels,
channels-redis, httpx, uv, Ruff, pytest, pytest-django, pytest-asyncio, coverage and pip-audit.
`uv.lock` is authoritative; `requirements.txt` is a generated production export.
SQLite is supported for local development only. Production requires PostgreSQL.

From `backend/`:

```sh
# Copy .env.example to .env (PowerShell: Copy-Item .env.example .env)
uv sync --locked
uv run python manage.py migrate
uv run python manage.py import_futsal_snapshot
uv run python manage.py createsuperuser
uv run uvicorn config.asgi:application --reload --host 127.0.0.1 --port 8000
```

Generate a real secret with `uv run python -c "import secrets; print(secrets.token_urlsafe(64))"`
and save it privately in `.env`. URL-safe secrets avoid Docker Compose interpolation. Keep `DJANGO_DEBUG=True` for local HTTP development.
`DJANGO_DEBUG` takes precedence over the legacy `DEBUG` variable; this avoids
unrelated inherited values such as `DEBUG=release`. The new settings use `DATABASE_URL`; the old separate DATABASE_* variables are
replaced. Existing `.env` files must be updated accordingly.

For local PostgreSQL and Redis, set `POSTGRES_PASSWORD` in `.env`, then:

```sh
docker compose up -d db redis
docker compose build api
docker compose run --rm api python manage.py migrate
docker compose run --rm api python manage.py createsuperuser
docker compose up -d api worker beat
```

Database and Redis have no published ports. API binds to localhost port 8000.
Compose overrides DATABASE_URL and REDIS_URL for its private network.
Never use these development credentials for a deployed service.

## API and authentication

OpenAPI: `/api/schema/` (also checked into `schema.yml`). Interactive docs:
`/api/docs/`. Schema and documentation are publicly readable. Swagger assets
are loaded from the library's default CDN; restrict them or self-host for offline use.

All collections use `/api/v1/<resource>/` and UUID detail URLs. Collections return
`{count, next, previous, results}`. Default page size is 25, configurable with
`page_size` up to 100. Writes require an active staff session and a valid CSRF
cookie/header. Log in at `/api-auth/login/` or `/admin/login/`; send the session
cookie and `X-CSRFToken` on unsafe requests. There is no public registration or
staff escalation endpoint. Prefer serving frontend and API from the same origin.
Django admin provides account management and read-only domain inspection; domain
writes go through the transactional API so admin edits cannot bypass its locks.

| Resource | Purpose / filters |
| --- | --- |
| `leagues` | League name, icon; `search`, `ordering=name` |
| `seasons` | League, date range; `league` |
| `teams` | Name, city, icon URL; `search` |
| `players` | Current team, shirt number, position; `team`, `position`, `search` |
| `coaches` | Name and current team; `team`, `search` |
| `referees` | Referee directory; `search` |
| `matches` | Season, teams, referee, kickoff, round, status, scores |
| `performances` | Player appearances, goals, assists, cards; `match`, `player`, `team`, `match__season` |
| `news` | Draft/published news; anonymous readers see published entries only |
| `data-sources` | Read-only source URLs, retrieval dates, coverage, checksums and reported player totals |
| `health` | Lightweight process liveness; not a database readiness check |

Matches support `season`, `season__league`, `home_team`, `away_team`, `team`
(either side), `group_name`, `is_knockout`, `referee`, `status`, `round`, `kickoff_after`, `kickoff_before`,
and `ordering=kickoff` (or `-kickoff`). Date filters accept ISO 8601 timestamps.
List APIs have explicit ordering allowlists; undocumented sort fields are ignored.

Create data in this order: league, season, teams, players/referees, match, performances.
Example match POST body (replace UUID placeholders with created record IDs):

```json
{
  "season": "<season-uuid>",
  "home_team": "<team-a-uuid>",
  "away_team": "<team-b-uuid>",
  "kickoff": "2026-12-01T18:00:00+05:00",
  "venue": "TATU sports hall",
  "round": 1,
  "status": "scheduled"
}
```

A `live` or `finished` match must have both nonnegative scores; `scheduled` and
`cancelled` matches must have null scores. Teams must differ. These rules also
have database constraints. PATCH both scores and status together when starting
or finishing a match. A finished result can be corrected, but cannot be reduced
below already-recorded player goals. Remove/correct performances first when needed.
Parent records referenced by results cannot be deleted accidentally (HTTP 400).

Record one performance per player/match, including zero-stat appearances.
Its team snapshots the player's current team at creation and must participate
in that match. Match/player/team associations cannot be reassigned; delete and
recreate instead. Player transfers change the current team but preserve historical
performance teams. Aggregate recorded goals cannot exceed the corresponding team
score. Missing player breakdowns are allowed: own goals/unassigned goals may make
the player sum smaller than the match score. Performances require a live/finished
match. Cross-record rules are enforced by the API; raw ORM/bulk writes must not be
used as an alternative mutation path.

## Statistics

Every statistics endpoint requires `?season=<uuid>` (400 if missing/malformed,
404 if unknown). List endpoints use the standard pagination envelope.

| Endpoint | Calculation |
| --- | --- |
| `/api/v1/statistics/standings/` | Played, wins, draws, losses, goals for/against, difference, points, rank |
| `/api/v1/statistics/players/` | Appearances, goals, assists, yellow/red cards; ordered by goals then assists |
| `/api/v1/statistics/referees/` | Matches officiated and player cards recorded in those matches |
| `/api/v1/statistics/source-players/` | Paginated source-reported player aggregates with provenance; separate from match-derived totals |
| `/api/v1/statistics/summary/` | Finished matches, home/away wins, draws, total goals, goals per match |

Only **finished** matches count. Standings exclude knockout fixtures, keep
`group_name` tables separate, and restart rank for each group. Source-reported
player aggregates are preserved separately: unavailable assists remain null, and
no per-match appearances/goals are invented from aggregate totals. Teams appear once they have a fixture in the
season, including unplayed fixtures. Standings award 3 points per win and 1 per
draw; ties sort by goal difference, goals scored, name, UUID. There are no points
deductions, head-to-head rules, penalty shootouts or league-specific tiebreakers.
A performance row means an appearance; absent rows are not inferred appearances.
Referee cards count recorded player cards, not coach sanctions or penalties.
Coach statistics are not invented from incomplete data.

Totals derive directly from stored results, with no stale statistics cache.
Standings use a single grouped UNION query (plus season lookup), keeping home and
away totals in one database snapshot during corrections. Only per-team aggregates
are merged/sorted in Python. Match lists eager-load related teams and use bounded
pagination. Foreign-key and season/status/kickoff indexes support common filters.
Per-match row locks serialize result/performance edits; player locks coordinate
transfers. Unrelated matches can be edited concurrently. PostgreSQL is required
for these locking guarantees.

## Security and production operations

- Set `DJANGO_DEBUG=False`, a random secret of at least 50 characters, exact ALLOWED_HOSTS,
  PostgreSQL DATABASE_URL, HTTPS CORS/CSRF origins, and a private shared REDIS_URL.
  Use database TLS (`?sslmode=require`) when connecting over an untrusted network.
- HTTPS redirect, secure session/CSRF cookies, CSRF checks, Argon2 passwords,
  nosniff and frame denial are enabled for production. No wildcard CORS or hosts.
- Login locks after five failures by username **or** direct client IP for one hour.
  Use `python manage.py axes_reset` for authorized recovery and `axes_reset_logs`
  to prune expired records according to your retention policy.
- Anonymous/user API throttles are 120/600 requests per minute. Redis shares state
  between workers; without it, counters are process-local. DRF throttles are
  best-effort load controls, not a DDoS boundary. Enforce limits at the ingress too.
- Keep the app and Redis private behind a trusted HTTPS ingress. Set
  `TRUST_X_FORWARDED_PROTO=True` only when that ingress strips/replaces the header
  and direct app access is blocked. Otherwise leave it false. Client-IP forwarding
  is intentionally not trusted; configure it deliberately before scaling behind
  a proxy, otherwise login IP limits group users by the proxy address.
- `SECURE_HSTS_SECONDS` is opt-in (default 0); enable only after confirming HTTPS
  and domain scope. Django's deployment check reports W004 while it is disabled.
- Run `uv run python manage.py check --deploy`, migrations and `collectstatic`
  during release, then start Gunicorn on Linux (Dockerfile included). Migration
  runs are explicit, not repeated by every worker at startup. The container uses
  a non-root account. Keep backups and test restores before schema changes.
- Do not log request bodies, passwords, cookies or authorization headers. Protect
  logs and private database backups. Restrict production docs if the schema is private.
- Maintain dependency updates and rerun pip-audit. Passing an audit does not prove
  absence of vulnerabilities. User-supplied image URLs are stored, not fetched by
  the backend. Uploaded files and arbitrary remote URL fetching are not supported.

## Verification / CI commands

Run these from `backend/`. Test settings force an isolated in-memory SQLite DB
unless TEST_DATABASE_URL is explicitly supplied. Never use a customer database.

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest --cov=football --cov-report=term-missing
uv run python manage.py check --settings=config.test_settings
uv run python manage.py makemigrations --check --dry-run --settings=config.test_settings
uv run python manage.py spectacular --validate --fail-on-warn --settings=config.test_settings --file schema.yml
uv run pip-audit
```

For PostgreSQL verification, use a dedicated disposable instance with a role
allowed to create test databases, then set TEST_DATABASE_URL to its postgres URL
(PowerShell: `$env:TEST_DATABASE_URL = 'postgres://...'`). pytest creates/drops a
separate `test_` database. The concurrency test deliberately skips SQLite because
it cannot verify PostgreSQL row locks. Root-level GitHub workflows now live in
`../.github/workflows/`, as explicitly requested. See [CI_CD.md](../CI_CD.md) for
CI tests, image builds and the manually dispatched GHCR image release.

After dependency changes, regenerate the production export:

```sh
uv export --no-dev --no-hashes --format requirements-txt --output-file requirements.txt
```


## Original internet data

The frontend references **futsal**, specifically TALABALAR LIGASI 2025,
AFC Women's Futsal Asian Cup China 2025, and CAFA Women's Futsal Championship 2025.
See [SOURCES.md](SOURCES.md) for the primary URLs, retrieval limitations, source
coverage and refresh commands. This repository includes a factual historical
snapshot: three tournaments, nine teams and thirteen verified results. CAFA has
all ten published results; Talabalar has three TATU fixtures; AFC has metadata
only because the accessible archive did not contain verified final scores.
These are real archived records, not demo-generated teams or invented scores.

```sh
uv run python manage.py import_futsal_snapshot --dry-run
uv run python manage.py import_futsal_snapshot
uv run python manage.py sync_uff --list
# Explicitly select a federation tournament; do not substitute it for a different league.
uv run python manage.py sync_uff --tournament <uuid> --dry-run
uv run python manage.py sync_uff --tournament <uuid>
```

Imports validate the entire batch, preserve source external IDs, and use stable
UUIDs so repeated imports do not duplicate data. A transaction rolls back the
whole batch on errors. Existing manual identities are not merged by display name.
Local edits are protected; `--force-source` deliberately permits replacement but
never bypasses result/performance validation or stale-snapshot protection. Missing
upstream records are not deleted automatically. Run only one scheduled process
per provider; the database also coordinates competing importers. Network requests
finish before database write locks are acquired. Imported match rows use the same
locks as staff edits. SQLite is local-only; PostgreSQL provides the concurrency
guarantees. After a dry run, repeat without `--dry-run` to commit the import.

The HTTP client uses a fixed HTTPS host, verified TLS, no redirects, connection/read
timeouts, bounded connection retries and a 5 MiB response limit. Remote URLs are
not accepted from API clients or pagination links. There are no HTTP import actions;
only the operator's management commands can contact the provider. Provider outages,
invalid schemas and security-gateway pages fail without changing stored results.
Celery Beat dispatches configured tournament refreshes every six hours. The
`UFF_SYNC_TOURNAMENTS` allowlist defaults to empty; no unrelated competition is
selected automatically. See [OPERATIONS.md](OPERATIONS.md) for worker and Beat setup.


## Async runtime and query optimization

Use ASGI to serve HTTP and WebSockets. Atomic DRF mutations and imports retain
synchronous ORM transactions; Channels and the `/health/live/` route are async.
Database persistent connections are disabled under ASGI; use an external pool
when production connection volume requires it. The Docker image starts Gunicorn
with the maintained Uvicorn worker and bounds WebSocket frames to 16 KiB.

Read-only live subscriptions use `/ws/seasons/<season-uuid>/matches/`, an explicit
origin allowlist, and public invalidation hints. Result/performance changes create
a durable outbox row inside the database transaction. Beat and the worker publish
these through Redis/Channels; clients refetch REST data and deduplicate event IDs.
See [OPERATIONS.md](OPERATIONS.md) for the protocol, queues, retries and retention.

[QUERY_OPTIMIZATION.md](QUERY_OPTIMIZATION.md) records query-count reductions and
PostgreSQL EXPLAIN observations. Calendar pages select a bounded ID window before
loading team details; standings use group-specific covering indexes. Stable UUID
tiebreakers preserve page consistency. Unchanged imports refresh provenance
without saving unchanged results or generating duplicate notifications.

Frontend handoff: [FRONTEND_API.md](FRONTEND_API.md), with request/response examples
and [OpenAPI JSON](openapi.json) for Swagger/Postman import.
