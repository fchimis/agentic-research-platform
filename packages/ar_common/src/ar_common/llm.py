"""Ollama model factories (text, vision, embeddings) — fully local & open-source."""
from __future__ import annotations

from functools import lru_cache

from .config import settings


@lru_cache(maxsize=1)
def get_llm():
    from langchain_ollama import ChatOllama

    # num_ctx=8192: Ollama defaults to a small 2048-token context; the critic and
    # summariser prompts (multiple findings + sources) can exceed that and error,
    # so we widen the window for reliable multi-finding reasoning.
    return ChatOllama(
        model=settings.llm_model,
        base_url=settings.ollama_base_url,
        temperature=0.1,
        num_ctx=8192,
    )


@lru_cache(maxsize=1)
def get_vision_llm():
    from langchain_ollama import ChatOllama

    return ChatOllama(
        model=settings.vision_model, base_url=settings.ollama_base_url, temperature=0.1
    )


@lru_cache(maxsize=1)
def get_embeddings():
    from langchain_ollama import OllamaEmbeddings

    return OllamaEmbeddings(model=settings.embed_model, base_url=settings.ollama_base_url)


def build_vision_message(text: str, image_b64: str, media_type: str = "image/png") -> dict:
    """Multimodal chat message in the format Ollama (llava) expects."""
    data_uri = f"data:{media_type};base64,{image_b64}"
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": data_uri},
        ],
    }
