import json
from pathlib import Path

import pytest

from app.adapters.quran import QuranAdapter

FIXTURE = Path("tests/fixtures/source_truth/quran-fixture-id.json")


def test_validate_raw_fixture_is_clean():
    errors = QuranAdapter(language="id").validate_raw(FIXTURE)
    assert errors == []


def test_validate_raw_reports_missing_surah_fields(tmp_path):
    data = [{"id": 1, "verses": [{"id": 1, "text": "x", "translation": "y"}]}]
    p = tmp_path / "q.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(p)
    assert any("transliteration" in e for e in errors)


def test_validate_raw_reports_verse_count_mismatch(tmp_path):
    data = [{
        "id": 1, "name": "n", "transliteration": "T", "translation": "t",
        "type": "meccan", "total_verses": 5,
        "verses": [{"id": 1, "text": "x", "translation": "y"}],
    }]
    p = tmp_path / "q.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(p)
    assert any("total_verses" in e for e in errors)


def test_validate_raw_reports_duplicate_verse(tmp_path):
    verse = {"id": 1, "text": "x", "translation": "y"}
    data = [{
        "id": 1, "name": "n", "transliteration": "T", "translation": "t",
        "type": "meccan", "total_verses": 2, "verses": [verse, dict(verse)],
    }]
    p = tmp_path / "q.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(p)
    assert any("duplicate" in e for e in errors)


def test_validate_raw_count_gates():
    errors = QuranAdapter(language="id").validate_raw(
        FIXTURE, expected_surahs=114, expected_ayat=6236
    )
    assert any("expected 114 surahs" in e for e in errors)
    assert any("expected 6236 ayat" in e for e in errors)
    ok = QuranAdapter(language="id").validate_raw(
        FIXTURE, expected_surahs=2, expected_ayat=3
    )
    assert ok == []


def test_iter_documents_routes_translation_by_language():
    docs = list(QuranAdapter(language="id").iter_documents(FIXTURE))
    assert len(docs) == 3
    first = docs[0]
    assert first.source_id == "quran:1:1"
    assert first.reference == "QS. Al-Fatihah[1]:1"
    assert first.indonesian is not None and first.english is None
    assert first.raw_locator == {"file": "quran-fixture-id.json", "surah_id": 1, "verse_id": 1}
    assert first.metadata["surah_name"] == "Al-Fatihah"
    assert first.metadata["revelation_type"] == "meccan"
    assert first.search_text is None
    baqarah = [d for d in docs if d.source_id == "quran:2:183"][0]
    assert baqarah.reference == "QS. Al-Baqarah[2]:183"


def test_iter_documents_english_file():
    en = list(QuranAdapter(language="en").iter_documents(
        Path("tests/fixtures/source_truth/quran-fixture-en.json")))
    assert all(d.english is not None and d.indonesian is None for d in en)


def test_unknown_language_raises():
    with pytest.raises(ValueError):
        QuranAdapter(language="EN")
