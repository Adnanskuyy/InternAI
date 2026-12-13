import os
from pathlib import Path

import pytest
import requests
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.indexing.embedding import FastembedBM25, STDense
from app.indexing.indexer import index_documents, point_id, validate_index
from app.indexing.normalizer import normalize_sources

pytestmark = pytest.mark.slow
ROOT = Path("source_truth")
CONFIG = Path("config/sources.json")
# Dedicated scratch collection: must NEVER collide with a real evaluation
# collection (the pre-W5 run of this test rebuilt `islamic-sources-v2`, the
# W5 A/B baseline, in place — see the W8 report's Task 8.4 findings).
COLLECTION = "islamic-sources-build-test"
URL = os.getenv("QDRANT_URL", "http://localhost:6333")


def _server_up() -> bool:
    try:
        requests.get(f"{URL}/collections", timeout=3)
        return True
    except Exception:
        return False


def test_real_normalize_counts_and_unique_ids():
    docs = list(normalize_sources(load_registry(CONFIG, ROOT)))
    # Corpus truth since the W5 kitab expansion (report
    # 2026-09-07-week5-kitab-corpus-expansion): 6,236 merged Quran + 7,277
    # Bukhari + 890 kitab pages (Fathul Qorib 379, Fiqih Empat Mazhab 511,
    # empty pages skipped) = 14,403 — the W2-era 13,513 is pre-kitab.
    assert len(docs) == 14403
    ids = [d.source_id for d in docs]
    assert len(set(ids)) == 14403
    quran = [d for d in docs if d.source_type == "quran"]
    assert len(quran) == 6236
    assert all(d.indonesian and d.english for d in quran)
    kitab = [d for d in docs if d.source_type == "kitab"]
    assert len(kitab) == 890


def test_real_encoders_smoke():
    dense = STDense()
    vecs = dense.embed(["bismillah", "sepuluh"])
    assert len(vecs) == 2 and len(vecs[0]) == dense.dim == 768
    sparse = FastembedBM25().encode(["kitab shalat"])
    assert sparse[0].indices and sparse[0].values


def test_real_build_to_server():
    if not _server_up():
        pytest.skip(f"Qdrant server not reachable at {URL}")
    client = QdrantClient(url=URL)
    stats = index_documents(client, COLLECTION, normalize_sources(load_registry(CONFIG, ROOT)),
                            STDense(), FastembedBM25(), batch_size=256)
    # 14,403 total points; kitab pages carry no Arabic text, so the ar
    # vectors stay at the pre-kitab 13,513 (quran + hadith only) while
    # id/en cover every document (W5 kitab-expansion report).
    assert stats.points == 14403
    assert stats.dense_counts == {"dense_ar": 13513, "dense_id": 14403, "dense_en": 14403}
    assert stats.sparse_counts == {"sparse_ar": 13513, "sparse_id": 14403, "sparse_en": 14403}
    assert validate_index(client, COLLECTION, expected_points=14403)
    point = client.retrieve(COLLECTION, ids=[point_id("quran:2:183")],
                            with_payload=True, with_vectors=False)[0]
    assert point.payload["indonesian"] and point.payload["english"]
    assert len(point.payload["raw_locator"]) == 2
