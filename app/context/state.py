from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

STATE_VERSION = 1
DEFAULT_STORE_DIR = "data/conversations"


@dataclass
class TurnRecord:
    turn_index: int
    question: str
    standalone_question: str | None
    resolution_kind: str
    reference_type: str | None
    evidence_ids: list[str] = field(default_factory=list)
    topic: str | None = None
    issue: str | None = None
    sources: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "TurnRecord":
        return cls(**data)


@dataclass
class ConversationState:
    conversation_id: str
    version: int = STATE_VERSION
    active_topic: str | None = None
    active_issue: str | None = None
    active_sources: list[str] = field(default_factory=list)
    last_evidence_ids: list[str] = field(default_factory=list)
    turns: list[TurnRecord] = field(default_factory=list)

    @property
    def last_turn(self) -> TurnRecord | None:
        return self.turns[-1] if self.turns else None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ConversationState":
        turns = [TurnRecord.from_dict(turn) for turn in data.get("turns", [])]
        return cls(
            conversation_id=data["conversation_id"],
            version=data.get("version", STATE_VERSION),
            active_topic=data.get("active_topic"),
            active_issue=data.get("active_issue"),
            active_sources=list(data.get("active_sources", [])),
            last_evidence_ids=list(data.get("last_evidence_ids", [])),
            turns=turns,
        )


class ConversationStore(Protocol):
    def load(self, conversation_id: str) -> ConversationState | None: ...
    def save(self, state: ConversationState) -> None: ...
    def delete(self, conversation_id: str) -> None: ...
    def list_conversations(self) -> list[str]: ...


class JsonConversationStore:
    def __init__(self, root: str | Path = DEFAULT_STORE_DIR) -> None:
        self._root = Path(root)

    def _path(self, conversation_id: str) -> Path:
        if (
            not conversation_id
            or "/" in conversation_id
            or "\\" in conversation_id
            or ".." in conversation_id
        ):
            raise ValueError(f"unsafe conversation_id: {conversation_id!r}")
        return self._root / f"{conversation_id}.json"

    def load(self, conversation_id: str) -> ConversationState | None:
        path = self._path(conversation_id)
        if not path.exists():
            return None
        return ConversationState.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def save(self, state: ConversationState) -> None:
        path = self._path(state.conversation_id)
        self._root.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(state.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, path)

    def delete(self, conversation_id: str) -> None:
        self._path(conversation_id).unlink(missing_ok=True)

    def list_conversations(self) -> list[str]:
        if not self._root.exists():
            return []
        return sorted(path.stem for path in self._root.glob("*.json"))
