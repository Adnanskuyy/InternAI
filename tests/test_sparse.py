import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.indexing.indexer import index_documents
from app.indexing.normalizer import normalize_sources
from app.retrieval.sparse import BM25Retriever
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
    ret = BM25Retriever(indexed, "w3col", StubSparse())
    with pytest.raises(ValueError, match="lang"):
        ret.search("niat", lang="de")


def test_sparse_search_returns_hits_with_ranks(indexed):
    ret = BM25Retriever(indexed, "w3col", StubSparse())
    hits = ret.search("amal niatnya", lang="id", limit=5)
    assert hits
    assert all(h.origin == "sparse" for h in hits)
    assert [h.rank for h in hits] == list(range(len(hits)))
    # StubSparse hashes tokens, so a shared token (niat) must surface doc payloads
    assert all({"reference", "source_type"} <= set(h.payload) for h in hits)
