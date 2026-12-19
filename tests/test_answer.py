import json
from dataclasses import replace

import pytest

from app.rag.answer import AnswerGenerationError, AnswerGenerator
from app.rag.answer_models import StructuredAnswer
from app.rag.evidence import Evidence
from app.rag.llm import LLMTransportError

VALID_PAYLOAD = {
    "summary": "Haji wajib bagi muslim yang mampu.",
    "sections": [
        {"text": "Haji diwajibkan sekali seumur hidup.", "evidence_ids": ["EV-001"]},
    ],
    "conclusion": "Kesimpulannya, haji wajib bagi yang mampu.",
}

INSUFFICIENCY_PAYLOAD = {
    "summary": "Basis data saat ini belum memadai untuk menjawab pertanyaan ini.",
    "sections": [],
    "conclusion": "Jawaban tidak dapat diberikan karena dalil yang tersedia tidak mencukupi.",
}


class FakeLLMClient:
    """LLMClient stub: records every call and replays canned payloads."""

    def __init__(self, responses=None, error: Exception | None = None):
        self.responses = list(responses or [])
        self.error = error
        self.calls: list[dict] = []

    def complete(self, messages, *, temperature: float = 0.0, response_format=None) -> str:
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "response_format": response_format,
            }
        )
        if self.error is not None:
            raise self.error
        if not self.responses:
            raise AssertionError("FakeLLMClient ran out of canned responses")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


BASE_EVIDENCE = Evidence(
    evidence_id="EV-001",
    source_id="quran:2:183",
    source_type="quran",
    source_name="Al-Quran",
    reference="QS. Al-Baqarah[2]:183",
    arabic="يَا أَيُّهَا الَّذِينَ آمَنُوا",
    indonesian="Wahai orang-orang yang beriman, diwajibkan atas kamu berpuasa",
    score=0.94,
    raw_locator={"file": "quran-uthmani-id.json"},
)


def _evidence(**overrides) -> Evidence:
    return replace(BASE_EVIDENCE, **overrides)


def _system_prompt(client: FakeLLMClient) -> str:
    return client.calls[0]["messages"][0]["content"]


def test_system_prompt_encodes_section_22_rules():
    client = FakeLLMClient([json.dumps(VALID_PAYLOAD)])

    AnswerGenerator(client).generate(
        "Apa hukum puasa?", [_evidence()], language="id"
    )

    prompt = _system_prompt(client).lower()
    assert "only" in prompt and "provided evidence" in prompt
    assert "never invent" in prompt
    assert "evidence_ids" in prompt
    assert "insufficiency" in prompt
    assert "absence of retrieval results" in prompt
    assert "valid json only" in prompt


def test_user_message_carries_numbered_evidence_blocks():
    client = FakeLLMClient([json.dumps(VALID_PAYLOAD)])
    evidences = [
        _evidence(),
        _evidence(
            evidence_id="EV-002",
            source_id="bukhari:book-1:row-1",
            source_type="hadith",
            source_name="Sahih Bukhari",
            reference="HR. Bukhari no. 1",
            arabic="",
            indonesian="Sesungguhnya amal itu tergantung niatnya.",
        ),
    ]

    AnswerGenerator(client).generate("Apa hukum puasa?", evidences, language="id")

    user_message = client.calls[0]["messages"][1]["content"]
    assert "Apa hukum puasa?" in user_message
    assert (
        "EV-001 — Al-Quran (QS. Al-Baqarah[2]:183) — "
        "Wahai orang-orang yang beriman, diwajibkan atas kamu berpuasa"
    ) in user_message
    assert "Arab: يَا أَيُّهَا الَّذِينَ آمَنُوا" in user_message
    assert "EV-002 — Sahih Bukhari (HR. Bukhari no. 1) — Sesungguhnya amal itu tergantung niatnya." in user_message
    assert user_message.count("Arab:") == 1


def test_valid_json_returns_structured_answer_in_requested_language():
    client = FakeLLMClient([json.dumps(VALID_PAYLOAD)])

    answer = AnswerGenerator(client).generate(
        "Apa hukum puasa?", [_evidence()], language="id"
    )

    assert isinstance(answer, StructuredAnswer)
    assert answer.summary == VALID_PAYLOAD["summary"]
    assert [section.text for section in answer.sections] == [
        "Haji diwajibkan sekali seumur hidup."
    ]
    assert answer.sections[0].evidence_ids == ["EV-001"]
    assert answer.conclusion == VALID_PAYLOAD["conclusion"]
    assert "Answer language: id" in client.calls[0]["messages"][1]["content"]


def test_insufficiency_payload_with_empty_sections_parses():
    client = FakeLLMClient([json.dumps(INSUFFICIENCY_PAYLOAD)])

    answer = AnswerGenerator(client).generate(
        "Apa hukum zakat hewan ternak?", [_evidence()], language="id"
    )

    assert answer.sections == []
    assert answer.summary == INSUFFICIENCY_PAYLOAD["summary"]
    assert answer.conclusion == INSUFFICIENCY_PAYLOAD["conclusion"]
    assert len(client.calls) == 1


def test_malformed_json_retries_once_then_succeeds():
    client = FakeLLMClient(["Sure! Here is the answer.", json.dumps(VALID_PAYLOAD)])

    answer = AnswerGenerator(client).generate(
        "Apa hukum puasa?", [_evidence()], language="id"
    )

    assert answer.summary == VALID_PAYLOAD["summary"]
    assert len(client.calls) == 2
    first_messages = client.calls[0]["messages"]
    retry_messages = client.calls[1]["messages"]
    assert retry_messages[:2] == first_messages
    assert len(retry_messages) == 3
    assert "valid json only" in retry_messages[-1]["content"].lower()


@pytest.mark.parametrize(
    "bad",
    [
        "Still not JSON.",
        json.dumps({"summary": "s", "conclusion": "c"}),
    ],
    ids=["invalid-json", "invalid-shape"],
)
def test_two_malformed_replies_raise_answer_generation_error(bad):
    client = FakeLLMClient([bad, bad])

    with pytest.raises(AnswerGenerationError):
        AnswerGenerator(client).generate("Apa hukum puasa?", [_evidence()], language="id")

    assert len(client.calls) == 2


def test_transport_error_propagates_uncaught():
    client = FakeLLMClient(error=LLMTransportError("endpoint unreachable"))

    with pytest.raises(LLMTransportError, match="endpoint unreachable"):
        AnswerGenerator(client).generate("Apa hukum puasa?", [_evidence()], language="id")

    assert len(client.calls) == 1


def test_transport_error_on_retry_attempt_propagates_uncaught():
    client = FakeLLMClient(["not json", LLMTransportError("endpoint dropped")])

    with pytest.raises(LLMTransportError, match="endpoint dropped"):
        AnswerGenerator(client).generate("Apa hukum puasa?", [_evidence()], language="id")

    assert len(client.calls) == 2


def test_temperature_zero_and_json_response_format_pass_through():
    client = FakeLLMClient(["not json", json.dumps(VALID_PAYLOAD)])

    AnswerGenerator(client).generate("Apa hukum puasa?", [_evidence()], language="id")

    assert len(client.calls) == 2
    for call in client.calls:
        assert call["temperature"] == 0.0
        assert call["response_format"] == {"type": "json_object"}


def test_messages_are_system_then_user_with_question():
    client = FakeLLMClient([json.dumps(VALID_PAYLOAD)])

    AnswerGenerator(client).generate(
        "Bagaimana tata cara ibadah haji menurut kitab Fathul Qarib?",
        [_evidence()],
        language="id",
    )

    messages = client.calls[0]["messages"]
    assert [message["role"] for message in messages] == ["system", "user"]
    assert "Fathul Qarib" in messages[1]["content"]


def test_system_prompt_requires_answering_in_the_given_language():
    client = FakeLLMClient([json.dumps(VALID_PAYLOAD)])

    AnswerGenerator(client).generate("Apa hukum puasa?", [_evidence()], language="id")

    assert "answer in the language" in _system_prompt(client).lower()
