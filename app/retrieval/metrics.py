import math


def recall_at_k(ranked: list[str], expected: set[str], k: int) -> float:
    if not expected:
        return 1.0
    found = {source_id for source_id in ranked[:k] if source_id in expected}
    return len(found) / len(expected)


def mrr_at_k(ranked: list[str], expected: set[str], k: int) -> float:
    for rank, source_id in enumerate(ranked[:k], start=1):
        if source_id in expected:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked: list[str], grades: dict[str, int], k: int) -> float:
    if not grades:
        return 0.0
    dcg = 0.0
    for rank, source_id in enumerate(ranked[:k], start=1):
        gain = grades.get(source_id, 0)
        if gain > 0:
            dcg += gain / math.log2(rank + 1)
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = 0.0
    for rank, gain in enumerate(ideal, start=1):
        if gain > 0:
            idcg += gain / math.log2(rank + 1)
    if idcg == 0.0:
        return 0.0
    return dcg / idcg
