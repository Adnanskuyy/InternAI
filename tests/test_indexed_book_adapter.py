import json
from pathlib import Path

from app.adapters.indexed_book import IndexedBookAdapter

FIXTURE = Path("tests/fixtures/source_truth/kitab/kitab-fixture.json")


def _write_book(tmp_path: Path, book: dict) -> Path:
    p = tmp_path / "book.json"
    p.write_text(json.dumps(book), encoding="utf-8")
    return p


def _minimal_book(**page_overrides) -> dict:
    page = {
        "id": "page-pdf-0001",
        "pdf_page": 1,
        "printed_page": 1,
        "page_type": "content",
        "text": "isi",
        "text_en": "content",
    }
    page.update(page_overrides)
    return {
        "schema": {"name": "indexed_bilingual_book", "version": "1.0.0"},
        "document": {"id": "kitab-x", "title": "Kitab X"},
        "pages": [page],
    }


def test_validate_raw_fixture_is_clean():
    errors = IndexedBookAdapter().validate_raw(FIXTURE)
    assert errors == []


def test_validate_raw_page_count_gates():
    errors = IndexedBookAdapter().validate_raw(FIXTURE, expected_pages=97)
    assert any("expected 97 pages, found 4" in e for e in errors)
    errors = IndexedBookAdapter().validate_raw(FIXTURE, expected_content_pages=97)
    assert any("expected 97 content pages, found 3" in e for e in errors)


def test_validate_raw_reports_missing_field(tmp_path):
    book = _minimal_book(text_en=None)
    del book["pages"][0]["text_en"]
    errors = IndexedBookAdapter().validate_raw(_write_book(tmp_path, book))
    assert any("page-pdf-0001 missing field 'text_en'" in e for e in errors)


def test_validate_raw_reports_duplicate_page_id(tmp_path):
    book = _minimal_book()
    book["pages"].append({**book["pages"][0]})
    errors = IndexedBookAdapter().validate_raw(_write_book(tmp_path, book))
    assert any("duplicate page id page-pdf-0001" in e for e in errors)


def test_validate_raw_rejects_list_root(tmp_path):
    p = tmp_path / "list.json"
    p.write_text(json.dumps([{"id": "x"}]), encoding="utf-8")
    errors = IndexedBookAdapter().validate_raw(p)
    assert any("root must be an object" in e for e in errors)


def test_validate_raw_reports_unknown_schema(tmp_path):
    book = _minimal_book()
    book["schema"]["name"] = "something_else"
    errors = IndexedBookAdapter().validate_raw(_write_book(tmp_path, book))
    assert any("unknown schema name" in e for e in errors)


def test_validate_raw_reports_missing_document(tmp_path):
    book = _minimal_book()
    del book["document"]
    errors = IndexedBookAdapter().validate_raw(_write_book(tmp_path, book))
    assert any("missing 'document' object" in e for e in errors)


def test_validate_raw_reports_empty_pages(tmp_path):
    book = _minimal_book()
    book["pages"] = []
    errors = IndexedBookAdapter().validate_raw(_write_book(tmp_path, book))
    assert any("'pages' must be a non-empty list" in e for e in errors)


def test_iter_documents_fixture_mapping():
    docs = list(IndexedBookAdapter().iter_documents(FIXTURE))
    assert [d.source_id for d in docs] == [
        "kitab:kitab-fixture:page-pdf-0001",
        "kitab:kitab-fixture:page-pdf-0002",
        "kitab:kitab-fixture:page-pdf-0003",
    ]
    first = docs[0]
    assert first.source_type == "kitab"
    assert first.source_name == "Kitab Fixture"
    assert first.arabic == ""
    assert first.indonesian == "Najis adalah sesuatu yang harus dibersihkan."
    assert first.english == "Najis is something that must be cleaned."
    assert first.reference == "hlm. 1"
    assert first.raw_locator == {
        "file": "kitab-fixture.json",
        "pdf_page": 1,
        "printed_page": 1,
    }
    assert first.metadata["book_id"] == "kitab-fixture"
    assert first.metadata["category_id"] == "ritual_purification"
    assert first.metadata["section_id"] == "sec-001"
    assert "primary_reference" not in first.metadata


def test_iter_documents_skip_empty_and_only_english_page():
    docs = list(IndexedBookAdapter().iter_documents(FIXTURE))
    only_en = docs[-1]
    assert only_en.indonesian is None
    assert only_en.english == "Zakat fitrah is one sa of food."


def test_iter_documents_printed_page_fallback_to_pdf_page(tmp_path):
    book = _minimal_book(printed_page=None, pdf_page=7)
    docs = list(IndexedBookAdapter().iter_documents(_write_book(tmp_path, book)))
    assert docs[0].reference == "pdf 7"
    assert docs[0].raw_locator["printed_page"] is None
