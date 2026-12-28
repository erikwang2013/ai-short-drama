# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
# Backend image: FastAPI API, Celery workers and beat. Build context: backend/.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    PATH="/app/.venv/bin:$PATH"

# ffmpeg for media processing, Noto CJK fonts for rendered text/subtitles, curl for healthchecks,
# libmagic1 for python-magic upload inspection.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-noto-cjk curl libmagic1 \
    && rm -rf /var/lib/apt/lists/*

# Optional PyPI mirror for restricted networks, e.g.
#   docker build --build-arg PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple ...
ARG PYPI_INDEX_URL=https://pypi.org/simple

RUN PIP_INDEX_URL="$PYPI_INDEX_URL" pip install --no-cache-dir uv==0.11.14

WORKDIR /app

# Dependencies first for layer caching; the project is virtual (no build backend).
COPY pyproject.toml uv.lock ./
RUN UV_DEFAULT_INDEX="$PYPI_INDEX_URL" uv sync --frozen --no-dev --no-install-project

# App code, alembic.ini and alembic/ when present. .dockerignore drops .venv, caches, tests.
COPY . .

# Compose runs the image as 1000:1000; create a matching user and own /app.
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin app \
    && chown -R app:app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
