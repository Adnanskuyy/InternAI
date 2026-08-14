import csv

from app.retrieval.retriever import RetrievalHit
from scripts.export_eval_csv import HITS_HEADER, hit_to_row, write_hits_csv, write_summary_csv


def _make_hit(**overrides):
    fields = dict(
        rank=1,
        score=0.812345,
        source_key="quran_id",
        source_id="quran:5:6",
        source_type="quran",
        source_name="Quran",
        reference="QS. Al-Maidah [5]:6",
        arabic="يَا أَيُّهَا الَّذِينَ آمَنُوا إِذَا قُمْتُمْ إِلَى الصَّلَاةِ",
        indonesian="Hai orang-orang yang beriman, apabila kamu hendak mengerjakan shalat...",
        english=None,
        metadata={"surah": 5, "verse": 6},
        raw_locator="quran-uthmani-id.json",
    )
    fields.update(overrides)
    return RetrievalHit(**fields)


def test_hit_to_row_maps_all_columns():
    question = {
        "id": "Q01",
        "language": "id",
        "question": "Bagaimana tata cara berwudhu?",
        "expected": ["quran:5:6", "bukhari:book-4:row-6"],
    }
    hit = _make_hit()
    row = hit_to_row(question, "base", hit, {"quran:5:6"})
    assert row == [
        "Q01",
        "id",
        "Bagaimana tata cara berwudhu?",
        "quran:5:6;bukhari:book-4:row-6",
        "base",
        1,
        "0.812345",
        "quran_id",
        "quran:5:6",
        "quran",
        "Quran",
        "QS. Al-Maidah [5]:6",
        "يَا أَيُّهَا الَّذِينَ آمَنُوا إِذَا قُمْتُمْ إِلَى الصَّلَاةِ",
        "Hai orang-orang yang beriman, apabila kamu hendak mengerjakan shalat...",
        "",
        "yes",
    ]


def test_hit_to_row_marks_non_expected_hit_as_no():
    question = {
        "id": "Q01",
        "language": "id",
        "question": "Bagaimana tata cara berwudhu?",
        "expected": ["quran:5:6"],
    }
    hit = _make_hit(source_id="quran:5:7")
    row = hit_to_row(question, "expanded", hit, {"quran:5:6"})
    assert row[4] == "expanded"
    assert row[-1] == "no"


def test_write_hits_csv_writes_bom_header_and_rows(tmp_path):
    path = tmp_path / "hits.csv"
    rows = [
        hit_to_row(
            {"id": "Q01", "language": "id", "question": "q?", "expected": ["quran:5:6"]},
            "base",
            _make_hit(),
            {"quran:5:6"},
        )
    ]
    write_hits_csv(path, rows)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        assert next(reader) == HITS_HEADER
        data_row = next(reader)
    assert data_row[0] == "Q01"
    assert data_row[12] == "يَا أَيُّهَا الَّذِينَ آمَنُوا إِذَا قُمْتُمْ إِلَى الصَّلَاةِ"


def test_write_summary_csv_writes_bom_and_rows(tmp_path):
    path = tmp_path / "summary.csv"
    rows = [
        ["metrics", "e5-base/base recall@5", "0.253"],
        ["tests", "passed", "59"],
    ]
    write_summary_csv(path, rows)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        assert next(reader) == ["section", "label", "value"]
        assert next(reader) == ["metrics", "e5-base/base recall@5", "0.253"]
        assert next(reader) == ["tests", "passed", "59"]
