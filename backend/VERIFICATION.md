# Verification - 2026-11-29

## Completed

- 78 tests passed on PostgreSQL 18, Python 3.14 and real Redis 8. The football app
  has 96% statement coverage. Row-lock tests use separate database connections.
- Async Channels tests cover origin restrictions, unknown seasons, read-only
  messages, subscription isolation and delivery. Async HTTP liveness is verified.
- A real native Beat scheduler queued a task into Redis; a Celery worker drained
  the database outbox and published its event through a Redis Channels layer.
- A Linux Docker image was built successfully. A separate full container smoke
  test ran Gunicorn ASGI, a prefork Celery worker and Beat against disposable
  PostgreSQL/Redis. Staff session login, CSRF-protected score update, durable
  outbox insertion, scheduled publication and a live network WebSocket event
  succeeded end-to-end. The REST score reflected the update afterward.
- Root GitHub Backend CI passed at commit 924d30f: checks, PostgreSQL/Redis tests,
  OpenAPI comparison, dependency audit and Linux image build succeeded.
  Run: https://github.com/Bekk-cap1/footbal_tatu/actions/runs/46189620102
- Ruff lint/format, Django system checks, fresh migrations and migration drift
  checks passed. OpenAPI validates with fail-on-warning and matches both SQLite
  and PostgreSQL (portable small-integer limits are explicit).
- Dependency audit reports no known vulnerabilities at verification time.
- Concurrent index migration applies and reverses on PostgreSQL; SQLite uses
  standard development DDL. Query profiling used only synthetic disposable data.
- Match validation queries dropped 5 -> 2. Unchanged historical import queries
  dropped 326 -> 76, and false match notifications dropped 13 -> 0. Calendar and
  standings index plans are documented in QUERY_OPTIMIZATION.md.
- Source imports verify batch rollback, deterministic identity, repeatability,
  local editorial protection, explicit overrides and concurrent editor/sync locks.
- The local development SQLite database contains the verified historical source
  snapshot. No pre-existing customer or production database was used for tests.

## Operational boundaries

- Root CI/CD workflows are configured. The manual release workflow publishes a
  verified GHCR image; it has not been dispatched. No production deployment,
  production migration or service restart was performed.
- HSTS remains opt-in. Production `check --deploy` reports security.W004 while
  it is disabled; enable only after HTTPS and domain scope have been verified.
- HTTP result mutations and imports intentionally keep synchronous atomic ORM
  transactions under ASGI. WebSocket consumers and liveness are asynchronous.
- Native Celery Beat is used because maintained django-celery-beat releases do
  not support this project's Django 6.1. Run one scheduler per environment.
- The earlier Docker-engine blocker was resolved for this task; image and runtime
  checks above were actually executed. Containers/services used for verification
  were dedicated disposable instances, not a production stack.
- Two Windows-only Daphne dependency deprecation notices occur in local socket
  tests on Python 3.14. They do not occur in the production Linux runtime, which
  uses Uvicorn and does not install Daphne. CI runs the socket tests on Linux.
- User edits to the root .gitignore and the user-model working copy were preserved.
  The committed user-model stub received only its unused-import lint cleanup so
  clean GitHub checkouts pass CI; the user's local comment removal is unstaged.

## Original source limitations

The retired frontend API did not resolve, and direct historical website requests
hit a security gateway. Publicly indexed primary tournament pages supplied the
checked-in historical snapshot; it is not a live historical feed. CAFA results
are complete (10), Talabalar TATU results partial (3), and AFC has metadata only.
Missing player events and final scores were not fabricated. Current federation
sync only runs for explicitly selected tournament UUIDs, with an empty default
allowlist. No frontend code or hardcoded frontend source URL was changed.

See SOURCES.md, OPERATIONS.md, QUERY_OPTIMIZATION.md and ../CI_CD.md for source
coverage, environment setup, schedules, WebSocket semantics and delivery workflow.
