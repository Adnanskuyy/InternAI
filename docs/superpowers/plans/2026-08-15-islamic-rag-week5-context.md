# Week 5 Multi-Turn Context Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the pedoman Week 5 deliverables (conversation state, follow-up resolver, standalone question generator) plus the §16.1 intent/topic classifier backfill, and evaluate them with the six §28 metrics on a ~12-conversation golden set.

**Architecture:** A thin orchestrator — `ConversationPipeline` in `app/context/pipeline.py` — coordinates: load state → classify (§16.1 lexicon) → resolve (follow-up detection + evidence reference) → rewrite (rule templates) → call the untouched `HybridRetriever.search()` (or direct point re-fetch for evidence-reference turns) → attach evidence IDs → update and persist state. Everything deterministic; `Rewriter` is a protocol so an LLM implementation can drop in later.

**Tech Stack:** Python 3.12, pydantic v2, qdrant-client, pytest (existing deps only — no new dependencies this week).

## Global Constraints

- Python >= 3.12; `uv run` is the command runner (see pyproject.toml).
- No LLM-generated religious text anywhere; everything deterministic.
- State persistence rule (spec §16.3): state files contain IDs and user-authored text only — no generated answer text field may exist on `TurnRecord`/`ConversationState`.
- Deterministic rules: first match by declared table/dict order wins; this ordering is tested explicitly.
- Test command: `uv run pytest -m "not slow"` from the project root; must stay green after every task.
- Qdrant-dependent tests self-skip when the daemon is down (copy the `_qdrant_or_skip()` pattern from `tests/test_hybrid.py:170-179`).
- Source ID formats: quran = `quran:{surah_id}:{verse_id}`; bukhari = `bukhari:book-{book_file_no}:row-{row_no}` (1-based row).
- `data/conversations/` must be gitignored (add to `.gitignore`).
- `HybridRetriever` and its `search()` behavior are NOT modified (week 4 comparability).
- Commits follow repo style: `feat: ...` / `docs: ...` / `chore: ...`.
- Golden-set `expected_evidence_ids` must exist in the index; `evaluate_conversations.py` exits 1 on missing IDs.

---

## File Structure

| File | Responsibility |
|---|---|
| `app/context/__init__.py` | Package marker (empty) |
| `app/context/state.py` | `TurnRecord`, `ConversationState`, `ConversationStore` protocol, `JsonConversationStore` |
| `app/context/classifier.py` | `Classification`, `LexiconClassifier`, `TOPICS`, `SUBTOPICS`, `TOPIC_EN_LABELS` |
| `app/context/resolver.py` | `EvidenceReference`, `ResolutionOutcome`, `ContextResolver` |
| `app/context/rewriter.py` | `RewriteResult`, `Rewriter` protocol, `normalize_standalone`, `RuleBasedRewriter` |
| `app/context/pipeline.py` | `TurnResult`, `ConversationPipeline` |
| `app/retrieval/retriever.py` | MODIFY: add module-level `fetch_by_source_id` (spec §24 re-fetch path) |
| `.gitignore` | MODIFY: add `data/conversations/` |
| `evaluation/conversations.json` | CREATE: 12 multi-turn golden conversations |
| `scripts/evaluate_conversations.py` | CREATE: eval CLI producing the six §28 metrics + CSV artifacts + report |
| `tests/test_state.py`, `test_classifier.py`, `test_resolver.py`, `test_rewriter.py`, `test_retriever_fetch.py`, `test_pipeline.py` | CREATE: unit tests per module |

---

### Task 1: Conversation state + JSON store (`app/context/state.py`)

**Files:**
- Create: `app/context/__init__.py`
- Create: `app/context/state.py`
- Modify: `.gitignore` (append `data/conversations/` after the existing `.worktrees/` line)
- Test: `tests/test_state.py`

**Interfaces:**
- Consumes: pydantic `BaseModel`/`Field` (existing dep).
- Produces (used by Tasks 3, 4, 6, 8):
  - `class TurnRecord(BaseModel)`: fields `turn_index: int`, `raw_question: str`, `language: str`, `classification: dict | None = None`, `detected_follow_up: bool`, `standalone_question: str | None = None`, `evidence_ids: list[str] = []` (default via `Field(default_factory=list)`)
  - `class ConversationState(BaseModel)`: fields `conversation_id: str`, `active_topic: str | None = None`, `active_issue: str | None = None`, `active_sources: list[str] = []`, `last_evidence_ids: list[str] = []`, `turns: list[TurnRecord] = []`, `created_at: datetime`, `updated_at: datetime` (both default to `datetime.now(timezone.utc)`)
  - `class ConversationStore(Protocol)`: `load(self, conversation_id: str) -> ConversationState | None`, `save(self, state: ConversationState) -> None`, `list_conversations(self) -> list[str]`, `delete(self, conversation_id: str) -> None`
  - `class JsonConversationStore`: `__init__(self, root: Path)` (auto-creates dir); `load`, `save` (atomic: tmp + `os.replace`, pretty-printed `model_dump_json(indent=2)`); `list_conversations` (sorted stems of `*.json`); `delete`; raises `ValueError` for conversation_ids not matching `^[A-Za-z0-9_-]+$`

- [ ] **Step 1: Write the failing tests** — `tests/test_state.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_state.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.context'`

- [ ] **Step 3: Write the implementation** — `app/context/__init__.py` (empty file) and `app/context/state.py`:

```python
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
```

- [ ] **Step 4: Add the gitignore entry** — in `.gitignore`, append a new line `data/conversations/` after the `.worktrees/` line.

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_state.py -v`
Expected: 8 PASS

- [ ] **Step 6: Commit**

```bash
git add app/context/__init__.py app/context/state.py tests/test_state.py .gitignore
git commit -m "feat: conversation state model and JSON file store"
```

---

### Task 2: §16.1 intent & topic classifier (`app/context/classifier.py`)

**Files:**
- Create: `app/context/classifier.py`
- Test: `tests/test_classifier.py`

**Interfaces:**
- Consumes: nothing outside stdlib + pydantic.
- Produces (used by Tasks 3, 4, 6, 8):
  - `class Classification(BaseModel)`: fields `intent: str` (one of `fiqh_question | evidence_lookup | context_switch | general_question`), `topic: str | None`, `subtopic: str | None`, `issue: str | None`, `source_preference: str` (one of `quran | hadith | any`)
  - `class LexiconClassifier`: `detect_language(self, question: str) -> str` (returns `ar` if Arabic script present; else counts ID vs EN stopword token hits, tie → `id`); `classify(self, question: str, *, language: str | None = None, previous_topic: str | None = None) -> Classification`
  - `TOPICS: dict[str, dict[str, str]]`, `SUBTOPICS: dict[str, dict[str, str]]`, `TOPIC_EN_LABELS: dict[str, str]` module constants

**Matching rules (deterministic, tested for order):**
- Latin keyword match = regex `(?:^|\W){escaped}(?:$|\W)` with `re.IGNORECASE` (token boundary; no substring hits, so `riba` never matches `ribanya`).
- Arabic keyword match = plain substring (Arabic morphology attaches particles; e.g. `وضوء` matches `الوضوء`).
- Topic = first hit iterating `TOPICS` in declared order; subtopic = first hit within that topic's `SUBTOPICS`; `issue = subtopic or topic`.
- `source_preference`: `quran` cues `ayat|al-qur'an|alquran|quran|q.s|surat|surah|verse|آية|قرآن`; `hadith` cues `hadis|hadits|hadith|h.r|bukhari|muslim|حديث|سنة`; else `any`.
- `intent`: `evidence_lookup` cues first (`hadis yang tadi|hadits yang tadi|ayat yang tadi|hadis tadi|ayat tadi|the hadith you mentioned|الحديث السابق|الآية السابقة`); then `context_switch` when `previous_topic` is not None, topic detected, and `topic != previous_topic`; then `fiqh_question` when topic detected; else `general_question`.

- [ ] **Step 1: Write the failing tests** — `tests/test_classifier.py`:

```python
from app.context.classifier import LexiconClassifier


def _classifier() -> LexiconClassifier:
    return LexiconClassifier()


def test_detect_language_arabic_script():
    assert _classifier().detect_language("ما هي صفة الوضوء الصحيح؟") == "ar"


def test_detect_language_id_vs_en():
    assert _classifier().detect_language("Bagaimana hukum air sedikit terkena najis?") == "id"
    assert _classifier().detect_language("What is the ruling on water impurity?") == "en"


def test_classify_topic_subtopic_issue():
    c = _classifier().classify("Bagaimana hukum air sedikit terkena najis?")
    assert c.topic == "thaharah"
    assert c.subtopic == "water_impurity"
    assert c.issue == "water_impurity"
    assert c.intent == "fiqh_question"


def test_classify_english_topic():
    c = _classifier().classify("What is the ruling on riba in Islam?", language="en")
    assert c.topic == "muamalah"


def test_classify_arabic_topic():
    c = _classifier().classify("ما هي صفة الوضوء الصحيح؟")
    assert c.topic == "thaharah"


def test_source_preference():
    cl = _classifier()
    assert cl.classify("Apa bunyi ayat tentang wudhu?").source_preference == "quran"
    assert cl.classify("Hadis tentang wudhu apa saja?").source_preference == "hadith"
    assert cl.classify("Bagaimana tata cara wudhu?").source_preference == "any"


def test_intent_context_switch():
    c = _classifier().classify("Bagaimana hukum riba dalam Islam?", previous_topic="zakat")
    assert c.intent == "context_switch"


def test_intent_same_topic_not_switch():
    c = _classifier().classify("Apa saja rukun-rukun haji?", previous_topic="haji")
    assert c.intent == "fiqh_question"


def test_intent_evidence_lookup():
    c = _classifier().classify("Hadis yang tadi maksudnya apa?")
    assert c.intent == "evidence_lookup"


def test_intent_general_question_fallback():
    c = _classifier().classify("Terima kasih atas bantuannya")
    assert c.intent == "general_question"
    assert c.topic is None


def test_word_boundary_no_partial_token_match():
    assert _classifier().classify("Kalau ribanya sudah berjalan lama?").topic is None


def test_first_match_determinism():
    cl = _classifier()
    q = "Bagaimana tata cara shalat?"
    assert [cl.classify(q).topic for _ in range(3)] == ["shalat"] * 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_classifier.py -v`
Expected: FAIL with `ImportError` (module missing)

- [ ] **Step 3: Write the implementation** — `app/context/classifier.py`:

```python
import re

from pydantic import BaseModel

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

_ID_STOPWORDS = (
    "apa", "apakah", "bagaimana", "hukum", "kalau", "tidak", "yang",
    "berapa", "siapa", "kapan", "mengapa", "dengan", "tata", "cara",
    "dan", "atau", "itu", "dari",
)
_EN_STOPWORDS = (
    "what", "how", "why", "when", "who", "if", "the", "about", "is",
    "does", "ruling", "please", "and", "or", "mean", "that", "of",
)

TOPICS: dict[str, dict[str, str]] = {
    "thaharah": {
        "id": "terkena najis|air kena najis|air sedikit|berwudhu|wudhu|tayamum|najis|hadas|bersuci|air",
        "en": "purification|purity|ablution|impurity|wudu",
        "ar": "طهارة|وضوء|نجس|نجاسة|تيمم",
    },
    "shalat": {
        "id": "tata cara shalat|meninggalkan shalat|rakaat|shalat|sholat|salat|sujud",
        "en": "prayer|salat|salah|praying|prayers",
        "ar": "صلاة|ركعة|سجود",
    },
    "puasa": {
        "id": "membatalkan puasa|berbuka|sahur|ramadhan|puasa",
        "en": "fasting|fast|ramadan",
        "ar": "صيام|صوم|رمضان",
    },
    "zakat": {
        "id": "zakat fitrah|menerima zakat|berhak menerima|menerimanya|nisab|zakat",
        "en": "zakat|almsgiving|charity",
        "ar": "زكاة",
    },
    "haji": {
        "id": "rukun-rukun haji|ibadah haji|umrah|ihram|haji",
        "en": "hajj|pilgrimage|umrah",
        "ar": "حج|عمرة",
    },
    "tauhid": {
        "id": "berbuat syirik|bertaubat|taubat|syirik|tauhid|iman|akidah",
        "en": "tawhid|monotheism|shirk|faith|repent",
        "ar": "توحيد|شرك|إيمان|توبة",
    },
    "muamalah": {
        "id": "jual beli|perdagangan|hutang|riba|muamalah",
        "en": "riba|usury|trade|transaction",
        "ar": "ربا|بيع",
    },
    "adab": {
        "id": "berbakti kepada|kedua orang tua|orang tua|akhlak|adab|doa",
        "en": "manners|parents|ethics|supplication|dua",
        "ar": "أدب|دعاء|والدين",
    },
}

SUBTOPICS: dict[str, dict[str, str]] = {
    "thaharah": {
        "water_impurity": "terkena najis|air kena najis|air sedikit|najis",
        "wudhu": "berwudhu|wudhu",
        "tayamum": "tayamum",
    },
    "shalat": {
        "tata_cara_shalat": "tata cara shalat",
        "meninggalkan_shalat": "meninggalkan shalat",
    },
    "puasa": {"pembatal_puasa": "membatalkan puasa"},
    "zakat": {
        "mustahik_zakat": "menerima zakat|berhak menerima|menerimanya",
        "zakat_fitrah": "fitrah",
    },
    "haji": {
        "rukun_haji": "rukun",
        "wajib_haji": "wajib",
    },
    "tauhid": {
        "syirik": "syirik",
        "taubat": "bertaubat|taubat",
    },
    "muamalah": {"riba": "riba"},
    "adab": {"birrul_walidain": "berbakti kepada|kedua orang tua|orang tua"},
}

TOPIC_EN_LABELS = {
    "thaharah": "purification",
    "shalat": "prayer",
    "puasa": "fasting",
    "zakat": "zakat",
    "haji": "hajj",
    "tauhid": "tawhid",
    "muamalah": "riba and trade",
    "adab": "manners",
}

_QURAN_CUES = "ayat|al-qur'an|alquran|quran|q.s|surat|surah|verse|آية|قرآن"
_HADITH_CUES = "hadis|hadits|hadith|h.r|bukhari|muslim|حديث|سنة"
_EVIDENCE_LOOKUP_CUES = (
    "hadis yang tadi|hadits yang tadi|ayat yang tadi|hadis tadi|ayat tadi|"
    "the hadith you mentioned|الحديث السابق|الآية السابقة"
)


def _contains(question: str, alternatives: str) -> bool:
    for alt in alternatives.split("|"):
        if _ARABIC_RE.search(alt):
            if alt in question:
                return True
        elif re.search(rf"(?:^|\W){re.escape(alt)}(?:$|\W)", question, re.IGNORECASE):
            return True
    return False


class Classification(BaseModel):
    intent: str
    topic: str | None
    subtopic: str | None
    issue: str | None
    source_preference: str


class LexiconClassifier:
    def detect_language(self, question: str) -> str:
        if _ARABIC_RE.search(question):
            return "ar"
        tokens = [t for t in re.split(r"\W+", question.lower()) if t]
        id_hits = sum(1 for t in tokens if t in _ID_STOPWORDS)
        en_hits = sum(1 for t in tokens if t in _EN_STOPWORDS)
        return "en" if en_hits > id_hits else "id"

    def _match_topic(self, question: str) -> tuple[str | None, str | None]:
        for topic, keywords in TOPICS.items():
            if (
                _contains(question, keywords["id"])
                or _contains(question, keywords["en"])
                or _contains(question, keywords["ar"])
            ):
                subtopic = None
                for name, sub_keywords in SUBTOPICS.get(topic, {}).items():
                    if _contains(question, sub_keywords):
                        subtopic = name
                        break
                return topic, subtopic
        return None, None

    def _source_preference(self, question: str) -> str:
        if _contains(question, _QURAN_CUES):
            return "quran"
        if _contains(question, _HADITH_CUES):
            return "hadith"
        return "any"

    def _intent(self, question: str, topic: str | None, previous_topic: str | None) -> str:
        if _contains(question, _EVIDENCE_LOOKUP_CUES):
            return "evidence_lookup"
        if previous_topic is not None and topic is not None and topic != previous_topic:
            return "context_switch"
        if topic is not None:
            return "fiqh_question"
        return "general_question"

    def classify(
        self,
        question: str,
        *,
        language: str | None = None,
        previous_topic: str | None = None,
    ) -> Classification:
        topic, subtopic = self._match_topic(question)
        return Classification(
            intent=self._intent(question, topic, previous_topic),
            topic=topic,
            subtopic=subtopic,
            issue=subtopic or topic,
            source_preference=self._source_preference(question),
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_classifier.py -v`
Expected: 12 PASS. If `test_word_boundary_no_partial_token_match` fails, check that `riba` is matched with `\W` boundaries in `_contains` (never substring for Latin).

- [ ] **Step 5: Commit**

```bash
git add app/context/classifier.py tests/test_classifier.py
git commit -m "feat: deterministic trilingual intent and topic classifier"
```

---

### Task 3: Context resolver (`app/context/resolver.py`)

**Files:**
- Create: `app/context/resolver.py`
- Test: `tests/test_resolver.py`

**Interfaces:**
- Consumes: `ConversationState`, `TurnRecord` (Task 1); `Classification` (Task 2, type-hint only).
- Produces (used by Tasks 4, 6, 8):
  - `class EvidenceReference(BaseModel)`: fields `source_type: str` (`hadis` | `ayat` | `generic`), `cue_text: str`
  - `class ResolutionOutcome(BaseModel)`: fields `is_follow_up: bool`, `evidence_reference: EvidenceReference | None = None`, `resolution_kind: str` (`first_turn | anaphoric | evidence_reference | context_switch | standalone`), `resolved_evidence_ids: list[str] = []`, `condition: str | None = None` (anaphoric fragment after the cue)
  - `class ContextResolver`: `resolve(self, question: str, state: ConversationState, *, classification: Classification | None = None) -> ResolutionOutcome` — pure, no state mutation.

**Rule order (first hit wins):**
1. `first_turn` when `state.turns` is empty.
2. Evidence reference when the question contains a source word (`hadis|hadits|hadith|حديث|سنة` → `hadis`; `ayat|verse|آية|سورة|surat|surah|quran|q.s` → `ayat`) AND a back-reference word (`tadi|tersebut|itu|sebelumnya|barusan|earlier|before|above|previous|mentioned|quoted|السابق|السابقة|المذكور`), AND `state.last_evidence_ids` is non-empty. `resolved_evidence_ids` = last_evidence_ids filtered by prefix (`hadis` → `bukhari:`, `ayat` → `quran:`).
3. Anaphoric opener: question starts with a cue (longest first, case-insensitive): ID `bagaimana kalau|kalau begitu|bagaimana dengan|dan jika|kalau|lalu|kemudian|jika|apabila`; EN `what if|what about|how about|and if|if|then`; AR (plain prefix match, no `\b`) `ماذا لو|كيف لو|فماذا|ولو|ثم`. `condition` = question minus cue, trailing `?!.؟ ` stripped; empty condition → fall through.
4. Ellipsis: token count ≤ 4 AND no token in the question-word set (`apa|apakah|bagaimana|mengapa|kenapa|siapa|kapan|berapa|dimana|mana|what|how|why|who|when|where|which|ما|كيف|لماذا|من|متى|أين|هل`) AND (`classification` is None or `classification.topic` is None) → `anaphoric`.
5. `context_switch` when `classification is not None and classification.intent == "context_switch"` (else `standalone`).

- [ ] **Step 1: Write the failing tests** — `tests/test_resolver.py`:

```python
from app.context.classifier import LexiconClassifier
from app.context.resolver import ContextResolver
from app.context.state import ConversationState, TurnRecord

_CLASSIFIER = LexiconClassifier()


def _state(**kwargs) -> ConversationState:
    state = ConversationState(conversation_id="c", **kwargs)
    return state


def _with_turn(state: ConversationState, language: str = "id") -> ConversationState:
    state.turns.append(
        TurnRecord(turn_index=0, raw_question="x", language=language, detected_follow_up=False)
    )
    return state


def test_first_turn():
    r = ContextResolver().resolve("Bagaimana tata cara berwudhu?", _state())
    assert r.resolution_kind == "first_turn"
    assert r.is_follow_up is False


def test_anaphoric_kalau_condition_extracted():
    state = _with_turn(_state(active_topic="thaharah"))
    r = ContextResolver().resolve("Kalau tidak berubah warna dan baunya?", state)
    assert r.resolution_kind == "anaphoric"
    assert r.is_follow_up is True
    assert r.condition == "tidak berubah warna dan baunya"


def test_anaphoric_english_what_if():
    state = _with_turn(_state(), language="en")
    r = ContextResolver().resolve("What if the water is not available?", state)
    assert r.resolution_kind == "anaphoric"
    assert r.condition == "the water is not available"


def test_anaphoric_arabic():
    state = _with_turn(_state(), language="ar")
    r = ContextResolver().resolve("ماذا لو انقطع الماء؟", state)
    assert r.resolution_kind == "anaphoric"
    assert r.condition == "انقطع الماء"


def test_evidence_reference_hadis_filters_bukhari():
    state = _with_turn(_state(last_evidence_ids=["quran:5:6", "bukhari:book-4:row-6"]))
    r = ContextResolver().resolve("Hadis yang tadi maksudnya apa?", state)
    assert r.resolution_kind == "evidence_reference"
    assert r.evidence_reference.source_type == "hadis"
    assert r.resolved_evidence_ids == ["bukhari:book-4:row-6"]


def test_evidence_reference_ayat_filters_quran():
    state = _with_turn(_state(last_evidence_ids=["quran:5:6", "bukhari:book-4:row-6"]))
    r = ContextResolver().resolve("Ayat yang tadi apa bunyinya?", state)
    assert r.resolution_kind == "evidence_reference"
    assert r.resolved_evidence_ids == ["quran:5:6"]


def test_evidence_reference_english():
    state = _with_turn(
        _state(last_evidence_ids=["quran:5:6", "bukhari:book-4:row-6"]), language="en"
    )
    r = ContextResolver().resolve("What does the hadith you mentioned mean?", state)
    assert r.resolution_kind == "evidence_reference"
    assert r.evidence_reference.source_type == "hadis"
    assert r.resolved_evidence_ids == ["bukhari:book-4:row-6"]


def test_evidence_reference_without_prior_evidence_falls_through():
    state = _with_turn(_state(last_evidence_ids=[]))
    classification = _CLASSIFIER.classify("Hadis yang tadi maksudnya apa?")
    r = ContextResolver().resolve("Hadis yang tadi maksudnya apa?", state, classification=classification)
    assert r.resolution_kind == "standalone"


def test_ellipsis_short_fragment():
    state = _with_turn(_state())
    r = ContextResolver().resolve("Artinya?", state)
    assert r.resolution_kind == "anaphoric"
    assert r.is_follow_up is True


def test_context_switch():
    state = _with_turn(_state(active_topic="zakat"))
    classification = _CLASSIFIER.classify("Bagaimana hukum riba dalam Islam?", previous_topic="zakat")
    r = ContextResolver().resolve("Bagaimana hukum riba dalam Islam?", state, classification=classification)
    assert r.resolution_kind == "context_switch"
    assert r.is_follow_up is False


def test_standalone_same_topic():
    state = _with_turn(_state(active_topic="haji"))
    classification = _CLASSIFIER.classify("Apa saja rukun-rukun haji?", previous_topic="haji")
    r = ContextResolver().resolve("Apa saja rukun-rukun haji?", state, classification=classification)
    assert r.resolution_kind == "standalone"


def test_resolver_is_pure():
    state = _with_turn(_state(active_topic="thaharah", last_evidence_ids=["quran:5:6"]))
    before = state.model_dump_json()
    ContextResolver().resolve("Kalau tidak berubah?", state)
    assert state.model_dump_json() == before
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_resolver.py -v`
Expected: FAIL with `ImportError` (module missing)

- [ ] **Step 3: Write the implementation** — `app/context/resolver.py`:

```python
import re

from pydantic import BaseModel, Field

from app.context.classifier import Classification
from app.context.state import ConversationState

_HADITH_WORDS = ("hadis", "hadits", "hadith", "حديث", "سنة")
_AYAT_WORDS = ("ayat", "verse", "آية", "سورة", "surat", "surah", "quran", "q.s")
_BACK_WORDS = (
    "tadi", "tersebut", "itu", "sebelumnya", "barusan",
    "earlier", "before", "above", "previous", "mentioned", "quoted",
    "السابق", "السابقة", "المذكور",
)

_ANAPHORIC_CUES = (
    "bagaimana kalau", "kalau begitu", "bagaimana dengan",
    "what if", "what about", "how about",
    "dan jika", "kalau", "lalu", "kemudian", "jika", "apabila",
    "and if", "if", "then",
    "ماذا لو", "كيف لو", "فماذا", "ولو", "ثم",
)

_QUESTION_WORDS = {
    "apa", "apakah", "bagaimana", "mengapa", "kenapa", "siapa", "kapan",
    "berapa", "dimana", "mana",
    "what", "how", "why", "who", "when", "where", "which",
    "ما", "كيف", "لماذا", "من", "متى", "أين", "هل",
}

_PREFIX_BY_SOURCE_TYPE = {"hadis": "bukhari:", "ayat": "quran:", "generic": None}


def _contains(question: str, word: str) -> bool:
    if re.search(r"[\u0600-\u06FF]", word):
        return word in question
    return re.search(rf"(?:^|\W){re.escape(word)}(?:$|\W)", question, re.IGNORECASE) is not None


class EvidenceReference(BaseModel):
    source_type: str
    cue_text: str


class ResolutionOutcome(BaseModel):
    is_follow_up: bool
    evidence_reference: EvidenceReference | None = None
    resolution_kind: str
    resolved_evidence_ids: list[str] = Field(default_factory=list)
    condition: str | None = None


class ContextResolver:
    def resolve(
        self,
        question: str,
        state: ConversationState,
        *,
        classification: Classification | None = None,
    ) -> ResolutionOutcome:
        if not state.turns:
            return ResolutionOutcome(is_follow_up=False, resolution_kind="first_turn")
        ref = self._evidence_reference(question)
        if ref is not None and state.last_evidence_ids:
            prefix = _PREFIX_BY_SOURCE_TYPE[ref.source_type]
            ids = [i for i in state.last_evidence_ids if prefix is None or i.startswith(prefix)]
            return ResolutionOutcome(
                is_follow_up=True,
                evidence_reference=ref,
                resolution_kind="evidence_reference",
                resolved_evidence_ids=ids,
            )
        condition = self._anaphoric_condition(question)
        if condition is not None:
            return ResolutionOutcome(
                is_follow_up=True, resolution_kind="anaphoric", condition=condition
            )
        if self._is_ellipsis(question, classification):
            return ResolutionOutcome(is_follow_up=True, resolution_kind="anaphoric")
        if classification is not None and classification.intent == "context_switch":
            return ResolutionOutcome(is_follow_up=False, resolution_kind="context_switch")
        return ResolutionOutcome(is_follow_up=False, resolution_kind="standalone")

    def _evidence_reference(self, question: str) -> EvidenceReference | None:
        q = question.lower()
        source_type = None
        for word in _HADITH_WORDS:
            if _contains(q, word):
                source_type = "hadis"
                break
        if source_type is None:
            for word in _AYAT_WORDS:
                if _contains(q, word):
                    source_type = "ayat"
                    break
        if source_type is None:
            return None
        for word in _BACK_WORDS:
            if _contains(q, word):
                return EvidenceReference(source_type=source_type, cue_text=word)
        return None

    def _anaphoric_condition(self, question: str) -> str | None:
        q = question.strip()
        for cue in _ANAPHORIC_CUES:
            pattern = rf"^{re.escape(cue)}\b" if cue.isascii() else rf"^{re.escape(cue)}"
            m = re.match(pattern, q, re.IGNORECASE)
            if m:
                rest = q[m.end():].strip().rstrip("?!.؟ ")
                return rest or None
        return None

    def _is_ellipsis(self, question: str, classification: Classification | None) -> bool:
        tokens = [t for t in re.split(r"\W+", question.lower().strip("? !.؟")) if t]
        if len(tokens) > 4:
            return False
        if any(t in _QUESTION_WORDS for t in tokens):
            return False
        return classification is None or classification.topic is None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_resolver.py -v`
Expected: 12 PASS

- [ ] **Step 5: Commit**

```bash
git add app/context/resolver.py tests/test_resolver.py
git commit -m "feat: follow-up detector and evidence reference resolver"
```

---

### Task 4: Standalone question rewriter (`app/context/rewriter.py`)

**Files:**
- Create: `app/context/rewriter.py`
- Test: `tests/test_rewriter.py`

**Interfaces:**
- Consumes: `Classification`, `TOPIC_EN_LABELS` (Task 2); `ResolutionOutcome` (Task 3); `ConversationState` (Task 1).
- Produces (used by Tasks 6, 8):
  - `class RewriteResult(BaseModel)`: fields `standalone_question: str | None = None`, `used_rule: str | None = None`, `confidence: float = 1.0`
  - `class Rewriter(Protocol)`: `rewrite(self, question: str, outcome: ResolutionOutcome, classification: Classification, state: ConversationState) -> RewriteResult`
  - `def normalize_standalone(text: str) -> str` — lowercase, strip punctuation, collapse whitespace (`re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()`)
  - `class RuleBasedRewriter`: implements `Rewriter`.

**Templates (by `resolution_kind`):**
- `first_turn | standalone | context_switch` → `RewriteResult(standalone_question=None, used_rule="pass_through")`
- `evidence_reference` → `RewriteResult(standalone_question=None, used_rule="evidence_reference")` (re-fetch path, no search query)
- `anaphoric`:
  - ID (prev turn `language == "id"`): stem = previous raw question minus trailing `?!.؟ `, cut at the FIRST conditional marker (`\b(kalau|jika|apabila|when|if)\b`, case-insensitive); output `f"{stem} apabila {condition}?"`, `used_rule="anaphora:id"`
  - EN (prev `language == "en"`): output `f"What is the ruling on {TOPIC_EN_LABELS.get(classification.topic or '', 'this matter')} if {condition}?"`, `used_rule="anaphora:en"`
  - AR (prev `language == "ar"`): output `f"{prev_raw.rstrip('؟?!. ')} إذا {condition}؟"`, `used_rule="anaphora:ar_fallback"`

Known deviation (noted for the week 5 report): the pedoman §16.4 example inserts "yang" ("air sedikit *yang* terkena najis") and reorders the condition. The rule produces `prev_stem + " apabila " + condition + "?"` verbatim; golden `expected_standalone` strings are authored to match the rule output.

- [ ] **Step 1: Write the failing tests** — `tests/test_rewriter.py`:

```python
from app.context.classifier import LexiconClassifier
from app.context.resolver import ResolutionOutcome
from app.context.rewriter import RuleBasedRewriter, normalize_standalone
from app.context.state import ConversationState, TurnRecord

_CLASSIFIER = LexiconClassifier()


def _anaphoric_state(prev_question: str, prev_language: str = "id") -> ConversationState:
    state = ConversationState(conversation_id="c", active_topic="thaharah")
    state.turns.append(
        TurnRecord(
            turn_index=0,
            raw_question=prev_question,
            language=prev_language,
            detected_follow_up=False,
        )
    )
    return state


def _outcome(kind: str, condition: str | None = None) -> ResolutionOutcome:
    return ResolutionOutcome(
        is_follow_up=kind == "anaphoric", resolution_kind=kind, condition=condition
    )


def test_pedoman_worked_example_id():
    state = _anaphoric_state("Bagaimana hukum air sedikit terkena najis?")
    classification = _CLASSIFIER.classify("Bagaimana hukum air sedikit terkena najis?")
    outcome = _outcome("anaphoric", condition="tidak berubah warna dan baunya")
    result = RuleBasedRewriter().rewrite(
        "Kalau tidak berubah warna dan baunya?", outcome, classification, state
    )
    assert result.standalone_question == (
        "Bagaimana hukum air sedikit terkena najis apabila tidak berubah warna dan baunya?"
    )
    assert result.used_rule == "anaphora:id"


def test_prev_stem_cuts_at_conditional_marker():
    state = _anaphoric_state("Bagaimana hukum puasa kalau sakit?")
    classification = _CLASSIFIER.classify("Bagaimana hukum puasa kalau sakit?")
    outcome = _outcome("anaphoric", condition="perjalanan jauh")
    result = RuleBasedRewriter().rewrite("Kalau perjalanan jauh?", outcome, classification, state)
    assert result.standalone_question == "Bagaimana hukum puasa apabila perjalanan jauh?"


def test_english_template():
    state = _anaphoric_state("How should one perform wudu before prayer?", prev_language="en")
    classification = _CLASSIFIER.classify("What if the water is not available?", language="en")
    outcome = _outcome("anaphoric", condition="the water is not available")
    result = RuleBasedRewriter().rewrite(
        "What if the water is not available?", outcome, classification, state
    )
    assert result.standalone_question == (
        "What is the ruling on purification if the water is not available?"
    )
    assert result.used_rule == "anaphora:en"


def test_arabic_conservative_fallback():
    state = _anaphoric_state("ما هي صفة الوضوء الصحيح؟", prev_language="ar")
    classification = _CLASSIFIER.classify("ما هي صفة الوضوء الصحيح؟")
    outcome = _outcome("anaphoric", condition="انقطع الماء")
    result = RuleBasedRewriter().rewrite("ماذا لو انقطع الماء؟", outcome, classification, state)
    assert result.standalone_question == "ما هي صفة الوضوء الصحيح إذا انقطع الماء؟"
    assert result.used_rule == "anaphora:ar_fallback"


def test_pass_through_kinds():
    cl = _CLASSIFIER
    for kind in ("first_turn", "standalone", "context_switch"):
        state = _anaphoric_state("Bagaimana tata cara wudhu?")
        result = RuleBasedRewriter().rewrite(
            "Bagaimana tata cara wudhu?",
            _outcome(kind),
            cl.classify("Bagaimana tata cara wudhu?"),
            state,
        )
        assert result.standalone_question is None
        assert result.used_rule == "pass_through"


def test_evidence_reference_has_no_standalone():
    state = _anaphoric_state("x")
    result = RuleBasedRewriter().rewrite(
        "Hadis yang tadi maksudnya apa?",
        _outcome("evidence_reference"),
        _CLASSIFIER.classify("Hadis yang tadi maksudnya apa?"),
        state,
    )
    assert result.standalone_question is None
    assert result.used_rule == "evidence_reference"


def test_normalize_standalone():
    assert normalize_standalone("Bagaimana hukum air apabila tidak berubah?") == (
        "bagaimana hukum air apabila tidak berubah"
    )
    assert normalize_standalone("What is the ruling on purification if X?") == (
        "what is the ruling on purification if x"
    )
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_rewriter.py -v`
Expected: FAIL with `ImportError` (module missing)

- [ ] **Step 3: Write the implementation** — `app/context/rewriter.py`:

```python
import re
from typing import Protocol

from pydantic import BaseModel

from app.context.classifier import TOPIC_EN_LABELS, Classification
from app.context.resolver import ResolutionOutcome
from app.context.state import ConversationState

_CONDITIONAL_MARKERS = re.compile(r"\b(kalau|jika|apabila|when|if)\b", re.IGNORECASE)


def normalize_standalone(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()


class RewriteResult(BaseModel):
    standalone_question: str | None = None
    used_rule: str | None = None
    confidence: float = 1.0


class Rewriter(Protocol):
    def rewrite(
        self,
        question: str,
        outcome: ResolutionOutcome,
        classification: Classification,
        state: ConversationState,
    ) -> RewriteResult: ...


class RuleBasedRewriter:
    def rewrite(
        self,
        question: str,
        outcome: ResolutionOutcome,
        classification: Classification,
        state: ConversationState,
    ) -> RewriteResult:
        if outcome.resolution_kind == "anaphoric":
            return self._rewrite_anaphoric(question, outcome, classification, state)
        if outcome.resolution_kind == "evidence_reference":
            return RewriteResult(standalone_question=None, used_rule="evidence_reference")
        return RewriteResult(standalone_question=None, used_rule="pass_through")

    def _prev_stem(self, prev_question: str) -> str:
        text = prev_question.strip().rstrip("? !.؟")
        m = _CONDITIONAL_MARKERS.search(text)
        if m:
            return text[: m.start()].strip()
        return text

    def _rewrite_anaphoric(
        self,
        question: str,
        outcome: ResolutionOutcome,
        classification: Classification,
        state: ConversationState,
    ) -> RewriteResult:
        prev = state.turns[-1]
        condition = (outcome.condition or question).strip().rstrip("? !.؟")
        if prev.language == "en":
            topic_label = TOPIC_EN_LABELS.get(classification.topic or "", "this matter")
            return RewriteResult(
                standalone_question=f"What is the ruling on {topic_label} if {condition}?",
                used_rule="anaphora:en",
            )
        if prev.language == "ar":
            base = prev.raw_question.strip().rstrip("؟?!. ")
            return RewriteResult(
                standalone_question=f"{base} إذا {condition}؟",
                used_rule="anaphora:ar_fallback",
            )
        stem = self._prev_stem(prev.raw_question)
        return RewriteResult(
            standalone_question=f"{stem} apabila {condition}?",
            used_rule="anaphora:id",
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_rewriter.py -v`
Expected: 7 PASS

- [ ] **Step 5: Commit**

```bash
git add app/context/rewriter.py tests/test_rewriter.py
git commit -m "feat: rule-based standalone question rewriter with protocol"
```

---

### Task 5: Evidence re-fetch helper (`app/retrieval/retriever.py`)

**Files:**
- Modify: `app/retrieval/retriever.py` (add top-level `from qdrant_client import models` import; add `fetch_by_source_id` function; do NOT touch `Retriever` or `hit_from_payload`)
- Test: `tests/test_retriever_fetch.py`

**Interfaces:**
- Consumes: `hit_from_payload` (existing, same file).
- Produces (used by Tasks 6, 8):
  - `def fetch_by_source_id(client, *, collection: str, source_id: str) -> RetrievalHit | None` — scrolls the collection filtered on `source_id`, sorts quran results so `quran_id` beats `quran_en` (mirrors `HybridRetriever._lookup`, `app/retrieval/hybrid.py:68-77`), returns `hit_from_payload(page[0].payload, rank=0, score=1.0)` or `None` if absent.

- [ ] **Step 1: Write the failing tests** — `tests/test_retriever_fetch.py`:

```python
from app.retrieval.retriever import RetrievalHit, fetch_by_source_id

QURAN_PAYLOAD = {
    "source_key": "quran_id",
    "source_id": "quran:5:6",
    "source_type": "quran",
    "source_name": "Al-Quran",
    "reference": "QS. Al-Ma'idah [5]:6",
    "arabic": "يَا أَيُّهَا",
    "indonesian": "Wahai orang-orang yang beriman",
    "english": None,
    "search_text": "x",
    "metadata": {"surah_id": 5},
    "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 5, "verse_id": 6},
}

BUKHARI_PAYLOAD = {
    "source_key": "bukhari",
    "source_id": "bukhari:book-4:row-6",
    "source_type": "hadith",
    "source_name": "Sahih al-Bukhari",
    "reference": "Sahih al-Bukhari 4",
    "arabic": "حَدَّثَنَا",
    "indonesian": "Telah menceritakan",
    "english": "Narrated",
    "search_text": "x",
    "metadata": {"primary_reference": ["4"]},
    "raw_locator": {"file": "bukhari_4.json", "row_no": 6},
}


class _Point:
    def __init__(self, payload):
        self.payload = payload


class _ScrollClient:
    def __init__(self, points):
        self._points = points

    def scroll(self, collection_name=None, limit=None, with_payload=None, scroll_filter=None):
        cond = scroll_filter.must[0]
        return [p for p in self._points if p.payload["source_id"] == cond.match.value], None


def test_fetch_returns_hit_for_existing_id():
    client = _ScrollClient([_Point(QURAN_PAYLOAD), _Point(BUKHARI_PAYLOAD)])
    hit = fetch_by_source_id(client, collection="c", source_id="quran:5:6")
    assert isinstance(hit, RetrievalHit)
    assert hit.source_id == "quran:5:6"
    assert hit.rank == 0
    assert hit.score == 1.0


def test_fetch_missing_id_returns_none():
    client = _ScrollClient([_Point(QURAN_PAYLOAD)])
    assert fetch_by_source_id(client, collection="c", source_id="quran:9:999") is None


def test_fetch_prefers_quran_id_over_quran_en():
    quran_en = {**QURAN_PAYLOAD, "source_key": "quran_en"}
    client = _ScrollClient([_Point(quran_en), _Point(QURAN_PAYLOAD)])
    hit = fetch_by_source_id(client, collection="c", source_id="quran:5:6")
    assert hit.source_key == "quran_id"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_retriever_fetch.py -v`
Expected: FAIL with `ImportError: cannot import name 'fetch_by_source_id'`

- [ ] **Step 3: Write the implementation** — in `app/retrieval/retriever.py`, add after `hit_from_payload`:

```python
def fetch_by_source_id(client, *, collection: str, source_id: str) -> RetrievalHit | None:
    page, _ = client.scroll(
        collection_name=collection,
        limit=10,
        with_payload=True,
        scroll_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="source_id", match=models.MatchValue(value=source_id)
                )
            ]
        ),
    )
    if not page:
        return None
    page.sort(key=lambda p: p.payload.get("source_key") != "quran_id")
    return hit_from_payload(page[0].payload, rank=0, score=1.0)
```

And add at the top of the file, next to the existing imports:

```python
from qdrant_client import models
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_retriever_fetch.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/retriever.py tests/test_retriever_fetch.py
git commit -m "feat: fetch_by_source_id for evidence reference re-fetch"
```

---

### Task 6: Conversation pipeline (`app/context/pipeline.py`)

**Files:**
- Create: `app/context/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: Tasks 1-5 (`ConversationState`, `TurnRecord`, `ConversationStore`, `LexiconClassifier`, `ContextResolver`, `Rewriter`, `RuleBasedRewriter`, `fetch_by_source_id`, `RetrievalHit`).
- Produces (used by Task 8):
  - `class TurnResult(BaseModel)`: fields `conversation_id: str`, `turn_index: int`, `resolution_kind: str`, `detected_follow_up: bool`, `standalone_question: str | None = None`, `classification: Classification`, `evidence_ids: list[str] = []`, `resolved_evidence_ids: list[str] = []`, `hits: list[RetrievalHit] = []`, `elapsed_ms: float | None = None`
  - `class ConversationPipeline`: `__init__(self, store: ConversationStore, retriever, *, classifier: LexiconClassifier | None = None, resolver: ContextResolver | None = None, rewriter: Rewriter | None = None)`; `ask(self, conversation_id: str, question: str) -> TurnResult`

**`ask()` flow (spec §17 W5 slice):**
1. Load state (missing → fresh `ConversationState(conversation_id=...)`).
2. `language = classifier.detect_language(question)`; `classification = classifier.classify(question, language=language, previous_topic=state.active_topic)`.
3. `outcome = resolver.resolve(question, state, classification=classification)`.
4. `rewrite = rewriter.rewrite(question, outcome, classification, state)`.
5. Retrieve — evidence-reference: `fetch_by_source_id(self.retriever.client, collection=self.retriever.collection, source_id=sid)` per resolved ID (order preserved; missing IDs logged via `logging.getLogger(__name__).warning` and dropped); all other kinds: `self.retriever.search(rewrite.standalone_question or question, top_k=10)`.
6. `evidence_ids` = resolved/fetched IDs (evidence-ref) or `[h.source_id for h in hits]`.
7. Update state: append `TurnRecord` (classification stored via `classification.model_dump()`); if kind != evidence_reference → `last_evidence_ids = evidence_ids` and `active_sources = sorted({h.source_key for h in hits})` (evidence-ref turns leave both unchanged); if `classification.topic is not None` → `active_topic`/`active_issue` overwritten (anaphoric turns with no topic keywords inherit); `store.save(state)`.
8. Return `TurnResult` with `resolved_evidence_ids = outcome.resolved_evidence_ids` and `elapsed_ms`.

- [ ] **Step 1: Write the failing tests** — `tests/test_pipeline.py`:

```python
from app.context.pipeline import ConversationPipeline
from app.retrieval.retriever import RetrievalHit

QURAN_PAYLOAD = {
    "source_key": "quran_id",
    "source_id": "quran:5:6",
    "source_type": "quran",
    "source_name": "Al-Quran",
    "reference": "QS. Al-Ma'idah [5]:6",
    "arabic": "يَا أَيُّهَا",
    "indonesian": "Wahai orang-orang yang beriman",
    "english": None,
    "search_text": "x",
    "metadata": {"surah_id": 5},
    "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 5, "verse_id": 6},
}

BUKHARI_PAYLOAD = {
    "source_key": "bukhari",
    "source_id": "bukhari:book-4:row-6",
    "source_type": "hadith",
    "source_name": "Sahih al-Bukhari",
    "reference": "Sahih al-Bukhari 4",
    "arabic": "حَدَّثَنَا",
    "indonesian": "Telah menceritakan",
    "english": "Narrated",
    "search_text": "x",
    "metadata": {"primary_reference": ["4"]},
    "raw_locator": {"file": "bukhari_4.json", "row_no": 6},
}


def _hit(source_key: str, source_id: str) -> RetrievalHit:
    return RetrievalHit(
        rank=1,
        score=0.9,
        source_key=source_key,
        source_id=source_id,
        source_type="quran" if source_key.startswith("quran") else "hadith",
        source_name="n",
        reference="r",
        arabic="a",
        indonesian="i",
        english=None,
        metadata={},
        raw_locator={},
    )


class _FakeStore:
    def __init__(self):
        self.states = {}

    def load(self, conversation_id):
        return self.states.get(conversation_id)

    def save(self, state):
        self.states[state.conversation_id] = state.model_copy(deep=True)

    def list_conversations(self):
        return list(self.states)

    def delete(self, conversation_id):
        self.states.pop(conversation_id, None)


class _Point:
    def __init__(self, payload):
        self.payload = payload


class _FakeClient:
    def __init__(self, points_by_id):
        self.points_by_id = points_by_id

    def scroll(self, collection_name=None, limit=None, with_payload=None, scroll_filter=None):
        cond = scroll_filter.must[0]
        return [p for p in self.points_by_id.get(cond.match.value, [])], None


class _FakeRetriever:
    def __init__(self, hits_by_query, client=None, collection="c"):
        self.hits_by_query = hits_by_query
        self.queries = []
        self.client = client or _FakeClient({})
        self.collection = collection

    def search(self, query, *, top_k=10):
        self.queries.append(query)
        return self.hits_by_query.get(query, [])


def _pipeline(retriever, store=None):
    return ConversationPipeline(store=store or _FakeStore(), retriever=retriever)


def test_first_turn_retrieves_and_persists():
    hits = [_hit("quran_id", "quran:5:6"), _hit("bukhari", "bukhari:book-4:row-6")]
    retriever = _FakeRetriever({"Bagaimana tata cara wudhu?": hits})
    store = _FakeStore()
    result = _pipeline(retriever, store).ask("conv-01", "Bagaimana tata cara wudhu?")
    assert result.resolution_kind == "first_turn"
    assert result.detected_follow_up is False
    assert result.standalone_question is None
    assert result.evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]
    state = store.load("conv-01")
    assert state.active_topic == "thaharah"
    assert state.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]
    assert state.active_sources == ["bukhari", "quran_id"]
    assert len(state.turns) == 1
    assert state.turns[0].classification["topic"] == "thaharah"


def test_anaphoric_turn_uses_standalone_query():
    hits = [_hit("quran_id", "quran:5:6")]
    retriever = _FakeRetriever(
        {
            "Bagaimana tata cara wudhu?": hits,
            "Bagaimana tata cara wudhu apabila lupa urutan?": hits,
        }
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    result = pipeline.ask("conv-01", "Kalau lupa urutan?")
    assert result.resolution_kind == "anaphoric"
    assert result.detected_follow_up is True
    assert result.standalone_question == "Bagaimana tata cara wudhu apabila lupa urutan?"
    assert retriever.queries == [
        "Bagaimana tata cara wudhu?",
        "Bagaimana tata cara wudhu apabila lupa urutan?",
    ]


def test_evidence_reference_skips_search_and_refetches():
    client = _FakeClient({"bukhari:book-4:row-6": [_Point(BUKHARI_PAYLOAD)]})
    retriever = _FakeRetriever(
        {"Bagaimana tata cara wudhu?": [_hit("quran_id", "quran:5:6"), _hit("bukhari", "bukhari:book-4:row-6")]},
        client=client,
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    result = pipeline.ask("conv-01", "Hadis yang tadi maksudnya apa?")
    assert result.resolution_kind == "evidence_reference"
    assert result.resolved_evidence_ids == ["bukhari:book-4:row-6"]
    assert result.evidence_ids == ["bukhari:book-4:row-6"]
    assert result.hits[0].source_id == "bukhari:book-4:row-6"
    assert retriever.queries == ["Bagaimana tata cara wudhu?"]
    state = store.load("conv-01")
    assert state.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]
    assert state.turns[-1].evidence_ids == ["bukhari:book-4:row-6"]


def test_missing_evidence_id_dropped():
    retriever = _FakeRetriever(
        {"x": [_hit("quran_id", "quran:5:6")]}, client=_FakeClient({})
    )
    pipeline = _pipeline(retriever)
    pipeline.ask("c", "x")
    result = pipeline.ask("c", "Ayat yang tadi apa bunyinya?")
    assert result.resolution_kind == "evidence_reference"
    assert result.resolved_evidence_ids == ["quran:5:6"]
    assert result.evidence_ids == []
    assert result.hits == []


def test_context_switch_replaces_topic():
    retriever = _FakeRetriever(
        {
            "Siapa golongan yang berhak menerima zakat?": [_hit("quran_id", "quran:9:60")],
            "Bagaimana hukum riba dalam Islam?": [_hit("quran_id", "quran:2:275")],
        }
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-05", "Siapa golongan yang berhak menerima zakat?")
    result = pipeline.ask("conv-05", "Bagaimana hukum riba dalam Islam?")
    assert result.resolution_kind == "context_switch"
    state = store.load("conv-05")
    assert state.active_topic == "muamalah"
    assert state.last_evidence_ids == ["quran:2:275"]


def test_anaphoric_turn_inherits_topic():
    retriever = _FakeRetriever(
        {
            "Bagaimana tata cara wudhu?": [_hit("quran_id", "quran:5:6")],
            "Bagaimana tata cara wudhu apabila lupa urutan?": [_hit("quran_id", "quran:5:6")],
        }
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    pipeline.ask("conv-01", "Kalau lupa urutan?")
    state = store.load("conv-01")
    assert state.active_topic == "thaharah"
    assert state.active_issue == "wudhu"


def test_unknown_conversation_starts_fresh():
    retriever = _FakeRetriever({"Bagaimana tata cara wudhu?": []})
    result = _pipeline(retriever).ask("brand-new", "Bagaimana tata cara wudhu?")
    assert result.turn_index == 0
    assert result.resolution_kind == "first_turn"


def test_state_persisted_after_every_turn():
    retriever = _FakeRetriever({"Bagaimana tata cara wudhu?": [_hit("quran_id", "quran:5:6")]})
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    pipeline.ask("conv-01", "Kalau lupa urutan?")
    assert len(store.load("conv-01").turns) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_pipeline.py -v`
Expected: FAIL with `ImportError` (module missing)

- [ ] **Step 3: Write the implementation** — `app/context/pipeline.py`:

```python
import logging
import time

from pydantic import BaseModel, Field

from app.context.classifier import Classification, LexiconClassifier
from app.context.resolver import ContextResolver
from app.context.rewriter import Rewriter, RuleBasedRewriter
from app.context.state import ConversationState, ConversationStore, TurnRecord
from app.retrieval.retriever import RetrievalHit, fetch_by_source_id

logger = logging.getLogger(__name__)


class TurnResult(BaseModel):
    conversation_id: str
    turn_index: int
    resolution_kind: str
    detected_follow_up: bool
    standalone_question: str | None = None
    classification: Classification
    evidence_ids: list[str] = Field(default_factory=list)
    resolved_evidence_ids: list[str] = Field(default_factory=list)
    hits: list[RetrievalHit] = Field(default_factory=list)
    elapsed_ms: float | None = None


class ConversationPipeline:
    def __init__(
        self,
        store: ConversationStore,
        retriever,
        *,
        classifier: LexiconClassifier | None = None,
        resolver: ContextResolver | None = None,
        rewriter: Rewriter | None = None,
    ):
        self.store = store
        self.retriever = retriever
        self.classifier = classifier or LexiconClassifier()
        self.resolver = resolver or ContextResolver()
        self.rewriter = rewriter or RuleBasedRewriter()

    def ask(self, conversation_id: str, question: str) -> TurnResult:
        started = time.perf_counter()
        state = self.store.load(conversation_id) or ConversationState(
            conversation_id=conversation_id
        )
        language = self.classifier.detect_language(question)
        classification = self.classifier.classify(
            question, language=language, previous_topic=state.active_topic
        )
        outcome = self.resolver.resolve(question, state, classification=classification)
        rewrite = self.rewriter.rewrite(question, outcome, classification, state)

        hits: list[RetrievalHit] = []
        if outcome.resolution_kind == "evidence_reference":
            for source_id in outcome.resolved_evidence_ids:
                hit = fetch_by_source_id(
                    self.retriever.client,
                    collection=self.retriever.collection,
                    source_id=source_id,
                )
                if hit is None:
                    logger.warning(
                        "conversation %s: resolved evidence id missing from index: %s",
                        conversation_id,
                        source_id,
                    )
                else:
                    hits.append(hit)
            evidence_ids = [h.source_id for h in hits]
        else:
            query = rewrite.standalone_question or question
            hits = self.retriever.search(query, top_k=10)
            evidence_ids = [h.source_id for h in hits]

        turn = TurnRecord(
            turn_index=len(state.turns),
            raw_question=question,
            language=language,
            classification=classification.model_dump(),
            detected_follow_up=outcome.is_follow_up,
            standalone_question=rewrite.standalone_question,
            evidence_ids=evidence_ids,
        )
        state.turns.append(turn)
        if outcome.resolution_kind != "evidence_reference":
            state.last_evidence_ids = list(evidence_ids)
            state.active_sources = sorted({h.source_key for h in hits})
        if classification.topic is not None:
            state.active_topic = classification.topic
            state.active_issue = classification.issue
        self.store.save(state)
        return TurnResult(
            conversation_id=conversation_id,
            turn_index=turn.turn_index,
            resolution_kind=outcome.resolution_kind,
            detected_follow_up=outcome.is_follow_up,
            standalone_question=rewrite.standalone_question,
            classification=classification,
            evidence_ids=evidence_ids,
            resolved_evidence_ids=outcome.resolved_evidence_ids,
            hits=hits,
            elapsed_ms=(time.perf_counter() - started) * 1000,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_pipeline.py -v`
Expected: 9 PASS

- [ ] **Step 5: Run the full offline suite**

Run: `uv run pytest -m "not slow"`
Expected: all previous tests + 46 new tests green, 0 failures.

- [ ] **Step 6: Commit**

```bash
git add app/context/pipeline.py tests/test_pipeline.py
git commit -m "feat: conversation pipeline orchestrating context and retrieval"
```

---

### Task 7: Multi-turn golden set (`evaluation/conversations.json`)

**Files:**
- Create: `evaluation/conversations.json`

**Interfaces:**
- Consumes: Tasks 1-6 (the author runs the pipeline live against Qdrant).
- Produces (consumed by Task 8): 12 conversations, each `{"id", "language", "turns": [...]}`; each turn `{"question", "expected_kind" (first_turn|anaphoric|evidence_reference|context_switch|standalone), "expected_follow_up" (bool), "expected_standalone" (str|null), "expected_evidence_ids" (list[str]), "expected_topic" (str|null)}`.

**Authoring rules:**
- `expected_standalone` for anaphoric ID turns = `prev_stem + " apabila " + condition + "?"` — the exact `RuleBasedRewriter` output (no "yang" insertion; see Task 4 deviation note). EN = `"What is the ruling on {topic_label} if {condition}?"`. AR = `"{prev_raw_stripped} إذا {condition}؟"`.
- For evidence-reference turns, `expected_evidence_ids` = the previous turn's expected IDs filtered to the referenced source type (hadis → `bukhari:*`, ayat → `quran:*`).
- Every `expected_evidence_ids` entry MUST exist in the index (verified in the last step).

- [ ] **Step 1: Resolve the four unknown evidence IDs from source truth**

Use the grep tool on these files (bukhari row numbers are 1-based array positions; quran id = `quran:{surah}:{verse}`):
1. Water impurity hadith for `conv-02` turn 1: search `najis` in `source_truth/hadist/bukhari/bukhari_4.json` (Book of Wudu, air/hukum air chapters). Pick the hadith about a small quantity of water touching impurity; record `bukhari:book-4:row-N`.
2. Forgetfulness-while-fasting hadith for `conv-03` turn 2: search `lupa` in `source_truth/hadist/bukhari/bukhari_30.json`. Record `bukhari:book-30:row-N`.
3. Shirk verse for `conv-06` turn 2: search `mempersekutukan` in `source_truth/quran-uthmani-id.json`; the verse "Allah tidak mengampuni orang yang mempersekutukan-Nya" should be `quran:4:48` — confirm by reading the matching translation, then record `quran:4:48`.
4. Sujud sahwi (forgotten rakat) hadith for `conv-08` turn 2: search `sahwi` in `source_truth/hadist/bukhari/bukhari_10.json`. Record `bukhari:book-10:row-N`.

- [ ] **Step 2: Write `evaluation/conversations.json`** — fill the `<LOOKUP>` slots with the IDs found in Step 1:

```json
[
  {
    "id": "conv-01-wudhu",
    "language": "id",
    "turns": [
      {"question": "Bagaimana tata cara berwudhu yang benar?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": "thaharah"},
      {"question": "Kalau urutannya tidak berurutan?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana tata cara berwudhu yang benar apabila urutannya tidak berurutan?", "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": null},
      {"question": "Hadis yang tadi maksudnya apa?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-4:row-6"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-02-air-najis",
    "language": "id",
    "turns": [
      {"question": "Bagaimana hukum air sedikit terkena najis?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["<LOOKUP>"], "expected_topic": "thaharah"},
      {"question": "Kalau tidak berubah warna dan baunya?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana hukum air sedikit terkena najis apabila tidak berubah warna dan baunya?", "expected_evidence_ids": ["<LOOKUP>"], "expected_topic": null},
      {"question": "Hadis tadi apa bunyinya?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_evidence_ids": ["<LOOKUP>"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-03-puasa",
    "language": "id",
    "turns": [
      {"question": "Apa saja yang membatalkan puasa?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-30:row-40"], "expected_topic": "puasa"},
      {"question": "Kalau makan karena lupa?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Apa saja yang membatalkan puasa apabila makan karena lupa?", "expected_evidence_ids": ["<LOOKUP>"], "expected_topic": null},
      {"question": "Hadis yang tadi, apa artinya?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_evidence_ids": ["<LOOKUP>"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-04-zakat",
    "language": "id",
    "turns": [
      {"question": "Berapa ukuran zakat fitrah yang harus dikeluarkan?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-24:row-103"], "expected_topic": "zakat"},
      {"question": "Kalau dibayar dengan uang?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Berapa ukuran zakat fitrah yang harus dikeluarkan apabila dibayar dengan uang?", "expected_evidence_ids": ["bukhari:book-24:row-103"], "expected_topic": null},
      {"question": "Golongan yang berhak menerimanya siapa saja?", "expected_kind": "standalone", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:9:60"], "expected_topic": "zakat"}
    ]
  },
  {
    "id": "conv-05-zakat-riba",
    "language": "id",
    "turns": [
      {"question": "Siapa saja golongan yang berhak menerima zakat?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:9:60"], "expected_topic": "zakat"},
      {"question": "Bagaimana hukum riba dalam Islam?", "expected_kind": "context_switch", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:2:275"], "expected_topic": "muamalah"},
      {"question": "Kalau ribanya sudah berjalan bertahun-tahun?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana hukum riba dalam Islam apabila ribanya sudah berjalan bertahun-tahun?", "expected_evidence_ids": ["quran:2:275"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-06-tauhid",
    "language": "id",
    "turns": [
      {"question": "Apa itu tauhid dan apa dalilnya?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:112:1", "quran:112:2", "quran:112:3", "quran:112:4", "quran:47:19"], "expected_topic": "tauhid"},
      {"question": "Kalau orang yang berbuat syirik bagaimana?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Apa itu tauhid dan apa dalilnya apabila orang yang berbuat syirik bagaimana?", "expected_evidence_ids": ["<LOOKUP>"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-07-haji",
    "language": "id",
    "turns": [
      {"question": "Kapan ibadah haji menjadi wajib bagi seorang muslim?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:3:97"], "expected_topic": "haji"},
      {"question": "Apa saja rukun-rukun haji?", "expected_kind": "standalone", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-25:row-109"], "expected_topic": "haji"},
      {"question": "Hadis yang barusan maksudnya apa?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-25:row-109"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-08-shalat",
    "language": "id",
    "turns": [
      {"question": "Bagaimana tata cara shalat yang benar?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-10:row-28"], "expected_topic": "shalat"},
      {"question": "Kalau lupa jumlah rakaat?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana tata cara shalat yang benar apabila lupa jumlah rakaat?", "expected_evidence_ids": ["<LOOKUP>"], "expected_topic": null},
      {"question": "Apa hukum orang yang meninggalkan shalat?", "expected_kind": "standalone", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:74:43", "bukhari:book-9:row-30"], "expected_topic": "shalat"},
      {"question": "Ayat yang tadi, tolong jelaskan!", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_evidence_ids": ["quran:74:43"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-09-taubat-zakat",
    "language": "id",
    "turns": [
      {"question": "Bagaimana cara bertaubat dari dosa?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:66:8", "quran:39:53"], "expected_topic": "tauhid"},
      {"question": "Kalau dosanya diulang lagi?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana cara bertaubat dari dosa apabila dosanya diulang lagi?", "expected_evidence_ids": ["quran:66:8", "quran:39:53"], "expected_topic": null},
      {"question": "Berapa ukuran zakat fitrah yang harus dikeluarkan?", "expected_kind": "context_switch", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-24:row-103"], "expected_topic": "zakat"}
    ]
  },
  {
    "id": "conv-10-en-wudu",
    "language": "en",
    "turns": [
      {"question": "How should one perform wudu before prayer?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": "thaharah"},
      {"question": "What if the water is not available?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "What is the ruling on purification if the water is not available?", "expected_evidence_ids": ["quran:5:6"], "expected_topic": null},
      {"question": "What does the hadith you mentioned mean?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_evidence_ids": ["bukhari:book-4:row-6"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-11-ar-wudu",
    "language": "ar",
    "turns": [
      {"question": "ما هي صفة الوضوء الصحيح؟", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": "thaharah"},
      {"question": "ماذا لو انقطع الماء؟", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "ما هي صفة الوضوء الصحيح إذا انقطع الماء؟", "expected_evidence_ids": ["quran:5:6"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-12-adab-riba",
    "language": "id",
    "turns": [
      {"question": "Bagaimana adab berbakti kepada kedua orang tua?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:17:23", "bukhari:book-78:row-1"], "expected_topic": "adab"},
      {"question": "Kalau orang tua memerintahkan maksiat?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana adab berbakti kepada kedua orang tua apabila orang tua memerintahkan maksiat?", "expected_evidence_ids": ["quran:31:15"], "expected_topic": null},
      {"question": "Bagaimana hukum riba dalam Islam?", "expected_kind": "context_switch", "expected_follow_up": false, "expected_standalone": null, "expected_evidence_ids": ["quran:2:275"], "expected_topic": "muamalah"}
    ]
  }
]
```

- [ ] **Step 3: Verify all expected IDs against the index**

Run:

```powershell
uv run python -c "
import json
from qdrant_client import QdrantClient
client = QdrantClient(url='http://localhost:6333', timeout=30)
known = set(); offset = None
while True:
    page, offset = client.scroll(collection_name='islamic-sources', limit=1000, offset=offset, with_payload=['source_id'])
    known.update(p.payload['source_id'] for p in page)
    if offset is None: break
convs = json.load(open('evaluation/conversations.json', encoding='utf-8'))
missing = [(c['id'], i, sid) for c in convs for i, t in enumerate(c['turns']) for sid in t['expected_evidence_ids'] if sid not in known]
print('missing:', missing)
assert not missing, 'fix the golden set before committing'
"
```

Expected: `missing: []` and exit 0. If anything is missing, re-check the source_truth lookup (Step 1) and fix the ID.

- [ ] **Step 4: Commit**

```bash
git add evaluation/conversations.json
git commit -m "feat: 12-conversation multi-turn golden set"
```

---

### Task 8: Conversation evaluation CLI (`scripts/evaluate_conversations.py`)

**Files:**
- Create: `scripts/evaluate_conversations.py`

**Interfaces:**
- Consumes: Tasks 1-7 (`ConversationPipeline`, `JsonConversationStore`, `LexiconClassifier`, `ContextResolver`, `RuleBasedRewriter`, `HybridRetriever`, `ExactDetector`, `BM25Tokenizer`, `SynonymExpander`, `MultilingualE5Embedder`, `MODEL_CATALOG`, `normalize_standalone`, `fetch_by_source_id`).
- Produces: terminal metric summary; `evaluation/results/YYYY-MM-DD-context-metrics.csv`; `evaluation/results/YYYY-MM-DD-context-turns.csv`; report `evaluation/reports/YYYY-MM-DD-week5-context-eval.md`.

**CLI:** `--conversations` (default `evaluation/conversations.json`), `--qdrant-config` (default `config/qdrant.json`), `--synonyms` (default `config/synonyms.json`), `--store-dir` (default `data/conversations`), `--conversation-id` (optional, run one conversation), `--top-k` (default 10). Mirrors `scripts/evaluate_retrieval.py` conventions: `PROJECT_ROOT` sys.path bootstrap, Qdrant reachability check with exit 1, JSON validation, `delete()` each conversation's state file before running (fresh state per eval run).

**The six §28 metrics** (computed over all turns of all conversations; each = correct/total, skipped when total is 0):
1. `follow_up_detection_accuracy` — `result.detected_follow_up == t["expected_follow_up"]` over all turns.
2. `standalone_question_correctness` — over turns with `expected_standalone is not None`: `normalize_standalone(result.standalone_question or "") == normalize_standalone(t["expected_standalone"])`.
3. `context_switch_accuracy` — over turns with `expected_kind in ("context_switch", "standalone")`: `result.resolution_kind == t["expected_kind"]`.
4. `evidence_reference_resolution_accuracy` — over turns with `expected_kind == "evidence_reference"`: `set(result.resolved_evidence_ids) == set(t["expected_evidence_ids"])`.
5. `recall_at_10_after_resolution` — over turns with `expected_kind in ("first_turn", "anaphoric", "context_switch", "standalone")`: `set(t["expected_evidence_ids"]) <= {h.source_id for h in result.hits}`.
6. `citation_correctness_per_turn` — denominator = `result.resolved_evidence_ids` for evidence-reference turns, else `result.evidence_ids`; numerator = IDs where `fetch_by_source_id(...)` returns a hit whose `source_id` matches.

- [ ] **Step 1: Write the script** — `scripts/evaluate_conversations.py`:

```python
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.context.classifier import LexiconClassifier
from app.context.pipeline import ConversationPipeline
from app.context.resolver import ContextResolver
from app.context.rewriter import RuleBasedRewriter, normalize_standalone
from app.context.state import JsonConversationStore
from app.indexing.embedding import MultilingualE5Embedder
from app.retrieval.bm25 import BM25Tokenizer
from app.retrieval.exact import ExactDetector
from app.retrieval.expansion import SynonymExpander
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import fetch_by_source_id

RETRIEVAL_KINDS = {"first_turn", "anaphoric", "context_switch", "standalone"}
REQUIRED_TURN_FIELDS = (
    "question", "expected_kind", "expected_follow_up",
    "expected_standalone", "expected_evidence_ids", "expected_topic",
)
VALID_KINDS = RETRIEVAL_KINDS | {"evidence_reference"}
METRIC_NAMES = (
    "follow_up_detection_accuracy",
    "standalone_question_correctness",
    "context_switch_accuracy",
    "evidence_reference_resolution_accuracy",
    "recall_at_10_after_resolution",
    "citation_correctness_per_turn",
)


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_source_ids(client, collection: str) -> set[str]:
    ids: set[str] = set()
    offset = None
    while True:
        page, offset = client.scroll(
            collection_name=collection,
            limit=1000,
            offset=offset,
            with_payload=["source_id"],
        )
        for point in page:
            ids.add(point.payload["source_id"])
        if offset is None:
            return ids


def _validate(convs) -> bool:
    ok = True
    for c in convs:
        for field in ("id", "language", "turns"):
            if field not in c:
                print(f"error: conversation missing field {field!r}", file=sys.stderr)
                ok = False
        if not c.get("turns"):
            print(f"error: {c.get('id')!r} has no turns", file=sys.stderr)
            ok = False
        for i, t in enumerate(c.get("turns", [])):
            for field in REQUIRED_TURN_FIELDS:
                if field not in t:
                    print(f"error: {c.get('id')!r} turn {i} missing {field!r}", file=sys.stderr)
                    ok = False
            if t.get("expected_kind") not in VALID_KINDS:
                print(f"error: {c.get('id')!r} turn {i} bad expected_kind {t.get('expected_kind')!r}", file=sys.stderr)
                ok = False
    return ok


def evaluate_conversation(pipeline, conv, client, collection) -> tuple[dict, list]:
    counts = {name + "_ok": 0 for name in METRIC_NAMES}
    counts.update({name + "_total": 0 for name in METRIC_NAMES})
    rows = []
    for i, t in enumerate(conv["turns"]):
        result = pipeline.ask(conv["id"], t["question"])
        expected = set(t["expected_evidence_ids"])
        counts["follow_up_detection_accuracy_total"] += 1
        counts["follow_up_detection_accuracy_ok"] += int(
            result.detected_follow_up == t["expected_follow_up"]
        )
        if t["expected_standalone"] is not None:
            counts["standalone_question_correctness_total"] += 1
            counts["standalone_question_correctness_ok"] += int(
                normalize_standalone(result.standalone_question or "")
                == normalize_standalone(t["expected_standalone"])
            )
        if t["expected_kind"] in ("context_switch", "standalone"):
            counts["context_switch_accuracy_total"] += 1
            counts["context_switch_accuracy_ok"] += int(
                result.resolution_kind == t["expected_kind"]
            )
        if t["expected_kind"] == "evidence_reference":
            counts["evidence_reference_resolution_accuracy_total"] += 1
            counts["evidence_reference_resolution_accuracy_ok"] += int(
                set(result.resolved_evidence_ids) == expected
            )
        if t["expected_kind"] in RETRIEVAL_KINDS:
            counts["recall_at_10_after_resolution_total"] += 1
            counts["recall_at_10_after_resolution_ok"] += int(
                expected <= {h.source_id for h in result.hits}
            )
        denominator = (
            result.resolved_evidence_ids
            if t["expected_kind"] == "evidence_reference"
            else result.evidence_ids
        )
        counts["citation_correctness_per_turn_total"] += len(denominator)
        turn_citation_ok = 0
        for sid in denominator:
            hit = fetch_by_source_id(client, collection=collection, source_id=sid)
            if hit is not None and hit.source_id == sid:
                turn_citation_ok += 1
                counts["citation_correctness_per_turn_ok"] += 1
        rows.append(
            {
                "conversation_id": conv["id"],
                "turn_index": i,
                "language": conv["language"],
                "question": t["question"],
                "expected_kind": t["expected_kind"],
                "actual_kind": result.resolution_kind,
                "expected_follow_up": t["expected_follow_up"],
                "detected_follow_up": result.detected_follow_up,
                "expected_standalone": t["expected_standalone"] or "",
                "actual_standalone": result.standalone_question or "",
                "expected_evidence_ids": "|".join(t["expected_evidence_ids"]),
                "actual_evidence_ids": "|".join(result.evidence_ids),
                "citation_ok": f"{turn_citation_ok}/{len(denominator)}",
                "elapsed_ms": f"{result.elapsed_ms:.1f}" if result.elapsed_ms else "",
            }
        )
    return counts, rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate multi-turn context resolution.")
    parser.add_argument("--conversations", type=Path, default=PROJECT_ROOT / "evaluation" / "conversations.json")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--store-dir", type=Path, default=PROJECT_ROOT / "data" / "conversations")
    parser.add_argument("--conversation-id", default=None, help="run only this conversation")
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    collection = qdrant_cfg["collection"]
    convs = _read_json(args.conversations)
    if args.conversation_id:
        convs = [c for c in convs if c["id"] == args.conversation_id]
        if not convs:
            print(f"error: conversation {args.conversation_id!r} not found", file=sys.stderr)
            return 1
    if not _validate(convs):
        return 1

    known_ids = _collect_source_ids(client, collection)
    missing = [
        (c["id"], i, sid)
        for c in convs
        for i, t in enumerate(c["turns"])
        for sid in t["expected_evidence_ids"]
        if sid not in known_ids
    ]
    if missing:
        for cid, i, sid in missing:
            print(f"error: {cid} turn {i}: expected id missing from index: {sid}", file=sys.stderr)
        return 1

    production_key = next(
        k for k, v in MODEL_CATALOG.items() if v.model_id == qdrant_cfg["embedding_model"]
    )
    retriever = HybridRetriever(
        client,
        collection=collection,
        embedder=MultilingualE5Embedder(model_name=qdrant_cfg["embedding_model"]),
        spec=MODEL_CATALOG[production_key],
        sparse_encoder=BM25Tokenizer(),
        detector=ExactDetector.from_index(client, collection),
        expander=SynonymExpander(args.synonyms),
    )
    store = JsonConversationStore(args.store_dir)
    pipeline = ConversationPipeline(
        store=store,
        retriever=retriever,
        classifier=LexiconClassifier(),
        resolver=ContextResolver(),
        rewriter=RuleBasedRewriter(),
    )

    overall = {name + "_ok": 0 for name in METRIC_NAMES}
    overall.update({name + "_total": 0 for name in METRIC_NAMES})
    all_rows = []
    for conv in convs:
        store.delete(conv["id"])
        counts, rows = evaluate_conversation(pipeline, conv, client, collection)
        for name in METRIC_NAMES:
            overall[name + "_ok"] += counts[name + "_ok"]
            overall[name + "_total"] += counts[name + "_total"]
        all_rows.extend(rows)

    print("\nConversation context metrics:")
    print(f"  {'metric':<42} {'score':>8}  {'ok/total':>12}")
    summary = {}
    for name in METRIC_NAMES:
        total = overall[name + "_total"]
        score = overall[name + "_ok"] / total if total else 0.0
        summary[name] = score
        print(f"  {name:<42} {score:>8.3f}  {overall[name + '_ok']:>4}/{total:<4}")

    stamp = date.today().isoformat()
    metrics_path = PROJECT_ROOT / "evaluation" / "results" / f"{stamp}-context-metrics.csv"
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    with metrics_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["section", "label", "value"])
        for name in METRIC_NAMES:
            writer.writerow(["metrics", name, f"{summary[name]:.3f}"])
            writer.writerow(["metrics", f"{name} ok/total", f"{overall[name + '_ok']}/{overall[name + '_total']}"])

    turns_path = PROJECT_ROOT / "evaluation" / "results" / f"{stamp}-context-turns.csv"
    turns_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(all_rows[0].keys()) if all_rows else []
    with turns_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    report_path = PROJECT_ROOT / "evaluation" / "reports" / f"{stamp}-week5-context-eval.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Multi-Turn Context Evaluation — {stamp}",
        "",
        f"- Conversations: {len(convs)} (turns: {len(all_rows)})",
        f"- Retrieval: hybrid (BM25+RRF), top-k {args.top_k}",
        "",
        "## Summary",
        "",
        "| metric | score | ok/total |",
        "|---|---|---|",
    ]
    for name in METRIC_NAMES:
        lines.append(f"| {name} | {summary[name]:.3f} | {overall[name + '_ok']}/{overall[name + '_total']} |")
    lines += ["", "## Per-turn results", "", "| conv | turn | expected kind | actual kind | follow-up ok | standalone ok | evidence ids |", "|---|---|---|---|---|---|---|"]
    for row in all_rows:
        lines.append(
            f"| {row['conversation_id']} | {row['turn_index']} | {row['expected_kind']} | {row['actual_kind']} "
            f"| {row['expected_follow_up'] == row['detected_follow_up']} "
            f"| {row['expected_standalone'] == row['actual_standalone']} "
            f"| {row['actual_evidence_ids']} |"
        )
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"\nmetrics written: {metrics_path}")
    print(f"turns written: {turns_path}")
    print(f"report written: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Smoke test the CLI**

Run: `uv run python scripts/evaluate_conversations.py --help`
Expected: usage text with the five flags.

- [ ] **Step 3: Verify the ID check catches a bad ID**

Run: `uv run python scripts/evaluate_conversations.py --conversation-id does-not-exist`
Expected: `error: conversation 'does-not-exist' not found` + exit 1.

- [ ] **Step 4: Run the full eval against live Qdrant** (Qdrant daemon must be up; if not, start it first)

Run: `uv run python scripts/evaluate_conversations.py`
Expected: terminal table with the six metrics (detection/resolution metrics should be ≥ 0.9 — if not, debug the failing turns with `--conversation-id` before moving on), three artifact paths printed, exit 0.

- [ ] **Step 5: Commit**

```bash
git add scripts/evaluate_conversations.py
git commit -m "feat: multi-turn context evaluation CLI with six metrics"
```

---

### Task 9: Week 5 retrospective + final verification

**Files:**
- Create: `docs/superpowers/reports/2026-08-15-week5-context-report.md`

**Report content** (follow the week 1-4 retrospective style in `docs/superpowers/reports/`): what was built (state/resolver/rewriter/classifier/pipeline, golden set, eval CLI); the six §28 metric scores from the Task 8 run; analysis per metric (which templates failed, e.g. anaphora rule misses); comparison vs week 4 baseline (recall@10 after resolution vs the 0.253 hybrid / 0.273 dense baseline — context resolution must not degrade it); noted deviations (no "yang" insertion in the ID rewriter template vs pedoman §16.4 wording; no condition reordering; evidence-reference turns skip search per §24); known week 4 ceilings that still apply (Arabic 0/4, near-dup crowding); V2 roadmap linkage (item #8: multi-turn metrics feed the roadmap); explicit "No LLM used — all deterministic rules" statement.

- [ ] **Step 1: Write the report** — content per above; keep it factual, cite the metrics CSV numbers from the Task 8 run. Also state the golden-set coverage matrix (12 convs, 35 turns, ≥4 anaphoric chains, ≥6 evidence references, ≥3 context switches, ID/EN/AR).

- [ ] **Step 2: Run the full offline suite once more**

Run: `uv run pytest -m "not slow"`
Expected: all green (92 previous + 46 new).

- [ ] **Step 3: Commit the report (+ the pending week 1-2 report move)**

```bash
git add docs/superpowers/reports/2026-08-15-week5-context-report.md
git commit -m "docs: week5 multi-turn context report with six-metric results"
git add reports/2026-08-13-week1-week2-report.md docs/superpowers/reports/2026-08-13-week1-week2-report.md
git commit -m "chore: move week1-2 report to docs/superpowers/reports"
```

- [ ] **Step 4: Sanity-check git state**

Run: `git status --short && git log --oneline -8`
Expected: clean tree; week 5 commits on top of `02856ce`.

---

## Self-Review Notes

- Spec coverage: §16.1 (Task 2), §16.3 (Task 1 + 6), §16.4 (Task 4), §24 (Tasks 3, 5, 6), §17 W5 slice (Task 6), §28 (Tasks 7-8), §15 layout (Tasks 1-6), eval artifacts + report (Tasks 8-9). All six metrics mapped in Task 8.
- Type consistency: `Classification`, `ResolutionOutcome` (incl. `condition`), `RewriteResult`, `TurnResult` (incl. `resolved_evidence_ids`) are defined once and referenced consistently in later tasks; `fetch_by_source_id(client, *, collection, source_id)` signature matches all call sites.
- Known deviations from the pedoman are explicit (rewriter template wording; noted in Task 4 and reported in Task 9).
