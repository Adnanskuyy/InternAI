import json
import os
from pathlib import Path

import pytest

from app.adapters.bukhari import BukhariAdapter
from app.adapters.indexed_book import IndexedBookAdapter
from app.adapters.quran import QuranAdapter
from app.rag.query_analyzer import load_topics

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "evaluation" / "conversations.json").read_text(encoding="utf-8"))
TOPICS = load_topics(ROOT / "config" / "topics.json")

TURN_KEYS = {
    "question", "expected_kind", "expected_follow_up", "expected_standalone",
    "expected_reference_type", "expected_evidence_ids", "expected_topic",
}
VALID_KINDS = {"first_turn", "anaphoric", "evidence_reference", "context_switch", "standalone"}
REFERENCE_PREFIXES = {"hadis": "bukhari:", "ayat": "quran:", "generic": ""}
EXPECTED_KIND_COUNTS = {
    "first_turn": 12, "anaphoric": 11, "evidence_reference": 6,
    "context_switch": 3, "standalone": 3,
}
KITAB_FILES = [
    "source_truth/kitab/Fathul_Qorib_bilingual_id_en_indexed.json",
    "source_truth/kitab/Fiqih_Empat_Mazhab_Muhammad_bin_Abdurrahman_ad_Dimasyqi_bilingual_id_en.json",
]


def _all_turns():
    return [turn for conv in GOLDEN for turn in conv["turns"]]


def test_schema_kinds_and_reference_type_rules():
    for turn in _all_turns():
        assert set(turn) == TURN_KEYS
        assert turn["expected_kind"] in VALID_KINDS
        assert isinstance(turn["expected_follow_up"], bool)
        if turn["expected_kind"] == "evidence_reference":
            assert turn["expected_reference_type"] in REFERENCE_PREFIXES
            prefix = REFERENCE_PREFIXES[turn["expected_reference_type"]]
            assert all(sid.startswith(prefix) for sid in turn["expected_evidence_ids"])
            assert turn["expected_standalone"] is None
        else:
            assert turn["expected_reference_type"] is None
        if turn["expected_kind"] == "anaphoric":
            assert turn["expected_standalone"] is not None
        else:
            assert turn["expected_standalone"] is None


def test_coverage_counts():
    assert len(GOLDEN) == 12
    turns = _all_turns()
    assert len(turns) == 35
    for kind, count in EXPECTED_KIND_COUNTS.items():
        assert sum(1 for turn in turns if turn["expected_kind"] == kind) == count
    assert {conv["language"] for conv in GOLDEN} == {"id", "en", "ar"}


def test_expected_topics_are_v2_keys():
    for turn in _all_turns():
        if turn["expected_topic"] is not None:
            assert turn["expected_topic"] in TOPICS


def test_expected_evidence_ids_exist_in_source_corpus():
    corpus_ids: set[str] = set()
    for lang in ("id", "en"):
        path = ROOT / f"source_truth/quran-uthmani-{lang}.json"
        corpus_ids.update(d.source_id for d in QuranAdapter(language=lang).iter_documents(path))
    corpus_ids.update(
        d.source_id for d in BukhariAdapter().iter_documents(ROOT / "source_truth/hadist/bukhari")
    )
    for kitab_file in KITAB_FILES:
        corpus_ids.update(d.source_id for d in IndexedBookAdapter().iter_documents(ROOT / kitab_file))
    for turn in _all_turns():
        missing = set(turn["expected_evidence_ids"]) - corpus_ids
        assert not missing, f"{turn['question']}: ids not in corpus: {sorted(missing)}"


@pytest.mark.slow
def test_expected_evidence_ids_exist_in_live_collection():
    from qdrant_client import QdrantClient

    client = QdrantClient(url=os.environ.get("QDRANT_URL", "http://localhost:6333"), timeout=10)
    collection = os.environ.get("W5_COLLECTION", "islamic-sources-v3-kitab")
    known: set[str] = set()
    offset = None
    while True:
        points, offset = client.scroll(
            collection, limit=1000, offset=offset, with_payload=["source_id"], with_vectors=False
        )
        known.update(p.payload["source_id"] for p in points if p.payload)
        if offset is None:
            break
    for turn in _all_turns():
        missing = set(turn["expected_evidence_ids"]) - known
        assert not missing, f"{turn['question']}: ids not in {collection}: {sorted(missing)}"
