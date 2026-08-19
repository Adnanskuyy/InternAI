import json
from typing import Literal

from pydantic import BaseModel

from app.rag.answer import StructuredAnswer
from app.rag.citation import CitationValidator
from app.rag.evidence import Evidence
from app.rag.llm import LLMClient

VERIFIER_SYSTEM_PROMPT = (
    "Kamu adalah verifikator jawaban berbasis dalil. "
    "Periksa apakah setiap klaim pada setiap section jawaban didukung oleh evidence yang dikutip. "
    "Sebuah klaim dianggap tidak didukung jika isinya tidak ada atau bertentangan dengan evidence yang dikutip. "
    'Balas HANYA dengan JSON bentuk: '
    '{"verdict": "supported" | "unsupported" | "uncertain", "unsupported_claims": [string]}'
)


def _build_verify_messages(question: str, evidence: list[Evidence], answer: StructuredAnswer) -> list[dict]:
    payload = {
        "question": question,
        "answer": answer.model_dump(),
        "evidence": [
            {
                "evidence_id": e.evidence_id,
                "source_type": e.source_type,
                "reference": e.reference,
                "arabic": e.arabic,
                "indonesian": e.indonesian,
                "english": e.english,
            }
            for e in evidence
        ],
    }
    return [
        {"role": "system", "content": VERIFIER_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


class VerificationReport(BaseModel):
    status: Literal["passed", "failed", "inconclusive"]
    citation_violations: list[str]
    unsupported_claims: list[str]


class ClaimVerifier:
    def __init__(self, client: LLMClient, citation_validator: CitationValidator | None = None):
        self.client = client
        self.citation_validator = citation_validator or CitationValidator()

    def verify(self, question: str, evidence: list[Evidence], answer: StructuredAnswer) -> VerificationReport:
        citation = self.citation_validator.validate(answer, evidence)
        if citation.violations:
            return VerificationReport(
                status="failed", citation_violations=citation.violations, unsupported_claims=[]
            )
        messages = _build_verify_messages(question, evidence, answer)
        for _ in range(2):
            try:
                content = self.client.complete(messages)
                data = json.loads(content)
                verdict = data["verdict"]
                claims = data.get("unsupported_claims", [])
                if not isinstance(claims, list) or not all(isinstance(c, str) for c in claims):
                    raise ValueError("unsupported_claims must be a list of strings")
            except Exception:  # noqa: BLE001
                continue
            if verdict == "supported":
                return VerificationReport(status="passed", citation_violations=[], unsupported_claims=claims)
            if verdict == "unsupported":
                return VerificationReport(status="failed", citation_violations=[], unsupported_claims=claims)
            return VerificationReport(status="inconclusive", citation_violations=[], unsupported_claims=claims)
        return VerificationReport(status="inconclusive", citation_violations=[], unsupported_claims=[])
