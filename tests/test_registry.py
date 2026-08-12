import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_registry_has_expected_sources():
    config = json.loads((PROJECT_ROOT / "config" / "sources.json").read_text(encoding="utf-8"))
    ids = [s["id"] for s in config["sources"]]
    assert ids == ["quran_id", "quran_en", "bukhari", "fathul_qarib", "fathul_muin"]


def test_enabled_sources_have_paths():
    config = json.loads((PROJECT_ROOT / "config" / "sources.json").read_text(encoding="utf-8"))
    for entry in config["sources"]:
        if entry["enabled"]:
            assert "path" in entry or "path_glob" in entry
        else:
            assert entry["type"] == "kitab"


def test_registry_paths_resolve_to_real_files():
    config = json.loads((PROJECT_ROOT / "config" / "sources.json").read_text(encoding="utf-8"))
    root = PROJECT_ROOT / "source_truth"
    for entry in config["sources"]:
        if "path" in entry:
            assert (root / entry["path"]).exists(), entry["path"]
        if "path_glob" in entry:
            assert list(root.glob(entry["path_glob"])), entry["path_glob"]
