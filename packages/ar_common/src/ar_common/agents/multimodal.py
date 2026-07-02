"""Multimodal agent logic — read a visual input with the vision model."""
from __future__ import annotations

from ..llm import build_vision_message, get_vision_llm
from ..observability import callbacks
from ..schemas import MultimodalRequest, MultimodalResponse

PROMPT = (
    "You are analysing a visual input for a research task. Describe the key data, "
    "trends, numbers, labels and any anomalies you can read. Be specific and factual. "
    "If text/numbers are unreadable, say so. Relate findings to: {query}"
)


async def handle(payload: dict, raw_text: str = "") -> dict:
    req = MultimodalRequest.model_validate(payload)
    llm = get_vision_llm()
    message = build_vision_message(
        PROMPT.format(query=req.query), req.image_b64, req.media_type
    )
    try:
        resp = await llm.ainvoke(
            [message], config={"callbacks": callbacks(), "run_name": "multimodal.read"}
        )
        insights = resp.content.strip()
    except Exception as exc:
        insights = f"(visual analysis failed: {exc})"
    return MultimodalResponse(visual_insights=insights).model_dump()
