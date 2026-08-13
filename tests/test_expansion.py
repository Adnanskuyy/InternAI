from pathlib import Path

from app.retrieval.expansion import SynonymExpander

ROOT = Path(__file__).resolve().parents[1]
SYNONYMS = ROOT / "config" / "synonyms.json"


def _expander():
    return SynonymExpander(SYNONYMS)


def test_expands_canonical_term():
    assert _expander().expand("cara wudhu") == "cara wudhu wudu wudhlu وضوء"


def test_expands_variant_to_canonical_and_others():
    assert _expander().expand("cara wudu") == "cara wudu wudhu wudhlu وضوء"


def test_arabic_definite_article_matches():
    out = _expander().expand("كيفية الوضوء")
    assert "وضوء" in out and "wudhu" in out


def test_no_duplicate_terms():
    out = _expander().expand("shalat salat")
    assert out.count("shalat") == 1
    assert out.count("salat") == 1
    assert "صلاة" in out and "salah" in out and "solat" in out


def test_unknown_words_untouched():
    assert _expander().expand("belajar matematika") == "belajar matematika"


def test_empty_query_untouched():
    assert _expander().expand("") == ""


def test_original_query_preserved_at_front():
    out = _expander().expand("Doa dan puasa")
    assert out.startswith("Doa dan puasa ")
