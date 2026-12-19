import json
import re
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.indexed_book import IndexedBookAdapter
from app.adapters.quran import QuranAdapter

QUESTIONS = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
KITAB_FILES = [
    "source_truth/kitab/Fathul_Qorib_bilingual_id_en_indexed.json",
    "source_truth/kitab/Fiqih_Empat_Mazhab_Muhammad_bin_Abdurrahman_ad_Dimasyqi_bilingual_id_en.json",
]


def test_all_questions_have_required_fields():
    for q in QUESTIONS:
        assert q["id"] and q["language"] in ("id", "en", "ar")
        assert isinstance(q["expected"], list)
        assert isinstance(q["grades"], dict)
        assert isinstance(q["expected_refusal"], bool)


def test_arabic_questions_contain_arabic_text():
    for q in QUESTIONS:
        if q["language"] == "ar":
            assert ARABIC_RE.search(q["question"]), f"{q['id']}: no Arabic characters"


def test_refusal_questions_target_unavailable_sources_only():
    for q in QUESTIONS:
        if q["expected_refusal"]:
            assert q["expected"] == [], f"{q['id']}: refusal question has expected docs"
            assert "fathul" in q["question"].lower(), f"{q['id']}: refusal reason unclear"


def test_grades_use_known_tiers():
    for q in QUESTIONS:
        for value in q["grades"].values():
            assert value in (1, 2, 3), f"{q['id']}: grade {value} outside tiers 1-3"


def test_golden_set_ids_exist_in_corpus():
    corpus_ids: set[str] = set()
    for lang in ("id", "en"):
        path = Path(f"source_truth/quran-uthmani-{lang}.json")
        corpus_ids.update(d.source_id for d in QuranAdapter(language=lang).iter_documents(path))
    corpus_ids.update(
        d.source_id for d in BukhariAdapter().iter_documents(Path("source_truth/hadist/bukhari"))
    )
    for kitab_file in KITAB_FILES:
        corpus_ids.update(
            d.source_id for d in IndexedBookAdapter().iter_documents(Path(kitab_file))
        )
    for q in QUESTIONS:
        refs = set(q["expected"]) | set(q["grades"])
        missing = refs - corpus_ids
        assert not missing, f"{q['id']}: ids not in corpus: {sorted(missing)}"
