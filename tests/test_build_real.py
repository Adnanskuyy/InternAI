import os
from pathlib import Path

import pytest
import requests
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.indexing.embedding import FastembedBM25, FastembedDense
from app.indexing.indexer import index_documents, point_id, validate_index
from app.indexing.normalizer import normalize_sources

pytestmark = pytest.mark.slow
ROOT = Path("source_truth")
CONFIG = Path("config/sources.json")
COLLECTION = "islamic-sources-v2"
URL = os.getenv("QDRANT_URL", "http://localhost:6333")


def _server_up() -> bool:
    try:
        requests.get(f"{URL}/collections", timeout=3)
        return True
    except Exception:
        return False


def test_real_normalize_counts_and_unique_ids():
    docs = list(normalize_sources(load_registry(CONFIG, ROOT)))
    assert len(docs) == 13513
    ids = [d.source_id for d in docs]
    assert len(set(ids)) == 13513
    quran = [d for d in docs if d.source_type == "quran"]
    assert len(quran) == 6236
    assert all(d.indonesian and d.english for d in quran)


def test_real_encoders_smoke():
    dense = FastembedDense()
    vecs = dense.embed(["bismillah", "sepuluh"])
    assert len(vecs) == 2 and len(vecs[0]) == dense.dim == 768
    sparse = FastembedBM25().encode(["kitab shalat"])
    assert sparse[0].indices and sparse[0].values


def test_real_build_to_server():
    if not _server_up():
        pytest.skip(f"Qdrant server not reachable at {URL}")
    client = QdrantClient(url=URL)
    stats = index_documents(client, COLLECTION, normalize_sources(load_registry(CONFIG, ROOT)),
                            FastembedDense(), FastembedBM25(), batch_size=256)
    assert stats.points == 13513
    assert all(v == 13513 for v in stats.dense_counts.values())
    assert all(v == 13513 for v in stats.sparse_counts.values())
    assert validate_index(client, COLLECTION, expected_points=13513)
    point = client.retrieve(COLLECTION, ids=[point_id("quran:2:183")],
                            with_payload=True, with_vectors=False)[0]
    assert point.payload["indonesian"] and point.payload["english"]
    assert len(point.payload["raw_locator"]) == 2
