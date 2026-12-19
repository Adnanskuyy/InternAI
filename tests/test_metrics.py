import math

import pytest

from evaluation.metrics import (
    exact_reference_accuracy,
    hit_rate,
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)


def test_ndcg_perfect_ranking():
    grades = {"a": 3, "b": 2}
    assert ndcg_at_k(["a", "b"], grades, k=2) == 1.0


def test_ndcg_imperfect_ranking():
    grades = {"a": 3, "b": 1}
    # retrieved ["b","a"]: DCG  = (2^1-1)/log2(2) + (2^3-1)/log2(3) = 1 + 4.4170
    # ideal ["a","b"]:      IDCG = (2^3-1)/log2(2) + (2^1-1)/log2(3) = 7 + 0.6309
    expected = (1 + 7 / math.log2(3)) / (7 + 1 / math.log2(3))
    assert ndcg_at_k(["b", "a"], grades, k=2) == pytest.approx(expected)


def test_ndcg_k_truncates():
    grades = {"a": 3}
    assert ndcg_at_k(["x", "a"], grades, k=1) == 0.0


def test_ndcg_empty():
    assert ndcg_at_k([], {}, k=5) == 0.0


def test_recall_at_k():
    assert recall_at_k(["a", "b", "c"], ["a", "c"], k=3) == 1.0
    assert recall_at_k(["a", "b"], ["a", "c"], k=2) == 0.5
    assert recall_at_k([], ["a"], k=3) == 0.0


def test_recall_at_k_guards_non_positive_k():
    assert recall_at_k(["a"], ["a"], 0) == 0.0
    assert recall_at_k(["a"], ["a"], -1) == 0.0


def test_mrr_first_and_second_hit():
    assert mrr(["bukhari:book-2:row-1", "quran:2:183"], ["quran:2:183"], 10) == 0.5
    assert mrr(["quran:2:183"], ["quran:2:183"], 10) == 1.0


def test_mrr_miss_or_empty():
    assert mrr(["a", "b"], ["c"], 10) == 0.0
    assert mrr([], ["c"], 10) == 0.0
    assert mrr(["a"], ["c"], 0) == 0.0


def test_hit_rate_binary_per_question():
    assert hit_rate(["a", "b"], ["b"], 10) == 1.0
    assert hit_rate(["a", "b"], ["c"], 10) == 0.0
    assert hit_rate(["a"], ["a"], 0) == 0.0


def test_precision_at_k_counts_expected_over_k():
    assert precision_at_k(["a", "x", "b"], ["a", "b"], 4) == 0.5
    assert precision_at_k(["a"], ["a"], 0) == 0.0


def test_exact_reference_accuracy():
    assert exact_reference_accuracy([True, True, False, True]) == 0.75
    assert exact_reference_accuracy([]) == 0.0
