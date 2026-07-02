"""Multimodal (Visual LLM) Agent — standalone A2A server."""
from __future__ import annotations

import uvicorn

from ar_common.a2a_server import build_a2a_app, make_agent_card
from ar_common.agents import multimodal
from ar_common.config import settings
from ar_common.observability import setup_tracing

PORT = 8004

card = make_agent_card(
    name="Multimodal Agent",
    description="Reads charts/screenshots/PDF pages with a vision model and extracts insights.",
    url=settings.multimodal_agent_url,
    skill_id="vision",
    examples=["Read this NPS chart", "Extract numbers from this dashboard screenshot"],
)

app = build_a2a_app(card, multimodal.handle)


def main() -> None:
    setup_tracing("multimodal-agent")
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()
