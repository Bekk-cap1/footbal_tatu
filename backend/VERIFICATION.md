# Verification ? 2026-11-29

Only backend files were changed. Existing root .gitignore and users/models.py
working changes were left unstaged and preserved.

## Completed

- PostgreSQL 18, Python 3.14: 29 tests passed, including genuine concurrent writes
  on separate database connections; football app statement coverage 98%.
- SQLite fast suite: concurrency case is intentionally skipped; other cases pass.
- Real local HTTP server backed by disposable PostgreSQL: session login, rotated
  CSRF token, staff writes, league/season/team/player creation, finished match,
  performance entry, standings and summary all verified.
- Ruff lint and formatting passed; Django system checks passed.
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
- Tests and HTTP smoke data used only a dedicated temporary PostgreSQL instance.
  No existing application database was migrated or populated.

## Documentation sources consulted

- [DRF permissions](https://www.django-rest-framework.org/api-guide/permissions/)
- [Django aggregation](https://docs.djangoproject.com/en/6.0/topics/db/aggregation/)
- [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/)
- [Axes installation](https://django-axes.readthedocs.io/en/latest/2_installation.html)
- [Django Redis cache](https://docs.djangoproject.com/en/6.0/topics/cache/#redis)
