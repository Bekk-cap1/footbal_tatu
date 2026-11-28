# TATU backend

Django REST Framework API. Frontend files are intentionally unchanged.

Setup: copy `.env.example` to `.env`, then run `uv sync --locked`,
`uv run python manage.py migrate`, `uv run python manage.py createsuperuser`,
and `uv run python manage.py runserver` from this directory.

Use `config.test_settings` for isolated tests; never point tests at production data.
