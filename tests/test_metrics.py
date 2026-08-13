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
