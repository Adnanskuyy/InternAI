import json
from pathlib import Path

from app.adapters.bukhari import REFERENCE_RE, BukhariAdapter

FIXTURE_DIR = Path("tests/fixtures/source_truth/hadist/bukhari")


def test_reference_regex_is_suffix_safe_against_concatenated_text():
    # Real data: number is directly followed by "In-book"; a case-insensitive
    # suffix group would wrongly capture "1I".
    m = REFERENCE_RE.search("Sahih al-Bukhari 1In-book reference: Book 1, Hadith 1")
    assert m.group(1) == "1"
    assert m.group(2) == ""
    m2 = REFERENCE_RE.search("Sahih al-Bukhari 690b In-book reference: Book 89, Hadith 16")
    assert m2.group(1) == "690"
    assert m2.group(2) == "b"


def test_validate_raw_fixture_is_clean():
    errors = BukhariAdapter().validate_raw(FIXTURE_DIR)
    assert errors == []


def test_validate_raw_reports_missing_file():
    errors = BukhariAdapter().validate_raw(FIXTURE_DIR, expected_files=3)
    assert any("bukhari_3.json" in e for e in errors)


def test_validate_raw_reports_extra_files(tmp_path):
    (tmp_path / "bukhari_1.json").write_text(
        json.dumps([{"reference": "Sahih al-Bukhari 1", "arabic": "x", "english": "y", "indonesian": "z"}]),
        encoding="utf-8")
    (tmp_path / "bukhari_2.json").write_text("[]", encoding="utf-8")
    errors = BukhariAdapter().validate_raw(tmp_path, expected_files=1)
    assert any("expected 1 files" in e and "found 2" in e for e in errors)


def test_validate_raw_reports_empty_field(tmp_path):
    book = tmp_path / "bukhari_1.json"
    book.write_text(json.dumps([{
        "reference": "Sahih al-Bukhari 1", "arabic": "x", "english": "y", "indonesian": "",
    }]), encoding="utf-8")
    errors = BukhariAdapter().validate_raw(tmp_path)
    assert any("indonesian" in e and "empty" in e for e in errors)


def test_validate_raw_count_gate():
    errors = BukhariAdapter().validate_raw(FIXTURE_DIR, expected_records=97)
    assert any("expected 97 records" in e for e in errors)


def test_non_numeric_book_file_is_skipped_and_reported(tmp_path):
    (tmp_path / "bukhari_1.json").write_text(json.dumps([{
        "reference": "Sahih al-Bukhari 1", "arabic": "x", "english": "y", "indonesian": "z",
    }]), encoding="utf-8")
    (tmp_path / "bukhari_notes.json").write_text("[]", encoding="utf-8")
    (tmp_path / "bukhari_.json").write_text("[]", encoding="utf-8")

    errors = BukhariAdapter().validate_raw(tmp_path)  # must return, never raise

    assert any("bukhari_notes.json" in e for e in errors)
    assert any("bukhari_.json" in e for e in errors)
    docs = list(BukhariAdapter().iter_documents(tmp_path))
    assert [d.source_id for d in docs] == ["bukhari:book-1:row-1"]


def test_iter_documents_suffix_safe_ids():
    docs = list(BukhariAdapter().iter_documents(FIXTURE_DIR))
    assert len(docs) == 3
    first = docs[0]
    assert first.source_id == "bukhari:book-1:row-1"
    assert first.reference.startswith("Reference")  # raw reference verbatim
    assert first.metadata["primary_reference"] == "1"
    assert first.metadata["in_book_reference"] == (1, 1)
    assert first.raw_locator == {"file": "bukhari_1.json", "row_no": 1}
    assert first.indonesian is not None and first.english is not None

    suffix_doc = [d for d in docs if d.source_id == "bukhari:book-1:row-2"][0]
    assert suffix_doc.metadata["primary_reference"] == "690b"

    book2 = [d for d in docs if d.source_id == "bukhari:book-2:row-1"][0]
    assert book2.raw_locator == {"file": "bukhari_2.json", "row_no": 1}
