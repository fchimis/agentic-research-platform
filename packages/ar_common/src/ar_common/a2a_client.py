"""Client helper to call a remote A2A agent and get its JSON result back.

Verified against a2a-sdk==1.1.0: discover the Agent Card, open a (non-streaming)
JSON-RPC client, send a DATA message, then read the DATA artifact off the
COMPLETED task returned in the StreamResponse `task` payload.
"""
from __future__ import annotations

import httpx

from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import get_data_parts, new_data_message
from a2a.types.a2a_pb2 import Role, SendMessageRequest


async def call_agent(
    base_url: str,
    payload: dict,
    *,
    httpx_client: httpx.AsyncClient | None = None,
    timeout: float = 120.0,
) -> dict:
    """Send `payload` (JSON) to the agent at `base_url`; return its JSON result.

    If `httpx_client` is provided it is reused (e.g. an in-process ASGI transport
    for tests); otherwise a short-lived client is created and closed.
    """
    own_client = httpx_client is None
    hc = httpx_client or httpx.AsyncClient(timeout=timeout)
    try:
        card = await A2ACardResolver(httpx_client=hc, base_url=base_url).get_agent_card()
        client = await create_client(
            agent=card,
            client_config=ClientConfig(streaming=False, httpx_client=hc),
        )
        request = SendMessageRequest(message=new_data_message(payload, role=Role.ROLE_USER))
        result: dict = {}
        async for chunk in client.send_message(request):
            which = chunk.WhichOneof("payload") if hasattr(chunk, "WhichOneof") else None
            if which == "task":
                for artifact in chunk.task.artifacts:
                    parts = get_data_parts(artifact.parts)
                    if parts:
                        result = parts[0]
            elif which == "artifact_update":
                parts = get_data_parts(chunk.artifact_update.artifact.parts)
                if parts:
                    result = parts[0]
        await client.close()
        return result
    finally:
        if own_client:
            await hc.aclose()
