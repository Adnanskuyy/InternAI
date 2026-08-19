import json

from app.rag.answer import OpenAICompatibleGenerator
from app.rag.pipeline import AnswerPipeline
from app.rag.verifier import ClaimVerifier
from app.retrieval.retriever import RetrievalHit


class ScriptedLLM:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def complete(self, messages):
        self.calls.append(messages)
        return self.contents.pop(0)


def _hit(source_id="quran:5:6"):
    return RetrievalHit(
        rank=1, score=0.9, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="QS. Al-Ma'idah [5]:6",
        arabic="a", indonesian="Wahai orang-orang yang beriman", english=None,
        metadata={}, raw_locator={"surah_id": 5, "verse_id": 6},
    )


def _pipeline(contents):
    llm = ScriptedLLM(contents)
    return AnswerPipeline(OpenAICompatibleGenerator(llm), ClaimVerifier(llm)), llm


ANSWER_JSON = json.dumps(
    {"summary": "S", "sections": [{"text": "T", "evidence_ids": ["EV-001"]}], "conclusion": "C"},
    ensure_ascii=False,
)
VERDICT_JSON = json.dumps({"verdict": "supported", "unsupported_claims": []})


def test_full_answer_flow():
    pipeline, llm = _pipeline([ANSWER_JSON, VERDICT_JSON])
    result = pipeline.answer("Bagaimana wudhu?", [_hit()], language="id", conversation_id="c1")
    assert result.answer.summary == "S"
    assert result.evidences[0].evidence_id == "EV-001"
    assert result.confidence == "high"
    assert result.verification.status == "passed"
    assert len(llm.calls) == 2


def test_empty_hits_refusal_no_llm():
    pipeline, llm = _pipeline([])
    result = pipeline.answer("Bagaimana wudhu?", [], language="id", conversation_id="c1")
    assert result.answer.summary == ""
    assert result.answer.sections == []
    assert result.confidence == "low"
    assert result.limitations
    assert llm.calls == []


def test_disabled_source_refusal():
    pipeline, llm = _pipeline([])
    result = pipeline.answer(
        "Bagaimana menurut Fathul Mu'in soal ini?", [_hit()], language="id", conversation_id="c1"
    )
    assert result.confidence == "low"
    assert any("Fathul Mu'in" in lim for lim in result.limitations)
    assert llm.calls == []


def test_verification_failure_lowers_confidence():
    bad_verdict = json.dumps({"verdict": "unsupported", "unsupported_claims": ["section 1: klaim tidak didukung"]})
    pipeline, llm = _pipeline([ANSWER_JSON, bad_verdict])
    result = pipeline.answer("q", [_hit()], language="id", conversation_id="c1")
    assert result.confidence == "low"
    assert result.verification.status == "failed"
    assert result.limitations