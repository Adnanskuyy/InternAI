import re
from pathlib import Path
from typing import Iterator, Optional

from app.adapters.base import load_json, parse_optional
from app.models.document import NormalizedDocument

# Suffix group is lowercase-only on purpose: real references concatenate
# fields ("Sahih al-Bukhari 1In-book reference") and re.I would capture "1I".
REFERENCE_RE = re.compile(r"Sahih al-Bukhari\s+(\d+)([a-z]?)")
BOOK_HADITH_RE = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)", re.I)

REQUIRED_FIELDS = ("reference", "arabic", "english", "indonesian")


def _book_files(directory: Path) -> list[Path]:
    return sorted(
        directory.glob("bukhari_*.json"),
        key=lambda p: int(p.stem.split("_")[1]),
    )


class BukhariAdapter:
    source_name = "Sahih al-Bukhari"

    def validate_raw(
        self,
        path: Path,
        *,
        expected_files: Optional[int] = None,
        expected_records: Optional[int] = None,
    ) -> list[str]:
        errors: list[str] = []
        if not path.is_dir():
            return [f"{path}: not a directory"]
        files = _book_files(path)
        if expected_files is not None:
            for no in range(1, expected_files + 1):
                if not (path / f"bukhari_{no}.json").exists():
                    errors.append(f"missing file bukhari_{no}.json")
            if files and int(files[0].stem.split("_")[1]) != 1:
                errors.append(f"first file is {files[0].name}, expected bukhari_1.json")
        total_records = 0
        for file_path in files:
            try:
                rows = load_json(file_path)
            except Exception as exc:  # noqa: BLE001 - validator reports, never raises
                errors.append(str(exc))
                continue
            for row_no, item in enumerate(rows, start=1):
                total_records += 1
                if not isinstance(item, dict):
                    errors.append(f"{file_path.name}: row {row_no} is not an object")
                    continue
                for field in REQUIRED_FIELDS:
                    value = item.get(field)
                    if not isinstance(value, str) or not value.strip():
                        errors.append(f"{file_path.name}: row {row_no} field '{field}' is empty")
        if expected_records is not None and total_records != expected_records:
            errors.append(f"expected {expected_records} records, found {total_records}")
        return errors

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]:
        for file_path in _book_files(path):
            book_file_no = int(file_path.stem.split("_")[1])
            rows = load_json(file_path)
            for row_no, item in enumerate(rows, start=1):
                raw_ref = item["reference"]
                primary = parse_optional(REFERENCE_RE, raw_ref, (1, 2))
                primary_ref = "".join(primary) if primary else None
                in_book = parse_optional(BOOK_HADITH_RE, raw_ref, (1, 2))
                yield NormalizedDocument(
                    source_id=f"bukhari:book-{book_file_no}:row-{row_no}",
                    source_type="hadith",
                    source_name=self.source_name,
                    reference=raw_ref,
                    arabic=item["arabic"],
                    indonesian=item["indonesian"],
                    english=item["english"],
                    raw_locator={"file": file_path.name, "row_no": row_no},
                    metadata={
                        "book_file_no": book_file_no,
                        "row_no": row_no,
                        "primary_reference": primary_ref,
                        "in_book_reference": tuple(map(int, in_book)) if in_book else None,
                    },
                )
