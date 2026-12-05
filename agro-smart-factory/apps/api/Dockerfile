# syntax=docker/dockerfile:1.7
# AGRO SMART FACTORY — API (FastAPI). Non-root, no secrets baked in.
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app

FROM base AS deps
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

FROM base AS runtime
RUN useradd --create-home --uid 10001 asf && mkdir -p /app/var/storage && chown -R asf /app
COPY --from=deps /app/.venv /app/.venv
COPY --chown=asf alembic.ini ./
COPY --chown=asf alembic ./alembic
COPY --chown=asf app ./app
ENV PATH="/app/.venv/bin:$PATH" STORAGE_LOCAL_PATH=/app/var/storage
USER asf
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
