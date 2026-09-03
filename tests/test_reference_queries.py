import json
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

PROBES = json.loads(Path("evaluation/reference_queries.json").read_text(encoding="utf-8"))


def test_probe_schema():
    for p in PROBES:
        assert p["id"] and p["query"] and p["kind"] in (
            "quran_numeric", "quran_surah_name", "bukhari_primary", "negative",
        )
        assert isinstance(p["negative"], bool)
        if p["negative"]:
            assert p["expected_source_id"] == ""
        else:
            assert p["expected_source_id"]


def test_probe_expected_ids_exist_in_corpus():
    corpus_ids: set[str] = set()
    for lang in ("id", "en"):
        path = Path(f"source_truth/quran-uthmani-{lang}.json")
        corpus_ids.update(d.source_id for d in QuranAdapter(language=lang).iter_documents(path))
    corpus_ids.update(
        d.source_id for d in BukhariAdapter().iter_documents(Path("source_truth/hadist/bukhari"))
    )
    for p in PROBES:
        if p["expected_source_id"]:
            assert p["expected_source_id"] in corpus_ids, p["id"]


def test_ambiguous_fallthrough_probe_present():
    bukit = [p for p in PROBES if p["query"] == "Bukit 15"]
    assert len(bukit) == 1
    assert bukit[0]["negative"] is True and bukit[0]["expected_source_id"] == ""
