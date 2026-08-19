import json

import pytest

from app.rag.answer import OpenAICompatibleGenerator
from app.rag.evidence import EvidenceBuilder
from app.rag.llm import AnswerGenerationError
from app.retrieval.retriever import RetrievalHit


def _evidence():
    hit = RetrievalHit(
        rank=1, score=0.9, source_key="quran_id", source_id="quran:5:6",
        source_type="quran", source_name="Al-Quran", reference="QS. Al-Ma'idah [5]:6",
        arabic="يَا أَيُّهَا", indonesian="Wahai orang-orang yang beriman", english=None,
        metadata={}, raw_locator={"surah_id": 5, "verse_id": 6},
    )
    return EvidenceBuilder().build([hit])


class FakeLLM:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def complete(self, messages):
        self.calls.append(messages)
        return self.content


ANSWER_JSON = json.dumps(
    {
        "summary": "Ringkasan",
        "sections": [{"text": "Isi", "evidence_ids": ["EV-001"]}],
        "conclusion": "Kesimpulan",
    },
    ensure_ascii=False,
)


def test_generate_parses_structured_answer():
    gen = OpenAICompatibleGenerator(FakeLLM(ANSWER_JSON))
    answer = gen.generate("Bagaimana wudhu?", _evidence(), language="id")
    assert answer.summary == "Ringkasan"
    assert answer.sections[0].text == "Isi"
    assert answer.sections[0].evidence_ids == ["EV-001"]
    assert answer.conclusion == "Kesimpulan"


def test_user_message_contains_question_and_evidence():
    llm = FakeLLM(ANSWER_JSON)
    gen = OpenAICompatibleGenerator(llm)
    gen.generate("Bagaimana wudhu?", _evidence(), language="id")
    user = json.loads(llm.calls[0][1]["content"])
    assert user["question"] == "Bagaimana wudhu?"
    assert user["language"] == "id"
    assert user["evidence"][0]["evidence_id"] == "EV-001"
    assert user["evidence"][0]["reference"] == "QS. Al-Ma'idah [5]:6"


def test_malformed_json_retries_once_then_raises():
    llm = FakeLLM("not json")
    gen = OpenAICompatibleGenerator(llm)
    with pytest.raises(AnswerGenerationError):
        gen.generate("q", _evidence(), language="id")
    assert len(llm.calls) == 2


def test_valid_json_after_retry_succeeds():
    class RetryLLM(FakeLLM):
        def complete(self, messages):
            self.calls.append(messages)
            return "not json" if len(self.calls) == 1 else ANSWER_JSON

    answer = OpenAICompatibleGenerator(RetryLLM(ANSWER_JSON)).generate("q", _evidence(), language="id")
    assert answer.summary == "Ringkasan"


def test_retry_reinforces_json_only_output():
    class RetryLLM(FakeLLM):
        def complete(self, messages):
            self.calls.append(messages)
            return "not json" if len(self.calls) == 1 else ANSWER_JSON

    llm = RetryLLM(ANSWER_JSON)
    OpenAICompatibleGenerator(llm).generate("q", _evidence(), language="id")
    assert len(llm.calls) == 2
    assert len(llm.calls[1]) == len(llm.calls[0]) + 1
    assert llm.calls[1][:-1] == llm.calls[0]
    assert llm.calls[1][-1] == {"role": "user", "content": "Balas HANYA dengan JSON yang valid."}


def test_invalid_schema_retries_then_raises():
    llm = FakeLLM(json.dumps({"summary": "x"}))
    gen = OpenAICompatibleGenerator(llm)
    with pytest.raises(AnswerGenerationError):
        gen.generate("q", _evidence(), language="id")
    assert len(llm.calls) == 2
