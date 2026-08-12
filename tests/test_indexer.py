import json
import os
import uuid
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.adapters.bukhari import BukhariAdapter
from app.adapters.factory import get_adapter
from app.adapters.quran import QuranAdapter
from app.indexing.indexer import make_point_id, make_raw_locator
from app.models.document import NormalizedDocument
from app.registry import enabled_sources, load_sources

ROOT = Path(__file__).resolve().parents[1]


def _doc(source_id):
    return NormalizedDocument(
        source_id=source_id, source_type="quran", source_name="Al-Quran",
        reference="ref", arabic="أ", search_text="t",
    )


def test_make_raw_locator_quran():
    loc = make_raw_locator(_doc("quran:2:183"), file="quran-uthmani-id.json")
    assert loc == {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183}


def test_make_raw_locator_bukhari():
    doc = _doc("bukhari:book-10:row-85")
    doc.source_type = "hadith"
    loc = make_raw_locator(doc, file="bukhari_10.json")
    assert loc == {"file": "bukhari_10.json", "row_no": 85}


def test_make_raw_locator_rejects_unknown():
    with pytest.raises(ValueError):
        make_raw_locator(_doc("kitab:x:y"), file="f.json")


def test_make_point_id():
    point_id = make_point_id("quran_id", "quran:2:183")
    assert isinstance(point_id, uuid.UUID)
    assert point_id == make_point_id("quran_id", "quran:2:183")
    assert point_id != make_point_id("quran_en", "quran:2:183")


def test_registry_load_and_enabled():
    path = ROOT / "config" / "sources.json"
    all_sources = load_sources(path)
    assert [s["id"] for s in all_sources] == ["quran_id", "quran_en", "bukhari", "fathul_qarib", "fathul_muin"]
    enabled = enabled_sources(path)
    assert [s["id"] for s in enabled] == ["quran_id", "quran_en", "bukhari"]


def test_adapter_factory():
    assert isinstance(get_adapter({"adapter": "QuranAdapter", "language": "id"}), QuranAdapter)
    assert isinstance(get_adapter({"adapter": "QuranAdapter", "language": "en"}), QuranAdapter)
    assert isinstance(get_adapter({"adapter": "BukhariAdapter"}), BukhariAdapter)
    with pytest.raises(ValueError):
        get_adapter({"adapter": "Nope"})


def _qdrant_or_skip():
    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_indexer_roundtrip_and_filters():
    client = _qdrant_or_skip()
    from app.indexing.indexer import Indexer, make_point_id

    indexer = Indexer(client, collection="test-islamic-sources", vector_size=768)
    indexer.ensure_collection(rebuild=True)
    from qdrant_client import models

    payload = {
        "source_key": "quran_id", "source_id": "quran:1:1", "source_type": "quran",
        "source_name": "Al-Quran", "reference": "QS. Al-Fatihah [1]:1",
        "arabic": "بِسْمِ اللهِ", "indonesian": "Dengan nama Allah", "english": None,
        "search_text": "x", "metadata": {"surah_id": 1},
        "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 1, "verse_id": 1},
    }
    point_id = make_point_id("quran_id", "quran:1:1")
    client.upsert("test-islamic-sources", [models.PointStruct(id=point_id, vector=[0.0] * 768, payload=payload)])
    fetched = client.retrieve("test-islamic-sources", ids=[point_id], with_payload=True)[0]
    assert fetched.payload == payload
    cnt = client.count("test-islamic-sources", count_filter=models.Filter(
        must=[models.FieldCondition(key="source_key", match=models.MatchValue(value="quran_id"))]
    ), exact=True).count
    assert cnt == 1
    client.delete_collection("test-islamic-sources")


@pytest.mark.slow
@pytest.mark.skipif(
    os.environ.get("RUN_SLOW") != "1",
    reason="requires RUN_SLOW=1 to run the full fake build",
)
def test_indexer_full_build_counts():
    client = _qdrant_or_skip()
    from app.indexing.indexer import Indexer
    from app.registry import enabled_sources
    from app.indexing.embedding import FakeEmbedder

    indexer = Indexer(client, collection="test-islamic-sources", vector_size=768)
    stats = indexer.build(enabled_sources(ROOT / "config" / "sources.json"), FakeEmbedder(dim=768), rebuild=True, batch_size=128)
    assert stats.counts == {"quran_id": 6_236, "quran_en": 6_236, "bukhari": 7_277}
    assert stats.total == 19_749
    client.delete_collection("test-islamic-sources")
