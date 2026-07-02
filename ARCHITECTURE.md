# Architecture

## 0. Diagrams

### Component / deployment view

```mermaid
flowchart TD
    user([User]) --> ui["Streamlit UI<br/>:8501"]
    ui -->|"REST + NDJSON stream"| gw["Gateway / Orchestrator<br/>FastAPI + LangGraph · :8000"]
    gw -->|"A2A JSON-RPC"| agents

    subgraph agents["A2A Agents · independent microservices"]
        direction LR
        ra["Research<br/>:8001"]
        ma["Multimodal<br/>:8004"]
        ca["Critic<br/>:8002"]
        sa["Summariser<br/>:8003"]
    end

    subgraph infra["Shared infrastructure"]
        direction LR
        web[("DuckDuckGo")]
        vdb[("Chroma")]
        ollama["Ollama<br/>llama3.2 · llava"]
        pg[("Postgres")]
        lf["Langfuse<br/>:3000"]
    end

    ra -->|"web search"| web
    ra -->|"vector retrieve"| vdb
    agents ==>|"LLM inference"| ollama
    gw -->|"checkpoints"| pg
    agents -.->|"traces"| lf
    gw -.->|"traces"| lf

    classDef svc fill:#E60000,stroke:#7a0000,color:#fff;
    classDef store fill:#16181c,stroke:#3a3f46,color:#e9eaec;
    class ui,gw,ra,ma,ca,sa svc;
    class web,vdb,ollama,pg,lf store;
```

### Request flow (sequence)

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Streamlit UI
    participant GW as Gateway (LangGraph)
    participant R as Research Agent
    participant M as Multimodal Agent
    participant C as Critic Agent
    participant S as Summariser Agent

    U->>UI: question (+ optional image)
    UI->>GW: POST /research/stream
    GW->>GW: Orchestrator decomposes → sub-questions
    GW->>R: A2A: research(tasks)
    R->>R: web_search + vector_db (per task, concurrent)
    R-->>GW: findings (+ tool_log)
    opt image provided
        GW->>M: A2A: read(image)
        M-->>GW: visual_insights
    end
    GW->>C: A2A: validate(findings)
    C-->>GW: verdict + confidence + issues
    alt confidence below threshold and revisions remaining
        GW->>R: A2A: research(focus = critic issues)
        R-->>GW: improved findings
        GW->>C: A2A: re-validate
        C-->>GW: verdict + confidence
    end
    GW->>S: A2A: summarise(validated findings)
    S-->>GW: structured answer
    GW-->>UI: streamed activity + final result
    Note over GW,S: Every LLM step traced to Langfuse and state checkpointed to Postgres
```

**Process in words.** The UI streams a request to the gateway, which acts as the
Orchestrator: it decomposes the problem, then calls each remote agent over the A2A
protocol (JSON-RPC). The Research agent fans out web-search + vector-DB lookups per
sub-question; the Multimodal agent reads any visual input; the Critic validates the
findings and scores confidence, optionally sending the work back to Research for one
bounded revision; the Summariser composes the final structured answer. Every agent
hop and tool call is streamed live to the UI, every LLM step is traced to Langfuse,
and graph state is checkpointed to Postgres for durability and resumability.

## 1. Topology

Five processes, each independently deployable:

- **Gateway / Orchestrator** (`services/gateway`) — FastAPI surface + LangGraph
  workflow + Postgres checkpointer. It is the **Orchestrator/Planner agent**: it
  decomposes the problem and coordinates the others. It holds no agent business
  logic beyond planning; it calls the remote agents over A2A.
- **Research / Critic / Summariser / Multimodal agents** (`services/*`) — each a
  standalone **A2A server** exposing an Agent Card and a JSON-RPC endpoint.

All agent business logic lives in the shared `ar_common` library and is
**transport-agnostic** (`async handle(payload, raw_text) -> dict`). The A2A layer
(`a2a_server.JsonAgentExecutor`) is a thin adapter, so the same logic can be unit
tested, embedded, or served — and an agent can be moved to another host with only a
URL change.

## 2. Why A2A (and what it buys us)

The [Agent2Agent protocol](https://a2a-protocol.org) standardises agent discovery
and invocation:

- **Discovery:** each agent publishes an Agent Card at
  `/.well-known/agent-card.json` (name, skills, I/O modes, streaming). The gateway's
  `GET /agents` resolves all of them live.
- **Invocation:** a JSON-RPC `message/send` carries a typed JSON (DATA) part; the
  agent returns a DATA artifact on a COMPLETED task.
- **Interoperability:** because the contracts are standard A2A + shared Pydantic
  schemas (`ar_common/schemas.py`), *any* A2A-capable client — not just our gateway —
  can call these agents. They are reusable building blocks, not private functions.
- **Independent scaling:** agents are separate containers with no shared memory, so
  the bottleneck agent scales horizontally on its own.

## 3. Agents and interactions

**Orchestrator/Planner (gateway).** `planner.plan()` decomposes the query into 3–5
non-overlapping sub-questions (and forces one visual sub-question when an image is
present). The LangGraph state machine then drives the flow.

**Research agent (`:8001`).** For each sub-task, calls two **real tools** — live
DuckDuckGo web search and a Chroma vector DB seeded from `data/knowledge` — and
synthesises a short, **source-tagged** finding. On a revision loop it receives the
critic's issues and re-researches.

**Multimodal agent (`:8004`).** Receives a base64 image (the gateway pre-renders PDF
pages to PNG via poppler) and a question; a vision model (`llava`) extracts trends,
numbers, labels and anomalies. These insights flow to the critic and summariser.

**Critic agent (`:8002`).** Independent validator (it did no research, so it stays
skeptical). Detects hallucinations, unsupported claims and contradictions, and
returns a **confidence score** plus a `needs_revision` flag.

**Summariser agent (`:8003`).** Composes the final concise, structured Markdown
(Executive Summary, Key Findings, Visual Insights, Confidence & Caveats) with a
machine-readable confidence footer. Adds no new facts.

### Control flow (LangGraph, in the gateway)
```
START → orchestrator → research → multimodal → critic
critic → research        (needs_revision, bounded by MAX_REVISIONS)
critic → summariser → END
```
State is checkpointed to Postgres after every node, so a long run is resumable and a
human-in-the-loop pause can be inserted at the critic.

## 4. Evaluation & guardrails (mandatory)

1. **Source grounding — LLM + deterministic.** Every finding must carry its sources.
   The critic flags claims unsupported by those sources, and a hard rule in
   `critic.py` independently flags any finding with **zero** sources and caps its
   confidence — so a confident-sounding but unsourced claim cannot pass silently.
2. **Cross-agent validation.** Research and critic are separate services with
   separate prompts and separate roles; the critic is explicitly told it did not
   produce the findings, reducing single-agent self-confirmation bias.
3. **Consistency checking.** The critic looks for contradictions among findings and
   between findings and the visual insights.
4. **Confidence scoring + bounded loop.** Confidence below `CONFIDENCE_THRESHOLD`
   (or a `revise` verdict) triggers one re-research pass with the critic's issues;
   `MAX_REVISIONS` guarantees termination and caps cost.
5. **Graceful degradation.** Tool failures return explicit "unavailable" markers,
   which lower confidence instead of inviting fabrication.

## 5. Observability — end-to-end

- **Langfuse (LLM/agent traces).** Every LLM call passes the Langfuse LangChain
  `CallbackHandler` (named runs: `orchestrator.plan`, `research.synthesise`,
  `critic.validate`, `summariser.compose`, `multimodal.read`), so each agent step is
  a nested observation with token counts and latency.
- **OpenTelemetry (distributed spans).** `observability.setup_tracing()` exports
  OTLP spans to Langfuse. The A2A SDK is OTel-instrumented, so trace context
  propagates across the HTTP hop — the gateway and every remote agent appear under
  **one trace**. This is how you watch a single request flow through all five
  services.
- **Self-hosted, offline.** The full Langfuse v3 stack (web, worker, Postgres,
  Clickhouse, Redis, MinIO) runs via the `observability` compose profile.

## 6. Production thinking

**Scaling.**
- Stateless agents → horizontal scale per agent (`--scale research-agent=N`) behind
  the gateway; the bottleneck (usually research/web) scales independently of vision.
- Sub-task research is embarrassingly parallel — fan out the `tasks` list with
  `asyncio.gather` (or LangGraph `Send`) and join before the critic.
- Swap local Chroma for managed pgvector/Pinecone and Ollama for a GPU inference
  pool; only `config.py` factories change. Postgres checkpointing already supports
  many concurrent threads.

**Monitoring (Quality / Cost / Latency).**
- *Quality:* Langfuse scores per run — confidence, revision-loop count, unsourced-
  finding count, critic issues. Sample for LLM-judge/human grading; track grounding
  rate over time.
- *Cost:* per-agent token counts in Langfuse (planner/research/critic/summariser/
  vision are separate observations); alert on cost-per-query drift; vision calls
  flagged as the pricey path.
- *Latency:* OTel spans give per-agent and per-hop timing; web search and vision are
  the usual tail — cache search and parallelise sub-tasks to cut p95.

## 7. Business / CX application

- **Customer complaints:** feed the complaint text + a screenshot of the bill/app
  error (visual input). Orchestrator splits into "what happened / known issue /
  remedy"; research pulls the internal KB + status pages; critic blocks invented
  policy; the summary is a grounded, cited agent-assist reply.
- **Call-centre insights:** point the research agent's vector DB at transcripts to
  surface recurring drivers (e.g. low FCR), validated before they hit a dashboard.
- **NPS analysis:** the multimodal agent reads an NPS chart
  (`data/samples/nps_chart.png`), research links the drop to churn drivers from the
  KB, and the summariser produces an executive brief with confidence and caveats —
  the demo in `SAMPLE_IO.md`.

## 8. Extensibility

**Open-source models, isolated behind factories.** All model construction lives in
three factories in `ar_common/llm.py` (`get_llm`, `get_vision_llm`, `get_embeddings`),
backed entirely by **Ollama** (`llama3.2`, `llava`, `nomic-embed-text`) — local,
open-source, no external APIs or keys. No agent or graph code constructs a model
directly, so models can be upgraded (or another backend added later) in one place
without touching the agents.

**Streaming UI.** The gateway exposes `/research/stream` (NDJSON, one object per
LangGraph node) alongside the blocking `/research`. The Streamlit service
(`services/ui`) is a pure HTTP client of the gateway — no shared code — and lights up
each agent's progress live. Depending only on the gateway API, the UI and the agents
deploy independently, the same decoupling A2A gives the agents.
