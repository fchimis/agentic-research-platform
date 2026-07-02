"""Critic agent logic — validation, hallucination/consistency checks, confidence."""
from __future__ import annotations

from ..config import settings
from ..llm import get_llm
from ..observability import callbacks
from ..schemas import CritiqueRequest, CritiqueResponse
from ..utils import extract_json

PROMPT = """You are an independent Validation/Critic agent. You did NOT do the
research, so be skeptical. Evaluate the findings for the research problem.

Research problem: {query}

FINDINGS (each lists the sources that should back it):
{findings}

VISUAL INSIGHTS (if any): {visual}

Check for: hallucinations / claims not supported by listed sources; internal
contradictions; vague or evasive answers.

Return ONLY JSON:
{{"verdict":"approved"|"revise","confidence":<float 0-1>,
  "issues":["..."],"unsupported_claims":["..."]}}"""


def _fmt(findings) -> str:
    out = []
    for f in findings:
        srcs = ", ".join(f.sources) or "NO SOURCES"
        out.append(f"Q: {f.task}\nA: {f.summary}\nSources: {srcs}\n")
    return "\n".join(out)


async def handle(payload: dict, raw_text: str = "") -> dict:
    req = CritiqueRequest.model_validate(payload)
    llm = get_llm()
    fallback = {"verdict": "approved", "confidence": 0.5, "issues": [], "unsupported_claims": []}
    try:
        resp = await llm.ainvoke(
            PROMPT.format(
                query=req.query,
                findings=_fmt(req.findings),
                visual=req.visual_insights or "none",
            ),
            config={"callbacks": callbacks(), "run_name": "critic.validate"},
        )
        parsed = extract_json(resp.content, fallback=fallback)
    except Exception as exc:
        parsed = {**fallback, "issues": [f"critic LLM unavailable: {exc}"]}

    # Deterministic guardrail: any finding with zero sources is auto-flagged.
    unsourced = [f.task for f in req.findings if not f.sources]
    issues = list(parsed.get("issues", []))
    if unsourced:
        issues.append(f"Findings with no supporting sources: {unsourced}")

    confidence = float(parsed.get("confidence", 0.5))
    if unsourced:
        confidence = min(confidence, 0.5)

    # Gate uses <= so a result sitting exactly at the threshold still triggers a
    # revision (borderline, often flagged, answers should be re-researched).
    needs_revision = (
        parsed.get("verdict") == "revise" or confidence <= settings.confidence_threshold
    ) and req.revision_count < settings.max_revisions

    return CritiqueResponse(
        verdict="revise" if needs_revision else "approved",
        confidence=round(confidence, 2),
        issues=issues,
        unsupported_claims=list(parsed.get("unsupported_claims", [])),
        needs_revision=needs_revision,
    ).model_dump()
