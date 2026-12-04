# syntax=docker/dockerfile:1

# ---------- Stage 1: build the virtual environment ----------
FROM python:3.12-slim AS builder

# Copy the uv binary in from Astral's image (pinned to a minor version)
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/

# Compile .pyc files now so the container starts faster; copy files instead of
# hard-linking (needed with cache mounts); use the image's own Python
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Dependencies first. This layer is reused until uv.lock or pyproject.toml change,
# so editing your code doesn't trigger a full reinstall.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev --no-editable

# Then the project itself
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# ---------- Stage 2: the small image that actually runs ----------
FROM python:3.12-slim

# A user with no special rights, so a bug in the app can't change the system
RUN groupadd --system app && useradd --system --gid app --no-create-home app

WORKDIR /app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
RUN mkdir logs && chown app:app logs

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER app
EXPOSE 8000

CMD ["uvicorn", "kpi_service.api:app", "--host", "0.0.0.0", "--port", "8000"]
