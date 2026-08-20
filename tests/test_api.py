import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.context.classifier import Classification
from app.context.pipeline import TurnResult
from app.rag.answer import StructuredAnswer
from app.rag.evidence import Evidence
from app.rag.llm import AnswerGenerationError
from app.rag.pipeline import AnswerResult
from app.rag.verifier import VerificationReport
from app.retrieval.retriever import RetrievalHit


def _answer_result(*, refusal=False):
    if refusal:
        return AnswerResult(
            conversation_id="c", question="q", language="id",
            answer=StructuredAnswer(summary="", sections=[], conclusion=""),
            evidences=[], confidence="low",
            limitations=["Tidak ditemukan dalil yang relevan pada basis data saat ini."],
            verification=VerificationReport(status="passed", citation_violations=[], unsupported_claims=[]),
        )
    return AnswerResult(
        conversation_id="c", question="q", language="id",
        answer=StructuredAnswer(summary="S", sections=[], conclusion="C"),
        evidences=[Evidence(evidence_id="EV-001", source_id="quran:5:6", source_type="quran",
                            source_name="n", reference="r", arabic="a", indonesian="i",
                            english=None, score=0.9, raw_locator={})],
        confidence="high", limitations=[],
        verification=VerificationReport(status="passed", citation_violations=[], unsupported_claims=[]),
    )


def _turn(conversation_id="api-default", *, answer=None, hits=None):
    return TurnResult(
        conversation_id=conversation_id, turn_index=0, resolution_kind="first_turn",
        detected_follow_up=False, standalone_question=None,
        classification=Classification(intent="question", topic=None, subtopic=None, issue=None, source_preference="any"),
        evidence_ids=["quran:5:6"], resolved_evidence_ids=[], hits=hits or [], elapsed_ms=1.0,
        answer=answer or _answer_result(),
    )


class _FakePipeline:
    def __init__(self, *, fail=False):
        self.calls = []
        self.fail = fail
        self.client = _FakeClient()
        self.collection = "islamic-sources"

    def ask(self, conversation_id, question):
        self.calls.append((conversation_id, question))
        if self.fail:
            raise AnswerGenerationError("boom")
        return _turn(conversation_id)

    @property
    def retriever(self):
        return self


class _FakeClient:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = 0

    def get_collections(self):
        self.calls += 1
        if not self.ok:
            raise RuntimeError("qdrant down")


def test_ask_happy_path():
    pipeline = _FakePipeline()
    client = TestClient(create_app(pipeline))
    resp = client.post("/api/v1/ask", json={"question": "Bagaimana wudhu?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["conversation_id"] == "api-default"
    assert body["resolution_kind"] == "first_turn"
    assert body["answer"]["answer"]["summary"] == "S"
    assert body["answer"]["confidence"] == "high"


def test_ask_defaults_conversation_id_and_persists_call():
    pipeline = _FakePipeline()
    client = TestClient(create_app(pipeline))
    client.post("/api/v1/ask", json={"question": "q1"})
    client.post("/api/v1/ask", json={"question": "q2", "conversation_id": "c2"})
    assert pipeline.calls == [("api-default", "q1"), ("c2", "q2")]


def test_ask_llm_error_returns_502():
    pipeline = _FakePipeline(fail=True)
    client = TestClient(create_app(pipeline))
    resp = client.post("/api/v1/ask", json={"question": "q"})
    assert resp.status_code == 502


def test_ask_empty_question_returns_422():
    client = TestClient(create_app(_FakePipeline()))
    resp = client.post("/api/v1/ask", json={"question": ""})
    assert resp.status_code == 422


def test_ask_unsafe_conversation_id_returns_422():
    client = TestClient(create_app(_FakePipeline()))
    resp = client.post("/api/v1/ask", json={"question": "q", "conversation_id": "a.b"})
    assert resp.status_code == 422


def test_ask_refusal_passthrough_returns_200():
    pipeline = _FakePipeline()
    pipeline.fail = False

    def _refusal_ask(conversation_id, question):
        pipeline.calls.append((conversation_id, question))
        return _turn(conversation_id, answer=_answer_result(refusal=True))

    pipeline.ask = _refusal_ask
    client = TestClient(create_app(pipeline))
    resp = client.post("/api/v1/ask", json={"question": "q"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"]["answer"]["sections"] == []
    assert body["answer"]["answer"]["summary"] == ""
    assert body["answer"]["confidence"] == "low"
    assert body["answer"]["limitations"] != []


def test_ask_serializes_hits():
    pipeline = _FakePipeline()
    hit = RetrievalHit(rank=1, score=0.9, source_key="quran_id", source_id="quran:5:6",
                       source_type="quran", source_name="n", reference="r", arabic="a",
                       indonesian="i", english=None, metadata={"ayat": "5:6"}, raw_locator={"juz": 6})

    def _hit_ask(conversation_id, question):
        pipeline.calls.append((conversation_id, question))
        return _turn(conversation_id, hits=[hit])

    pipeline.ask = _hit_ask
    client = TestClient(create_app(pipeline))
    resp = client.post("/api/v1/ask", json={"question": "q"})
    assert resp.status_code == 200
    hits = resp.json()["hits"]
    assert len(hits) == 1
    assert hits[0]["source_id"] == "quran:5:6"
    assert hits[0]["metadata"] == {"ayat": "5:6"}
    assert hits[0]["raw_locator"] == {"juz": 6}


def test_health_ok():
    client = TestClient(create_app(_FakePipeline()))
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "qdrant": True, "collection": "islamic-sources"}


def test_health_degraded_returns_503():
    pipeline = _FakePipeline()
    pipeline.client.ok = False
    client = TestClient(create_app(pipeline))
    resp = client.get("/health")
    assert resp.status_code == 503
