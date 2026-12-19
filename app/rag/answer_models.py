from dataclasses import dataclass

from app.rag.evidence import Evidence


@dataclass
class AnswerSection:
    text: str
    evidence_ids: list[str]


@dataclass
class StructuredAnswer:
    summary: str
    sections: list[AnswerSection]
    conclusion: str


@dataclass
class VerificationReport:
    status: str
    citation_violations: list[str]
    unsupported_claims: list[str]


@dataclass
class AnswerResult:
    conversation_id: str
    question: str
    language: str
    answer: StructuredAnswer
    evidences: list[Evidence]
    confidence: str
    limitations: list[str]
    verification: VerificationReport


class AnswerValidationError(ValueError):
    pass


def _require_str(payload: dict, field_name: str) -> str:
    value = payload.get(field_name)
    if not isinstance(value, str):
        raise AnswerValidationError(
            f"structured answer field {field_name!r} must be a string"
        )
    return value


def _parse_section(value, index: int) -> AnswerSection:
    if not isinstance(value, dict):
        raise AnswerValidationError(f"section {index} must be a JSON object")
    text = value.get("text")
    if not isinstance(text, str) or not text.strip():
        raise AnswerValidationError(
            f"section {index} field 'text' must be a non-empty string"
        )
    evidence_ids = value.get("evidence_ids")
    if not isinstance(evidence_ids, list) or not all(
        isinstance(evidence_id, str) for evidence_id in evidence_ids
    ):
        raise AnswerValidationError(
            f"section {index} field 'evidence_ids' must be a list of strings"
        )
    return AnswerSection(text=text, evidence_ids=list(evidence_ids))


def parse_structured_answer(payload: dict) -> StructuredAnswer:
    if not isinstance(payload, dict):
        raise AnswerValidationError("structured answer payload must be a JSON object")
    summary = _require_str(payload, "summary")
    conclusion = _require_str(payload, "conclusion")
    raw_sections = payload.get("sections")
    if not isinstance(raw_sections, list):
        raise AnswerValidationError(
            "structured answer field 'sections' must be a list"
        )
    return StructuredAnswer(
        summary=summary,
        sections=[_parse_section(section, index) for index, section in enumerate(raw_sections)],
        conclusion=conclusion,
    )
