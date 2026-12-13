"""Answer-quality metrics for the Week 8 evaluation harness.

Spec: docs/superpowers/specs/2026-12-13-v2-week8-api-evaluation-design.md §5.1

Pure functions only: no I/O, no network, no model calls.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.context.pipeline import TurnResult
from app.rag.pipeline import AnswerResult


@dataclass
class MetricResult:
    name: str
    score: float
    ok: int
    total: int


def is_refusal(result: AnswerResult) -> bool:
    """True when the answer carries no sections (refusal/insufficiency)."""
    return not result.answer.sections


def _metric(name: str, ok: int, total: int) -> MetricResult:
    score = ok / total if total else 0.0
    return MetricResult(name=name, score=score, ok=ok, total=total)


def citation_correctness(results: list[AnswerResult]) -> MetricResult:
    """ok = no citation_violations, over non-refusal results; total = non-refusals."""
    answered = [result for result in results if not is_refusal(result)]
    ok = sum(1 for result in answered if not result.verification.citation_violations)
    return _metric("citation_correctness", ok, len(answered))


def claim_support_rate(results: list[AnswerResult]) -> MetricResult:
    """ok = verification.status == "passed", over non-refusal results.

    "inconclusive" counts in total but not in ok.
    """
    answered = [result for result in results if not is_refusal(result)]
    ok = sum(1 for result in answered if result.verification.status == "passed")
    return _metric("claim_support_rate", ok, len(answered))


def refusal_correctness(results: list[AnswerResult], expected: list[bool]) -> MetricResult:
    """ok = is_refusal(result) == expected flag; total = len(results)."""
    if len(results) != len(expected):
        raise ValueError(
            f"refusal_correctness got {len(results)} results but {len(expected)} expected flags"
        )
    ok = sum(
        1
        for result, expected_refusal in zip(results, expected)
        if is_refusal(result) == expected_refusal
    )
    return _metric("refusal_correctness", ok, len(results))


def recall_at_10(turns: list[TurnResult], expected_ids: list[set[str]]) -> MetricResult:
    """W6 definition: expected set ⊆ {h.source_id for h in turn.hits[:10]}.

    All-or-nothing per row; rows with an empty expected set are excluded from
    the total (there is nothing to recall).
    """
    ok = 0
    total = 0
    for turn, expected in zip(turns, expected_ids):
        if not expected:
            continue
        total += 1
        top10 = {hit.source_id for hit in turn.hits[:10]}
        if expected <= top10:
            ok += 1
    return _metric("recall_at_10", ok, total)
