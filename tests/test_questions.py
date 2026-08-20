import json
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

ROOT = Path(__file__).resolve().parents[1]


def _load_questions() -> list[dict]:
    path = ROOT / "evaluation" / "questions.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, list) and 20 <= len(data) <= 30, "expected 20-30 questions"
    return data


def test_question_structure():
    for q in _load_questions():
        assert set(q) == {"id", "language", "question", "expected", "grades", "expected_refusal"}, q.get("id")
        assert q["language"] in ("id", "en", "ar"), q["id"]
        assert isinstance(q["question"], str) and q["question"].strip(), q["id"]
        assert isinstance(q["expected"], list), q["id"]
        assert all(isinstance(e, str) for e in q["expected"]), q["id"]
        assert isinstance(q["expected_refusal"], bool), q["id"]
        if q["expected_refusal"]:
            assert q["expected"] == [], q["id"]
            assert q["grades"] == {}, q["id"]


def test_question_language_mix():
    langs = [q["language"] for q in _load_questions()]
    assert all(lang in langs for lang in ("id", "en", "ar"))


def test_expected_ids_exist_in_source_truth():
    ids = set()
    for fname, language in (("quran-uthmani-id.json", "id"), ("quran-uthmani-en.json", "en")):
        for doc in QuranAdapter(language=language).iter_documents(ROOT / "source_truth" / fname):
            ids.add(doc.source_id)
    for path in sorted((ROOT / "source_truth" / "hadist" / "bukhari").glob("bukhari_*.json")):
        book_file_no = int(path.stem.split("_")[1])
        for doc in BukhariAdapter(book_file_no=book_file_no).iter_documents(path):
            ids.add(doc.source_id)
    for q in _load_questions():
        for expected in q["expected"]:
            assert expected in ids, f"{q['id']}: expected id {expected!r} not in source_truth"
    for q in _load_questions():
        if q["expected_refusal"]:
            assert q["expected"] == [], q["id"]


def test_refusal_goldens_present():
    refusal = [q for q in _load_questions() if q["expected_refusal"]]
    assert len(refusal) >= 2, "need at least 2 refusal goldens"
    disabled = [q for q in refusal if any(k in q["question"].lower() for k in ("fathul", "qarib", "mu'in"))]
    assert len(disabled) >= 2, "refusal goldens must include disabled-source cases"


def test_all_grades_are_valid():
    for q in _load_questions():
        grades = q.get("grades")
        if grades is None:
            continue
        assert set(grades.values()) <= {1, 2, 3}, q["id"]
        assert set(grades) >= set(q["expected"]), q["id"]
