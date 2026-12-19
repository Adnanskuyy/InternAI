import json
import unicodedata
from pathlib import Path

import pytest

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter
from app.rag.terminology import expand_query, load_synonyms

SYNONYMS = load_synonyms(Path("config/synonyms.json"))


def test_synonyms_shape():
    assert "wudhu" in SYNONYMS and "وضوء" in SYNONYMS["wudhu"]
    for canonical, variants in SYNONYMS.items():
        assert canonical == canonical.strip() and canonical
        assert isinstance(variants, list) and variants
        assert len(variants) == len(set(variants)), f"{canonical}: duplicate variants"


# Attestation is harakat-insensitive: corpus Arabic is fully diacritized (Uthmani
# text) while dictionary variants are plain; matching is modulo Unicode combining
# marks (Mn), standard Arabic IR practice (controller-approved 2026-09-03).
def _strip_harakat(text: str) -> str:
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _corpus_blob() -> str:
    parts: list[str] = []
    for lang in ("id", "en"):
        path = Path(f"source_truth/quran-uthmani-{lang}.json")
        for doc in QuranAdapter(language=lang).iter_documents(path):
            parts.append(doc.arabic)
            parts.append(doc.indonesian or "")
            parts.append(doc.english or "")
    for doc in BukhariAdapter().iter_documents(Path("source_truth/hadist/bukhari")):
        parts.append(doc.arabic)
        parts.append(doc.indonesian or "")
    return "\n".join(_strip_harakat(p) for p in parts).lower()


def test_every_variant_is_corpus_attested():
    blob = _corpus_blob()
    for canonical, variants in SYNONYMS.items():
        for variant in variants:
            assert variant.lower() in blob, f"{canonical}: variant not in corpus: {variant}"


def test_expand_appends_variants_of_matched_canonical():
    out = expand_query("Bagaimana hukum wudhu?", {"wudhu": ["wudu", "وضوء"]})
    assert out.startswith("Bagaimana hukum wudhu?")
    assert "wudu" in out and "وضوء" in out


def test_expand_word_boundary_only():
    out = expand_query("embark on the journey", {"riba": ["usury"]})
    assert out == "embark on the journey"


def test_expand_skips_variants_already_in_query():
    out = expand_query("wudhu wudu", {"wudhu": ["wudu", "وضوء"]})
    assert out.count("wudu") == 1


def test_expand_no_match_unchanged():
    assert expand_query("hello world", {"wudhu": ["wudu"]}) == "hello world"


def test_expand_dedupes_across_groups():
    out = expand_query("wudhu puasa", {"wudhu": ["wudu"], "puasa": ["wudu", "صوم"]})
    assert out.count("wudu") == 1


def test_load_synonyms_rejects_bad_schema(tmp_path):
    bad = tmp_path / "s.json"
    bad.write_text(json.dumps({"wudhu": "not-a-list"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_synonyms(bad)
    bad2 = tmp_path / "s2.json"
    bad2.write_text(json.dumps({"wudhu": ["wudu", ""]}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_synonyms(bad2)
