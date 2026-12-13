"""Dataclass -> transport schema conversion for ``app/api``.

Spec: docs/superpowers/specs/2026-12-13-v2-week8-api-evaluation-design.md §5.2 (D9).
The public response is the §23 answer shape plus turn metadata and the evidence
audit block; internal hits/scores never leave the core.
"""

from __future__ import annotations

from app.api.schemas import (
    AnswerOut,
    AnswerSectionOut,
    AskResponse,
    ClassificationOut,
    EvidenceOut,
    VerificationOut,
)
from app.context.pipeline import TurnResult


def _to_answer_out(turn: TurnResult) -> AnswerOut | None:
    result = turn.answer
    if result is None:
        return None
    return AnswerOut(
        summary=result.answer.summary,
        sections=[
            AnswerSectionOut(text=section.text, evidence_ids=list(section.evidence_ids))
            for section in result.answer.sections
        ],
        conclusion=result.answer.conclusion,
        confidence=result.confidence,
        limitations=list(result.limitations),
        verification=VerificationOut(
            status=result.verification.status,
            citation_violations=list(result.verification.citation_violations),
            unsupported_claims=list(result.verification.unsupported_claims),
        ),
    )


def to_ask_response(turn: TurnResult) -> AskResponse:
    """Render a ``TurnResult`` as the frozen §5.2 response.

    ``answer`` is ``None`` when the pipeline runs without an answerer; refusal
    results keep their answer object with ``sections == []`` (D3).
    """
    return AskResponse(
        conversation_id=turn.conversation_id,
        turn_index=turn.turn_index,
        resolution_kind=turn.resolution_kind,
        detected_follow_up=turn.detected_follow_up,
        standalone_question=turn.standalone_question,
        classification=ClassificationOut(
            intent=turn.classification.intent,
            topic=turn.classification.topic,
            subtopic=turn.classification.subtopic,
            issue=turn.classification.issue,
        ),
        evidences=[
            EvidenceOut(
                evidence_id=evidence.evidence_id,
                source_id=evidence.source_id,
                source_type=evidence.source_type,
                source_name=evidence.source_name,
                reference=evidence.reference,
                raw_locator=dict(evidence.raw_locator),
            )
            for evidence in turn.evidences
        ],
        answer=_to_answer_out(turn),
        elapsed_ms=float(turn.elapsed_ms),
    )
