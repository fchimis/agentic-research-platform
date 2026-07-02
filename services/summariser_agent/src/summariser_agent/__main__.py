"""Summarisation Agent — standalone A2A server."""
from __future__ import annotations

import uvicorn

from ar_common.a2a_server import build_a2a_app, make_agent_card
from ar_common.agents import summariser
from ar_common.config import settings
from ar_common.observability import setup_tracing

PORT = 8003

card = make_agent_card(
    name="Summariser Agent",
    description="Produces the final concise, structured Markdown answer from validated findings.",
    url=settings.summariser_agent_url,
    skill_id="summarise",
    examples=["Summarise these validated findings into a brief"],
)

app = build_a2a_app(card, summariser.handle)


def main() -> None:
    setup_tracing("summariser-agent")
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()
