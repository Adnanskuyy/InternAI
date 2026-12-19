import math


def ndcg_at_k(retrieved: list[str], grades: dict[str, int], k: int) -> float:
    if not retrieved or not grades or k <= 0:
        return 0.0
    gains = [2 ** grades.get(doc_id, 0) - 1 for doc_id in retrieved[:k]]
    dcg = sum(gain / math.log2(rank + 2) for rank, gain in enumerate(gains))
    ideal_gains = sorted((2 ** rel - 1 for rel in grades.values()), reverse=True)[:k]
    idcg = sum(gain / math.log2(rank + 2) for rank, gain in enumerate(ideal_gains))
    return dcg / idcg if idcg > 0 else 0.0


def recall_at_k(retrieved: list[str], expected: list[str], k: int) -> float:
    if not expected or k <= 0:
        return 0.0
    top = set(retrieved[:k])
    return sum(1 for doc_id in expected if doc_id in top) / len(expected)


def mrr(retrieved: list[str], expected: list[str], k: int) -> float:
    if not expected or k <= 0:
        return 0.0
    for rank, doc_id in enumerate(retrieved[:k], start=1):
        if doc_id in expected:
            return 1.0 / rank
    return 0.0


def hit_rate(retrieved: list[str], expected: list[str], k: int) -> float:
    if not expected or k <= 0:
        return 0.0
    return 1.0 if set(retrieved[:k]) & set(expected) else 0.0


def precision_at_k(retrieved: list[str], expected: list[str], k: int) -> float:
    if k <= 0:
        return 0.0
    return len(set(retrieved[:k]) & set(expected)) / k


def exact_reference_accuracy(matches: list[bool]) -> float:
    if not matches:
        return 0.0
    return sum(1 for m in matches if m) / len(matches)
