#!/usr/bin/env bash
# Launch all A2A agents + the gateway locally for development.
# Requires: `uv sync` done, Ollama running, models pulled, .env present
# (with *_URL pointing at localhost).
set -euo pipefail
cd "$(dirname "$0")/.."

pids=()
cleanup() { echo "stopping..."; kill "${pids[@]}" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "starting research-agent  :8001"; uv run python -m research_agent   & pids+=($!)
echo "starting critic-agent    :8002"; uv run python -m critic_agent     & pids+=($!)
echo "starting summariser-agent:8003"; uv run python -m summariser_agent & pids+=($!)
echo "starting multimodal-agent:8004"; uv run python -m multimodal_agent & pids+=($!)
sleep 2
echo "starting gateway         :8000"
uv run uvicorn gateway.main:app --host 0.0.0.0 --port 8000 & pids+=($!)

echo "all up — gateway at http://localhost:8000  (Ctrl-C to stop)"
wait
