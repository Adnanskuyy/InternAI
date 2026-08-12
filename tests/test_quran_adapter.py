from pathlib import Path

import pytest

from app.adapters.quran import QuranAdapter

SOURCE_TRUTH = Path(__file__).resolve().parents[1] / "source_truth"
QURAN_ID = SOURCE_TRUTH / "quran-uthmani-id.json"
QURAN_EN = SOURCE_TRUTH / "quran-uthmani-en.json"


def test_validator_passes_on_real_id_file():
    assert QuranAdapter(language="id").validate_raw(QURAN_ID) == []


def test_validator_passes_on_real_en_file():
    assert QuranAdapter(language="en").validate_raw(QURAN_EN) == []


def test_real_id_file_yields_6236_documents():
    docs = list(QuranAdapter(language="id").iter_documents(QURAN_ID))
    assert len(docs) == 6236
    assert all(d.source_type == "quran" for d in docs)
    assert all(d.indonesian and not d.english for d in docs)


def test_source_ids_unique_and_formatted():
    docs = list(QuranAdapter(language="id").iter_documents(QURAN_ID))
    ids = [d.source_id for d in docs]
    assert len(ids) == len(set(ids))
    assert ids[0] == "quran:1:1"
    assert ids[-1] == "quran:114:6"
    assert all(id.startswith("quran:") for id in ids)


def test_reference_format():
    doc = list(QuranAdapter(language="id").iter_documents(QURAN_ID))[189]
    assert doc.reference == "QS. Al-Baqarah [2]:183"


def test_metadata_complete():
    docs = list(QuranAdapter(language="id").iter_documents(QURAN_ID))
    meta = docs[0].metadata
    assert meta["surah_id"] == 1
    assert meta["surah_name"] == "Al-Fatihah"
    assert meta["revelation_type"] in {"meccan", "medinan"}
    assert meta["total_verses"] == 7
    assert meta["language"] == "id"


def test_search_text_contains_arabic_and_indonesian():
    doc = list(QuranAdapter(language="id").iter_documents(QURAN_ID))[189]
    assert "Al-Quran" in doc.search_text
    assert "Al-Baqarah" in doc.search_text
    assert doc.arabic in doc.search_text
    assert doc.indonesian in doc.search_text


def test_unsupported_language_rejected():
    with pytest.raises(ValueError):
        QuranAdapter(language="fr")


def test_validator_detects_malformed_raw(tmp_path):
    malformed = [
        {"id": 1, "total_verses": 1, "verses": [{"id": 1}]},
    ] * 114
    path = tmp_path / "malformed.json"
    path.write_text(str(malformed).replace("'", '"'), encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(path)
    assert any("missing field" in e for e in errors)


def test_validator_detects_wrong_surah_count(tmp_path):
    path = tmp_path / "short.json"
    path.write_text("[]", encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(path)
    assert any("114 surahs" in e for e in errors)
