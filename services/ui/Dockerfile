# Streamlit UI — build context = repo root.
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 UV_HTTP_TIMEOUT=120

COPY pyproject.toml ./
COPY packages ./packages
COPY services ./services
# Vodafone theme (red on dark). Copy to both project (/app) and global (~/.streamlit)
# locations so Streamlit reliably loads it regardless of how it resolves config.
COPY services/ui/.streamlit /app/.streamlit
COPY services/ui/.streamlit /root/.streamlit

RUN --mount=type=cache,target=/root/.cache/uv uv sync --package ui --no-dev
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8501
CMD ["streamlit", "run", "services/ui/src/ui/app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
