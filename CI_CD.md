# Backend CI/CD

The workflows are at the repository root in `.github/workflows/`. Frontend source
and build files are unchanged.

## Continuous integration

`backend-ci.yml` runs on backend/workflow pushes and pull requests and can also
be called as a reusable workflow. It uses Python 3.14, locked uv dependencies,
PostgreSQL 18 and Redis 8 service containers. Checks cover:

- Ruff lint/format, Django checks and migration drift.
- Fresh database migrations, application/permission/query tests and async sockets.
- A real Beat scheduler -> Redis broker -> Celery worker -> Channels Redis event test.
- OpenAPI validation and a checked-in schema comparison against PostgreSQL.
- Dependency vulnerability audit and a coverage artifact.
- Linux Docker image build and runtime dependency imports after checks pass.

Actions are pinned to verified commit SHAs. Pull-request jobs have only repository
read permission, do not publish images, and do not persist checkout credentials.
Tests use dedicated service databases, isolated Redis namespaces/queues and recorded
provider responses. They do not import external live data or touch production.

## Continuous delivery

`backend-release.yml` is manually dispatched. It reruns the reusable CI workflow,
then publishes an image to:

`ghcr.io/<repository-owner>/<repository-name>-backend:sha-<full-commit-sha>`

Only the publishing job receives `packages: write`. It records an immutable image
digest in the run summary. No registry password or server credential is stored in
the repository. The workflow becomes available in the Actions UI once it exists
on the repository's default branch; this work is pushed on the backend branch.

Image publication is separate from production deployment. No deployment target
or deployment credentials have been configured. No production service has been
restarted or migrated. For deployment to a selected host, use the verified image
digest for the API, worker and Beat, run explicit migrations/collectstatic during
the release, then restart those services. Keep one Beat scheduler, a trusted TLS
proxy supporting WebSocket upgrades, PostgreSQL backups and private Redis.

## Local verification

From `backend/`, `uv run pytest` runs the fast suite; PostgreSQL/concurrent-worker
cases require the integration settings described in [OPERATIONS.md](backend/OPERATIONS.md).
Use `docker compose -f backend/compose.test.yaml -p tatu-backend-tests up -d --wait`
from the root to provision disposable test services. The ports are local only;
these containers have no access to application databases.

Source changes are committed/pushed in coherent verified milestones. Merging the
backend branch, publishing an image, and deploying a service remain distinct
operations. See [VERIFICATION.md](backend/VERIFICATION.md) for observed checks.
