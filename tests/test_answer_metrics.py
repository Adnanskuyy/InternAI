import pytest

from app.evaluation.answer_metrics import (
    citation_correctness,
    claim_support_rate,
    is_refusal,
    recall_at_10,
    refusal_correctness,
)
from app.context.pipeline import TurnResult
from app.rag.answer_models import (
    AnswerResult,
    AnswerSection,
    StructuredAnswer,
    VerificationReport,
)
from app.rag.query_analyzer import QueryAnalysis
from app.retrieval.base import RetrievalHit

Q01 = "Bagaimana tata cara berwudhu yang benar?"
Q27 = "Apa hukum wudhu menurut Fathul Mu'in?"


def _result(
    *,
    sections: list[AnswerSection],
    question: str = Q01,
    status: str = "passed",
    citation_violations: list[str] | None = None,
) -> AnswerResult:
    return AnswerResult(
        conversation_id="conv-1",
        question=question,
        language="id",
        answer=StructuredAnswer(
            summary="Ringkasan jawaban.",
            sections=sections,
            conclusion="Kesimpulan jawaban.",
        ),
        evidences=[],
        confidence="high",
        limitations=[],
        verification=VerificationReport(
            status=status,
            citation_violations=list(citation_violations or []),
            unsupported_claims=[],
        ),
    )


SECTIONS = [AnswerSection(text="Wudhu dimulai dengan niat.", evidence_ids=["EV-001"])]


def _turn(source_ids: list[str]) -> TurnResult:
    return TurnResult(
        conversation_id="conv-1",
        turn_index=1,
        resolution_kind="first_turn",
        detected_follow_up=False,
        standalone_question=None,
        reference_type=None,
        resolved_evidence_ids=[],
        evidence_ids=list(source_ids),
        last_evidence_ids=[],
        classification=QueryAnalysis(intent="fiqh", topic="wudhu"),
        hits=[
            RetrievalHit(source_id=source_id, score=1.0, rank=rank, origin="dense")
            for rank, source_id in enumerate(source_ids, start=1)
        ],
    )


def test_empty_sections_is_refusal():
    refusal = _result(sections=[], question=Q27, status="passed")

    assert is_refusal(refusal) is True


def test_sections_present_is_not_refusal():
    answered = _result(sections=SECTIONS)

    assert is_refusal(answered) is False


def test_citation_correctness_clean_results_are_all_ok():
    metric = citation_correctness([_result(sections=SECTIONS), _result(sections=SECTIONS)])

    assert metric.name == "citation_correctness"
    assert metric.ok == 2
    assert metric.total == 2
    assert metric.score == 1.0


def test_citation_correctness_violation_is_not_ok():
    metric = citation_correctness(
        [_result(sections=SECTIONS, citation_violations=["Section 1 cites unknown id EV-999"])]
    )

    assert (metric.ok, metric.total) == (0, 1)
    assert metric.score == 0.0


def test_citation_correctness_excludes_refusals_from_total():
    metric = citation_correctness(
        [_result(sections=SECTIONS), _result(sections=[], question=Q27)]
    )

    assert (metric.ok, metric.total) == (1, 1)
    assert metric.score == 1.0


def test_claim_support_rate_passed_results_are_ok():
    metric = claim_support_rate([_result(sections=SECTIONS), _result(sections=SECTIONS)])

    assert metric.name == "claim_support_rate"
    assert (metric.ok, metric.total) == (2, 2)
    assert metric.score == 1.0


def test_claim_support_rate_failed_result_is_not_ok():
    metric = claim_support_rate(
        [_result(sections=SECTIONS), _result(sections=SECTIONS, status="failed")]
    )

    assert (metric.ok, metric.total) == (1, 2)
    assert metric.score == 0.5


def test_claim_support_rate_inconclusive_counts_in_total_not_ok():
    metric = claim_support_rate(
        [_result(sections=SECTIONS), _result(sections=SECTIONS, status="inconclusive")]
    )

    assert (metric.ok, metric.total) == (1, 2)
    assert metric.score == 0.5


def test_claim_support_rate_excludes_refusals_from_total():
    metric = claim_support_rate(
        [_result(sections=[], question=Q27), _result(sections=[], question=Q27)]
    )

    assert (metric.ok, metric.total) == (0, 0)
    assert metric.score == 0.0


def test_refusal_correctness_expected_refusal_and_refused():
    metric = refusal_correctness([_result(sections=[], question=Q27)], [True])

    assert metric.name == "refusal_correctness"
    assert (metric.ok, metric.total) == (1, 1)
    assert metric.score == 1.0


def test_refusal_correctness_expected_answer_and_answered():
    metric = refusal_correctness([_result(sections=SECTIONS)], [False])

    assert (metric.ok, metric.total) == (1, 1)
    assert metric.score == 1.0


def test_refusal_correctness_expected_refusal_but_answered():
    metric = refusal_correctness([_result(sections=SECTIONS)], [True])

    assert (metric.ok, metric.total) == (0, 1)
    assert metric.score == 0.0


def test_refusal_correctness_expected_answer_but_refused():
    metric = refusal_correctness([_result(sections=[], question=Q27)], [False])

    assert (metric.ok, metric.total) == (0, 1)
    assert metric.score == 0.0


def test_refusal_correctness_mixed_cases_aggregate():
    results = [
        _result(sections=[], question=Q27),
        _result(sections=SECTIONS),
        _result(sections=SECTIONS),
        _result(sections=[], question=Q27),
    ]
    expected = [True, False, True, False]

    metric = refusal_correctness(results, expected)

    assert (metric.ok, metric.total) == (2, 4)
    assert metric.score == 0.5


def test_refusal_correctness_length_mismatch_raises():
    with pytest.raises(ValueError):
        refusal_correctness([_result(sections=SECTIONS)], [True, False])


def test_recall_at_10_hit_counts_as_ok():
    metric = recall_at_10([_turn(["quran:5:6", "bukhari:book-4:row-6"])], [{"quran:5:6"}])

    assert metric.name == "recall_at_10"
    assert (metric.ok, metric.total) == (1, 1)
    assert metric.score == 1.0


def test_recall_at_10_miss_counts_in_total_not_ok():
    metric = recall_at_10([_turn(["quran:4:43"]), _turn(["quran:5:6"])], [{"quran:5:6"}, {"quran:5:6"}])

    assert (metric.ok, metric.total) == (1, 2)
    assert metric.score == 0.5


def test_recall_at_10_empty_expected_is_excluded_from_total():
    metric = recall_at_10([_turn(["quran:5:6"]), _turn([])], [{"quran:5:6"}, set()])

    assert (metric.ok, metric.total) == (1, 1)
    assert metric.score == 1.0


def test_recall_at_10_all_expected_empty_gives_zero_total():
    metric = recall_at_10([_turn(["quran:5:6"])], [set()])

    assert (metric.ok, metric.total) == (0, 0)
    assert metric.score == 0.0


def test_recall_at_10_requires_every_expected_id():
    metric = recall_at_10(
        [_turn(["quran:5:6", "bukhari:book-4:row-6"])],
        [{"quran:5:6", "bukhari:book-4:row-6"}],
    )

    assert (metric.ok, metric.total) == (1, 1)
    assert metric.score == 1.0


def test_recall_at_10_partial_overlap_is_all_or_nothing_miss():
    metric = recall_at_10(
        [_turn(["quran:5:6", "quran:4:43"])],
        [{"quran:5:6", "bukhari:book-4:row-6"}],
    )

    assert (metric.ok, metric.total) == (0, 1)
    assert metric.score == 0.0


def test_recall_at_10_ignores_hits_beyond_rank_10():
    hits = [f"quran:{index}:1" for index in range(1, 11)] + ["quran:5:6"]

    metric = recall_at_10([_turn(hits)], [{"quran:5:6"}])

    assert (metric.ok, metric.total) == (0, 1)
    assert metric.score == 0.0
