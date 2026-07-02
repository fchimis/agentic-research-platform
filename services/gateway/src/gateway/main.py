"""Gateway / Orchestrator — FastAPI surface for the multi-agent platform.

Endpoints:
  GET  /health           liveness
  GET  /config           active local models (handy for the UI)
  GET  /agents           discover every remote agent via its A2A Agent Card
  POST /research         {query, image_path?} -> structured answer
  POST /research/upload  multipart (query + file) -> structured answer
  POST /research/stream  {query, image_b64?} -> NDJSON stream of per-agent updates
"""
from __future__ import annotations

import base64
import json
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ar_common.a2a_client import call_agent  # noqa: F401  (re-exported for tests)
from ar_common.config import settings
from ar_common.observability import callbacks, flush, setup_tracing

from .graph import build_graph
from .visual import bytes_to_image_b64, to_image_b64

AGENT_URLS = {
    "research": settings.research_agent_url,
    "critic": settings.critic_agent_url,
    "summariser": settings.summariser_agent_url,
    "multimodal": settings.multimodal_agent_url,
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_tracing("gateway")
    builder = build_graph()
    # Durable, resumable runs via Postgres; fall back to in-memory if DB is down.
    try:
        from ar_common.checkpoint import postgres_checkpointer

        async with postgres_checkpointer() as cp:
            app.state.graph = builder.compile(checkpointer=cp)
            yield
    except Exception:
        from langgraph.checkpoint.memory import MemorySaver

        app.state.graph = builder.compile(checkpointer=MemorySaver())
        yield


app = FastAPI(title="Agentic Research Platform — Gateway", lifespan=lifespan)


class ResearchIn(BaseModel):
    query: str
    image_path: str | None = None


class StreamIn(BaseModel):
    query: str
    image_b64: str | None = None
    media_type: str = "image/png"


def _normalize_image(image_b64: str | None, media_type: str):
    """Pass images through; render PDFs to PNG. Returns (b64, media_type)."""
    if not image_b64:
        return None, media_type
    raw = base64.b64decode(image_b64)
    ext = {
        "application/pdf": "x.pdf",
        "image/png": "x.png",
        "image/jpeg": "x.jpg",
        "image/webp": "x.webp",
    }.get(media_type, "x.png")
    return bytes_to_image_b64(raw, ext)


def _new_config() -> dict:
    return {
        "configurable": {"thread_id": str(uuid.uuid4())},
        "callbacks": callbacks(),
    }


def _initial(query: str, image_b64: str | None, media_type: str) -> dict:
    return {
        "query": query,
        "image_b64": image_b64,
        "media_type": media_type,
        "revision_count": 0,
        "needs_revision": False,
    }


async def _run(query: str, image_b64: str | None, media_type: str) -> dict:
    try:
        final = await app.state.graph.ainvoke(
            _initial(query, image_b64, media_type), config=_new_config()
        )
    finally:
        flush()  # force-send Langfuse traces for this request
    return {
        "query": query,
        "tasks": final.get("tasks"),
        "final_output": final.get("final_output"),
        "critique": final.get("critique"),
        "visual_insights": final.get("visual_insights"),
    }


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/config")
async def config() -> dict:
    """Active local models (Ollama), for the UI to display."""
    return {
        "engine": "ollama",
        "llm": settings.llm_model,
        "vision": settings.vision_model,
        "embeddings": settings.embed_model,
    }


@app.get("/agents")
async def agents() -> dict:
    """Discover each agent through its public A2A Agent Card."""
    out = {}
    async with httpx.AsyncClient(timeout=10) as hc:
        from a2a.client import A2ACardResolver

        for name, url in AGENT_URLS.items():
            try:
                card = await A2ACardResolver(httpx_client=hc, base_url=url).get_agent_card()
                out[name] = {
                    "name": card.name,
                    "url": url,
                    "skills": [s.id for s in card.skills],
                    "streaming": card.capabilities.streaming,
                }
            except Exception as exc:
                out[name] = {"url": url, "error": str(exc)}
    return out


@app.post("/research")
async def research(body: ResearchIn) -> dict:
    image_b64, media_type = (None, "image/png")
    if body.image_path:
        image_b64, media_type = to_image_b64(body.image_path)
    return await _run(body.query, image_b64, media_type)


@app.post("/research/upload")
async def research_upload(query: str = Form(...), file: UploadFile = File(...)) -> dict:
    raw = await file.read()
    image_b64, media_type = bytes_to_image_b64(raw, file.filename or "upload.png")
    return await _run(query, image_b64, media_type or "image/png")


@app.post("/research/stream")
async def research_stream(body: StreamIn) -> StreamingResponse:
    """Stream live activity as newline-delimited JSON.

    Two event kinds:
      {"node":"log","update":{"msg":"..."}}   inner activity (A2A hops, tool calls)
      {"node":"<agent>","update":{...}}        a graph node completed
    A final {"node":"done","update":{...full result...}} closes the stream.

    A per-request asyncio.Queue is injected via the graph config; nodes push log
    lines onto it while the graph runs in a background task, and this generator
    drains the queue so logs and node updates interleave in real time.
    """
    import asyncio

    image_b64, media_type = _normalize_image(body.image_b64, body.media_type)
    queue: asyncio.Queue = asyncio.Queue()
    config = _new_config()
    config["configurable"]["log_queue"] = queue
    initial = _initial(body.query, image_b64, media_type)

    async def run_graph():
        try:
            async for event in app.state.graph.astream(
                initial, config=config, stream_mode="updates"
            ):
                queue.put_nowait(("update", event))
        except Exception as exc:  # surface errors to the stream
            queue.put_nowait(("error", str(exc)))
        finally:
            queue.put_nowait(("__done__", None))

    async def gen():
        final: dict = {}
        task = asyncio.create_task(run_graph())
        try:
            while True:
                kind, payload = await queue.get()
                if kind == "__done__":
                    break
                if kind == "log":
                    yield json.dumps({"node": "log", "update": {"msg": payload}}) + "\n"
                elif kind == "error":
                    yield json.dumps({"node": "error", "update": {"msg": payload}}) + "\n"
                elif kind == "update":
                    for node, update in payload.items():
                        final.update(update or {})
                        yield json.dumps({"node": node, "update": update or {}}) + "\n"
            yield json.dumps(
                {
                    "node": "done",
                    "update": {
                        "query": body.query,
                        "tasks": final.get("tasks"),
                        "final_output": final.get("final_output"),
                        "critique": final.get("critique"),
                        "visual_insights": final.get("visual_insights"),
                    },
                }
            ) + "\n"
        finally:
            await task
            flush()

    return StreamingResponse(gen(), media_type="application/x-ndjson")
