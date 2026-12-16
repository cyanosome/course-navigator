FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1
ENV UV_PROJECT_ENVIRONMENT=/loader_app/.venv

WORKDIR /loader_app

ENV PATH="/loader_app/.venv/bin:$PATH"

# Install build dependencies for compiling C-extensions
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock* ./
RUN uv sync --no-install-project

COPY . .

CMD ["tail", "-f", "/dev/null"]
