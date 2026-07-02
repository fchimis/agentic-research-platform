"""Summariser agent logic — final concise, structured Markdown output."""
from __future__ import annotations

from ..llm import get_llm
from ..observability import callbacks
from ..schemas import SummaryRequest, SummaryResponse

PROMPT = """You are the Summarisation agent. Produce a concise, well-structured final
answer to the research problem using the validated findings. Use Markdown with:
- **Executive Summary** (one paragraph)
- **Key Findings** (bullets)
- **Visual Insights** (only if provided)
- **Confidence & Caveats** (reflect the critic's assessment)

Do not introduce new facts beyond the findings.

Research problem: {query}

VALIDATED FINDINGS:
{findings}

VISUAL INSIGHTS: {visual}

CRITIC: confidence={confidence}, verdict={verdict}, issues={issues}

Final structured answer:"""


def _fmt(findings) -> str:
    return "\n".join(
        f"- {f.task}\n  {f.summary}\n  (sources: {', '.join(f.sources) or 'none'})"
        for f in findings
    )


async def handle(payload: dict, raw_text: str = "") -> dict:
    req = SummaryRequest.model_validate(payload)
    llm = get_llm()
    try:
        resp = await llm.ainvoke(
            PROMPT.format(
                query=req.query,
                findings=_fmt(req.findings),
                visual=req.visual_insights or "none",
                confidence=req.confidence,
                verdict=req.verdict,
                issues=req.issues,
            ),
            config={"callbacks": callbacks(), "run_name": "summariser.compose"},
        )
        body = resp.content.strip()
    except Exception as exc:
        # Graceful fallback: assemble a basic brief straight from the findings.
        bullets = "\n".join(f"- {f.task}: {f.summary}" for f in req.findings)
        body = f"**Key Findings**\n\n{bullets}\n\n_(LLM summary unavailable: {exc})_"
    footer = (
        f"\n\n---\n_Confidence: {req.confidence} | Verdict: {req.verdict} | "
        f"Open issues: {len(req.issues)}_"
    )
    return SummaryResponse(final_output=body + footer).model_dump()
