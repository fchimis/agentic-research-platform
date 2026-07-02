"""Real tools shared by agents: live web search + vector-DB retrieval."""
from __future__ import annotations

import os
from typing import List

from .config import settings
from .llm import get_embeddings


def web_search(query: str, max_results: int | None = None) -> List[dict]:
    """DuckDuckGo web search. Degrades gracefully if offline/rate-limited."""
    max_results = max_results or settings.web_results
    try:
        from ddgs import DDGS

        with DDGS() as ddgs:
            rows = list(ddgs.text(query, max_results=max_results))
        return [
            {"title": r.get("title", ""), "body": r.get("body", ""), "href": r.get("href", "")}
            for r in rows
        ]
    except Exception as exc:
        return [{"title": "web_search_unavailable", "body": str(exc), "href": ""}]


def _seed_documents() -> List:
    from langchain_core.documents import Document

    docs: List[Document] = []
    kdir = settings.knowledge_dir
    if not os.path.isdir(kdir):
        return docs
    for name in os.listdir(kdir):
        if name.lower().endswith((".txt", ".md")):
            with open(os.path.join(kdir, name), "r", encoding="utf-8", errors="ignore") as fh:
                docs.append(Document(page_content=fh.read(), metadata={"source": name}))
    return docs


def get_vector_store():
    from langchain_chroma import Chroma

    store = Chroma(
        collection_name="research_kb",
        embedding_function=get_embeddings(),
        persist_directory=settings.vector_dir,
    )
    try:
        empty = store._collection.count() == 0
    except Exception:
        empty = True
    if empty:
        docs = _seed_documents()
        if docs:
            store.add_documents(docs)
    return store


def vector_retrieve(query: str, k: int = 4) -> List[dict]:
    try:
        hits = get_vector_store().similarity_search(query, k=k)
        return [
            {"content": h.page_content[:1200], "source": h.metadata.get("source", "kb")}
            for h in hits
        ]
    except Exception as exc:
        return [{"content": f"vector_retrieve_unavailable: {exc}", "source": ""}]
