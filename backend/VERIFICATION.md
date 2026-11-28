# Verification ? 2026-11-29

Only backend files were changed. Existing root .gitignore and users/models.py
working changes were left unstaged and preserved.

## Completed

- PostgreSQL 18, Python 3.14: 53 tests passed, including genuine concurrent writes
  on separate database connections; football app statement coverage 96%.
- SQLite fast suite: concurrency case is intentionally skipped; other cases pass.
- Real local HTTP server backed by disposable PostgreSQL: session login, rotated
  CSRF token, staff writes, league/season/team/player creation, finished match,
  performance entry, standings and summary all verified.
- Ruff lint and formatting passed; Django system checks passed.
- Original-data ingestion verified: snapshot import/dry run/re-import; source
  score validation; full rollback; local-edit preservation and concurrent
  editor/import locking on PostgreSQL. Network tests use recorded public JSON
  and mocked HTTP failures, redirects and response-size limits.
- Live verified-HTTPS federation listing and selected tournament dry run fetched
  twelve teams and 63 matches. No current Oliy Liga data was applied locally.
- A new ignored local SQLite database was initialized with the historical frontend
  competition snapshot: three seasons, nine teams, thirteen verified results.
- OpenAPI pagination/authentication contracts tested against actual behavior.
- No model/migration drift. Full migration chain applied to a disposable database.
- OpenAPI generated with validation and fail-on-warning enabled.
- Dependency audit reports no known vulnerabilities after upgrading DRF from
  vulnerable 3.18.1 to locked 3.18.3. This is a point-in-time audit, not a guarantee.
- Production settings check completed; only security.W004 (HSTS disabled) remains.
  HSTS is deliberately opt-in pending confirmed HTTPS/domain configuration.
- Production static asset collection and compression completed successfully.
- uv lock consistency and Docker Compose configuration validated.

## Delivery limits

- Docker engine was unavailable, so container build/runtime were not verified.
- Redis-backed counters were configured but not integration-tested against a Redis
  server; rate-limit behavior was tested with Django's isolated local-memory cache.
- No production deployment or production database changes were performed.
- The frontend still calls its existing external API; wiring it to this backend
  and removing random fallback statistics require a separately authorized frontend task.
- Automated tests used isolated SQLite/test PostgreSQL databases. Earlier HTTP
  smoke data used a dedicated temporary PostgreSQL instance. The new local
  development SQLite database was populated separately with sourced historical
  records. No pre-existing application or production database was changed.

## Documentation sources consulted

- [DRF permissions](https://www.django-rest-framework.org/api-guide/permissions/)
- [Django aggregation](https://docs.djangoproject.com/en/6.0/topics/db/aggregation/)
- [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/)
- [Axes installation](https://django-axes.readthedocs.io/en/latest/2_installation.html)
- [Django Redis cache](https://docs.djangoproject.com/en/6.0/topics/cache/#redis)


## Original source limitations

The retired frontend API no longer resolved, and direct historical website
requests hit a security gateway. Publicly indexed primary tournament pages were
used for the checked-in historical snapshot; this is not live freshness.
CAFA match results are complete (10), Talabalar TATU results are partial (3), and
AFC has metadata only. Missing player events and results were not fabricated.
See SOURCES.md and the read-only data-sources API for coverage and provenance.
The current federation API lists a different competition and is only imported
when explicitly selected by the operator. No frontend URLs were rewritten.
