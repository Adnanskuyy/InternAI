"""Validate raw source truth against the pedoman rules (section 10).

Usage:
    uv run python scripts/validate_sources.py
"""

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
SOURCE_TRUTH_ROOT = PROJECT_ROOT / "source_truth"
CONFIG_PATH = PROJECT_ROOT / "config" / "sources.json"

EXPECTED_QURAN_SURAHS = 114
EXPECTED_QURAN_VERSES = 6_236
EXPECTED_BUKHARI_FILES = 97
EXPECTED_BUKHARI_RECORDS = 7_277

BOOK_FILE_RE = re.compile(r"bukhari_(\d+)\.json$")
SUFFIX_RE = re.compile(r"\b\d+[a-z]\b", re.I)

ADAPTERS = {}


def _register_adapters():
    if ADAPTERS:
        return
    from app.adapters.bukhari import BukhariAdapter
    from app.adapters.quran import QuranAdapter

    ADAPTERS["QuranAdapter"] = QuranAdapter
    ADAPTERS["BukhariAdapter"] = BukhariAdapter


def _adapter_for(entry: dict, book_file_no: int = 0):
    _register_adapters()
    adapter_cls = ADAPTERS[entry["adapter"]]
    if entry["adapter"] == "QuranAdapter":
        return adapter_cls(language=entry.get("language", "id"))
    if entry["adapter"] == "BukhariAdapter":
        return adapter_cls(book_file_no=book_file_no)
    raise ValueError(f"no factory for adapter {entry['adapter']!r}")


def _resolve_paths(entry: dict) -> list[Path]:
    root = SOURCE_TRUTH_ROOT
    if "path" in entry:
        return [root / entry["path"]]
    if "path_glob" in entry:
        return sorted(root.glob(entry["path_glob"]))
    return []


def _report(title: str, errors: list[str], ok_note: str = "") -> int:
    if errors:
        print(f"FAIL  {title}")
        for error in errors:
            print(f"      - {error}")
        return 1
    print(f"OK    {title}" + (f" ({ok_note})" if ok_note else ""))
    return 0


def validate_quran(entry: dict) -> int:
    adapter = _adapter_for(entry)
    failed = 0
    for path in _resolve_paths(entry):
        errors = adapter.validate_raw(path)
        if errors:
            failed += _report(f"{entry['id']} ({path.name})", errors)
            continue
        docs = list(adapter.iter_documents(path))
        ids = [doc.source_id for doc in docs]
        duplicate_ids = len(ids) - len(set(ids))
        source_errors = []
        if len(docs) != EXPECTED_QURAN_VERSES:
            source_errors.append(f"document count {len(docs)} != {EXPECTED_QURAN_VERSES}")
        if duplicate_ids:
            source_errors.append(f"{duplicate_ids} duplicate source_ids")
        failed += _report(
            f"{entry['id']} ({path.name})",
            source_errors,
            f"{len(docs)} documents",
        )
    return failed


def validate_bukhari(entry: dict) -> int:
    paths = _resolve_paths(entry)
    if len(paths) != EXPECTED_BUKHARI_FILES:
        return _report(
            f"{entry['id']}",
            [f"expected {EXPECTED_BUKHARI_FILES} files, found {len(paths)}"],
        )

    all_ids: set[str] = set()
    total_records = 0
    suffix_references = 0
    errors: list[str] = []

    for path in paths:
        match = BOOK_FILE_RE.search(path.name)
        if not match:
            errors.append(f"unexpected file name {path.name}")
            continue
        book_no = int(match.group(1))
        adapter = _adapter_for(entry, book_file_no=book_no)
        file_errors = adapter.validate_raw(path)
        if file_errors:
            errors.extend(file_errors)
            continue
        for doc in adapter.iter_documents(path):
            total_records += 1
            if doc.source_id in all_ids:
                errors.append(f"duplicate source_id {doc.source_id}")
            all_ids.add(doc.source_id)
            if doc.metadata["primary_reference"] and SUFFIX_RE.search(
                doc.metadata["primary_reference"][0]
            ):
                suffix_references += 1

    if total_records != EXPECTED_BUKHARI_RECORDS:
        errors.append(f"total records {total_records} != {EXPECTED_BUKHARI_RECORDS}")
    if not errors:
        print(
            f"INFO  {entry['id']}: {suffix_references} references carry a letter suffix "
            f"(kept as string)"
        )
    return _report(
        f"{entry['id']} ({EXPECTED_BUKHARI_FILES} files)",
        errors,
        f"{total_records} records, {len(all_ids)} unique source_ids",
    )


def main() -> int:
    if not CONFIG_PATH.exists():
        print(f"missing config: {CONFIG_PATH}", file=sys.stderr)
        return 1

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if not SOURCE_TRUTH_ROOT.exists():
        print(f"missing source truth root: {SOURCE_TRUTH_ROOT}", file=sys.stderr)
        return 1

    failed = 0
    checked = 0
    for entry in config["sources"]:
        if not entry.get("enabled"):
            print(f"SKIP  {entry['id']} (disabled)")
            continue
        checked += 1
        if entry["type"] == "quran":
            failed += validate_quran(entry)
        elif entry["type"] == "hadith":
            failed += validate_bukhari(entry)
        else:
            print(f"SKIP  {entry['id']} (no validator for type {entry['type']!r})")

    print()
    if failed:
        print(f"VALIDATION FAILED: {failed} problem(s) across {checked} enabled source(s)")
        return 1
    print(f"VALIDATION PASSED: {checked} enabled source(s) match the pedoman.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
