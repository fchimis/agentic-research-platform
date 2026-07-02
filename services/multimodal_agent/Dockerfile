# Build context = repo root.
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 UV_HTTP_TIMEOUT=120

COPY pyproject.toml ./
COPY packages ./packages
COPY services ./services

RUN --mount=type=cache,target=/root/.cache/uv uv sync --package multimodal-agent --no-dev
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8004
CMD ["python", "-m", "multimodal_agent"]
