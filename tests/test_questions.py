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
        assert set(q) == {"id", "language", "question", "expected", "grades"}, q.get("id")
        assert q["language"] in ("id", "en", "ar"), q["id"]
        assert isinstance(q["question"], str) and q["question"].strip(), q["id"]
        assert isinstance(q["expected"], list) and q["expected"], q["id"]
        assert all(isinstance(e, str) for e in q["expected"]), q["id"]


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


def test_all_grades_are_valid():
    for q in _load_questions():
        grades = q.get("grades")
        if grades is None:
            continue
        assert set(grades.values()) <= {1, 2, 3}, q["id"]
        assert set(grades) >= set(q["expected"]), q["id"]
