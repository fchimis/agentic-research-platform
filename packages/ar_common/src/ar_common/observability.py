"""End-to-end observability: Langfuse (LLM/agent traces) + OpenTelemetry (spans).

Langfuse v4 note: the LangChain CallbackHandler requires the `langchain` meta
package and a configured Langfuse client (created from LANGFUSE_* env vars). Every
LLM call passes this handler, so each agent step becomes a nested observation.
Because requests are short-lived, we expose flush() to force-send buffered traces.

OpenTelemetry exports cross-service spans to Langfuse's OTLP endpoint so a single
request can be followed across the gateway and every remote agent. All of this is a
silent no-op when no keys/endpoint are configured.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Optional

from .config import settings


def _export_keys_to_env() -> bool:
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return False
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_host)
    return True


@lru_cache(maxsize=1)
def _client():
    """Initialise (once) and return the global Langfuse client, or None."""
    if not _export_keys_to_env():
        return None
    try:
        from langfuse import Langfuse

        return Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
    except Exception:
        return None


@lru_cache(maxsize=1)
def get_langfuse_handler() -> Optional[object]:
    """LangChain callback handler for Langfuse, or None if not configured."""
    if _client() is None:
        return None
    try:
        from langfuse.langchain import CallbackHandler

        return CallbackHandler()
    except Exception:
        return None


def callbacks() -> list:
    """Pass as config={'callbacks': callbacks()} to any LCEL/LLM call."""
    handler = get_langfuse_handler()
    return [handler] if handler else []


def flush() -> None:
    """Force-send buffered traces (call at the end of a request)."""
    client = _client()
    if client is not None:
        try:
            client.flush()
        except Exception:
            pass


@lru_cache(maxsize=1)
def setup_tracing(service_name: str = "") -> None:
    """Configure an OTel tracer provider exporting to Langfuse (OTLP/HTTP).

    Skipped when the Langfuse client is active: Langfuse v4 owns its own OTel
    tracer provider, and setting a second one here would override it and break
    Langfuse tracing. Langfuse's CallbackHandler already gives per-step traces;
    this standalone exporter is only for the no-Langfuse-client case.
    """
    endpoint = settings.otel_exporter_otlp_endpoint
    if not endpoint or _client() is not None:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        resource = Resource.create(
            {"service.name": service_name or settings.service_name}
        )
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        trace.set_tracer_provider(provider)
    except Exception:
        return
