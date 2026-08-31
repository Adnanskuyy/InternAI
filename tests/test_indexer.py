import json
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance

from app.adapters.registry import load_registry
from app.indexing.indexer import ensure_collection, index_documents, point_id, validate_index
from app.indexing.normalizer import normalize_sources
from tests.stubs import StubDense, StubSparse

ROOT = Path("tests/fixtures/source_truth")


def _docs(tmp_path):
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-en.json", "language": "en", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return list(normalize_sources(load_registry(p, ROOT)))


def test_point_id_is_deterministic_uuid():
    assert point_id("quran:2:183") == point_id("quran:2:183")
    assert point_id("quran:2:183") != point_id("quran:2:184")


def test_index_build_and_idempotent_rebuild(tmp_path):
    client = QdrantClient(":memory:")
    docs = _docs(tmp_path)
    stats = index_documents(client, "test-col", docs, StubDense(), StubSparse(), batch_size=2)
    assert stats.points == 6
    assert all(v == 6 for v in stats.dense_counts.values())
    assert all(v == 6 for v in stats.sparse_counts.values())
    assert validate_index(client, "test-col", expected_points=6)

    stats2 = index_documents(client, "test-col", docs, StubDense(), StubSparse(), batch_size=2)
    assert stats2.points == 6  # recreate → same result, no duplicates
    assert validate_index(client, "test-col", expected_points=6)


def test_schema_has_six_named_vectors_and_payload_indexes(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "test-col", _docs(tmp_path), StubDense(), StubSparse())
    info = client.get_collection("test-col")
    assert set(info.config.params.vectors.keys()) == {"dense_ar", "dense_id", "dense_en"}
    for v in info.config.params.vectors.values():
        assert v.size == StubDense().dim and v.distance == Distance.COSINE
    assert set(info.config.params.sparse_vectors.keys()) == {"sparse_ar", "sparse_id", "sparse_en"}
    assert set(info.payload_schema.keys()) >= {"source_type", "sources"}


def test_point_id_matches_uuid5_and_payload_roundtrip(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "test-col", _docs(tmp_path), StubDense(), StubSparse())
    pid = point_id("quran:2:183")
    point = client.retrieve("test-col", ids=[pid], with_payload=True, with_vectors=True)[0]
    assert point.payload["source_id"] == "quran:2:183"
    assert point.payload["sources"] == ["quran_en", "quran_id"]
    assert isinstance(point.payload["raw_locator"], list)
    assert point.payload["indonesian"] and point.payload["english"]
    assert set(point.vector.keys()) == {"dense_ar", "dense_id", "dense_en",
                                        "sparse_ar", "sparse_id", "sparse_en"}
