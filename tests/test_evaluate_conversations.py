import importlib.util
import json
import sys
from pathlib import Path

import pytest

from app.context.classifier import Classification
from app.context.pipeline import TurnResult
from app.retrieval.retriever import RetrievalHit

ROOT = Path(__file__).resolve().parents[1]

_SPEC = importlib.util.spec_from_file_location(
    "evaluate_conversations", ROOT / "scripts" / "evaluate_conversations.py"
)
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def _load_golden_conversations() -> list[dict]:
    path = ROOT / "evaluation" / "conversations.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _classification() -> Classification:
    return Classification(intent="question", topic=None, subtopic=None, issue=None, source_preference="any")


def _hit(source_id: str) -> RetrievalHit:
    return RetrievalHit(
        rank=1,
        score=0.9,
        source_key="quran_id" if source_id.startswith("quran") else "bukhari",
        source_id=source_id,
        source_type="quran" if source_id.startswith("quran") else "hadith",
        source_name="n",
        reference="r",
        arabic="a",
        indonesian="i",
        english=None,
        metadata={},
        raw_locator={},
    )


def _result(*, kind, follow_up, standalone, evidence_ids, resolved, hit_ids):
    return TurnResult(
        conversation_id="c",
        turn_index=0,
        resolution_kind=kind,
        detected_follow_up=follow_up,
        standalone_question=standalone,
        classification=_classification(),
        evidence_ids=evidence_ids,
        resolved_evidence_ids=resolved,
        hits=[_hit(sid) for sid in hit_ids],
        elapsed_ms=1.0,
    )


def test_golden_set_validates():
    assert _MOD._validate(_load_golden_conversations()) is True


def test_validate_rejects_missing_conversation_field():
    convs = [{"turns": [{"question": "q"}]}]
    assert _MOD._validate(convs) is False


def test_validate_rejects_empty_turns():
    convs = [{"id": "c", "language": "id", "turns": []}]
    assert _MOD._validate(convs) is False


def test_validate_rejects_missing_turn_field():
    convs = [
        {
            "id": "c",
            "language": "id",
            "turns": [{"question": "q", "expected_kind": "first_turn"}],
        }
    ]
    assert _MOD._validate(convs) is False


def test_validate_rejects_bad_kind():
    convs = [
        {
            "id": "c",
            "language": "id",
            "turns": [
                {
                    "question": "q",
                    "expected_kind": "bogus",
                    "expected_follow_up": False,
                    "expected_standalone": None,
                    "expected_evidence_ids": [],
                    "expected_topic": None,
                }
            ],
        }
    ]
    assert _MOD._validate(convs) is False


def test_evaluate_conversation_computes_all_six_metrics(monkeypatch):
    results = [
        _result(kind="first_turn", follow_up=False, standalone=None, evidence_ids=["a", "b"], resolved=[], hit_ids=["a", "b"]),
        _result(kind="anaphoric", follow_up=True, standalone="X apabila Y", evidence_ids=["a"], resolved=[], hit_ids=["a"]),
        _result(kind="context_switch", follow_up=False, standalone=None, evidence_ids=["a"], resolved=[], hit_ids=["a"]),
        _result(kind="evidence_reference", follow_up=True, standalone=None, evidence_ids=["a"], resolved=["a"], hit_ids=["a"]),
        _result(kind="standalone", follow_up=False, standalone=None, evidence_ids=["b"], resolved=[], hit_ids=["b"]),
    ]

    class _FakePipeline:
        def ask(self, conversation_id, question):
            return results.pop(0)

    available = {"a", "b"}

    def _fake_fetch(client, *, collection, source_id):
        return _hit(source_id) if source_id in available else None

    monkeypatch.setattr(_MOD, "fetch_by_source_id", _fake_fetch)
    conv = {
        "id": "c",
        "language": "id",
        "turns": [
            {"question": "q0", "expected_kind": "first_turn", "expected_follow_up": False, "expected_standalone": None, "expected_evidence_ids": ["a"], "expected_topic": None},
            {"question": "q1", "expected_kind": "anaphoric", "expected_follow_up": True, "expected_standalone": "X apabila Y", "expected_evidence_ids": ["a"], "expected_topic": None},
            {"question": "q2", "expected_kind": "context_switch", "expected_follow_up": False, "expected_standalone": None, "expected_evidence_ids": ["a"], "expected_topic": None},
            {"question": "q3", "expected_kind": "evidence_reference", "expected_follow_up": True, "expected_standalone": None, "expected_evidence_ids": ["a"], "expected_topic": None},
            {"question": "q4", "expected_kind": "standalone", "expected_follow_up": False, "expected_standalone": None, "expected_evidence_ids": ["b"], "expected_topic": None},
        ],
    }
    counts, rows = _MOD.evaluate_conversation(_FakePipeline(), conv, None, "collection")
    assert counts["follow_up_detection_accuracy_ok"] == 5
    assert counts["follow_up_detection_accuracy_total"] == 5
    assert counts["standalone_question_correctness_ok"] == 1
    assert counts["standalone_question_correctness_total"] == 1
    assert counts["context_switch_accuracy_ok"] == 2
    assert counts["context_switch_accuracy_total"] == 2
    assert counts["evidence_reference_resolution_accuracy_ok"] == 1
    assert counts["evidence_reference_resolution_accuracy_total"] == 1
    assert counts["recall_at_10_after_resolution_ok"] == 4
    assert counts["recall_at_10_after_resolution_total"] == 4
    assert counts["citation_correctness_per_turn_ok"] == 6
    assert counts["citation_correctness_per_turn_total"] == 6
    assert len(rows) == 5
    assert rows[3]["actual_kind"] == "evidence_reference"
    assert rows[3]["citation_ok"] == "1/1"


def test_evaluate_conversation_counts_failures(monkeypatch):
    results = [
        _result(kind="first_turn", follow_up=False, standalone=None, evidence_ids=["b"], resolved=[], hit_ids=["b"]),
        _result(kind="anaphoric", follow_up=False, standalone="salah", evidence_ids=["b"], resolved=[], hit_ids=["b"]),
        _result(kind="evidence_reference", follow_up=True, standalone=None, evidence_ids=[], resolved=["a"], hit_ids=[]),
    ]

    class _FakePipeline:
        def ask(self, conversation_id, question):
            return results.pop(0)

    def _fake_fetch(client, *, collection, source_id):
        return None

    monkeypatch.setattr(_MOD, "fetch_by_source_id", _fake_fetch)
    conv = {
        "id": "c",
        "language": "id",
        "turns": [
            {"question": "q0", "expected_kind": "first_turn", "expected_follow_up": False, "expected_standalone": None, "expected_evidence_ids": ["a"], "expected_topic": None},
            {"question": "q1", "expected_kind": "anaphoric", "expected_follow_up": True, "expected_standalone": "benar", "expected_evidence_ids": ["a"], "expected_topic": None},
            {"question": "q2", "expected_kind": "evidence_reference", "expected_follow_up": True, "expected_standalone": None, "expected_evidence_ids": ["b"], "expected_topic": None},
        ],
    }
    counts, rows = _MOD.evaluate_conversation(_FakePipeline(), conv, None, "collection")
    assert counts["follow_up_detection_accuracy_ok"] == 2
    assert counts["standalone_question_correctness_ok"] == 0
    assert counts["standalone_question_correctness_total"] == 1
    assert counts["recall_at_10_after_resolution_ok"] == 0
    assert counts["recall_at_10_after_resolution_total"] == 2
    assert counts["evidence_reference_resolution_accuracy_ok"] == 0
    assert counts["evidence_reference_resolution_accuracy_total"] == 1
    assert counts["citation_correctness_per_turn_ok"] == 0
    assert counts["citation_correctness_per_turn_total"] == 3


def test_main_help_exits_zero(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["evaluate_conversations.py", "--help"])
    with pytest.raises(SystemExit) as excinfo:
        _MOD.main()
    assert excinfo.value.code == 0
