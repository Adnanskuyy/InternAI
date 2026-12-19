import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.registry import load_registry

DEFAULT_QURAN_GATES = {"surahs": 114, "ayat": 6236}
DEFAULT_BUKHARI_GATES = {"files": 97, "records": 7277}
DEFAULT_KITAB_GATES = {"pages": None, "content_pages": None}
MAX_PRINTED_ERRORS = 10


def run_audit(root: Path, config_path: Path) -> bool:
    ok = True
    for resolved in load_registry(config_path, root):
        adapter = resolved.adapter
        name = adapter.__class__.__name__
        expected = resolved.expected
        if name == "QuranAdapter":
            gates = {**DEFAULT_QURAN_GATES, **expected}
            kwargs = {"expected_surahs": gates["surahs"], "expected_ayat": gates["ayat"]}
            extra = ""
        elif name == "BukhariAdapter":
            gates = {**DEFAULT_BUKHARI_GATES, **expected}
            kwargs = {"expected_files": gates["files"], "expected_records": gates["records"]}
            extra = f" files={len(list(resolved.path.glob('bukhari_*.json'))) if resolved.path.is_dir() else 0}"
        elif name == "IndexedBookAdapter":
            gates = {**DEFAULT_KITAB_GATES, **expected}
            kwargs = {
                "expected_pages": gates["pages"],
                "expected_content_pages": gates["content_pages"],
            }
            extra = ""
        else:
            kwargs, extra = {}, ""

        errors = adapter.validate_raw(resolved.path, **kwargs)
        if errors:
            doc_count = None
            doc_summary = "skipped (validation errors)"
        else:
            try:
                doc_count = sum(1 for _ in adapter.iter_documents(resolved.path))
                doc_summary = str(doc_count)
            except Exception as exc:
                doc_summary = f"error (count failed: {type(exc).__name__})"
                errors.append(f"document count failed: {type(exc).__name__}")
        status = "OK" if not errors else "FAIL"
        print(f"[{resolved.source_id}] {status} docs={doc_summary}{extra} errors={len(errors)}")
        for err in errors[:MAX_PRINTED_ERRORS]:
            print(f"  - {err}")
        if len(errors) > MAX_PRINTED_ERRORS:
            print(f"  ... and {len(errors) - MAX_PRINTED_ERRORS} more")
        if errors:
            ok = False
    return ok


if __name__ == "__main__":
    success = run_audit(Path("source_truth"), Path("config/sources.json"))
    sys.exit(0 if success else 1)
