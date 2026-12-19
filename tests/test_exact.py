import json
import logging
from pathlib import Path

from app.adapters.registry import load_registry
from app.retrieval.exact import (
    ExactDetector,
    build_bukhari_primary,
    build_surah_aliases,
    build_surah_aliases_from_pairs,
)

ROOT = Path("tests/fixtures/source_truth")


def _resolved(tmp_path):
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return load_registry(p, ROOT)


def _detector(tmp_path):
    resolved = _resolved(tmp_path)
    return ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))


def _ids(matches):
    return [m.source_id for m in matches]


def test_numeric_patterns(tmp_path):
    det = _detector(tmp_path)
    for q in ("QS 2:183", "QS. 2:183", "QS 2 ayat 183", "Surah 2 ayat 183"):
        assert _ids(det.detect(q)) == ["quran:2:183"], q


def test_surah_name_patterns(tmp_path):
    det = _detector(tmp_path)
    for q in ("Al-Baqarah 183", "Al Baqarah ayat 183", "Surah Al-Baqarah 183",
              "sapi 183"):
        assert _ids(det.detect(q)) == ["quran:2:183"], q


def test_surah_arabic_name(tmp_path):
    # Fixture artifact: tests/fixtures store the Arabic surah name reversed
    # ("ةرقبلا"); the real archive stores it correctly ("البقرة", verified
    # 2026-09-02). Assert against the fixture's stored form so the alias path
    # is exercised; real-corpus correctness is checked in test_retrieval_real.
    det = _detector(tmp_path)
    assert _ids(det.detect("ةرقبلا 183")) == ["quran:2:183"]


def test_bukhari_primary_and_suffix_safety(tmp_path):
    det = _detector(tmp_path)
    # Fixture book-1 rows: primary "1" (row-1) and "690b" (row-2) — the adapter
    # derives source_id from the FILE number, so the suffix probe resolves to
    # book-1, not to the in-book "Book 89" string.
    assert _ids(det.detect("HR Bukhari 5")) == []  # fixture has no primary "5"
    assert _ids(det.detect("Bukhari 1")) == ["bukhari:book-1:row-1"]
    assert _ids(det.detect("Hadis Bukhari 1")) == ["bukhari:book-1:row-1"]
    assert _ids(det.detect("Bukhari 690b")) == ["bukhari:book-1:row-2"]
    assert _ids(det.detect("Bukhari 690")) == []  # "690" alone must not match "690b"
    assert _ids(det.detect("Bukhari 690B")) == ["bukhari:book-1:row-2"]


def test_out_of_range_reference_detected_then_dropped_by_validation(tmp_path):
    det = _detector(tmp_path)
    # Detection is pure string->source_id mapping; it cannot know verse totals.
    # Existence filtering is the retriever's job (Task 7, client.retrieve).
    assert _ids(det.detect("QS 2:999")) == ["quran:2:999"]


def test_ambiguous_and_garbage_ignored(tmp_path):
    det = _detector(tmp_path)
    assert det.detect("Bukhari") == []
    assert det.detect("no references here at all") == []


def test_mixed_query_returns_both_kinds(tmp_path):
    det = _detector(tmp_path)
    kinds = {m.kind for m in det.detect("QS 2:183 dan HR Bukhari 1")}
    assert kinds == {"quran_numeric", "bukhari_primary"}


def test_ambiguous_alias_excluded(tmp_path):
    resolved = _resolved(tmp_path)
    # Real corpus (2026-09-02): the Indonesian translation names both surah 15
    # (Al-Hijr) and surah 52 (At-Tur) "Bukit". A name mapping to several surahs
    # is ambiguous and must be excluded -- exact resolution never guesses.
    aliases = build_surah_aliases_from_pairs([("Sapi", 2), ("Sapi", 3), ("Sapi", 2)])
    assert "sapi" not in aliases
    # unique fixture names stay resolvable:
    aliases = build_surah_aliases(resolved)
    assert aliases["al-baqarah"] == 2 and aliases["sapi"] == 2


def test_build_bukhari_primary_shape(tmp_path):
    resolved = _resolved(tmp_path)
    primary = build_bukhari_primary(resolved)
    assert primary["1"] == ["bukhari:book-1:row-1"]
    assert primary["690b"] == ["bukhari:book-1:row-2"]


def test_build_surah_aliases_fixture_values(tmp_path):
    aliases = build_surah_aliases(_resolved(tmp_path))
    assert aliases["al-baqarah"] == 2 and aliases["sapi"] == 2
    assert aliases["ةرقبلا"] == 2  # fixture stores the Arabic name reversed; see note above


def test_leading_zero_references_canonicalized(tmp_path):
    det = _detector(tmp_path)
    assert _ids(det.detect("QS 02:183")) == ["quran:2:183"]
    assert _ids(det.detect("QS. 02:183")) == ["quran:2:183"]
    assert _ids(det.detect("Surah 02 ayat 083")) == ["quran:2:83"]
    assert _ids(det.detect("Al-Baqarah 083")) == ["quran:2:83"]


def test_ambiguous_alias_build_warns(caplog):
    with caplog.at_level(logging.WARNING, logger="app.retrieval.exact"):
        build_surah_aliases_from_pairs([("Sapi", 2), ("Sapi", 3), ("Sapi", 2)])
    assert any("sapi" in r.message and "dropped" in r.message for r in caplog.records)


def test_ambiguous_name_does_not_resolve(tmp_path):
    resolved = _resolved(tmp_path)
    aliases = build_surah_aliases_from_pairs([("Bukit", 15), ("Bukit", 52), ("Sapi", 2)])
    det = ExactDetector(aliases, build_bukhari_primary(resolved))
    assert det.detect("Bukit 15") == []  # ambiguous: falls through to semantic retrieval
