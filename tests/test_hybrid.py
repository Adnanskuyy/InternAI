from qdrant_client import models

from app.retrieval.exact import ExactDetector
from app.retrieval.hybrid import BUKHARI_FILTER, QURAN_FILTER, HybridRetriever
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import RetrievalHit

QURAN_PAYLOAD = {
    "source_key": "quran_id",
    "source_id": "quran:5:6",
    "source_type": "quran",
    "source_name": "Al-Quran",
    "reference": "QS. Al-Ma'idah [5]:6",
    "arabic": "يَا أَيُّهَا الَّذِينَ آمَنُوا",
    "indonesian": "Wahai orang-orang yang beriman",
    "english": None,
    "search_text": "x",
    "metadata": {"surah_id": 5},
    "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 5, "verse_id": 6},
}

BUKHARI_PAYLOAD = {
    "source_key": "bukhari",
    "source_id": "bukhari:book-10:row-85",
    "source_type": "hadith",
    "source_name": "Sahih al-Bukhari",
    "reference": "Sahih al-Bukhari 5 (Book 4, Hadith 137)",
    "arabic": "حَدَّثَنَا",
    "indonesian": "Telah menceritakan",
    "english": "Narrated",
    "search_text": "x",
    "metadata": {"primary_reference": ["5"], "raw_reference": "Sahih al-Bukhari 5"},
    "raw_locator": {"file": "bukhari_4.json", "row_no": 137},
}


class _Point:
    def __init__(self, payload):
        self.payload = payload


class _RecordingEmbedder:
    def __init__(self):
        self.texts = []

    def encode(self, texts, *, batch_size=32):
        self.texts.extend(texts)
        return [[0.5] * 768 for _ in texts]


class _FakeSparseEncoder:
    def __init__(self):
        self.query_texts = []

    def encode_documents(self, texts, *, batch_size=64):
        return [models.SparseVector(indices=[1], values=[1.0]) for _ in texts]

    def encode_queries(self, texts):
        self.query_texts.extend(texts)
        return [models.SparseVector(indices=[1], values=[1.0]) for _ in texts]


class _Expander:
    def expand(self, query):
        return query + " wudu"


class _RecordingClient:
    def __init__(self, points):
        self._points = points
        self.query_calls = []
        self.scroll_calls = []

    def query_points(self, collection_name=None, query=None, using=None, prefetch=None, limit=None, with_payload=None):
        self.query_calls.append({"query": query, "prefetch": prefetch, "limit": limit})
        scored = [
            models.ScoredPoint(id=i, version=0, score=0.8, payload=p.payload)
            for i, p in enumerate(self._points)
        ]
        return type("QueryResponse", (), {"points": scored})()

    def scroll(self, collection_name=None, limit=None, with_payload=None, scroll_filter=None):
        self.scroll_calls.append(scroll_filter)
        result = []
        for p in self._points:
            if self._matches(scroll_filter, p.payload):
                result.append(p)
        return result, None

    @staticmethod
    def _matches(scroll_filter, payload):
        for cond in scroll_filter.must:
            if cond.key == "source_id" and payload["source_id"] != cond.match.value:
                return False
            if cond.key == "metadata.primary_reference":
                refs = payload["metadata"].get("primary_reference") or []
                if not any(v in refs for v in cond.match.any):
                    return False
            if cond.key == "source_type" and payload["source_type"] != cond.match.value:
                return False
        return True


def _hybrid(client, detector=None, expander=None):
    return HybridRetriever(
        client, collection="c",
        embedder=_RecordingEmbedder(),
        spec=MODEL_CATALOG["e5-base"],
        sparse_encoder=_FakeSparseEncoder(),
        detector=detector,
        expander=expander,
    )


def test_prefetch_structure_rrf_and_expansion():
    client = _RecordingClient([_Point(QURAN_PAYLOAD), _Point(BUKHARI_PAYLOAD)])
    hybrid = _hybrid(client, expander=_Expander())
    hits = hybrid.search("cara wudhu", top_k=10)
    call = client.query_calls[0]
    assert isinstance(call["query"], models.FusionQuery)
    assert call["query"].fusion == models.Fusion.RRF
    assert len(call["prefetch"]) == 4
    assert [p.using for p in call["prefetch"]] == ["dense", "dense", "sparse", "sparse"]
    assert [p.limit for p in call["prefetch"]] == [15, 20, 15, 20]
    assert [p.filter for p in call["prefetch"]] == [QURAN_FILTER, BUKHARI_FILTER, QURAN_FILTER, BUKHARI_FILTER]
    assert hybrid.embedder.texts == ["query: cara wudhu"]
    assert hybrid.sparse_encoder.query_texts == ["cara wudhu wudu"]
    assert [h.rank for h in hits] == [1, 2]
    assert all(isinstance(h, RetrievalHit) for h in hits)


def test_dedupe_by_source_id_keeps_first():
    client = _RecordingClient([_Point(QURAN_PAYLOAD), _Point(QURAN_PAYLOAD)])
    hits = _hybrid(client).search("q", top_k=10)
    assert [h.source_id for h in hits] == ["quran:5:6"]


def test_exact_quran_hit_prepended_with_rank_0():
    client = _RecordingClient([_Point(QURAN_PAYLOAD), _Point(BUKHARI_PAYLOAD)])
    hybrid = _hybrid(client, detector=ExactDetector({}))
    hits = hybrid.search("QS 5:6", top_k=10)
    assert hits[0].rank == 0
    assert hits[0].source_id == "quran:5:6"
    assert hits[0].score == 1.0
    assert [h.source_id for h in hits] == ["quran:5:6", "bukhari:book-10:row-85"]


def test_exact_bukhari_validated_against_raw_reference():
    client = _RecordingClient([_Point(BUKHARI_PAYLOAD)])
    hybrid = _hybrid(client, detector=ExactDetector({}))
    hits = hybrid.search("HR Bukhari 5", top_k=10)
    assert hits[0].rank == 0
    assert hits[0].source_id == "bukhari:book-10:row-85"


def test_exact_bukhari_rejected_when_raw_reference_mismatches():
    payload = {**BUKHARI_PAYLOAD, "metadata": {"primary_reference": ["5"], "raw_reference": "Sahih al-Bukhari 6"}}
    client = _RecordingClient([_Point(payload)])
    hybrid = _hybrid(client, detector=ExactDetector({}))
    hits = hybrid.search("HR Bukhari 5", top_k=10)
    assert all(h.rank != 0 for h in hits)


def test_no_detector_skips_exact():
    client = _RecordingClient([_Point(QURAN_PAYLOAD)])
    hits = _hybrid(client).search("QS 5:6", top_k=10)
    assert [h.rank for h in hits] == [1]


def _qdrant_or_skip():
    import pytest
    from qdrant_client import QdrantClient

    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_hybrid_integration_named_vectors():
    client = _qdrant_or_skip()
    collection = "test-hybrid"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config={
            "dense": models.VectorParams(size=768, distance=models.Distance.COSINE),
        },
        sparse_vectors_config={"sparse": models.SparseVectorParams()},
    )
    try:
        from app.indexing.embedding import FakeEmbedder
        from app.indexing.indexer import make_point_id

        embedder = FakeEmbedder(dim=768)
        sparse = _FakeSparseEncoder()
        payloads = [QURAN_PAYLOAD, BUKHARI_PAYLOAD]
        points = [
            models.PointStruct(
                id=make_point_id(p["source_key"], p["source_id"]),
                vector={
                    "dense": embedder.encode([f"passage {p['reference']}"])[0],
                    "sparse": sparse.encode_queries([p["search_text"]])[0],
                },
                payload=p,
            )
            for p in payloads
        ]
        client.upsert(collection_name=collection, points=points)
        hybrid = HybridRetriever(
            client, collection=collection, embedder=embedder,
            spec=MODEL_CATALOG["e5-base"], sparse_encoder=sparse, detector=ExactDetector({}),
        )
        exact = hybrid.search("QS 5:6", top_k=10)
        assert exact[0].rank == 0 and exact[0].source_id == "quran:5:6"
        fused = hybrid.search("cara wudhu", top_k=10)
        assert 1 <= len(fused) <= 2
        assert all(isinstance(h, RetrievalHit) for h in fused)
    finally:
        client.delete_collection(collection)
