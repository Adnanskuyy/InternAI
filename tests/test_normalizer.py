import json
from pathlib import Path

from app.adapters.registry import load_registry
from app.indexing.normalizer import IndexedDocument, normalize_sources

ROOT = Path("tests/fixtures/source_truth")


def _config(tmp_path: Path) -> Path:
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-en.json", "language": "en", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
        {"id": "fathul_qarib", "type": "kitab", "adapter": "FathulQaribAdapter", "enabled": False},
    ]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def _docs(tmp_path):
    return list(normalize_sources(load_registry(_config(tmp_path), ROOT)))


def test_quran_merged_one_doc_per_ayat_with_both_translations(tmp_path):
    docs = _docs(tmp_path)
    quran = [d for d in docs if d.source_type == "quran"]
    assert len(quran) == 3  # 3 unique ayat, not 6
    first = [d for d in quran if d.source_id == "quran:1:1"][0]
    assert first.indonesian is not None and first.english is not None
    assert first.reference == "QS. Al-Fatihah[1]:1"
    assert first.sources == ["quran_en", "quran_id"]
    assert isinstance(first.raw_locator, list)
    assert first.raw_locator[0]["file"] == "quran-fixture-id.json"
    assert first.raw_locator[1]["file"] == "quran-fixture-en.json"
    assert first.metadata["languages"] == ["en", "id"]
    assert "language" not in first.metadata


def test_bukhari_passthrough(tmp_path):
    docs = _docs(tmp_path)
    suffix = [d for d in docs if d.metadata.get("primary_reference") == "690b"][0]
    assert suffix.source_type == "hadith"
    assert suffix.sources == ["bukhari"]
    assert isinstance(suffix.raw_locator, dict)
    assert suffix.indonesian and suffix.english


def test_search_text_follows_quran_template(tmp_path):
    doc = [d for d in _docs(tmp_path) if d.source_id == "quran:2:183"][0]
    lines = doc.search_text.splitlines()
    assert lines[0] == "Al-Quran QS. Al-Baqarah[2]:183"
    assert lines[1] == "Surah: Al-Baqarah"
    assert lines[2] == f"Arabic: {doc.arabic}"
    assert lines[3] == f"Indonesian: {doc.indonesian}"
    assert lines[4] == f"English: {doc.english}"


def test_search_text_follows_bukhari_template_with_clean_reference(tmp_path):
    doc = [d for d in _docs(tmp_path) if d.metadata.get("primary_reference") == "690b"][0]
    lines = doc.search_text.splitlines()
    assert lines[0] == "Sahih al-Bukhari 690b"
    assert lines[1] == f"Arabic: {doc.arabic}"
    assert lines[2] == f"Indonesian: {doc.indonesian}"
    assert lines[3] == f"English: {doc.english}"


def test_per_language_fields_are_raw_text_only(tmp_path):
    for doc in _docs(tmp_path):
        assert doc.search_ar == doc.arabic
        assert doc.search_id == (doc.indonesian or "")
        assert doc.search_en == (doc.english or "")
        assert "Surah:" not in doc.search_id and "Al-Quran" not in doc.search_ar


def test_all_indexed_docs_have_search_text(tmp_path):
    assert all(d.search_text for d in _docs(tmp_path))
