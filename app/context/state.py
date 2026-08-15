import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field

_CONVERSATION_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class TurnRecord(BaseModel):
    turn_index: int
    raw_question: str
    language: str
    classification: dict | None = None
    detected_follow_up: bool
    standalone_question: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)


class ConversationState(BaseModel):
    conversation_id: str
    active_topic: str | None = None
    active_issue: str | None = None
    active_sources: list[str] = Field(default_factory=list)
    last_evidence_ids: list[str] = Field(default_factory=list)
    turns: list[TurnRecord] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationStore(Protocol):
    def load(self, conversation_id: str) -> ConversationState | None: ...

    def save(self, state: ConversationState) -> None: ...

    def list_conversations(self) -> list[str]: ...

    def delete(self, conversation_id: str) -> None: ...


class JsonConversationStore:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, conversation_id: str) -> Path:
        if not _CONVERSATION_ID_RE.match(conversation_id):
            raise ValueError(f"unsafe conversation_id: {conversation_id!r}")
        return self.root / f"{conversation_id}.json"

    def load(self, conversation_id: str) -> ConversationState | None:
        path = self._path(conversation_id)
        if not path.exists():
            return None
        return ConversationState.model_validate_json(path.read_text(encoding="utf-8"))

    def save(self, state: ConversationState) -> None:
        path = self._path(state.conversation_id)
        state.updated_at = datetime.now(timezone.utc)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def list_conversations(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.json"))

    def delete(self, conversation_id: str) -> None:
        path = self._path(conversation_id)
        if path.exists():
            path.unlink()
