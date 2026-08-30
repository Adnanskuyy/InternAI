from pathlib import Path

import pytest

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

pytestmark = pytest.mark.slow

SOURCE_ROOT = Path("source_truth")


def test_quran_files_pass_full_gates():
    for lang in ("id", "en"):
        path = SOURCE_ROOT / f"quran-uthmani-{lang}.json"
        errors = QuranAdapter(language=lang).validate_raw(path, expected_surahs=114, expected_ayat=6236)
        assert errors == []
        assert sum(1 for _ in QuranAdapter(language=lang).iter_documents(path)) == 6236


def test_quran_source_ids_unique_per_file():
    # By design the same ayat in the id and en files shares the source_id
    # `quran:{surah}:{verse}` — the language namespace lives at the source
    # level (quran_id / quran_en). Uniqueness therefore holds per file.
    for lang in ("id", "en"):
        path = SOURCE_ROOT / f"quran-uthmani-{lang}.json"
        ids = [d.source_id for d in QuranAdapter(language=lang).iter_documents(path)]
        assert len(ids) == len(set(ids)) == 6236


def test_bukhari_passes_full_gates():
    errors = BukhariAdapter().validate_raw(
        SOURCE_ROOT / "hadist" / "bukhari", expected_files=97, expected_records=7277
    )
    assert errors == []


def test_bukhari_source_ids_unique_and_suffix_safe():
    docs = list(BukhariAdapter().iter_documents(SOURCE_ROOT / "hadist" / "bukhari"))
    ids = [d.source_id for d in docs]
    assert len(ids) == len(set(ids)) == 7277
    suffix_docs = [d for d in docs if (d.metadata["primary_reference"] or "").endswith(("b", "c"))]
    assert suffix_docs, "expected suffix references (690b-style) in corpus"
    for d in suffix_docs:
        assert any(c.isdigit() for c in d.metadata["primary_reference"])
