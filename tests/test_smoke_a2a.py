"""Pytest version of the in-process A2A roundtrip + import/schema checks."""
import httpx
import pytest


@pytest.mark.asyncio
async def test_a2a_roundtrip():
    from ar_common.a2a_client import call_agent
    from ar_common.a2a_server import build_a2a_app, make_agent_card

    async def handler(payload, raw_text):
        return {"echo": payload}

    card = make_agent_card(
        name="T", description="t", url="http://testserver", skill_id="t"
    )
    app = build_a2a_app(card, handler)
    hc = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    )
    try:
        result = await call_agent("http://testserver", {"q": 1}, httpx_client=hc)
    finally:
        await hc.aclose()
    assert result["echo"]["q"] == 1


def test_gateway_graph_builds():
    from gateway.graph import build_graph

    assert build_graph() is not None


def test_schemas_roundtrip():
    from ar_common.schemas import Finding, ResearchResponse

    r = ResearchResponse(findings=[Finding(task="x", summary="y", sources=["z"])])
    assert ResearchResponse.model_validate(r.model_dump()).findings[0].task == "x"


def test_extract_json():
    from ar_common.utils import extract_json

    assert extract_json('```json\n{"a":1}\n```', {}) == {"a": 1}
    assert extract_json("nope", []) == []
