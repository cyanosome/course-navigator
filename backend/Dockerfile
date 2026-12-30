# syntax=docker/dockerfile:1

FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/backend_app/.venv

WORKDIR /backend_app

# Install build dependencies for compiling asyncpg from source on Python 3.14
RUN apt-get update && apt-get install -y --no-install-recommends gcc python3-dev && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY seed ./seed

RUN uv sync --frozen --no-dev

FROM python:3.15-slim-bookworm AS runtime

# uv is required at runtime because mcp_agent spawns `uv run neo4j-mcp-server`
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/backend_app/.venv \
    UV_NO_SYNC=1 \
    UV_OFFLINE=1 \
    UV_CACHE_DIR=/tmp/uv-cache \
    HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/backend_app/.venv/bin:$PATH"

RUN groupadd --gid 10001 appuser && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin appuser

WORKDIR /backend_app

COPY --from=builder /backend_app/.venv /backend_app/.venv
COPY --from=builder /backend_app/pyproject.toml /backend_app/uv.lock /backend_app/README.md ./
COPY --from=builder /backend_app/src ./src
COPY --from=builder /backend_app/seed ./seed

USER 10001:10001

EXPOSE 8000

CMD ["fastapi", "run", "src/api/main.py", "--host", "0.0.0.0", "--port", "8000"]
