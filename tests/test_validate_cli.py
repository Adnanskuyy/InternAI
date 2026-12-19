import json
from pathlib import Path

import pytest

from scripts.validate_sources import run_audit

ROOT = Path("tests/fixtures/source_truth")


def _config(tmp_path: Path, gates: dict) -> Path:
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    cfg["sources"][0]["expected"] = gates["quran"]
    cfg["sources"][1]["expected"] = gates["bukhari"]
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_run_audit_passes_on_fixture(tmp_path):
    config = _config(tmp_path, {"quran": {"surahs": 2, "ayat": 3}, "bukhari": {"files": 2, "records": 3}})
    assert run_audit(ROOT, config) is True


def test_run_audit_fails_on_wrong_gate(tmp_path):
    config = _config(tmp_path, {"quran": {"surahs": 114, "ayat": 6236}, "bukhari": {"files": 2, "records": 3}})
    assert run_audit(ROOT, config) is False


@pytest.mark.slow
def test_run_audit_real_corpus():
    assert run_audit(Path("source_truth"), Path("config/sources.json")) is True


def test_run_audit_reports_instead_of_crashing_on_corrupt_source(tmp_path, capsys):
    root = tmp_path / "corpus"
    root.mkdir()
    (root / "corrupt.json").write_text("{not json", encoding="utf-8")
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "corrupt.json", "language": "id", "enabled": True},
    ]}
    config = tmp_path / "sources.json"
    config.write_text(json.dumps(cfg), encoding="utf-8")

    assert run_audit(root, config) is False
    out = capsys.readouterr().out
    assert "FAIL" in out
    assert "errors=" in out
    assert "docs=skipped" in out
