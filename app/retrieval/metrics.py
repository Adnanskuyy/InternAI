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
