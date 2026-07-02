"""Typed contracts exchanged between agents over A2A (as JSON DATA parts).

Keeping these in the shared package is what makes the agents interoperable: any
client (including third parties) can import these schemas to call an agent.
"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class Finding(BaseModel):
    task: str
    summary: str
    sources: List[str] = Field(default_factory=list)


# ---- Research agent ----
class ResearchRequest(BaseModel):
    tasks: List[str]
    focus_issues: List[str] = Field(default_factory=list)  # set on a revision loop


class ResearchResponse(BaseModel):
    findings: List[Finding]
    tool_log: List[str] = Field(default_factory=list)  # human-readable tool calls made


# ---- Multimodal agent ----
class MultimodalRequest(BaseModel):
    query: str
    image_b64: str                      # base64-encoded PNG/JPG (PDF pre-rendered)
    media_type: str = "image/png"


class MultimodalResponse(BaseModel):
    visual_insights: str


# ---- Critic agent ----
class CritiqueRequest(BaseModel):
    query: str
    findings: List[Finding]
    visual_insights: Optional[str] = None
    revision_count: int = 0


class CritiqueResponse(BaseModel):
    verdict: str                        # "approved" | "revise"
    confidence: float
    issues: List[str] = Field(default_factory=list)
    unsupported_claims: List[str] = Field(default_factory=list)
    needs_revision: bool = False


# ---- Summariser agent ----
class SummaryRequest(BaseModel):
    query: str
    findings: List[Finding]
    visual_insights: Optional[str] = None
    confidence: float = 0.0
    issues: List[str] = Field(default_factory=list)
    verdict: str = "approved"


class SummaryResponse(BaseModel):
    final_output: str
