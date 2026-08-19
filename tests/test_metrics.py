import math

from app.retrieval.metrics import mrr_at_k, recall_at_k


def test_recall_at_k_basic():
    ranked = ["a", "x", "b", "y"]
    assert recall_at_k(ranked, {"a", "b"}, 3) == 1.0
    assert recall_at_k(ranked, {"a", "b"}, 2) == 0.5
    assert recall_at_k(ranked, {"a", "b"}, 1) == 0.5


def test_recall_at_k_dedupes_same_source_id():
    # quran_id and quran_en may both return the same source_id
    ranked = ["quran:2:183", "quran:2:183", "x"]
    assert recall_at_k(ranked, {"quran:2:183"}, 3) == 1.0


def test_recall_at_k_empty_expected():
    assert recall_at_k(["a"], set(), 5) == 1.0


def test_recall_at_k_no_hits():
    assert recall_at_k(["x", "y"], {"a", "b"}, 5) == 0.0


def test_mrr_at_k_hit_at_rank_3():
    assert mrr_at_k(["x", "y", "a"], {"a"}, 5) == 1.0 / 3


def test_mrr_at_k_first_hit_only():
    assert mrr_at_k(["a", "b"], {"a", "b"}, 5) == 1.0


def test_mrr_at_k_no_hit():
    assert mrr_at_k(["x", "y"], {"a"}, 5) == 0.0


def test_mrr_at_k_beyond_k_is_miss():
    assert mrr_at_k(["x", "y", "a"], {"a"}, 2) == 0.0


from app.retrieval.metrics import ndcg_at_k


def test_ndcg_at_k_perfect_ranking_is_1():
    ranked = ["q1", "q2", "q3"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 3) == 1.0


def test_ndcg_at_k_worst_ranking_is_below_1():
    ranked = ["q3", "q2", "q1"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 3) < 1.0
    assert ndcg_at_k(ranked, grades, 3) > 0.0


def test_ndcg_at_k_missing_docs_gain_zero():
    ranked = ["q1", "q2"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 2) == 1.0


def test_ndcg_at_k_empty_grades_zero():
    assert ndcg_at_k(["q1"], {}, 5) == 0.0


def test_ndcg_at_k_all_irrelevant_zero():
    assert ndcg_at_k(["x", "y"], {"q1": 3}, 5) == 0.0


def test_ndcg_at_k_truncated_by_k():
    ranked = ["q1", "q2", "q3"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 2) == 1.0


def test_ndcg_at_k_known_value():
    ranked = ["q1", "q3", "q2"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    dcg = 3 / 1 + 1 / math.log2(3) + 2 / 2  # log2(2)=1, log2(3)=1.585, log2(4)=2
    idcg = 3 / 1 + 2 / math.log2(3) + 1 / 2
    assert abs(ndcg_at_k(ranked, grades, 3) - dcg / idcg) < 1e-9
