from typing import Literal

from pydantic import BaseModel

from app.rag.answer import AnswerGenerator, StructuredAnswer
from app.rag.evidence import Evidence, EvidenceBuilder
from app.rag.verifier import ClaimVerifier, VerificationReport
from app.retrieval.retriever import RetrievalHit

_DISABLED_SOURCE_KEYWORDS = {
    "fathul qarib": "Fathul Qarib",
    "fathul mu'in": "Fathul Mu'in",
    "fathul": "Fathul Qarib/Fathul Mu'in",
    "qarib": "Fathul Qarib",
    "mu'in": "Fathul Mu'in",
}


def _disabled_sources(question: str) -> list[str]:
    lowered = question.lower()
    matched: list[str] = []
    for keyword, name in _DISABLED_SOURCE_KEYWORDS.items():
        if keyword in lowered and name not in matched:
            matched.append(name)
    return matched


class AnswerResult(BaseModel):
    conversation_id: str
    question: str
    language: str
    answer: StructuredAnswer
    evidences: list[Evidence]
    confidence: Literal["high", "medium", "low"]
    limitations: list[str]
    verification: VerificationReport


class AnswerPipeline:
    def __init__(
        self,
        generator: AnswerGenerator,
        verifier: ClaimVerifier,
        *,
        evidence_builder: EvidenceBuilder | None = None,
    ):
        self.generator = generator
        self.verifier = verifier
        self.evidence_builder = evidence_builder or EvidenceBuilder()

    def answer(self, question: str, hits: list[RetrievalHit], *, language: str, conversation_id: str) -> AnswerResult:
        missing = _disabled_sources(question)
        if missing:
            return self._refusal(
                conversation_id, question, language,
                [f"Source {', '.join(missing)} belum tersedia pada basis data saat ini."],
            )
        if not hits:
            return self._refusal(
                conversation_id, question, language,
                ["Tidak ditemukan dalil yang relevan pada basis data saat ini."],
            )
        evidence = self.evidence_builder.build(hits)
        answer = self.generator.generate(question, evidence, language=language)
        verification = self.verifier.verify(question, evidence, answer)
        limitations: list[str] = []
        confidence: Literal["high", "medium", "low"] = "high"
        if verification.status != "passed":
            confidence = "low"
            if verification.citation_violations:
                limitations.append("Verifikasi citation gagal: " + "; ".join(verification.citation_violations))
            if verification.unsupported_claims:
                limitations.append("Verifikasi klaim gagal: " + "; ".join(verification.unsupported_claims))
        return AnswerResult(
            conversation_id=conversation_id,
            question=question,
            language=language,
            answer=answer,
            evidences=evidence,
            confidence=confidence,
            limitations=limitations,
            verification=verification,
        )

    @staticmethod
    def _refusal(conversation_id: str, question: str, language: str, limitations: list[str]) -> AnswerResult:
        return AnswerResult(
            conversation_id=conversation_id,
            question=question,
            language=language,
            answer=StructuredAnswer(summary="", sections=[], conclusion=""),
            evidences=[],
            confidence="low",
            limitations=limitations,
            verification=VerificationReport(status="passed", citation_violations=[], unsupported_claims=[]),
        )