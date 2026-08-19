import json
from typing import Protocol

from pydantic import BaseModel, ValidationError

from app.rag.evidence import Evidence
from app.rag.llm import LLMClient, AnswerGenerationError

ANSWER_SYSTEM_PROMPT = (
    "Kamu adalah penjelas dalil Islam. Kamu hanya menjawab berdasarkan evidence yang diberikan. "
    "Kamu TIDAK boleh menciptakan ayat, hadis, nomor, nama kitab, atau pendapat ulama. "
    "Kamu TIDAK boleh menyimpulkan hukum dari ketiadaan hasil retrieval. "
    "Jika evidence tidak cukup, nyatakan bahwa basis data saat ini belum cukup. "
    "Jika pertanyaan memerlukan kitab fiqh yang tidak tersedia pada sumber, nyatakan keterbatasan sumber. "
    "Jawab dalam bahasa yang sama dengan pertanyaan. "
    "Setiap bagian jawaban wajib mencantumkan evidence_id dari evidence yang diberikan. "
    'Balas HANYA dengan JSON bentuk: '
    '{"summary": string, "sections": [{"text": string, "evidence_ids": [string]}], "conclusion": string}'
)


class AnswerSection(BaseModel):
    text: str
    evidence_ids: list[str]


class StructuredAnswer(BaseModel):
    summary: str
    sections: list[AnswerSection]
    conclusion: str


def build_answer_messages(question: str, evidence: list[Evidence], language: str) -> list[dict]:
    payload = {
        "question": question,
        "language": language,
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
        {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


class AnswerGenerator(Protocol):
    def generate(self, question: str, evidence: list[Evidence], *, language: str) -> StructuredAnswer: ...


class OpenAICompatibleGenerator:
    def __init__(self, client: LLMClient):
        self.client = client

    def generate(self, question: str, evidence: list[Evidence], *, language: str) -> StructuredAnswer:
        initial_messages = build_answer_messages(question, evidence, language)
        last_error: Exception | None = None
        for attempt in range(2):
            messages = initial_messages
            if attempt == 1:
                messages = initial_messages + [
                    {"role": "user", "content": "Balas HANYA dengan JSON yang valid."}
                ]
            content = self.client.complete(messages)
            try:
                data = json.loads(content)
                return StructuredAnswer.model_validate(data)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
        raise AnswerGenerationError(f"malformed answer JSON after retry: {last_error}")
