import pytest

from app.rag.answer import StructuredAnswer, AnswerSection
from app.rag.evidence import Evidence
from app.rag.pipeline import AnswerResult
from app.rag.verifier import VerificationReport
from app.retrieval.retriever import RetrievalHit
from app.context.pipeline import TurnResult
from app.context.classifier import Classification
from app.evaluation.answer_metrics import (
    is_refusal,
    citation_correctness,
    claim_support_rate,
    refusal_correctness,
    recall_at_10,
)


def _evidence(evidence_id="EV-001", source_id="quran:5:6"):
    return Evidence(
        evidence_id=evidence_id, source_id=source_id, source_type="quran",
        source_name="Al-Quran", reference="QS. Al-Ma'idah [5]:6",
        arabic="a", indonesian="i", english=None, score=0.9, raw_locator={},
    )


def _answer_result(*, refusal=False, status="passed", violations=None, conv="c"):
    if refusal:
        return AnswerResult(
            conversation_id=conv, question="q", language="id",
            answer=StructuredAnswer(summary="", sections=[], conclusion=""),
            evidences=[], confidence="low",
            limitations=["Tidak ditemukan dalil yang relevan pada basis data saat ini."],
            verification=VerificationReport(status="passed", citation_violations=[], unsupported_claims=[]),
        )
    answer = StructuredAnswer(
        summary="S",
        sections=[AnswerSection(text="T", evidence_ids=["EV-001"])],
        conclusion="C",
    )
    return AnswerResult(
        conversation_id=conv, question="q", language="id",
        answer=answer, evidences=[_evidence()], confidence="high",
        limitations=[],
        verification=VerificationReport(
            status=status, citation_violations=violations or [], unsupported_claims=[],
        ),
    )


def _turn(hit_ids, *, conv="c", kind="first_turn"):
    hits = [
        RetrievalHit(rank=i + 1, score=0.9, source_key="quran_id", source_id=sid,
                     source_type="quran", source_name="n", reference="r",
                     arabic="a", indonesian="i", english=None, metadata={}, raw_locator={})
        for i, sid in enumerate(hit_ids)
    ]
    return TurnResult(
        conversation_id=conv, turn_index=0, resolution_kind=kind,
        detected_follow_up=False, standalone_question=None,
        classification=Classification(intent="question", topic=None, subtopic=None, issue=None, source_preference="any"),
        evidence_ids=hit_ids, resolved_evidence_ids=[], hits=hits, elapsed_ms=1.0,
    )


def test_is_refusal_true():
    assert is_refusal(_answer_result(refusal=True)) is True


def test_is_refusal_false_for_real_answer():
    assert is_refusal(_answer_result()) is False


def test_citation_correctness_filters_refusals():
    results = [
        _answer_result(refusal=True),
        _answer_result(),  # clean
        _answer_result(status="passed", violations=["section 1: unknown evidence_id"]),
    ]
    assert citation_correctness(results) == 0.5  # only the 2 non-refusals count


def test_claim_support_rate_inconclusive_not_passed():
    results = [_answer_result(status="passed"), _answer_result(status="inconclusive"), _answer_result(refusal=True)]
    assert claim_support_rate(results) == 0.5


def test_claim_support_rate_empty_returns_zero():
    assert claim_support_rate([_answer_result(refusal=True)]) == 0.0


def test_refusal_correctness_matches_all_four_cases():
    results = [_answer_result(refusal=True), _answer_result(refusal=True), _answer_result(), _answer_result()]
    expected = [True, True, False, False]
    assert refusal_correctness(results, expected) == 1.0
    assert refusal_correctness(results, [True, False, False, True]) == 0.5


def test_refusal_correctness_rejects_length_mismatch():
    results = [_answer_result(refusal=True), _answer_result()]
    with pytest.raises(ValueError, match="expected_refusal length must match results"):
        refusal_correctness(results, [True])


def test_recall_at_10_ignores_empty_expected():
    turns = [_turn(["quran:5:6", "quran:2:183"]), _turn([])]
    expected = [{"quran:5:6"}, set()]
    assert recall_at_10(turns, expected) == 1.0


def test_recall_at_10_misses_count_as_failures():
    turns = [_turn(["quran:5:6"]), _turn(["quran:9:60"])]
    expected = [{"quran:2:183"}, {"quran:9:60"}]
    assert recall_at_10(turns, expected) == 0.5
