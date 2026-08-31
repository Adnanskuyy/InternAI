import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

import scripts.build_index as build_module
from scripts.build_index import BuildError, build_index, main
from tests.stubs import StubDense, StubSparse

ROOT = Path("tests/fixtures/source_truth")


def _config(tmp_path, gates=None):
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True,
         "expected": {"surahs": 2, "ayat": 3}},
        {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-en.json", "language": "en", "enabled": True,
         "expected": {"surahs": 2, "ayat": 3}},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True,
         "expected": {"files": 2, "records": 3}},
    ]}
    if gates:
        cfg["sources"][0]["expected"] = gates
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_build_index_builds_and_validates(tmp_path):
    client = QdrantClient(":memory:")
    stats = build_index(client, "cli-col", ROOT, _config(tmp_path),
                        dense=StubDense(), sparse=StubSparse())
    assert stats.points == 6


def test_build_index_aborts_when_validation_fails(tmp_path):
    client = QdrantClient(":memory:")
    with pytest.raises(Exception):
        build_index(client, "cli-col", ROOT, _config(tmp_path, gates={"surahs": 999}),
                    dense=StubDense(), sparse=StubSparse())
    assert not client.collection_exists("cli-col")  # abort happened before indexing


def test_main_returns_nonzero_without_server(tmp_path):
    # unreachable URL -> main returns 1 (not an unhandled traceback)
    rc = main(["--url", "http://localhost:59999", "--collection", "nope",
               "--source-root", str(ROOT), "--config", str(_config(tmp_path))])
    assert rc == 1


def test_build_index_builderror_on_per_language_count_mismatch(tmp_path, monkeypatch):
    client = QdrantClient(":memory:")
    real = build_module.index_documents

    def undercounting_index_documents(*args, **kwargs):
        stats = real(*args, **kwargs)
        stats.sparse_counts["sparse_en"] -= 1
        return stats

    monkeypatch.setattr(build_module, "index_documents", undercounting_index_documents)
    with pytest.raises(BuildError, match="sparse_en"):
        build_index(client, "cli-col", ROOT, _config(tmp_path),
                    dense=StubDense(), sparse=StubSparse())
