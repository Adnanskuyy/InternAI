import re
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter

SOURCE_TRUTH = Path(__file__).resolve().parents[1] / "source_truth"
BUKHARI_DIR = SOURCE_TRUTH / "hadist" / "bukhari"
BUKHARI_FILES = sorted(BUKHARI_DIR.glob("bukhari_*.json"))
SUFFIX_RE = re.compile(r"\b\d+[a-z]\b", re.I)


def test_all_97_files_exist():
    assert len(BUKHARI_FILES) == 97


def test_every_file_passes_validation():
    for path in BUKHARI_FILES:
        errors = BukhariAdapter(book_file_no=1).validate_raw(path)
        assert errors == [], f"{path.name}: {errors}"


def test_source_ids_unique_across_all_files():
    seen = set()
    for path in BUKHARI_FILES:
        book_no = int(path.stem.split("_")[1])
        for doc in BukhariAdapter(book_file_no=book_no).iter_documents(path):
            assert doc.source_id not in seen, f"duplicate {doc.source_id}"
            seen.add(doc.source_id)
    assert len(seen) == 7277


def test_source_id_format():
    path = BUKHARI_FILES[0]
    doc = next(BukhariAdapter(book_file_no=1).iter_documents(path))
    assert doc.source_id == "bukhari:book-1:row-1"


def test_raw_reference_preserved_verbatim():
    path = BUKHARI_FILES[0]
    raw = path.open(encoding="utf-8")
    first_item = __import__("json").load(raw)[0]
    doc = next(BukhariAdapter(book_file_no=1).iter_documents(path))
    assert doc.reference == first_item["reference"]
    assert doc.metadata["raw_reference"] == first_item["reference"]


def test_suffix_references_kept_as_string():
    found_suffix = False
    for path in BUKHARI_FILES:
        book_no = int(path.stem.split("_")[1])
        for doc in BukhariAdapter(book_file_no=book_no).iter_documents(path):
            primary = doc.metadata["primary_reference"]
            if primary and SUFFIX_RE.search(primary[0]):
                found_suffix = True
                assert re.fullmatch(r"\d+[a-z]", primary[0])
    assert found_suffix, "expected at least one suffixed reference in the corpus"


def test_parsed_metadata():
    path = BUKHARI_FILES[0]
    doc = next(BukhariAdapter(book_file_no=1).iter_documents(path))
    assert doc.metadata["primary_reference"] == ("1",)
    assert doc.metadata["in_book_reference"] == ("1", "1")
    assert doc.metadata["clean_reference"] == "Sahih al-Bukhari 1 (Book 1, Hadith 1)"


def test_document_fields_complete():
    path = BUKHARI_FILES[0]
    doc = next(BukhariAdapter(book_file_no=1).iter_documents(path))
    assert doc.source_type == "hadith"
    assert doc.source_name == "Sahih al-Bukhari"
    assert doc.arabic and doc.indonesian and doc.english
    assert doc.search_text.startswith("Sahih al-Bukhari")


def test_validator_detects_missing_fields(tmp_path):
    malformed = [{"reference": "Reference : Sahih al-Bukhari 1", "arabic": ""}]
    path = tmp_path / "bad.json"
    path.write_text(str(malformed).replace("'", '"'), encoding="utf-8")
    errors = BukhariAdapter(book_file_no=1).validate_raw(path)
    assert len(errors) == 3
