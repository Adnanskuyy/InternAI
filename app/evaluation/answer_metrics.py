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
    return result.answer.summary == "" and not result.answer.sections


def citation_correctness(results: list[AnswerResult]) -> float:
    non_refusals = [r for r in results if not is_refusal(r)]
    if not non_refusals:
        return 0.0
    ok = sum(1 for r in non_refusals if not r.verification.citation_violations)
    return ok / len(non_refusals)


def claim_support_rate(results: list[AnswerResult]) -> float:
    non_refusals = [r for r in results if not is_refusal(r)]
    if not non_refusals:
        return 0.0
    ok = sum(1 for r in non_refusals if r.verification.status == "passed")
    return ok / len(non_refusals)


def refusal_correctness(results: list[AnswerResult], expected_refusal: list[bool]) -> float:
    if not results:
        return 0.0
    if len(results) != len(expected_refusal):
        raise ValueError("expected_refusal length must match results")
    ok = sum(1 for r, exp in zip(results, expected_refusal) if is_refusal(r) == exp)
    return ok / len(results)


def recall_at_10(results: list[TurnResult], expected_ids: list[set[str]]) -> float:
    pairs = [(r, exp) for r, exp in zip(results, expected_ids) if exp]
    if not pairs:
        return 0.0
    ok = sum(1 for r, exp in pairs if exp <= {h.source_id for h in r.hits[:10]})
    return ok / len(pairs)
