"""Research agent logic — gather evidence (web + vector DB) and synthesise findings.

Sub-questions are researched concurrently: each task's evidence gathering (blocking
web search + vector lookup) runs in a worker thread and its LLM synthesis is awaited,
all fanned out with asyncio.gather — so N sub-questions cost ~one round, not N.
"""
from __future__ import annotations

import asyncio

from ..llm import get_llm
from ..observability import callbacks
from ..schemas import Finding, ResearchRequest, ResearchResponse
from ..tools import vector_retrieve, web_search

PROMPT = """You are a Research Agent. Answer the sub-question using ONLY the evidence
below. Be concise (2-4 sentences). If evidence is insufficient, say so explicitly —
never invent facts.

Sub-question: {task}

WEB EVIDENCE:
{web}

LOCAL KNOWLEDGE BASE:
{kb}

Answer:"""


def _evidence(task: str):
    web = web_search(task)
    kb = vector_retrieve(task)
    web_txt = "\n".join(f"- {r['title']}: {r['body']} ({r['href']})" for r in web) or "none"
    kb_txt = "\n".join(f"- [{r['source']}] {r['content']}" for r in kb) or "none"
    sources = [r["href"] for r in web if r.get("href")] + [
        f"kb:{r['source']}" for r in kb if r.get("source")
    ]
    return web_txt, kb_txt, sources


async def _research_one(task: str, focus: str, llm) -> Finding:
    # Evidence gathering is blocking I/O -> run it off the event loop.
    web_txt, kb_txt, sources = await asyncio.to_thread(_evidence, task)
    try:
        resp = await llm.ainvoke(
            PROMPT.format(task=task + focus, web=web_txt, kb=kb_txt),
            config={"callbacks": callbacks(), "run_name": "research.synthesise"},
        )
        summary = resp.content.strip()
    except Exception as exc:
        summary = f"(research synthesis unavailable: {exc})"
    return Finding(task=task, summary=summary, sources=sources[:6])


async def handle(payload: dict, raw_text: str = "") -> dict:
    req = ResearchRequest.model_validate(payload)
    focus = (" Focus on fixing: " + "; ".join(req.focus_issues)) if req.focus_issues else ""
    llm = get_llm()

    # Record the real tools each sub-task triggers (web search + vector DB).
    tool_log: list[str] = []
    for task in req.tasks:
        short = task if len(task) <= 60 else task[:57] + "…"
        tool_log.append(f"🔎 web_search · {short}")
        tool_log.append(f"📚 vector_db · {short}")

    findings = await asyncio.gather(
        *(_research_one(task, focus, llm) for task in req.tasks)
    )
    return ResearchResponse(findings=list(findings), tool_log=tool_log).model_dump()
