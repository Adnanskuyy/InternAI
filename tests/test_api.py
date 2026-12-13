"""Offline tests for the v2 HTTP edge (``app/api/``) and the ``sources`` threading.

Everything here runs without Qdrant, network, models, or API keys: the retriever,
answerer, and Qdrant client are fakes, and conversations persist in ``tmp_path``.
Spec: docs/superpowers/specs/2026-12-13-v2-week8-api-evaluation-design.md §5.2/§5.3.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.app import create_app
from app.context.pipeline import ConversationPipeline
from app.context.state import JsonConversationStore
from app.rag.answer_models import (
    AnswerResult,
    AnswerSection,
    StructuredAnswer,
    VerificationReport,
)
from app.rag.answer import AnswerGenerationError
from app.rag.llm import LLMTransportError
from app.rag.query_analyzer import load_topics
from app.rag.capability import SourceCapabilities
from app.retrieval.base import RetrievalHit

ROOT = Path(__file__).resolve().parents[1]
TOPICS = load_topics(ROOT / "config" / "topics.json")

# Golden question strings, VERBATIM from evaluation/questions.json (Q01).
Q01 = "Bagaimana tata cara berwudhu yang benar?"
FOLLOW_UP = "Kalau urutannya tidak berurutan?"


def _hit(source_id: str) -> RetrievalHit:
    return RetrievalHit(
        source_id=source_id,
        score=0.9,
        rank=0,
        origin="dense",
        payload={
            "source_id": source_id,
            "source_type": "hadith",
            "source_name": "Shahih Bukhari",
            "reference": "HR Bukhari 6",
            "arabic": "نِيَّةُ",
            "indonesian": "Niat",
            "raw_locator": {"file": "bukhari_001.json", "row_no": 6},
        },
    )


class FakeRetriever:
    """Every query returns the same hit; searches are recorded for assertions."""

    def __init__(self, hits: list[RetrievalHit] | None = None) -> None:
        self._hits = hits if hits is not None else [_hit("bukhari:book-4:row-6")]
        self.searches: list[tuple[str, int]] = []

    def search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]:
        self.searches.append((query, top_k))
        return list(self._hits)

    def fetch_by_source_id(self, source_id: str):
        return None


def _pipe(tmp_path, retriever=None, answerer=None) -> ConversationPipeline:
    return ConversationPipeline(
        retriever or FakeRetriever(),
        JsonConversationStore(tmp_path / "state"),
        TOPICS,
        answerer=answerer,
    )


def test_sources_override_classification_and_are_recorded(tmp_path):
    pipe = _pipe(tmp_path)
    pipe.ask("c1", Q01, sources=["fathul_qarib"])
    result = pipe.ask("c1", FOLLOW_UP, sources=["fathul_qarib"])

    state = JsonConversationStore(tmp_path / "state").load("c1")
    assert state.active_sources == ["fathul_qarib"]
    assert [turn.sources for turn in state.turns] == [["fathul_qarib"], ["fathul_qarib"]]
    assert result.resolution_kind == "anaphoric"


def test_sources_none_keeps_classification_written_sources(tmp_path):
    pipe = _pipe(tmp_path)
    pipe.ask("c1", Q01)

    state = JsonConversationStore(tmp_path / "state").load("c1")
    assert state.active_sources == ["quran", "bukhari"]
    assert state.turns[0].sources == ["quran", "bukhari"]


class FakeAnswerer:
    """Duck-typed ``AnswerPipeline``: no LLM, deterministic §23 payload."""

    def __init__(self, result: AnswerResult | None = None, error: Exception | None = None) -> None:
        self._result = result
        self._error = error
        self.calls: list[tuple[str, list, str, str]] = []

    def answer(self, question, evidences, *, language, conversation_id):
        self.calls.append((question, list(evidences), language, conversation_id))
        if self._error is not None:
            raise self._error
        if self._result is not None:
            return self._result
        return AnswerResult(
            conversation_id=conversation_id,
            question=question,
            language=language,
            answer=StructuredAnswer(
                summary="Wudhu dilakukan dengan urutan yang tertib.",
                sections=[
                    AnswerSection(
                        text="Membasuh muka adalah rukun pertama wudhu.",
                        evidence_ids=["EV-001"],
                    )
                ],
                conclusion="Urutan wudhu wajib dijaga.",
            ),
            evidences=list(evidences),
            confidence="high",
            limitations=[],
            verification=VerificationReport(
                status="passed", citation_violations=[], unsupported_claims=[]
            ),
        )


def _client(tmp_path, capabilities=None, store=None, **pipeline_kwargs) -> TestClient:
    pipe = ConversationPipeline(
        pipeline_kwargs.pop("retriever", None) or FakeRetriever(),
        store or JsonConversationStore(tmp_path / "state"),
        TOPICS,
        **pipeline_kwargs,
    )
    return TestClient(create_app(pipe, capabilities))


def test_ask_returns_spec_shape_happy_path(tmp_path):
    client = _client(tmp_path, answerer=FakeAnswerer())

    response = client.post("/api/v1/ask", json={"question": Q01, "conversation_id": "c1"})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "conversation_id",
        "turn_index",
        "resolution_kind",
        "detected_follow_up",
        "standalone_question",
        "classification",
        "evidences",
        "answer",
        "elapsed_ms",
    }
    assert body["conversation_id"] == "c1"
    assert body["turn_index"] == 1
    assert body["resolution_kind"] == "first_turn"
    assert body["detected_follow_up"] is False
    assert body["standalone_question"] is None
    assert body["classification"] == {
        "intent": "fiqh_question",
        "topic": "thaharah",
        "subtopic": "wudhu",
        "issue": "wudhu",
    }
    assert body["evidences"] == [
        {
            "evidence_id": "EV-001",
            "source_id": "bukhari:book-4:row-6",
            "source_type": "hadith",
            "source_name": "Shahih Bukhari",
            "reference": "HR Bukhari 6",
            "raw_locator": {"file": "bukhari_001.json", "row_no": 6},
        }
    ]
    assert body["answer"] == {
        "summary": "Wudhu dilakukan dengan urutan yang tertib.",
        "sections": [
            {
                "text": "Membasuh muka adalah rukun pertama wudhu.",
                "evidence_ids": ["EV-001"],
            }
        ],
        "conclusion": "Urutan wudhu wajib dijaga.",
        "confidence": "high",
        "limitations": [],
        "verification": {
            "status": "passed",
            "citation_violations": [],
            "unsupported_claims": [],
        },
    }
    assert isinstance(body["elapsed_ms"], float)


def test_ask_defaults_conversation_id_when_omitted(tmp_path):
    client = _client(tmp_path, answerer=FakeAnswerer())

    response = client.post("/api/v1/ask", json={"question": Q01})

    assert response.status_code == 200
    assert response.json()["conversation_id"] == "api-default"


def test_ask_unknown_source_id_returns_422_naming_it(tmp_path):
    client = _client(
        tmp_path, capabilities=SourceCapabilities.from_config(), answerer=FakeAnswerer()
    )

    response = client.post(
        "/api/v1/ask",
        json={"question": Q01, "options": {"sources": ["not_a_source"]}},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "unknown source id: not_a_source"


def test_ask_threads_valid_sources_into_the_turn_record(tmp_path):
    store = JsonConversationStore(tmp_path / "state")
    client = _client(
        tmp_path,
        capabilities=SourceCapabilities.from_config(),
        store=store,
        answerer=FakeAnswerer(),
    )

    response = client.post(
        "/api/v1/ask",
        json={
            "question": Q01,
            "conversation_id": "c-src",
            # fathul_muin is registered but disabled: a VALID id (the §26 gate
            # decides availability, not the API).
            "options": {"sources": ["fathul_qarib", "fathul_muin"]},
        },
    )

    assert response.status_code == 200
    state = store.load("c-src")
    assert state.active_sources == ["fathul_qarib", "fathul_muin"]
    assert state.turns[0].sources == ["fathul_qarib", "fathul_muin"]


def test_ask_refusal_passes_through_with_200_and_empty_sections(tmp_path):
    refusal = AnswerResult(
        conversation_id="c1",
        question="Apa hukum wudhu menurut Fathul Mu'in?",
        language="id",
        answer=StructuredAnswer(
            summary="Sumber yang dimaksud belum tersedia di basis data saat ini: Fathul Mu'in.",
            sections=[],
            conclusion="Sumber yang dimaksud belum tersedia di basis data saat ini: Fathul Mu'in.",
        ),
        evidences=[],
        confidence="low",
        limitations=["Sumber yang dimaksud belum tersedia di basis data saat ini: Fathul Mu'in."],
        verification=VerificationReport(
            status="passed", citation_violations=[], unsupported_claims=[]
        ),
    )
    client = _client(tmp_path, answerer=FakeAnswerer(result=refusal))

    response = client.post(
        "/api/v1/ask",
        json={"question": "Apa hukum wudhu menurut Fathul Mu'in?", "conversation_id": "c1"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"]["sections"] == []
    assert body["answer"]["confidence"] == "low"
    assert body["answer"]["summary"].startswith("Sumber yang dimaksud belum tersedia")
    assert body["answer"]["verification"]["status"] == "passed"
    assert body["answer"]["limitations"] == [body["answer"]["summary"]]


def test_ask_returns_null_answer_when_answerer_is_inactive(tmp_path):
    client = _client(tmp_path)

    response = client.post("/api/v1/ask", json={"question": Q01, "conversation_id": "c1"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] is None
    assert len(body["evidences"]) == 1


def test_ask_answer_generation_error_returns_502(tmp_path):
    client = _client(
        tmp_path, answerer=FakeAnswerer(error=AnswerGenerationError("model returned garbage"))
    )

    response = client.post("/api/v1/ask", json={"question": Q01, "conversation_id": "c1"})

    assert response.status_code == 502
    assert response.json()["detail"] == "model returned garbage"


def test_ask_llm_transport_error_returns_502(tmp_path):
    client = _client(
        tmp_path, answerer=FakeAnswerer(error=LLMTransportError("connection refused"))
    )

    response = client.post("/api/v1/ask", json={"question": Q01, "conversation_id": "c1"})

    assert response.status_code == 502
    assert response.json()["detail"] == "connection refused"


def test_ask_empty_question_returns_422(tmp_path):
    client = _client(tmp_path, answerer=FakeAnswerer())

    response = client.post("/api/v1/ask", json={"question": "", "conversation_id": "c1"})

    assert response.status_code == 422


class FakeQdrantClient:
    """Minimal ``QdrantClient`` surface used by the /health probe."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.probed: list[str] = []

    def get_collection(self, collection_name: str):
        self.probed.append(collection_name)
        if self.error is not None:
            raise self.error
        return {"name": collection_name}

    def get_collections(self):
        if self.error is not None:
            raise self.error
        return {"collections": []}


class ProbeRetriever(FakeRetriever):
    """Fake retriever carrying the same client/collection attributes as BalancedRetriever."""

    def __init__(self, client, collection: str = "islamic-sources-v3-kitab") -> None:
        super().__init__()
        self._client = client
        self._collection = collection


def test_health_returns_ok_when_qdrant_is_reachable(tmp_path):
    qdrant = FakeQdrantClient()
    client = _client(tmp_path, retriever=ProbeRetriever(qdrant), answerer=FakeAnswerer())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "qdrant": True,
        "collection": "islamic-sources-v3-kitab",
    }
    assert qdrant.probed == ["islamic-sources-v3-kitab"]


def test_health_returns_503_when_qdrant_is_unreachable(tmp_path):
    qdrant = FakeQdrantClient(error=RuntimeError("connection refused"))
    client = _client(tmp_path, retriever=ProbeRetriever(qdrant), answerer=FakeAnswerer())

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "qdrant": False,
        "collection": "islamic-sources-v3-kitab",
    }


def test_two_posts_same_conversation_id_resolve_as_follow_up_and_persist_state(tmp_path):
    store = JsonConversationStore(tmp_path / "state")
    retriever = FakeRetriever()
    client = _client(tmp_path, store=store, retriever=retriever, answerer=FakeAnswerer())

    first = client.post("/api/v1/ask", json={"question": Q01, "conversation_id": "c-multi"})
    second = client.post(
        "/api/v1/ask", json={"question": FOLLOW_UP, "conversation_id": "c-multi"}
    )

    assert first.status_code == 200
    assert first.json()["resolution_kind"] == "first_turn"
    assert first.json()["turn_index"] == 1
    assert first.json()["detected_follow_up"] is False

    assert second.status_code == 200
    body = second.json()
    assert body["conversation_id"] == "c-multi"
    assert body["turn_index"] == 2
    assert body["resolution_kind"] == "anaphoric"
    assert body["detected_follow_up"] is True
    assert body["standalone_question"] == (
        "Bagaimana tata cara berwudhu yang benar apabila urutannya tidak berurutan?"
    )

    # Retrieval re-runs per turn: the raw first question, then the rewritten one.
    assert [query for query, _ in retriever.searches] == [
        Q01,
        body["standalone_question"],
    ]

    state_path = tmp_path / "state" / "c-multi.json"
    assert state_path.exists()
    state = store.load("c-multi")
    assert [turn.resolution_kind for turn in state.turns] == ["first_turn", "anaphoric"]
    assert state.last_evidence_ids == ["bukhari:book-4:row-6"]


