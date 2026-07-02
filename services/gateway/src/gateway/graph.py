"""Orchestrator workflow (LangGraph). Each node calls a remote agent over A2A.

    START -> orchestrator -> research -> multimodal -> critic
    critic --needs_revision--> research   (bounded loop)
    critic --approved--------> summariser -> END

The gateway IS the Orchestrator/Planner agent: it decomposes the problem and
coordinates the loosely-coupled remote agents. Swapping any agent's URL (or
scaling it to N replicas) requires no code change here.
"""
from __future__ import annotations

from typing import List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from ar_common.a2a_client import call_agent
from ar_common.agents.planner import plan
from ar_common.config import settings
from ar_common.schemas import (
    CritiqueRequest,
    Finding,
    MultimodalRequest,
    ResearchRequest,
    SummaryRequest,
)


class State(TypedDict, total=False):
    query: str
    image_b64: Optional[str]
    media_type: str
    tasks: List[str]
    findings: List[dict]
    visual_insights: Optional[str]
    critique: dict
    needs_revision: bool
    revision_count: int
    final_output: str


def _log(config, msg: str) -> None:
    """Push a human-readable activity line to the per-request stream queue (if any)."""
    try:
        q = (config or {}).get("configurable", {}).get("log_queue")
        if q is not None:
            q.put_nowait(("log", msg))
    except Exception:
        pass


async def orchestrator_node(state: State, config) -> dict:
    _log(config, "🧭 Orchestrator: decomposing the research problem…")
    tasks = await plan(state["query"], has_image=bool(state.get("image_b64")))
    _log(config, f"🧭 Orchestrator → {len(tasks)} sub-questions")
    return {"tasks": tasks, "revision_count": state.get("revision_count", 0)}


async def research_node(state: State, config) -> dict:
    issues = state.get("critique", {}).get("issues", []) if state.get("needs_revision") else []
    if state.get("needs_revision"):
        _log(config, "🔁 Critic requested a revision — re-researching")
    _log(config, "📡 Gateway → Research Agent  ·  A2A JSON-RPC")
    req = ResearchRequest(tasks=state["tasks"], focus_issues=issues)
    result = await call_agent(settings.research_agent_url, req.model_dump())
    for line in result.get("tool_log", []):
        _log(config, f"   {line}")
    n = len(result.get("findings", []))
    _log(config, f"✅ Research Agent → Gateway  ·  {n} grounded findings")
    return {"findings": result.get("findings", [])}


async def multimodal_node(state: State, config) -> dict:
    if not state.get("image_b64"):
        return {"visual_insights": None}
    _log(config, "📡 Gateway → Multimodal Agent  ·  A2A JSON-RPC")
    _log(config, "   🖼️ vision model reading the visual input")
    req = MultimodalRequest(
        query=state["query"],
        image_b64=state["image_b64"],
        media_type=state.get("media_type", "image/png"),
    )
    result = await call_agent(settings.multimodal_agent_url, req.model_dump())
    _log(config, "✅ Multimodal Agent → Gateway  ·  visual insights")
    return {"visual_insights": result.get("visual_insights")}


async def critic_node(state: State, config) -> dict:
    _log(config, "📡 Gateway → Critic Agent  ·  A2A JSON-RPC")
    req = CritiqueRequest(
        query=state["query"],
        findings=[Finding(**f) for f in state.get("findings", [])],
        visual_insights=state.get("visual_insights"),
        revision_count=state.get("revision_count", 0),
    )
    result = await call_agent(settings.critic_agent_url, req.model_dump())
    # Safety net: if the agent returned an error / blank, never propagate a None verdict.
    if not result or "verdict" not in result:
        _log(config, f"⚠️ Critic returned no verdict ({result.get('error', 'empty response')})")
        result = {
            "verdict": "approved", "confidence": 0.5, "issues": [],
            "unsupported_claims": [], "needs_revision": False,
        }
    needs = bool(result.get("needs_revision"))
    _log(
        config,
        f"🛡️ Critic → verdict={result.get('verdict')} · "
        f"confidence={result.get('confidence')} · issues={len(result.get('issues', []))}",
    )
    return {
        "critique": result,
        "needs_revision": needs,
        "revision_count": state.get("revision_count", 0) + (1 if needs else 0),
    }


async def summariser_node(state: State, config) -> dict:
    _log(config, "📡 Gateway → Summariser Agent  ·  A2A JSON-RPC")
    crit = state.get("critique", {})
    req = SummaryRequest(
        query=state["query"],
        findings=[Finding(**f) for f in state.get("findings", [])],
        visual_insights=state.get("visual_insights"),
        confidence=crit.get("confidence", 0.0),
        issues=crit.get("issues", []),
        verdict=crit.get("verdict", "approved"),
    )
    result = await call_agent(settings.summariser_agent_url, req.model_dump())
    _log(config, "✅ Summariser Agent → Gateway  ·  final answer composed")
    return {"final_output": result.get("final_output", "")}


def _route(state: State) -> str:
    return "research" if state.get("needs_revision") else "summariser"


def build_graph() -> StateGraph:
    g = StateGraph(State)
    g.add_node("orchestrator", orchestrator_node)
    g.add_node("research", research_node)
    g.add_node("multimodal", multimodal_node)
    g.add_node("critic", critic_node)
    g.add_node("summariser", summariser_node)

    g.add_edge(START, "orchestrator")
    g.add_edge("orchestrator", "research")
    g.add_edge("research", "multimodal")
    g.add_edge("multimodal", "critic")
    g.add_conditional_edges(
        "critic", _route, {"research": "research", "summariser": "summariser"}
    )
    g.add_edge("summariser", END)
    return g
