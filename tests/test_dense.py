import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.adapters.registry import load_registry
from app.indexing.indexer import index_documents
from app.indexing.normalizer import normalize_sources
from app.retrieval.dense import DenseRetriever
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


@pytest.fixture()
def indexed(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "w3col", _docs(tmp_path), StubDense(), StubSparse())
    return client


def test_unknown_language_raises(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    with pytest.raises(ValueError, match="lang"):
        ret.search("apa itu wudhu", lang="fr")


def test_routes_to_language_named_vector(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    hits = ret.search("Wahai orang-orang yang beriman", lang="id", limit=5)
    assert hits, "expected hits from the fixture index"
    assert all(h.origin == "dense" for h in hits)
    assert [h.rank for h in hits] == list(range(len(hits)))


def test_source_filter_restricts_pool(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    quran_only = Filter(must=[FieldCondition(key="source_type", match=MatchValue(value="quran"))])
    hadith_only = Filter(must=[FieldCondition(key="source_type", match=MatchValue(value="hadith"))])
    q_hits = ret.search("amal tergantung niat", lang="id", source_filter=quran_only, limit=10)
    h_hits = ret.search("amal tergantung niat", lang="id", source_filter=hadith_only, limit=10)
    assert all(h.payload["source_type"] == "quran" for h in q_hits)
    assert all(h.payload["source_type"] == "hadith" for h in h_hits)


def test_hit_payload_carries_reference(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    hits = ret.search("Sesungguhnya setiap amal itu tergantung niatnya", lang="id", limit=3)
    assert hits and {"reference", "source_name", "source_type"} <= set(hits[0].payload)
