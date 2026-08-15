import json

import pytest

from app.context.state import (
    ConversationState,
    JsonConversationStore,
    TurnRecord,
)


def test_turn_record_has_no_answer_text_field():
    record = TurnRecord(
        turn_index=0, raw_question="q", language="id", detected_follow_up=False
    )
    assert "answer" not in record.model_fields
    assert "answer_text" not in record.model_fields
    assert record.evidence_ids == []


def test_json_store_round_trip(tmp_path):
    store = JsonConversationStore(tmp_path)
    state = ConversationState(
        conversation_id="conv-01",
        active_topic="thaharah",
        active_issue="water_impurity",
        active_sources=["quran_id", "bukhari"],
        last_evidence_ids=["quran:5:6", "bukhari:book-4:row-6"],
    )
    state.turns.append(
        TurnRecord(
            turn_index=0,
            raw_question="Bagaimana tata cara berwudhu?",
            language="id",
            detected_follow_up=False,
            evidence_ids=["quran:5:6"],
        )
    )
    store.save(state)
    loaded = store.load("conv-01")
    assert loaded.conversation_id == "conv-01"
    assert loaded.active_topic == "thaharah"
    assert loaded.active_issue == "water_impurity"
    assert loaded.active_sources == ["quran_id", "bukhari"]
    assert loaded.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]
    assert loaded.turns == state.turns


def test_json_store_pretty_printed(tmp_path):
    store = JsonConversationStore(tmp_path)
    store.save(ConversationState(conversation_id="conv-x"))
    text = (tmp_path / "conv-x.json").read_text(encoding="utf-8")
    assert json.loads(text)["conversation_id"] == "conv-x"
    assert '  "conversation_id"' in text


def test_json_store_load_missing_returns_none(tmp_path):
    assert JsonConversationStore(tmp_path).load("nope") is None


def test_json_store_rejects_unsafe_ids(tmp_path):
    store = JsonConversationStore(tmp_path)
    with pytest.raises(ValueError):
        store.save(ConversationState(conversation_id="../etc/passwd"))


def test_atomic_save_leaves_no_tmp_files(tmp_path):
    store = JsonConversationStore(tmp_path)
    store.save(ConversationState(conversation_id="c"))
    assert list(tmp_path.glob("*.tmp")) == []


def test_delete_removes_file(tmp_path):
    store = JsonConversationStore(tmp_path)
    store.save(ConversationState(conversation_id="c"))
    store.delete("c")
    assert store.load("c") is None


def test_list_conversations_sorted(tmp_path):
    store = JsonConversationStore(tmp_path)
    for cid in ("conv-02", "conv-01"):
        store.save(ConversationState(conversation_id=cid))
    assert store.list_conversations() == ["conv-01", "conv-02"]
