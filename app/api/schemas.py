"""Pydantic transport schemas for the v2 HTTP edge.

Spec: docs/superpowers/specs/2026-12-13-v2-week8-api-evaluation-design.md §5.2.
This module is the ONLY place in v2 ``app/`` allowed to import pydantic (D1);
everything below the HTTP edge stays plain dataclasses.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class AskOptions(BaseModel):
    sources: list[str] | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    options: AskOptions | None = None


class EvidenceOut(BaseModel):
    evidence_id: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    raw_locator: dict = {}


class AnswerSectionOut(BaseModel):
    text: str
    evidence_ids: list[str]


class VerificationOut(BaseModel):
    status: str
    citation_violations: list[str]
    unsupported_claims: list[str]


class AnswerOut(BaseModel):
    summary: str
    sections: list[AnswerSectionOut]
    conclusion: str
    confidence: str
    limitations: list[str]
    verification: VerificationOut


class ClassificationOut(BaseModel):
    intent: str
    topic: str | None = None
    subtopic: str | None = None
    issue: str | None = None


class AskResponse(BaseModel):
    conversation_id: str
    turn_index: int
    resolution_kind: str
    detected_follow_up: bool
    standalone_question: str | None
    classification: ClassificationOut
    evidences: list[EvidenceOut]
    answer: AnswerOut | None
    elapsed_ms: float


class HealthResponse(BaseModel):
    status: str  # "ok" | "degraded"
    qdrant: bool
    collection: str
