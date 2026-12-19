"""AnswerPipeline — composes capability gates, generation, and verification.

Spec: docs/superpowers/specs/2026-12-12-v2-week7-answer-verification-design.md §5.5
"""

from __future__ import annotations

from app.rag.answer import AnswerGenerator
from app.rag.answer_models import AnswerResult, StructuredAnswer, VerificationReport
from app.rag.capability import SourceCapabilities
from app.rag.citation import CitationValidator
from app.rag.evidence import Evidence
from app.rag.llm import LLMClient
from app.rag.verifier import ClaimVerifier

MISSING_SOURCE_TEMPLATE = (
    "{name} belum tersedia di basis data saat ini; "
    "jawaban disusun hanya dari sumber yang tersedia."
)

INSUFFICIENCY_MESSAGE = (
    "Tidak ditemukan dalil pada basis data saat ini untuk pertanyaan tersebut."
)


def _refusal_result(
    *,
    question: str,
    evidences: list[Evidence],
    language: str,
    conversation_id: str,
    message: str,
    limitations: list[str],
) -> AnswerResult:
    """A fully populated refusal: nothing was generated, so verification passed."""
    return AnswerResult(
        conversation_id=conversation_id,
        question=question,
        language=language,
        answer=StructuredAnswer(summary=message, sections=[], conclusion=message),
        evidences=list(evidences),
        confidence="low",
        limitations=list(limitations),
        verification=VerificationReport(
            status="passed",
            citation_violations=[],
            unsupported_claims=[],
        ),
    )


class AnswerPipeline:
    def __init__(
        self,
        client: LLMClient,
        capabilities: SourceCapabilities,
        *,
        generator=None,
        validator=None,
        verifier=None,
    ) -> None:
        self._capabilities = capabilities
        self._generator = generator if generator is not None else AnswerGenerator(client)
        self._validator = validator if validator is not None else CitationValidator()
        self._verifier = verifier if verifier is not None else ClaimVerifier(client)

    def answer(
        self,
        question: str,
        evidences: list[Evidence],
        *,
        language: str,
        conversation_id: str,
    ) -> AnswerResult:
        decision = self._capabilities.decide(question)
        if decision.refusal:
            reason = decision.reason or ""
            return _refusal_result(
                question=question,
                evidences=evidences,
                language=language,
                conversation_id=conversation_id,
                message=reason,
                limitations=[reason],
            )
        limitations = [
            MISSING_SOURCE_TEMPLATE.format(name=name)
            for name in decision.missing_sources
        ]

        if not evidences:
            return _refusal_result(
                question=question,
                evidences=evidences,
                language=language,
                conversation_id=conversation_id,
                message=INSUFFICIENCY_MESSAGE,
                limitations=[*limitations, INSUFFICIENCY_MESSAGE],
            )

        answer = self._generator.generate(question, list(evidences), language=language)
        citation_violations = self._validator.validate(answer, list(evidences))
        verdict, unsupported_claims = self._verifier.verify(
            question, list(evidences), answer
        )
        if citation_violations or unsupported_claims:
            status = "failed"
        elif verdict == "inconclusive":
            status = "inconclusive"
        else:
            status = "passed"
        if status in ("failed", "inconclusive"):
            confidence = "low"
        elif verdict == "uncertain":
            confidence = "medium"
        else:
            confidence = "high"
        if status == "failed":
            limitations.extend(citation_violations)
            limitations.extend(unsupported_claims)
        return AnswerResult(
            conversation_id=conversation_id,
            question=question,
            language=language,
            answer=answer,
            evidences=list(evidences),
            confidence=confidence,
            limitations=limitations,
            verification=VerificationReport(
                status=status,
                citation_violations=citation_violations,
                unsupported_claims=unsupported_claims,
            ),
        )
