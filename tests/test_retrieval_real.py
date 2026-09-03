from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases

pytestmark = pytest.mark.slow
COLLECTION = "islamic-sources-v2"


@pytest.fixture(scope="module")
def client():
    try:
        c = QdrantClient(url="http://localhost:6333", timeout=5)
        if not c.collection_exists(COLLECTION):
            pytest.skip(f"{COLLECTION} not found on server")
        return c
    except Exception as exc:  # noqa: BLE001 - server-down is a skip, not a failure
        pytest.skip(f"Qdrant server unreachable: {exc}")


def test_exact_detection_validates_against_real_index(client):
    resolved = load_registry(Path("config/sources.json"), Path("source_truth"))
    detector = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    matches = detector.detect("QS 2:183")
    assert [m.source_id for m in matches] == ["quran:2:183"]
    # Real archive stores Arabic names correctly (unlike the fixture artifact):
    assert [m.source_id for m in detector.detect("البقرة 183")] == ["quran:2:183"]
    assert [m.source_id for m in detector.detect("HR Bukhari 5")] == ["bukhari:book-1:row-5"]
    assert [m.source_id for m in detector.detect("Bukhari 690b")] == ["bukhari:book-10:row-85"]
    from app.indexing.indexer import point_id
    records = client.retrieve(COLLECTION, ids=[point_id("quran:2:183")], with_payload=True)
    assert records and records[0].payload["source_type"] == "quran"


def test_routed_dense_search_returns_hits(client):
    from app.retrieval.balanced import BalancedRetriever
    from app.retrieval.dense import DenseRetriever
    from app.indexing.embedding import STDense

    retriever = BalancedRetriever(
        client, COLLECTION, dense=DenseRetriever(client, COLLECTION, STDense()),
        paths=("dense",),
    )
    hits = retriever.search("Bagaimana tata cara puasa di bulan Ramadhan?", lang="id", top_k=5)
    assert hits and all(h.payload.get("reference") for h in hits)


def test_routed_dense_search_en_and_ar_paths(client):
    from app.retrieval.balanced import BalancedRetriever
    from app.retrieval.dense import DenseRetriever
    from app.indexing.embedding import STDense

    retriever = BalancedRetriever(
        client, COLLECTION, dense=DenseRetriever(client, COLLECTION, STDense()),
        paths=("dense",),
    )
    en_hits = retriever.search("How should one perform wudu before prayer?", lang="en", top_k=5)
    assert en_hits and all(h.payload.get("reference") for h in en_hits)
    ar_hits = retriever.search("ما هي فرائض الوضوء؟", lang="ar", top_k=5)
    assert ar_hits and all(h.payload.get("reference") for h in ar_hits)
