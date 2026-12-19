import json

from app.rag.answer_models import (
    AnswerValidationError,
    StructuredAnswer,
    parse_structured_answer,
)
from app.rag.evidence import Evidence
from app.rag.llm import LLMClient

SYSTEM_PROMPT = """You are an Islamic knowledge assistant. Answer ONLY from the provided evidence.

Rules (Pedoman §22):
1. Answer only from the provided evidence excerpts. You explain the evidence; you never originate dalil.
2. Never invent ayat, hadith, numbers, kitab titles, page numbers, or ulama opinions.
3. Every section must cite at least one evidence_id taken from the evidence pack.
4. If the evidence cannot answer the question, return the insufficiency shape instead of guessing:
   a summary stating that the current database is insufficient, an empty "sections" list, and a
   conclusion restating that limitation.
5. Never infer a ruling from the absence of retrieval results.
6. Answer in the language stated in the user message; keep quoted dalil in its original form.

Respond with valid JSON only, using this shape:
{"summary": "...", "sections": [{"text": "...", "evidence_ids": ["EV-001"]}], "conclusion": "..."}
"""


class AnswerGenerationError(RuntimeError):
    pass


def _format_evidence(evidence: Evidence) -> str:
    block = (
        f"{evidence.evidence_id} — {evidence.source_name} "
        f"({evidence.reference}) — {evidence.indonesian}"
    )
    if evidence.arabic:
        block += f"\nArab: {evidence.arabic}"
    return block


def build_user_message(question: str, evidences: list[Evidence], language: str) -> str:
    blocks = "\n\n".join(_format_evidence(evidence) for evidence in evidences)
    return (
        f"Question: {question}\n"
        f"Answer language: {language}\n\n"
        f"Evidence:\n\n{blocks}"
    )


RESPONSE_FORMAT = {"type": "json_object"}
TEMPERATURE = 0.0

RETRY_INSTRUCTION = (
    "Your previous reply could not be parsed as a structured answer. "
    "Respond with valid JSON only, matching the required shape exactly: "
    '{"summary": str, "sections": [{"text": str, "evidence_ids": [str]}], "conclusion": str}.'
)


class AnswerGenerator:
    def __init__(self, client: LLMClient) -> None:
        self.client = client

    def _complete(self, messages: list[dict]) -> StructuredAnswer:
        raw = self.client.complete(
            messages, temperature=TEMPERATURE, response_format=RESPONSE_FORMAT
        )
        return parse_structured_answer(json.loads(raw))

    def generate(
        self, question: str, evidences: list[Evidence], *, language: str
    ) -> StructuredAnswer:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(question, evidences, language)},
        ]
        try:
            return self._complete(messages)
        except (json.JSONDecodeError, AnswerValidationError):
            retry_messages = [*messages, {"role": "user", "content": RETRY_INSTRUCTION}]
        try:
            return self._complete(retry_messages)
        except (json.JSONDecodeError, AnswerValidationError) as exc:
            raise AnswerGenerationError(
                "LLM did not return a parsable structured answer after one retry"
            ) from exc
