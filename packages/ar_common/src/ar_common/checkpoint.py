"""Postgres-backed LangGraph checkpointer (durable state + resumable runs)."""
from __future__ import annotations

from contextlib import asynccontextmanager

from .config import settings


@asynccontextmanager
async def postgres_checkpointer():
    """Yield an AsyncPostgresSaver, creating tables on first use.

    Usage:
        async with postgres_checkpointer() as cp:
            graph = builder.compile(checkpointer=cp)
    """
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with AsyncPostgresSaver.from_conn_string(settings.postgres_url) as saver:
        await saver.setup()
        yield saver
