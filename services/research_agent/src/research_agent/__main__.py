"""Research Agent — standalone A2A server (independently deployable & scalable)."""
from __future__ import annotations

import uvicorn

from ar_common.a2a_server import build_a2a_app, make_agent_card
from ar_common.agents import research
from ar_common.config import settings
from ar_common.observability import setup_tracing

PORT = 8001

card = make_agent_card(
    name="Research Agent",
    description="Gathers and synthesises grounded findings via web search and a vector DB.",
    url=settings.research_agent_url,
    skill_id="research",
    examples=["Research drivers of telecom churn", "Find evidence on NPS benchmarks"],
)

# Module-level ASGI app so `uvicorn research_agent.__main__:app` works too.
app = build_a2a_app(card, research.handle)


def main() -> None:
    setup_tracing("research-agent")
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()
