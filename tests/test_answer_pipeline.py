"""Offline tests for the Week 7 AnswerPipeline composition (spec §5.5/§5.6).

Every LLM boundary is faked: no network, no API key, no Qdrant.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from app.rag.answer_models import (
    AnswerResult,
    AnswerSection,
    StructuredAnswer,
    VerificationReport,
)
from app.context.pipeline import ConversationPipeline
from app.context.state import JsonConversationStore
from app.rag.capability import CapabilityDecision, REFUSAL_TEMPLATE, SourceCapabilities
from app.rag.evidence import Evidence
from app.rag.llm import LLMTransportError
from app.rag.pipeline import INSUFFICIENCY_MESSAGE, AnswerPipeline
from tests.test_context_pipeline import TOPICS, FakeRetriever, _hit

Q27 = "Apa hukum wudhu menurut Fathul Mu'in?"
Q28 = "Bagaimana tata cara ibadah haji menurut kitab Fathul Qarib dan Fathul Mu'in?"

VALID_ANSWER = StructuredAnswer(
    summary="Haji wajib bagi muslim yang mampu.",
    sections=[
        AnswerSection(
            text="Haji diwajibkan sekali seumur hidup bagi yang mampu.",
            evidence_ids=["EV-001"],
        )
    ],
    conclusion="Kesimpulannya, haji wajib bagi yang mampu.",
)

BASE_EVIDENCE = Evidence(
    evidence_id="EV-001",
    source_id="kitab:fathul-qorib-terjemah:page-pdf-0133",
    source_type="kitab",
    source_name="Fathul Qarib",
    reference="Fathul Qarib, hal. 133",
    arabic="",
    indonesian="Haji adalah menuju Baitullah untuk menunaikan manasik.",
    score=0.91,
    raw_locator={"file": "kitab/Fathul_Qorib_bilingual_id_en_indexed.json"},
)


def _evidence(**overrides) -> Evidence:
    return replace(BASE_EVIDENCE, **overrides)


class FakeLLMClient:
    """LLMClient stub: records every call, replays canned payloads, can error."""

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


class FakeCapabilities:
    def __init__(self, decision: CapabilityDecision):
        self._decision = decision
        self.questions: list[str] = []

    def decide(self, question: str) -> CapabilityDecision:
        self.questions.append(question)
        return self._decision


class FakeGenerator:
    def __init__(self, answer: StructuredAnswer | None = None, error: Exception | None = None):
        self.answer = answer
        self.error = error
        self.calls: list[dict] = []

    def generate(self, question, evidences, *, language):
        self.calls.append(
            {"question": question, "evidences": evidences, "language": language}
        )
        if self.error is not None:
            raise self.error
        return self.answer


class FakeValidator:
    def __init__(self, violations=None):
        self.violations = list(violations or [])
        self.calls: list[dict] = []

    def validate(self, answer, evidences):
        self.calls.append({"answer": answer, "evidences": evidences})
        return list(self.violations)


class FakeVerifier:
    def __init__(self, verdict: str = "supported", unsupported_claims=None):
        self.verdict = verdict
        self.unsupported_claims = list(unsupported_claims or [])
        self.calls: list[dict] = []

    def verify(self, question, evidences, answer):
        self.calls.append(
            {"question": question, "evidences": evidences, "answer": answer}
        )
        return self.verdict, list(self.unsupported_claims)


def test_refusal_short_circuits_without_any_llm_call():
    missing = "Fathul Mu'in"
    reason = REFUSAL_TEMPLATE.format(names=missing)
    decision = CapabilityDecision(refusal=True, missing_sources=[missing], reason=reason)
    client = FakeLLMClient()
    generator = FakeGenerator(answer=VALID_ANSWER)
    verifier = FakeVerifier()
    pipeline = AnswerPipeline(
        client,
        FakeCapabilities(decision),
        generator=generator,
        verifier=verifier,
    )

    result = pipeline.answer(Q27, [_evidence()], language="id", conversation_id="c1")

    assert isinstance(result, AnswerResult)
    assert client.calls == []
    assert generator.calls == []
    assert verifier.calls == []
    assert result.conversation_id == "c1"
    assert result.question == Q27
    assert result.language == "id"
    assert result.answer.summary == reason
    assert result.answer.sections == []
    assert result.answer.conclusion == reason
    assert result.confidence == "low"
    assert result.limitations == [reason]
    assert result.verification.status == "passed"
    assert result.verification.citation_violations == []
    assert result.verification.unsupported_claims == []
    assert result.evidences == [_evidence()]


def test_partial_capability_seeds_limitation_and_still_generates():
    decision = CapabilityDecision(refusal=False, missing_sources=["Fathul Mu'in"], reason=None)
    generator = FakeGenerator(answer=VALID_ANSWER)
    validator = FakeValidator()
    verifier = FakeVerifier(verdict="supported")
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=generator,
        validator=validator,
        verifier=verifier,
    )

    result = pipeline.answer(Q28, [_evidence()], language="id", conversation_id="c1")

    assert generator.calls[0]["question"] == Q28
    assert generator.calls[0]["language"] == "id"
    assert result.answer is VALID_ANSWER
    assert result.limitations == [
        "Fathul Mu'in belum tersedia di basis data saat ini; "
        "jawaban disusun hanya dari sumber yang tersedia."
    ]
    assert validator.calls and verifier.calls


def test_empty_evidences_refuses_without_generation():
    decision = CapabilityDecision(refusal=False, missing_sources=[], reason=None)
    generator = FakeGenerator(answer=VALID_ANSWER)
    verifier = FakeVerifier()
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=generator,
        verifier=verifier,
    )

    result = pipeline.answer("Apa hukum vaksinasi COVID-19?", [], language="id", conversation_id="c1")

    assert generator.calls == []
    assert verifier.calls == []
    assert result.answer.summary == INSUFFICIENCY_MESSAGE
    assert result.answer.sections == []
    assert result.answer.conclusion == INSUFFICIENCY_MESSAGE
    assert result.confidence == "low"
    assert INSUFFICIENCY_MESSAGE in result.limitations
    assert result.verification.status == "passed"
    assert result.evidences == []


def test_insufficiency_message_text():
    assert (
        INSUFFICIENCY_MESSAGE
        == "Tidak ditemukan dalil pada basis data saat ini untuk pertanyaan tersebut."
    )


def test_happy_compose_marks_answer_passed_with_high_confidence():
    decision = CapabilityDecision(refusal=False, missing_sources=[], reason=None)
    generator = FakeGenerator(answer=VALID_ANSWER)
    validator = FakeValidator()
    verifier = FakeVerifier(verdict="supported")
    evidences = [_evidence()]
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=generator,
        validator=validator,
        verifier=verifier,
    )

    result = pipeline.answer("Bagaimana tata cara haji?", evidences, language="id", conversation_id="c7")

    assert result.answer is VALID_ANSWER
    assert result.evidences == evidences
    assert result.confidence == "high"
    assert result.limitations == []
    assert result.verification.status == "passed"
    assert result.verification.citation_violations == []
    assert result.verification.unsupported_claims == []
    assert validator.calls[0]["answer"] is VALID_ANSWER
    assert verifier.calls[0]["answer"] is VALID_ANSWER
    assert verifier.calls[0]["question"] == "Bagaimana tata cara haji?"


def test_citation_violations_fail_the_answer_and_append_limitations():
    decision = CapabilityDecision(refusal=False, missing_sources=[], reason=None)
    violation = (
        "Section 1 cites evidence_id 'EV-999' which is not present in the evidence pack."
    )
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=FakeGenerator(answer=VALID_ANSWER),
        validator=FakeValidator(violations=[violation]),
        verifier=FakeVerifier(verdict="supported"),
    )

    result = pipeline.answer("Bagaimana tata cara haji?", [_evidence()], language="id", conversation_id="c1")

    assert result.verification.status == "failed"
    assert result.confidence == "low"
    assert result.verification.citation_violations == [violation]
    assert violation in result.limitations


def test_unsupported_claims_fail_the_answer_and_append_limitations():
    decision = CapabilityDecision(refusal=False, missing_sources=[], reason=None)
    claim = "Haji wajib tiga kali seumur hidup."
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=FakeGenerator(answer=VALID_ANSWER),
        validator=FakeValidator(),
        verifier=FakeVerifier(verdict="unsupported", unsupported_claims=[claim]),
    )

    result = pipeline.answer("Bagaimana tata cara haji?", [_evidence()], language="id", conversation_id="c1")

    assert result.verification.status == "failed"
    assert result.confidence == "low"
    assert result.verification.unsupported_claims == [claim]
    assert result.verification.citation_violations == []
    assert claim in result.limitations


def test_uncertain_verdict_downgrades_confidence_to_medium():
    decision = CapabilityDecision(refusal=False, missing_sources=[], reason=None)
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=FakeGenerator(answer=VALID_ANSWER),
        validator=FakeValidator(),
        verifier=FakeVerifier(verdict="uncertain"),
    )

    result = pipeline.answer("Bagaimana tata cara haji?", [_evidence()], language="id", conversation_id="c1")

    assert result.verification.status == "passed"
    assert result.confidence == "medium"
    assert result.verification.unsupported_claims == []
    assert result.limitations == []


def test_inconclusive_verifier_marks_status_inconclusive_with_low_confidence():
    decision = CapabilityDecision(refusal=False, missing_sources=[], reason=None)
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=FakeGenerator(answer=VALID_ANSWER),
        validator=FakeValidator(),
        verifier=FakeVerifier(verdict="inconclusive"),
    )

    result = pipeline.answer("Bagaimana tata cara haji?", [_evidence()], language="id", conversation_id="c1")

    assert result.verification.status == "inconclusive"
    assert result.confidence == "low"
    assert result.answer is VALID_ANSWER
    assert result.limitations == []


def test_generator_transport_error_propagates():
    decision = CapabilityDecision(refusal=False, missing_sources=[], reason=None)
    pipeline = AnswerPipeline(
        FakeLLMClient(),
        FakeCapabilities(decision),
        generator=FakeGenerator(error=LLMTransportError("endpoint unreachable")),
        validator=FakeValidator(),
        verifier=FakeVerifier(),
    )

    with pytest.raises(LLMTransportError, match="endpoint unreachable"):
        pipeline.answer("Bagaimana tata cara haji?", [_evidence()], language="id", conversation_id="c1")


def test_default_components_compose_end_to_end_with_fake_llm():
    client = FakeLLMClient(
        responses=[
            json.dumps(
                {
                    "summary": "Haji wajib bagi yang mampu.",
                    "sections": [
                        {
                            "text": "Haji diwajibkan sekali seumur hidup.",
                            "evidence_ids": ["EV-001"],
                        }
                    ],
                    "conclusion": "Haji wajib bagi yang mampu.",
                }
            ),
            json.dumps({"verdict": "supported", "unsupported_claims": []}),
        ]
    )
    pipeline = AnswerPipeline(client, SourceCapabilities({"fathul_qarib"}))

    result = pipeline.answer(Q28, [_evidence()], language="id", conversation_id="c1")

    assert len(client.calls) == 2
    assert client.calls[0]["temperature"] == 0.0
    assert client.calls[0]["response_format"] == {"type": "json_object"}
    assert result.answer.sections[0].evidence_ids == ["EV-001"]
    assert result.verification.status == "passed"
    assert result.confidence == "high"
    assert result.limitations == [
        "Fathul Mu'in belum tersedia di basis data saat ini; "
        "jawaban disusun hanya dari sumber yang tersedia."
    ]


class SpyAnswerer:
    """Duck-typed AnswerPipeline: records the call, returns a canned AnswerResult."""

    def __init__(self, result: AnswerResult | None = None):
        self.result = result or _answer_result()
        self.calls: list[dict] = []

    def answer(self, question, evidences, *, language, conversation_id):
        self.calls.append(
            {
                "question": question,
                "evidences": evidences,
                "language": language,
                "conversation_id": conversation_id,
            }
        )
        return self.result


def _answer_result(**overrides) -> AnswerResult:
    result = AnswerResult(
        conversation_id="c1",
        question="q",
        language="id",
        answer=VALID_ANSWER,
        evidences=[_evidence()],
        confidence="high",
        limitations=[],
        verification=VerificationReport(
            status="passed", citation_violations=[], unsupported_claims=[]
        ),
    )
    for key, value in overrides.items():
        setattr(result, key, value)
    return result


def _conversation_pipeline(tmp_path, retriever, answerer=None):
    return ConversationPipeline(
        retriever,
        JsonConversationStore(tmp_path / "state"),
        TOPICS,
        answerer=answerer,
    )


def test_conversation_pipeline_stores_answer_on_turn_result(tmp_path):
    question = "Bagaimana pendapat kitab Fathul Qarib tentang najis?"
    retriever = FakeRetriever({question: [_hit("kitab:fathul-qorib:page-41")]})
    spy = SpyAnswerer()
    pipe = _conversation_pipeline(tmp_path, retriever, answerer=spy)

    turn = pipe.ask("c1", question, lang="id")

    assert turn.answer is spy.result
    assert len(spy.calls) == 1
    call = spy.calls[0]
    assert call["question"] == question
    assert call["language"] == "id"
    assert call["conversation_id"] == "c1"
    assert [e.evidence_id for e in call["evidences"]] == ["EV-001"]
    assert [e.source_id for e in call["evidences"]] == ["kitab:fathul-qorib:page-41"]


def test_conversation_pipeline_answer_is_none_without_answerer(tmp_path):
    question = "Bagaimana pendapat kitab Fathul Qarib tentang najis?"
    retriever = FakeRetriever({question: [_hit("kitab:fathul-qorib:page-41")]})

    turn = _conversation_pipeline(tmp_path, retriever).ask("c1", question, lang="id")

    assert turn.answer is None


def test_conversation_pipeline_passes_original_question_not_standalone(tmp_path):
    first = "Bagaimana tata cara berwudhu yang benar?"
    question = "Kalau urutannya tidak berurutan?"
    retriever = FakeRetriever({first: [_hit("quran:5:6")]})
    spy = SpyAnswerer()
    pipe = _conversation_pipeline(tmp_path, retriever, answerer=spy)
    pipe.ask("c1", first, lang="id")

    turn = pipe.ask("c1", question, lang="id")

    assert turn.standalone_question is not None
    assert spy.calls[-1]["question"] == question
    assert spy.calls[-1]["question"] != turn.standalone_question
