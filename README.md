# Agentic Research Platform

A **distributed** multi-agent research assistant. Each agent runs as its own
**A2A-protocol** microservice (loosely coupled, independently scalable, callable by
any A2A client). A FastAPI **gateway** is the Orchestrator: it decomposes a research
problem with **LangGraph** and coordinates the agents over A2A. Everything runs
locally on **Ollama** (no paid APIs), with **Postgres** for durable checkpointing
and **self-hosted Langfuse + OpenTelemetry** for end-to-end observability.

Built for the *Senior Data Scientist (CX + Agentic AI)* assessment.

---

## Why this design

| Goal | How it's achieved |
|---|---|
| Loose coupling / interoperability | Every agent exposes a standard **A2A Agent Card** (`/.well-known/agent-card.json`) and speaks JSON-RPC. Any A2A client — including third parties — can call them. |
| Independent scaling | Each agent is its **own container**; scale hot agents (e.g. research) with `docker compose up --scale research-agent=N`. |
| Open-source & local | Text, vision and embeddings all run on **Ollama** (`llama3.2`, `llava`, `nomic-embed-text`) — no external LLM APIs, no keys, runs offline. |
| Streaming UI | A **Streamlit** app consumes the gateway's NDJSON stream and lights up each agent live as it works. |
| Durable, resumable runs | **Postgres** LangGraph checkpointer (falls back to in-memory if DB is absent). |
| End-to-end observability | **Langfuse** traces every LLM step (flushed per request); **OpenTelemetry** spans propagate across A2A calls for one trace spanning gateway → all agents. |
| Reproducible env | **uv** workspace (monorepo): one shared library, thin per-service packages. |

---

## Architecture

```
   Streamlit UI :8501 ──┐  (streams agent-by-agent)
                        ▼
                       ┌──────────────────────────────┐
   HTTP / NDJSON       │  Gateway  (Orchestrator)      │
  ────────────────────▶│  FastAPI + LangGraph          │
                       │  + Postgres checkpointer       │
                       └───┬───────┬───────┬───────┬────┘
                  A2A      │       │       │       │   A2A (JSON-RPC over HTTP)
              ┌────────────┘   ┌───┘   ┌───┘   └────────────┐
              ▼                ▼       ▼                    ▼
     ┌─────────────┐  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
     │  Research   │  │ Multimodal  │ │   Critic    │ │ Summariser  │
     │  :8001      │  │  :8004      │ │   :8002     │ │  :8003      │
     │ web+vectorDB│  │ vision LLM  │ │ guardrails  │ │ final output│
     └─────────────┘  └─────────────┘ └─────────────┘ └─────────────┘
              \________________ Ollama (llama3.1 / llava) _______________/

   Observability: each LLM call + each A2A hop → Langfuse + OTel (one trace).
```

The Orchestrator loops **critic → research** (bounded) when confidence is low.
See `ARCHITECTURE.md` for agent roles, guardrails, scaling and CX application.

---

## Assessment requirements — coverage

| # | Requirement | Where |
|---|---|---|
| 1 | Agentic framework | **LangGraph** state graph (`services/gateway/src/gateway/graph.py`) |
| 2 | Orchestrator/Planner agent | Gateway + `ar_common/agents/planner.py` (task decomposition) |
| 2 | Research agent | `ar_common/agents/research.py` (concurrent, grounded) |
| 2 | Validation/Critic agent | `ar_common/agents/critic.py` (hallucination + consistency checks) |
| 2 | Summarisation agent | `ar_common/agents/summariser.py` (structured output) |
| 2 | Clear role separation & interaction | Each agent is a separate **A2A microservice**; gateway coordinates over JSON-RPC |
| 3 | Real tool integrated | **Web search** (DuckDuckGo) + **vector DB** (Chroma) in `ar_common/tools.py` |
| 4 | Multimodal / visual LLM | `ar_common/agents/multimodal.py` — `llava` reads charts/screenshots/PDF; insight feeds the final output |
| 5 | Evaluation & guardrails | Critic + deterministic source-grounding rule + confidence score + bounded revision loop (`ARCHITECTURE.md §4`) |
| 6 | System design & production thinking | Scaling + Quality/Cost/Latency monitoring (`ARCHITECTURE.md §6`) |
| 7 | Business / CX application | Complaints, call-centre, NPS (`ARCHITECTURE.md §7`) |
| D1 | Source code + README + deps | This repo (uv workspace); each service pinned via `pyproject.toml` |
| D2 | Architecture overview | `ARCHITECTURE.md` + diagram in this README |
| D3 | Sample input & output | `SAMPLE_IO.md` (captured from real runs) |
| D4 | Screen recording | Run the UI (`:8501`) or the API while `docker compose logs -f` shows agent handoffs |
| + | Bonus: streaming UI, self-hosted observability | Streamlit `:8501`, Langfuse profile |

## Prerequisites

- Docker + Docker Compose **or** (for local dev) Python 3.11+, [`uv`](https://docs.astral.sh/uv/), and [Ollama](https://ollama.com).
- Models (pulled automatically into the Ollama container, or `make pull-models` locally):
  `llama3.1`, `llava`, `nomic-embed-text`.

---

## Quickstart — one command

```bash
./run.sh            # preflight checks → build → start → pull models → print URLs
./run.sh --obs      # same, plus self-hosted Langfuse observability
./run.sh --check    # only verify prerequisites (Docker, compose, GPU), then exit
```

`run.sh` auto-detects an NVIDIA GPU, creates `.env` if missing, and waits for the
gateway to report healthy. Open the UI at **http://localhost:8501** when it finishes.
(On Windows, run it from Git Bash: `bash run.sh`.)

<details><summary>Or run the steps manually</summary>

## Quickstart — Docker (manual)

```bash
cp .env.example .env

# 1) Core stack: 4 A2A agents + gateway + ollama + postgres
docker compose up -d --build

# 2) Pull models into the ollama container (first run only)
docker compose exec ollama ollama pull llama3.2        # fast 3B default
docker compose exec ollama ollama pull llava
docker compose exec ollama ollama pull nomic-embed-text
# (optional, stronger reasoning) docker compose exec ollama ollama pull llama3.1
#   then set LLM_MODEL=llama3.1 in .env and `docker compose up -d`

# 3) Open the UI  →  http://localhost:8501   (streams each agent live)
#    Or use the API directly:

# Discover the agents (reads each Agent Card over A2A)
curl localhost:8000/agents | jq

# 4) Run a research query
curl -s localhost:8000/research \
  -H 'content-type: application/json' \
  -d '{"query":"What are the main drivers of telecom customer churn?"}' | jq

# 5) With a visual input (chart/screenshot/PDF)
make chart   # writes data/samples/nps_chart.png
curl -s localhost:8000/research/upload \
  -F 'query=Explain the NPS trend and its churn implications' \
  -F 'file=@data/samples/nps_chart.png' | jq
```

</details>

### Streaming UI

Open **http://localhost:8501**. Enter a question (optionally attach a chart /
screenshot / PDF) and hit Run — the pipeline lights up agent-by-agent as the NDJSON
stream arrives, then renders the final answer with confidence, flagged claims and
visual insights. The sidebar shows the active provider/model and live A2A agent health.

### With observability (self-hosted Langfuse)

```bash
docker compose --profile observability up -d --build
# open http://localhost:3000  → create account + project → copy API keys into .env:
#   LANGFUSE_PUBLIC_KEY=pk-...   LANGFUSE_SECRET_KEY=sk-...
#   LANGFUSE_HOST=http://langfuse-web:3000
docker compose up -d            # recreate so agents/gateway pick up the keys
```

Every run then appears in Langfuse as nested observations (orchestrator.plan,
research.synthesise, critic.validate, summariser.compose, multimodal.read), with
token counts and latency per step. Traces are flushed at the end of each request.
Optionally set `OTEL_EXPORTER_OTLP_ENDPOINT=http://langfuse-web:3000/api/public/otel/v1/traces`
to also export cross-service OpenTelemetry spans.

---

## Local dev (no Docker)

```bash
uv sync                 # install the whole workspace
make pull-models        # ollama models
# start postgres however you like, or just rely on the in-memory fallback
make dev                # launches all 4 agents + gateway (Ctrl-C stops all)
```

`make dev` uses the `localhost` URLs from `.env`. Then hit `http://localhost:8000`
exactly as above.

---

## Verify it works (no Ollama/Docker needed)

```bash
make smoke    # in-process A2A roundtrip through the real client+server
make test     # pytest: A2A roundtrip, gateway graph builds, schemas, utils
```

---

## Project layout (uv workspace)

```
agentic-research-platform/
├── pyproject.toml                # uv workspace root (members: packages/*, services/*)
├── docker-compose.yml            # ollama, postgres, 4 agents, gateway, + langfuse profile
├── Makefile
├── infra/postgres/init-arp.sql   # creates the checkpointer DB
├── data/
│   ├── knowledge/                # vector-DB seed docs
│   └── samples/                  # generated visual inputs
├── packages/
│   └── ar_common/                # SHARED LIBRARY
│       └── src/ar_common/
│           ├── config.py · llm.py · tools.py · utils.py
│           ├── schemas.py         # typed A2A contracts (interoperability)
│           ├── a2a_server.py      # expose any handler as an A2A server
│           ├── a2a_client.py      # call a remote A2A agent
│           ├── observability.py   # Langfuse + OpenTelemetry
│           ├── checkpoint.py      # Postgres LangGraph saver
│           └── agents/            # transport-agnostic agent logic
│               ├── planner.py · research.py · critic.py
│               ├── summariser.py · multimodal.py
├── services/                     # one independently-deployable service each
│   ├── research_agent/   (A2A :8001)   + Dockerfile
│   ├── critic_agent/     (A2A :8002)   + Dockerfile
│   ├── summariser_agent/ (A2A :8003)   + Dockerfile
│   ├── multimodal_agent/ (A2A :8004)   + Dockerfile
│   ├── gateway/          (FastAPI :8000, LangGraph orchestrator) + Dockerfile
│   └── ui/               (Streamlit :8501, streaming client)     + Dockerfile
├── scripts/   (dev.sh, smoke_a2a.py, make_sample_chart.py)
└── tests/
```

---

## Notes
- **Pinned A2A:** `a2a-sdk==1.1.0` (A2A spec v1.0). The server/client helpers were
  verified against this exact version with a real roundtrip.
- **Graceful degradation:** missing web/DB/Langfuse never crashes a run — tools
  return explicit "unavailable" markers and the critic lowers confidence.
- For fully pinned builds run `uv lock` and add `--frozen` to the Dockerfiles.
