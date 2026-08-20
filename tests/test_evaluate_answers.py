import importlib.util
import json
import sys
from pathlib import Path

import pytest

from app.context.classifier import Classification
from app.context.pipeline import TurnResult
from app.rag.answer import StructuredAnswer
from app.rag.evidence import Evidence
from app.rag.pipeline import AnswerResult
from app.rag.verifier import VerificationReport
from app.retrieval.retriever import RetrievalHit

ROOT = Path(__file__).resolve().parents[1]

_SPEC = importlib.util.spec_from_file_location(
    "evaluate_answers", ROOT / "scripts" / "evaluate_answers.py"
)
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def _answer_result(*, refusal=False, status="passed"):
    if refusal:
        return AnswerResult(
            conversation_id="c", question="q", language="id",
            answer=StructuredAnswer(summary="", sections=[], conclusion=""),
            evidences=[], confidence="low", limitations=["x"],
            verification=VerificationReport(status="passed", citation_violations=[], unsupported_claims=[]),
        )
    return AnswerResult(
        conversation_id="c", question="q", language="id",
        answer=StructuredAnswer(summary="S", sections=[], conclusion="C"),
        evidences=[Evidence(evidence_id="EV-001", source_id="quran:5:6", source_type="quran",
                            source_name="n", reference="r", arabic="a", indonesian="i",
                            english=None, score=0.9, raw_locator={})],
        confidence="high", limitations=[],
        verification=VerificationReport(status=status, citation_violations=[], unsupported_claims=[]),
    )


def _turn(*, hit_ids, answer=None, kind="first_turn"):
    hits = [
        RetrievalHit(rank=i + 1, score=0.9, source_key="quran_id", source_id=sid,
                     source_type="quran", source_name="n", reference="r", arabic="a",
                     indonesian="i", english=None, metadata={}, raw_locator={})
        for i, sid in enumerate(hit_ids)
    ]
    return TurnResult(
        conversation_id="c", turn_index=0, resolution_kind=kind,
        detected_follow_up=False, standalone_question=None,
        classification=Classification(intent="question", topic=None, subtopic=None, issue=None, source_preference="any"),
        evidence_ids=hit_ids, resolved_evidence_ids=[], hits=hits, elapsed_ms=1.0,
        answer=answer,
    )


def test_question_set_metrics(monkeypatch):
    questions = [
        {"id": "Q01", "language": "id", "question": "q1", "expected": ["quran:5:6"], "grades": {}, "expected_refusal": False},
        {"id": "Q26", "language": "id", "question": "q2", "expected": [], "grades": {}, "expected_refusal": True},
    ]
    turns = [
        _turn(hit_ids=["quran:5:6"], answer=_answer_result()),
        _turn(hit_ids=["quran:5:6"], answer=_answer_result(refusal=True)),
    ]
    seen_ids = []

    class _FakePipeline:
        def ask(self, conversation_id, question):
            seen_ids.append(conversation_id)
            return turns.pop(0)

    class _FakeStore:
        def delete(self, conversation_id):
            pass

    col = _MOD._Collected()
    pipeline = _FakePipeline()
    store = _FakeStore()
    for q in questions:
        _MOD._run_question(pipeline, store, q, col)
    summary = _MOD._summarize(col)
    assert seen_ids == ["eval-q-Q01", "eval-q-Q26"]
    assert len(col.rows) == 2
    assert summary["citation_correctness"].score == 1.0
    assert summary["claim_support_rate"].score == 1.0
    assert summary["refusal_correctness"].score == 1.0
    assert summary["recall_at_10"].score == 1.0
    assert summary["recall_at_10"].total == 1  # refusal entry excluded


def test_conversation_set_metrics(monkeypatch):
    convs = [
        {
            "id": "c1", "language": "id",
            "turns": [
                {"question": "q1", "expected_kind": "first_turn", "expected_follow_up": False,
                 "expected_standalone": None, "expected_evidence_ids": ["quran:5:6"], "expected_topic": None},
                {"question": "q2", "expected_kind": "evidence_reference", "expected_follow_up": True,
                 "expected_standalone": None, "expected_evidence_ids": ["quran:5:6"], "expected_topic": None},
            ],
        }
    ]
    turns = [
        _turn(hit_ids=["quran:5:6"], answer=_answer_result()),
        _turn(hit_ids=["quran:5:6"], answer=_answer_result(), kind="evidence_reference"),
    ]

    class _FakePipeline:
        def ask(self, conversation_id, question):
            return turns.pop(0)

    class _FakeStore:
        def delete(self, conversation_id):
            pass

    col = _MOD._Collected()
    pipeline = _FakePipeline()
    store = _FakeStore()
    for i, t in enumerate(convs[0]["turns"]):
        _MOD._run_turn(pipeline, store, convs[0], i, t, col)
    summary = _MOD._summarize(col)
    assert len(col.rows) == 2
    assert summary["recall_at_10"].total == 1  # evidence_reference excluded
    assert summary["citation_correctness"].score == 1.0


def test_check_gates():
    from app.evaluation.answer_metrics import MetricResult
    summary = {
        "citation_correctness": MetricResult("citation_correctness", 0.96, 24, 25),
        "claim_support_rate": MetricResult("claim_support_rate", 0.70, 14, 20),
        "refusal_correctness": MetricResult("refusal_correctness", 1.0, 5, 5),
        "recall_at_10": MetricResult("recall_at_10", 0.30, 6, 20),
    }
    gates = {"citation_correctness": 0.95, "claim_support_rate": 0.75,
             "refusal_correctness": 0.90, "recall_at_10": 0.25}
    breaches = _MOD.check_gates(summary, gates)
    assert len(breaches) == 1
    assert "claim_support_rate" in breaches[0]


def test_validate_golden_sets():
    questions = json.loads((ROOT / "evaluation" / "questions.json").read_text(encoding="utf-8"))
    convs = json.loads((ROOT / "evaluation" / "conversations.json").read_text(encoding="utf-8"))
    assert _MOD._validate_questions(questions) is True
    assert _MOD._validate_conversations(convs) is True


def test_main_help_exits_zero(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["evaluate_answers.py", "--help"])
    with pytest.raises(SystemExit) as excinfo:
        _MOD.main()
    assert excinfo.value.code == 0


def test_write_artifacts_records_claim_verify_mode(tmp_path, monkeypatch):
    from app.evaluation.answer_metrics import MetricResult
    monkeypatch.setattr(_MOD, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(_MOD, "CLAIM_VERIFY_MODE", "skipped")
    rows = [_MOD._row("Q01", _turn(hit_ids=["quran:5:6"], answer=_answer_result()), "id",
                      expected_refusal=False, expected_ids=["quran:5:6"], recall_eligible=True)]
    summary = {
        "citation_correctness": MetricResult("citation_correctness", 1.0, 1, 1),
        "claim_support_rate": MetricResult("claim_support_rate", 1.0, 1, 1),
        "refusal_correctness": MetricResult("refusal_correctness", 1.0, 1, 1),
        "recall_at_10": MetricResult("recall_at_10", 1.0, 1, 1),
    }
    _, summary_path = _MOD._write_artifacts(rows, summary)
    content = summary_path.read_text(encoding="utf-8-sig")
    assert "mode,claim_verify,skipped" in content.replace("\ufeff", "")
