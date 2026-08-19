from pydantic import BaseModel

from app.rag.answer import StructuredAnswer
from app.rag.evidence import Evidence

_SOURCE_ID_PREFIXES = ("quran:", "bukhari:", "kitab:")


class CitationReport(BaseModel):
    violations: list[str]


class CitationValidator:
    def validate(self, answer: StructuredAnswer, evidence: list[Evidence]) -> CitationReport:
        by_id = {e.evidence_id: e for e in evidence}
        violations: list[str] = []
        for i, section in enumerate(answer.sections, start=1):
            for cited in section.evidence_ids:
                if cited in by_id:
                    continue
                if cited.startswith(_SOURCE_ID_PREFIXES):
                    violations.append(
                        f"section {i}: {cited!r} is a source_id, not an evidence_id; cite EV-xxx ids"
                    )
                else:
                    violations.append(f"section {i}: unknown evidence_id {cited!r}")
        return CitationReport(violations=violations)
