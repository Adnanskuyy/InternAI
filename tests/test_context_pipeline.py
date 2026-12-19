from pathlib import Path

from qdrant_client import QdrantClient

from app.context.pipeline import ConversationPipeline
from app.context.state import ConversationState, JsonConversationStore, TurnRecord
from app.indexing.indexer import index_documents
from app.rag.query_analyzer import load_topics
from app.retrieval.base import RetrievalHit
from app.retrieval.balanced import BalancedRetriever
from app.retrieval.dense import DenseRetriever
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases
from tests.stubs import StubDense, StubSparse
from tests.test_balanced import _docs, _resolved

ROOT = Path(__file__).resolve().parents[1]
TOPICS = load_topics(ROOT / "config" / "topics.json")


def _hit(source_id, origin="dense"):
    return RetrievalHit(
        source_id=source_id, score=0.9, rank=0, origin=origin,
        payload={
            "source_id": source_id, "source_type": "hadith",
            "source_name": "Shahih Bukhari", "reference": "HR Bukhari 1",
            "arabic": "نِيَّةُ", "indonesian": "Niat",
            "raw_locator": {"file": "bukhari_001.json", "row_no": 1},
        },
    )


class FakeRetriever:
    def __init__(self, hits_by_query=None, fetch=None):
        self.searches = []
        self.fetched = []
        self._hits_by_query = hits_by_query or {}
        self._fetch = fetch or {}

    def search(self, query, *, top_k=10):
        self.searches.append((query, top_k))
        return list(self._hits_by_query.get(query, []))

    def fetch_by_source_id(self, source_id):
        self.fetched.append(source_id)
        return self._fetch.get(source_id)


def _pipe(tmp_path, retriever):
    return ConversationPipeline(retriever, JsonConversationStore(tmp_path / "state"), TOPICS)


def test_first_turn_searches_raw_question_and_updates_state(tmp_path):
    question = "Bagaimana hukum air sedikit terkena najis?"
    retriever = FakeRetriever({question: [_hit("bukhari:book-4:row-105")]})
    result = _pipe(tmp_path, retriever).ask("c1", question)
    assert retriever.searches == [(question, 10)]
    assert retriever.fetched == []
    assert result.turn_index == 1
    assert result.resolution_kind == "first_turn"
    assert result.detected_follow_up is False
    assert result.standalone_question is None
    assert result.evidence_ids == ["bukhari:book-4:row-105"]
    assert result.last_evidence_ids == ["bukhari:book-4:row-105"]
    state = JsonConversationStore(tmp_path / "state").load("c1")
    assert state.active_topic == "thaharah"
    assert state.active_issue == "water_impurity"
    assert state.active_sources == ["quran", "bukhari"]
    assert state.turns[0].question == question


def test_anaphoric_rewrites_and_searches_standalone(tmp_path):
    first = "Bagaimana tata cara berwudhu yang benar?"
    standalone = "Bagaimana tata cara berwudhu yang benar apabila urutannya tidak berurutan?"
    retriever = FakeRetriever({first: [_hit("quran:5:6")], standalone: [_hit("bukhari:book-4:row-6")]})
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", "Kalau urutannya tidak berurutan?")
    assert retriever.searches[-1] == (standalone, 10)
    assert result.resolution_kind == "anaphoric"
    assert result.detected_follow_up is True
    assert result.standalone_question == standalone
    assert result.evidence_ids == ["bukhari:book-4:row-6"]


def test_evidence_reference_fetches_without_search(tmp_path):
    first = "Bagaimana tata cara berwudhu yang benar?"
    retriever = FakeRetriever(
        {first: [_hit("quran:5:6"), _hit("bukhari:book-4:row-6")]},
        fetch={"bukhari:book-4:row-6": _hit("bukhari:book-4:row-6", origin="fetch")},
    )
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", "Hadis yang tadi maksudnya apa?")
    assert retriever.searches == [(first, 10)]
    assert retriever.fetched == ["bukhari:book-4:row-6"]
    assert result.resolution_kind == "evidence_reference"
    assert result.reference_type == "hadis"
    assert result.resolved_evidence_ids == ["bukhari:book-4:row-6"]
    assert result.evidence_ids == ["bukhari:book-4:row-6"]
    assert result.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]


def test_evidence_reference_missing_id_is_dropped_but_resolution_kept(tmp_path):
    first = "Bagaimana tata cara berwudhu yang benar?"
    retriever = FakeRetriever({first: [_hit("bukhari:book-4:row-6")]})
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", "Hadis yang tadi maksudnya apa?")
    assert result.resolved_evidence_ids == ["bukhari:book-4:row-6"]
    assert result.evidence_ids == []
    assert result.last_evidence_ids == ["bukhari:book-4:row-6"]


def test_context_switch_replaces_topic_and_uses_raw_question(tmp_path):
    first = "Bagaimana hukum air sedikit terkena najis?"
    switch = "Bagaimana hukum riba dalam Islam?"
    retriever = FakeRetriever({first: [_hit("bukhari:book-4:row-105")], switch: [_hit("quran:2:275")]})
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", switch)
    assert result.resolution_kind == "context_switch"
    assert result.standalone_question is None
    assert retriever.searches[-1] == (switch, 10)
    state = JsonConversationStore(tmp_path / "state").load("c1")
    assert state.active_topic == "muamalah"
    assert state.active_sources == ["quran", "bukhari"]
    assert state.last_evidence_ids == ["quran:2:275"]


def test_turn_index_increments_across_calls(tmp_path):
    pipe = _pipe(tmp_path, FakeRetriever())
    assert pipe.ask("c1", "Apa itu najis?").turn_index == 1
    assert pipe.ask("c1", "Dan bagaimana bersucinya?").turn_index == 2


def test_anaphoric_fallback_to_raw_question_when_rewrite_unavailable(tmp_path):
    retriever = FakeRetriever()
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", "Kalau?")
    result = pipe.ask("c1", "Kalau tidak berubah?")
    assert result.resolution_kind == "anaphoric"
    assert result.standalone_question is None
    assert retriever.searches[-1] == ("Kalau tidak berubah?", 10)


def test_evidence_ids_capped_at_ten(tmp_path):
    hits = [_hit(f"quran:2:{i}") for i in range(1, 13)]
    retriever = FakeRetriever({"Apa itu najis?": hits})
    result = _pipe(tmp_path, retriever).ask("c1", "Apa itu najis?")
    assert result.evidence_ids == [f"quran:2:{i}" for i in range(1, 11)]
    assert result.last_evidence_ids == result.evidence_ids


def test_turn_result_carries_evidences(tmp_path):
    first = "Bagaimana hukum air sedikit terkena najis?"
    retriever = FakeRetriever({first: [_hit("bukhari:book-4:row-105")]})
    result = _pipe(tmp_path, retriever).ask("c1", first)
    assert len(result.evidences) == 1
    e = result.evidences[0]
    assert e.evidence_id == "EV-001"
    assert e.source_id == "bukhari:book-4:row-105"


def test_evidence_reference_fetch_path_integration(tmp_path):
    client = QdrantClient(":memory:")
    docs = _docs(tmp_path)
    index_documents(client, "w5col", docs, StubDense(), StubSparse())
    resolved = _resolved(tmp_path)
    exact = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    retriever = BalancedRetriever(
        client, "w5col",
        dense=DenseRetriever(client, "w5col", StubDense()),
        exact=exact,
        paths=("dense",),
    )
    bukhari_id = next(d.source_id for d in docs if d.source_id.startswith("bukhari:"))
    store = JsonConversationStore(tmp_path / "state")
    store.save(
        ConversationState(
            conversation_id="c1",
            active_topic="thaharah",
            last_evidence_ids=[bukhari_id],
            turns=[
                TurnRecord(
                    turn_index=1,
                    question="q",
                    standalone_question=None,
                    resolution_kind="first_turn",
                    reference_type=None,
                    evidence_ids=[bukhari_id],
                )
            ],
        )
    )
    pipe = ConversationPipeline(retriever, store, TOPICS)
    result = pipe.ask("c1", "Hadis yang tadi maksudnya apa?")
    assert result.resolved_evidence_ids == [bukhari_id]
    assert [hit.source_id for hit in result.hits] == [bukhari_id]
    assert result.hits[0].origin == "fetch"
    assert result.hits[0].payload["source_id"] == bukhari_id
