FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.6.16 /uv /usr/local/bin/uv

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV UV_PYTHON_DOWNLOADS=never \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    DATABASE_URL=sqlite:////app/data/brandstack.db \
    CHECKPOINTER_DB_PATH=/app/data/brandstack_checkpoints.db \
    UPLOAD_DIR=/app/uploads \
    HERMES_HOME_ROOT=/app/data/hermes_homes \
    HERMES_SKILLS_DIR=/app/packages/hermes-skills

WORKDIR /app/apps/api

COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY apps/api/app ./app
# Startup runs `alembic upgrade head`; the image needs the config and revisions.
COPY apps/api/alembic.ini ./alembic.ini
COPY apps/api/migrations ./migrations
# Preserve the repository layout used by prompt and schema resource lookups.
COPY packages/prompts /app/packages/prompts
COPY packages/schemas /app/packages/schemas
COPY packages/hermes-skills /app/packages/hermes-skills

# Build contexts can carry restrictive modes (e.g. a 007 umask on the deploy
# host); the runtime user must be able to read app and resource files.
RUN chmod -R a+rX /app \
    && groupadd --gid 10001 brandstack \
    && useradd --uid 10001 --gid brandstack --no-create-home brandstack \
    && mkdir -p /app/data /app/uploads \
    && chown -R brandstack:brandstack /app/data /app/uploads

USER brandstack

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8765/health || exit 1

CMD [".venv/bin/python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
