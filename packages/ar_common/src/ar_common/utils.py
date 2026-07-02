"""Robust JSON extraction from LLM output. Never raises."""
from __future__ import annotations

import json
import re
from typing import Any


def extract_json(text: str, fallback: Any) -> Any:
    if not text:
        return fallback
    text = re.sub(r"```(?:json)?", "", text).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except Exception:
            return fallback
    return fallback
