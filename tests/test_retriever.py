from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import Retriever

BASE_PAYLOAD = {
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


class _RecordingEmbedder:
    def __init__(self):
        self.texts = []

    def encode(self, texts, *, batch_size=32):
        self.texts.extend(texts)
        return [[0.5] * 768 for _ in texts]


class _StubClient:
    def __init__(self, payloads):
        self._payloads = payloads
        self.using = None

    def query_points(self, collection_name=None, query=None, using=None, limit=None, with_payload=None):
        from qdrant_client.models import ScoredPoint

        self.using = using
        points = [
            ScoredPoint(id=i, version=0, score=0.9 - i * 0.1, payload=self._payloads[i])
            for i in range(min(limit, len(self._payloads)))
        ]
        return type("QueryResponse", (), {"points": points})()


def test_e5_query_prefix_applied_and_hits_mapped():
    client = _StubClient([BASE_PAYLOAD])
    emb = _RecordingEmbedder()
    retriever = Retriever(client, collection="c", embedder=emb, spec=MODEL_CATALOG["e5-base"])
    hits = retriever.search("cara wudhu", top_k=1)
    assert emb.texts == ["query: cara wudhu"]
    assert client.using == "dense"
    assert len(hits) == 1
    assert hits[0].rank == 1
    assert hits[0].score == 0.9
    assert hits[0].reference == "QS. Al-Ma'idah [5]:6"
    assert hits[0].source_id == "quran:5:6"
    assert hits[0].indonesian == "Wahai orang-orang yang beriman"
    assert hits[0].english is None


def test_labse_no_prefix():
    client = _StubClient([BASE_PAYLOAD])
    emb = _RecordingEmbedder()
    retriever = Retriever(client, collection="c", embedder=emb, spec=MODEL_CATALOG["labse"])
    retriever.search("cara wudhu", top_k=1)
    assert emb.texts == ["cara wudhu"]


def test_top_k_limits_results():
    client = _StubClient([BASE_PAYLOAD, BASE_PAYLOAD, BASE_PAYLOAD])
    emb = _RecordingEmbedder()
    retriever = Retriever(client, collection="c", embedder=emb, spec=MODEL_CATALOG["e5-base"])
    hits = retriever.search("q", top_k=2)
    assert [h.rank for h in hits] == [1, 2]


def _qdrant_or_skip():
    import pytest
    from qdrant_client import QdrantClient

    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_retriever_integration_roundtrip():
    import pytest
    from qdrant_client import models

    from app.indexing.embedding import FakeEmbedder

    client = _qdrant_or_skip()
    collection = "test-retriever"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config={"dense": models.VectorParams(size=768, distance=models.Distance.COSINE)},
    )
    try:
        embedder = FakeEmbedder(dim=768)
        payloads = [BASE_PAYLOAD, {**BASE_PAYLOAD, "source_id": "quran:2:183", "reference": "QS. Al-Baqarah [2]:183"}]
        points = [
            models.PointStruct(id=i, vector={"dense": embedder.encode([f"passage {p['reference']}"])[0]}, payload=p)
            for i, p in enumerate(payloads)
        ]
        client.upsert(collection_name=collection, points=points)
        retriever = Retriever(client, collection=collection, embedder=embedder, spec=MODEL_CATALOG["e5-base"])
        hits = retriever.search("apa saja", top_k=10)
        assert len(hits) == 2
        assert all(isinstance(h.score, float) for h in hits)
        assert [h.rank for h in hits] == [1, 2]
        assert {h.source_id for h in hits} == {"quran:5:6", "quran:2:183"}
        assert all(h.raw_locator["file"] == "quran-uthmani-id.json" for h in hits)
    finally:
        client.delete_collection(collection)
