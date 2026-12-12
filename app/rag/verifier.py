import json

from app.rag.answer_models import StructuredAnswer
from app.rag.evidence import Evidence
from app.rag.llm import LLMClient, LLMTransportError

VERDICTS = ("supported", "unsupported", "uncertain")

SYSTEM_PROMPT = (
    "You verify answers produced by an Islamic retrieval-augmented system.\n"
    "You receive a user question, an evidence pack, and a draft answer.\n"
    "Decide whether every substantive claim in the answer is supported by the "
    "evidence pack.\n"
    "Rules:\n"
    "- Judge support strictly from the evidence texts provided. Do not use "
    "outside knowledge.\n"
    "- Never infer from the absence of retrieval results: a ruling, ruling "
    "category, or fact that does not appear in the evidence is unverified, "
    "not automatically false or forbidden. Missing evidence is reported as "
    "uncertain, never as proof of a prohibition.\n"
    "- A claim that adds numbers, page numbers, kitab titles, ayat or hadith "
    "quotations, or ulama opinions absent from the evidence is unsupported.\n"
    "- Verdict values: \"supported\" (all claims supported), \"unsupported\" "
    "(at least one claim contradicted or invented), \"uncertain\" (evidence "
    "silent on a claim).\n"
    'Respond with JSON only: {"verdict": "supported" | "unsupported" | '
    '"uncertain", "unsupported_claims": ["..."]}. List every unsupported '
    "claim verbatim; use an empty list when there are none.\n"
)


def _format_evidence(evidence: Evidence) -> str:
    lines = [
        f"{evidence.evidence_id} — {evidence.source_name} ({evidence.reference})",
        f"Indonesian: {evidence.indonesian}",
    ]
    if evidence.arabic:
        lines.append(f"Arabic: {evidence.arabic}")
    return "\n".join(lines)


def _format_answer(answer: StructuredAnswer) -> str:
    lines = [f"Summary: {answer.summary}", "Sections:"]
    for index, section in enumerate(answer.sections, start=1):
        cited = ", ".join(section.evidence_ids) or "none"
        lines.append(f"  {index}. [{cited}] {section.text}")
    if not answer.sections:
        lines.append("  (none)")
    lines.append(f"Conclusion: {answer.conclusion}")
    return "\n".join(lines)


def _build_messages(
    question: str,
    evidences: list[Evidence],
    answer: StructuredAnswer,
) -> list[dict]:
    evidence_block = "\n\n".join(_format_evidence(evidence) for evidence in evidences)
    user = (
        f"Question:\n{question}\n\n"
        f"Evidence pack:\n{evidence_block or '(empty)'}\n\n"
        f"Draft answer:\n{_format_answer(answer)}\n\n"
        "Return the verification JSON now."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


class _MalformedVerification(Exception):
    """The verifier reply is not a usable verification JSON object."""


def _parse_verification(raw: str) -> tuple[str, list[str]]:
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise _MalformedVerification(f"verifier reply is not JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise _MalformedVerification("verifier reply must be a JSON object")
    verdict = payload.get("verdict")
    if verdict not in VERDICTS:
        raise _MalformedVerification(
            f"verifier verdict must be one of {VERDICTS}, got {verdict!r}"
        )
    claims = payload.get("unsupported_claims", [])
    if not isinstance(claims, list) or not all(
        isinstance(claim, str) for claim in claims
    ):
        raise _MalformedVerification(
            "'unsupported_claims' must be a list of strings"
        )
    return verdict, list(claims)


def _retry_messages(messages: list[dict]) -> list[dict]:
    return [
        *messages,
        {
            "role": "user",
            "content": (
                "Your previous reply was not valid verification JSON. "
                "Respond with valid JSON only, exactly one object with the keys "
                '"verdict" (one of "supported", "unsupported", "uncertain") '
                'and "unsupported_claims" (a list of strings).'
            ),
        },
    ]


class ClaimVerifier:
    def __init__(self, client: LLMClient) -> None:
        self._client = client

    def _ask(self, messages: list[dict]) -> str:
        return self._client.complete(
            messages,
            temperature=0.0,
            response_format={"type": "json_object"},
        )

    def verify(
        self,
        question: str,
        evidences: list[Evidence],
        answer: StructuredAnswer,
    ) -> tuple[str, list[str]]:
        messages = _build_messages(question, evidences, answer)
        try:
            raw = self._ask(messages)
            try:
                return _parse_verification(raw)
            except _MalformedVerification:
                raw = self._ask(_retry_messages(messages))
            return _parse_verification(raw)
        except (LLMTransportError, _MalformedVerification):
            return "inconclusive", []
