.PHONY: install pull-models dev up up-obs down logs smoke chart test fmt clean

# Local dev (no Docker) — needs Ollama running on the host.
install:
	uv sync

pull-models:
	ollama pull llama3.2 && ollama pull llava && ollama pull nomic-embed-text

# Launch all 4 A2A agents + the gateway locally (Ctrl-C stops all).
dev:
	./scripts/dev.sh

# Docker: core stack (agents + gateway + ollama + postgres).
up:
	docker compose up -d --build

# Docker: core + self-hosted Langfuse observability stack.
up-obs:
	docker compose --profile observability up -d --build

down:
	docker compose --profile observability down

logs:
	docker compose logs -f gateway

# Verify the A2A wiring end-to-end in-process (no Ollama, no Docker needed).
smoke:
	uv run python scripts/smoke_a2a.py

# Generate the sample NPS chart used as the visual input.
chart:
	uv run python scripts/make_sample_chart.py

test:
	uv run pytest -q

fmt:
	uv run ruff format . && uv run ruff check --fix .

clean:
	rm -rf data/chroma .pytest_cache
