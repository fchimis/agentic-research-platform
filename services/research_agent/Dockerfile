# Build context = repo root. One container per agent (shares the workspace lockfile).
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 UV_HTTP_TIMEOUT=120

# Workspace metadata + all members (uv resolves the whole workspace).
COPY pyproject.toml ./
COPY packages ./packages
COPY services ./services

RUN --mount=type=cache,target=/root/.cache/uv uv sync --package research-agent --no-dev
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8001
CMD ["python", "-m", "research_agent"]
