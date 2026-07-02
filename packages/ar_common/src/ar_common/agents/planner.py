"""Planner logic used by the Orchestrator (gateway) to decompose a problem."""
from __future__ import annotations

from typing import List

from ..llm import get_llm
from ..observability import callbacks
from ..utils import extract_json

PROMPT = """You are the Orchestrator/Planner of a research team.
Break the research problem into 3-5 focused, non-overlapping sub-questions that
together fully address it. If a visual input is provided, include one sub-question
that depends on reading that visual.

Research problem: {query}
Visual input provided: {has_image}

Return ONLY a JSON array of short strings."""


async def plan(query: str, has_image: bool) -> List[str]:
    llm = get_llm()
    try:
        resp = await llm.ainvoke(
            PROMPT.format(query=query, has_image=has_image),
            config={"callbacks": callbacks(), "run_name": "orchestrator.plan"},
        )
        tasks = extract_json(resp.content, fallback=[query])
    except Exception:
        tasks = [query]
    if not isinstance(tasks, list) or not tasks:
        tasks = [query]
    return [str(t) for t in tasks][:5]
