"""Critic / Validation Agent — standalone A2A server."""
from __future__ import annotations

import uvicorn

from ar_common.a2a_server import build_a2a_app, make_agent_card
from ar_common.agents import critic
from ar_common.config import settings
from ar_common.observability import setup_tracing

PORT = 8002

card = make_agent_card(
    name="Critic Agent",
    description="Validates findings: detects hallucinations/inconsistencies, scores confidence.",
    url=settings.critic_agent_url,
    skill_id="critic",
    examples=["Validate these findings", "Score confidence and flag unsupported claims"],
)

app = build_a2a_app(card, critic.handle)


def main() -> None:
    setup_tracing("critic-agent")
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()
