#!/usr/bin/env bash
# One-command launcher for the Agentic Research Platform.
#
#   ./run.sh            start core stack (UI + agents + gateway + ollama + postgres)
#   ./run.sh --obs      also start self-hosted Langfuse (observability profile)
#   ./run.sh --check    only run the prerequisite checks, then exit
#
# Safe to re-run: it rebuilds changed images and leaves healthy ones in place.
set -euo pipefail
cd "$(dirname "$0")"

WITH_OBS=0
CHECK_ONLY=0
for a in "$@"; do
  case "$a" in
    --obs) WITH_OBS=1 ;;
    --check) CHECK_ONLY=1 ;;
    *) echo "Unknown flag: $a"; exit 2 ;;
  esac
done

pass(){ echo "  ✓ $1"; }
fail(){ echo "  ✗ $1"; FAILED=1; }

echo "──────────────────────────────────────────────"
echo " Agentic Research Platform — preflight checks"
echo "──────────────────────────────────────────────"
FAILED=0

if command -v docker >/dev/null 2>&1; then pass "docker installed ($(docker --version | cut -d, -f1))"; else fail "docker not found — install Docker Desktop"; fi
if docker info >/dev/null 2>&1; then pass "docker daemon running"; else fail "docker daemon not running — start Docker Desktop"; fi
if docker compose version >/dev/null 2>&1; then pass "docker compose v2 available"; else fail "docker compose v2 required"; fi
if command -v curl >/dev/null 2>&1; then pass "curl available"; else fail "curl not found"; fi

# Optional: NVIDIA GPU
COMPOSE="-f docker-compose.yml"
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi >/dev/null 2>&1; then
  pass "NVIDIA GPU detected — GPU acceleration ON"
  COMPOSE="$COMPOSE -f docker-compose.gpu.yml"
else
  echo "  • no NVIDIA GPU — running CPU-only (slower, still works)"
fi

# Disk space hint (images total ~6-8 GB)
pass "note: first run pulls/builds ~6-8 GB of images"

if [ "${FAILED:-0}" = "1" ]; then
  echo; echo "❌ Preflight failed — fix the items above and re-run."; exit 1
fi
echo "✓ All prerequisites satisfied."

if [ "$CHECK_ONLY" = "1" ]; then exit 0; fi

# .env
if [ ! -f .env ]; then cp .env.example .env; echo "✓ created .env from .env.example"; fi

PROFILE=""
[ "$WITH_OBS" = "1" ] && PROFILE="--profile observability"

echo; echo "== Building & starting services (first run can take several minutes) =="
docker compose $COMPOSE $PROFILE up -d --build

echo; echo "== Pulling Ollama models (first run only) =="
for m in llama3.2 llava nomic-embed-text; do
  echo "  - $m"
  docker compose exec -T ollama ollama pull "$m" >/dev/null 2>&1 \
    && echo "    ✓ $m ready" || echo "    ! $m pull failed (re-run later: docker compose exec ollama ollama pull $m)"
done

echo; echo "== Waiting for the gateway to become healthy =="
for i in $(seq 1 60); do
  if curl -sf localhost:8000/health >/dev/null 2>&1; then echo "  ✓ gateway healthy"; break; fi
  sleep 2
  [ "$i" = "60" ] && echo "  ! gateway not healthy yet — check: docker compose logs gateway"
done

echo; echo "== A2A agent discovery =="
curl -s localhost:8000/agents || true
echo; echo

echo "════════════════════════════════════════════"
echo "  Ready."
echo "  UI:       http://localhost:8501"
echo "  Gateway:  http://localhost:8000   (/agents, /config, /health)"
[ "$WITH_OBS" = "1" ] && echo "  Langfuse: http://localhost:3000"
echo "  Logs:     docker compose logs -f gateway research-agent critic-agent summariser-agent"
echo "════════════════════════════════════════════"
