import json
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.indexed_book import IndexedBookAdapter
from app.adapters.quran import QuranAdapter
from app.adapters.registry import load_registry

CONFIG = Path("config/sources.json")
ROOT = Path("tests/fixtures/source_truth")


def _fixture_config(tmp_path: Path) -> Path:
    cfg = {
        "sources": [
            {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
             "path": "quran-fixture-id.json", "language": "id", "enabled": True},
            {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
             "path": "quran-fixture-en.json", "language": "en", "enabled": True},
            {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
             "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
            {"id": "fathul_qarib", "type": "kitab", "adapter": "IndexedBookAdapter",
             "path": "kitab/kitab-fixture.json", "language": "id", "enabled": True},
            {"id": "fathul_muin", "type": "kitab", "enabled": False},
        ]
    }
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_load_registry_resolves_enabled_sources(tmp_path):
    resolved = load_registry(_fixture_config(tmp_path), ROOT)
    assert [r.source_id for r in resolved] == ["quran_id", "quran_en", "bukhari", "fathul_qarib"]
    assert isinstance(resolved[0].adapter, QuranAdapter)
    assert resolved[0].adapter.language == "id"
    assert resolved[0].path == ROOT / "quran-fixture-id.json"
    assert isinstance(resolved[2].adapter, BukhariAdapter)
    assert resolved[2].path == ROOT / "hadist" / "bukhari"
    assert isinstance(resolved[3].adapter, IndexedBookAdapter)
    assert resolved[3].path == ROOT / "kitab" / "kitab-fixture.json"


def test_real_config_resolves_against_fixture_root():
    # Real config names the real corpus files, so only shape + adapter wiring
    # is asserted here; the real corpus is exercised in slow tests.
    resolved = load_registry(CONFIG, ROOT)
    assert resolved[0].source_id == "quran_id"
    assert isinstance(resolved[0].adapter, QuranAdapter)
    kitab_ids = {r.source_id for r in resolved if isinstance(r.adapter, IndexedBookAdapter)}
    assert kitab_ids == {"fathul_qarib", "fiqih_empat_mazhab"}


def test_registry_documents_iterate(tmp_path):
    resolved = load_registry(_fixture_config(tmp_path), ROOT)
    counts = {r.source_id: sum(1 for _ in r.adapter.iter_documents(r.path)) for r in resolved}
    assert counts == {"quran_id": 3, "quran_en": 3, "bukhari": 3, "fathul_qarib": 3}
