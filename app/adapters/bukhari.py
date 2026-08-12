import json
import re
from collections.abc import Iterator
from pathlib import Path

from app.models.document import NormalizedDocument

REFERENCE_RE = re.compile(r"(?i:Sahih al-Bukhari\s+)(\d+[a-z]?)")
BOOK_HADITH_RE = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)", re.I)
SUFFIX_RE = re.compile(r"\b\d+[a-z]\b", re.I)

_REQUIRED_FIELDS = ("reference", "arabic", "english", "indonesian")


class BukhariAdapter:
    source_name = "Sahih al-Bukhari"

    def __init__(self, book_file_no: int):
        self.book_file_no = book_file_no

    def validate_raw(self, path: Path) -> list[str]:
        rows = self._load(path)
        if not isinstance(rows, list):
            return [f"{path.name}: root must be a list"]

        errors: list[str] = []
        for row_no, item in enumerate(rows, start=1):
            if not isinstance(item, dict):
                errors.append(f"{path.name} row {row_no}: record is not an object")
                continue
            for field in _REQUIRED_FIELDS:
                value = item.get(field)
                if not isinstance(value, str) or not value.strip():
                    errors.append(f"{path.name} row {row_no}: field {field!r} missing or empty")
        return errors

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]:
        rows = self._load(path)
        for row_no, item in enumerate(rows, start=1):
            raw_ref = item["reference"]
            primary = self._match_optional(REFERENCE_RE, raw_ref)
            in_book = self._match_optional(BOOK_HADITH_RE, raw_ref)
            clean_ref = self._clean_reference(raw_ref, primary, in_book)
            yield NormalizedDocument(
                source_id=f"bukhari:book-{self.book_file_no}:row-{row_no}",
                source_type="hadith",
                source_name=self.source_name,
                reference=raw_ref,
                arabic=item["arabic"],
                indonesian=item["indonesian"],
                english=item["english"],
                search_text=self._build_search_text(clean_ref, item),
                metadata={
                    "book_file_no": self.book_file_no,
                    "row_no": row_no,
                    "primary_reference": primary,
                    "in_book_reference": in_book,
                    "clean_reference": clean_ref,
                    "raw_reference": raw_ref,
                },
            )

    def _build_search_text(self, clean_reference: str, item: dict) -> str:
        return "\n".join(
            [
                "Sahih al-Bukhari",
                clean_reference,
                f"Arabic: {item['arabic']}",
                f"Indonesian: {item['indonesian']}",
                f"English: {item['english']}",
            ]
        )

    @staticmethod
    def _match_optional(pattern: re.Pattern, raw_ref: str):
        match = pattern.search(raw_ref)
        return match.groups() if match else None

    @staticmethod
    def _clean_reference(raw_ref: str, primary, in_book) -> str:
        if primary:
            text = f"Sahih al-Bukhari {primary[0]}"
            if in_book:
                text += f" (Book {in_book[0]}, Hadith {in_book[1]})"
            return text
        return raw_ref

    @staticmethod
    def _load(path: Path) -> list:
        try:
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot load {path}: {exc}") from exc
