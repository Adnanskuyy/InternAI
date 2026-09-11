import json

import pytest

from app.context.state import ConversationState, JsonConversationStore, TurnRecord


def _turn(index=1):
    return TurnRecord(
        turn_index=index,
        question="Bagaimana hukum air sedikit terkena najis?",
        standalone_question=None,
        resolution_kind="first_turn",
        reference_type=None,
        evidence_ids=["bukhari:book-4:row-6"],
        topic="thaharah",
        issue="water_impurity",
        sources=["quran", "bukhari"],
    )


def _state(conversation_id="conv-1"):
    return ConversationState(
        conversation_id=conversation_id,
        active_topic="thaharah",
        active_issue="water_impurity",
        active_sources=["quran", "bukhari"],
        last_evidence_ids=["bukhari:book-4:row-6"],
        turns=[_turn()],
    )


def test_round_trip_state(tmp_path):
    store = JsonConversationStore(tmp_path)
    store.save(_state())
    loaded = store.load("conv-1")
    assert loaded == _state()
    assert loaded.last_turn.turn_index == 1


def test_load_missing_returns_none(tmp_path):
    assert JsonConversationStore(tmp_path).load("nope") is None


def test_persisted_json_has_no_answer_field(tmp_path):
    store = JsonConversationStore(tmp_path)
    store.save(_state())
    raw = json.loads((tmp_path / "conv-1.json").read_text(encoding="utf-8"))
    assert set(raw) == {
        "version",
        "conversation_id",
        "active_topic",
        "active_issue",
        "active_sources",
        "last_evidence_ids",
        "turns",
    }
    assert set(raw["turns"][0]) == {
        "turn_index",
        "question",
        "standalone_question",
        "resolution_kind",
        "reference_type",
        "evidence_ids",
        "topic",
        "issue",
        "sources",
    }


def test_delete_and_list_conversations(tmp_path):
    store = JsonConversationStore(tmp_path)
    store.save(_state("conv-1"))
    store.save(_state("conv-2"))
    assert store.list_conversations() == ["conv-1", "conv-2"]
    store.delete("conv-1")
    assert store.load("conv-1") is None
    assert store.list_conversations() == ["conv-2"]
    store.delete("conv-1")  # idempotent


def test_rejects_unsafe_conversation_ids(tmp_path):
    store = JsonConversationStore(tmp_path)
    for bad in ("", "a/b", "a\\b", "..", "../etc"):
        with pytest.raises(ValueError):
            store.load(bad)
