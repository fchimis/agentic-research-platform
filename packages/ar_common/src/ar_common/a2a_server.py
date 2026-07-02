"""Helpers to expose any agent as an A2A server.

Verified against a2a-sdk==1.1.0 (A2A spec v1.0, JSON-RPC binding):
- agents receive a JSON (DATA) message and return a JSON (DATA) artifact.
- a thin generic executor wraps a pure async handler `fn(dict) -> dict`, so the
  agent's domain logic stays transport-agnostic and unit-testable.
"""
from __future__ import annotations

from typing import Awaitable, Callable

from starlette.applications import Starlette

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.helpers import (
    get_data_parts,
    get_message_text,
    new_data_part,
    new_task_from_user_message,
    new_text_message,
)
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from a2a.types.a2a_pb2 import TaskState

Handler = Callable[[dict, str], Awaitable[dict]]


def make_agent_card(
    *, name: str, description: str, url: str, skill_id: str, examples: list[str] | None = None
) -> AgentCard:
    """Build a discoverable Agent Card (served at /.well-known/agent-card.json)."""
    skill = AgentSkill(
        id=skill_id,
        name=name,
        description=description,
        tags=["research", "a2a", skill_id],
        input_modes=["application/json", "text/plain"],
        output_modes=["application/json"],
        examples=examples or [],
    )
    return AgentCard(
        name=name,
        description=description,
        version="0.1.0",
        default_input_modes=["application/json", "text/plain"],
        default_output_modes=["application/json"],
        capabilities=AgentCapabilities(streaming=True),
        supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", url=url)],
        skills=[skill],
    )


class JsonAgentExecutor(AgentExecutor):
    """Adapts a pure async handler into an A2A AgentExecutor.

    The handler receives (payload_dict, raw_text) and returns a dict that is
    sent back as a single DATA artifact on a COMPLETED task.
    """

    def __init__(self, handler: Handler) -> None:
        self._handler = handler

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task or new_task_from_user_message(context.message)
        if not context.current_task:
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(
            event_queue=event_queue, task_id=task.id, context_id=task.context_id
        )
        await updater.update_status(
            state=TaskState.TASK_STATE_WORKING,
            message=new_text_message("processing"),
        )

        # Extract JSON payload (preferred) or fall back to raw text.
        data_parts = get_data_parts(context.message.parts) if context.message.parts else []
        payload: dict = data_parts[0] if data_parts else {}
        raw_text = get_message_text(context.message)

        try:
            result = await self._handler(payload, raw_text)
        except Exception as exc:  # never crash the task — report it
            result = {"error": str(exc)}

        await updater.add_artifact(parts=[new_data_part(result)])
        await updater.update_status(
            state=TaskState.TASK_STATE_COMPLETED,
            message=new_text_message("done"),
        )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("Cancellation is not supported.")


def build_a2a_app(card: AgentCard, handler: Handler) -> Starlette:
    """Assemble the ASGI app: agent-card discovery + JSON-RPC task routes."""
    request_handler = DefaultRequestHandler(
        agent_executor=JsonAgentExecutor(handler),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    routes = []
    routes.extend(create_agent_card_routes(card))
    routes.extend(create_jsonrpc_routes(request_handler, "/"))
    return Starlette(routes=routes)
