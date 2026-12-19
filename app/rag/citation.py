"""Deterministic citation validation for structured answers.

Pure, offline code: every citation must point at an evidence in the pack, and
every section must cite at least one evidence. No LLM, no network.
"""

from app.rag.answer_models import StructuredAnswer
from app.rag.evidence import Evidence


class CitationValidator:
    """Validates an answer's citations against the evidence pack it was built from."""

    def validate(self, answer: StructuredAnswer, evidences: list[Evidence]) -> list[str]:
        known_ids = {evidence.evidence_id for evidence in evidences}
        violations: list[str] = []
        for position, section in enumerate(answer.sections, start=1):
            if not section.evidence_ids:
                violations.append(f"Section {position} does not cite any evidence.")
            for evidence_id in section.evidence_ids:
                if evidence_id not in known_ids:
                    violations.append(
                        f"Section {position} cites evidence_id {evidence_id!r} "
                        "which is not present in the evidence pack."
                    )
        return violations
