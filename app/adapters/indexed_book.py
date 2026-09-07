import json
from pathlib import Path
from typing import Iterator, Optional

from app.adapters.base import RawSourceError
from app.models.document import NormalizedDocument

ALLOWED_SCHEMAS = {"indexed_bilingual_book", "indexed_book_ocr"}
PAGE_FIELDS = ("id", "pdf_page", "page_type", "text", "text_en")


class IndexedBookAdapter:
    source_name = "Kitab"

    def __init__(self, language: str = "id"):
        self.language = language

    def _load_book(self, path: Path) -> dict:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RawSourceError(f"cannot load {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise RawSourceError(f"{path}: root must be an object, got {type(data).__name__}")
        return data

    def validate_raw(
        self,
        path: Path,
        *,
        expected_pages: Optional[int] = None,
        expected_content_pages: Optional[int] = None,
    ) -> list[str]:
        errors: list[str] = []
        try:
            data = self._load_book(path)
        except RawSourceError as exc:
            return [str(exc)]

        schema = data.get("schema")
        if not isinstance(schema, dict):
            errors.append(f"{path.name}: missing 'schema' object")
        elif schema.get("name") not in ALLOWED_SCHEMAS:
            errors.append(f"{path.name}: unknown schema name {schema.get('name')!r}")

        document = data.get("document")
        if not isinstance(document, dict):
            errors.append(f"{path.name}: missing 'document' object")
        else:
            for field in ("id", "title"):
                if not document.get(field):
                    errors.append(f"{path.name}: document missing field '{field}'")

        pages = data.get("pages")
        if not isinstance(pages, list) or not pages:
            errors.append(f"{path.name}: 'pages' must be a non-empty list")
            return errors

        seen: set[str] = set()
        content_pages = 0
        for page in pages:
            if not isinstance(page, dict):
                errors.append(f"{path.name}: page entry is not an object")
                continue
            pid = page.get("id")
            for field in PAGE_FIELDS:
                if field not in page:
                    errors.append(f"{path.name}: page {pid} missing field '{field}'")
            if isinstance(pid, str):
                if pid in seen:
                    errors.append(f"{path.name}: duplicate page id {pid}")
                seen.add(pid)
            if page.get("page_type") == "content":
                content_pages += 1

        if expected_pages is not None and len(pages) != expected_pages:
            errors.append(
                f"{path.name}: expected {expected_pages} pages, found {len(pages)}"
            )
        if expected_content_pages is not None and content_pages != expected_content_pages:
            errors.append(
                f"{path.name}: expected {expected_content_pages} content pages, found {content_pages}"
            )
        return errors

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]:
        data = self._load_book(path)
        document = data["document"]
        title = document["title"]
        file_name = path.name
        for page in data["pages"]:
            text = (page.get("text") or "").strip()
            text_en = (page.get("text_en") or "").strip()
            if not text and not text_en:
                continue
            printed = page.get("printed_page")
            locator = f"hlm. {printed}" if printed is not None else f"pdf {page['pdf_page']}"
            yield NormalizedDocument(
                source_id=f"kitab:{document['id']}:{page['id']}",
                source_type="kitab",
                source_name=title,
                reference=locator,
                arabic="",
                indonesian=text or None,
                english=text_en or None,
                raw_locator={
                    "file": file_name,
                    "pdf_page": page["pdf_page"],
                    "printed_page": printed,
                },
                metadata={
                    "book_id": document["id"],
                    "page_type": page.get("page_type"),
                    "category_id": page.get("category_id"),
                    "section_id": page.get("section_id"),
                    "section_title": page.get("section_title"),
                    "section_title_en": page.get("section_title_en"),
                },
            )
