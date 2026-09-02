import json
from pathlib import Path

import pytest

from scripts.evaluate_retrieval import aggregate_by_language, main, mean


def test_mean_empty_is_zero():
    assert mean([]) == 0.0
    assert mean([0.5, 1.0]) == 0.75


def _row(qid, lang, retrieved, grades):
    return {
        "id": qid, "language": lang, "retrieved": retrieved,
        "expected": ["quran:2:183"], "grades": grades,
    }


def test_aggregate_by_language_metrics():
    rows = [
        _row("Q01", "id", ["quran:2:183", "bukhari:book-4:row-6"], {"quran:2:183": 3}),
        _row("Q03", "en", ["bukhari:book-4:row-6"], {"quran:2:183": 3}),
    ]
    agg = aggregate_by_language(rows, top_k=10)
    assert set(agg) == {"id", "en"}
    id_row = agg["id"]
    assert id_row["recall@10"] == 1.0 and id_row["mrr@10"] == 1.0
    assert id_row["hit_rate@10"] == 1.0 and id_row["precision@5"] == 0.2
    assert 0.0 < id_row["ndcg@10"] <= 1.0
    assert agg["en"]["recall@10"] == 0.0


def test_aggregate_by_language_dynamic_labels():
    rows = [_row("Q01", "id", ["quran:2:183", "x1", "x2", "x3", "x4", "x5"], {"quran:2:183": 3})]
    agg = aggregate_by_language(rows, top_k=5)
    id_row = agg["id"]
    assert id_row["recall@5"] == 1.0
    assert id_row["mrr@5"] == 1.0 and id_row["hit_rate@5"] == 1.0
    assert id_row["precision@5"] == 0.2
    assert "recall@10" not in id_row and "mrr@10" not in id_row


def test_main_rejects_unknown_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--mode", "fused"])
    assert exc.value.code == 2  # argparse error exit code


def test_main_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "mode" in capsys.readouterr().out
