"""End-to-end A2A wiring check — in-process, no Ollama/Docker required.

Builds a real A2A server app, then calls it through the real A2A client over an
in-process ASGI transport. Proves card discovery + JSON-RPC message/send +
DATA-artifact roundtrip all work with the pinned a2a-sdk.
"""
from __future__ import annotations

import asyncio

import httpx

from ar_common.a2a_client import call_agent
from ar_common.a2a_server import build_a2a_app, make_agent_card


async def echo_handler(payload: dict, raw_text: str) -> dict:
    return {"echo": payload, "raw": raw_text}


async def main() -> None:
    card = make_agent_card(
        name="Smoke Agent",
        description="echo for smoke test",
        url="http://testserver",
        skill_id="smoke",
    )
    app = build_a2a_app(card, echo_handler)
    hc = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
    try:
        result = await call_agent("http://testserver", {"task": "ping", "n": 1}, httpx_client=hc)
    finally:
        await hc.aclose()
    assert result.get("echo", {}).get("task") == "ping", result
    print("A2A SMOKE OK ->", result)


if __name__ == "__main__":
    asyncio.run(main())
