FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN DJANGO_DEBUG=True SECRET_KEY=build-only-placeholder DATABASE_URL=sqlite:///:memory: \
    python manage.py collectstatic --noinput
RUN useradd --uid 10001 --create-home app \
    && mkdir -p /var/lib/celery \
    && chown app:app /var/lib/celery
USER 10001
EXPOSE 8000
CMD ["gunicorn", "config.asgi:application", "--config", "gunicorn.conf.py"]
