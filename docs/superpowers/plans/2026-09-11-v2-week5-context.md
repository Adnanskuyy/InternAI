# v2 Week 5 — Multi-Turn Context Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add stateful multi-turn context to the v2 RAG pipeline: conversation state, follow-up detection, evidence-reference resolution, standalone question generation, and the six pedoman §28 context metrics with a refreshed golden conversation set.

**Architecture:** A thin `ConversationPipeline` orchestrates untouched retrieval: `ContextResolver` (ordered deterministic rules) → `RuleBasedRewriter` (templates) → `BalancedRetriever.search()` or the new `fetch_by_source_id()` for evidence references → `JsonConversationStore` (one JSON per conversation, IDs + user text only). The eval CLI replays `evaluation/conversations.json` per conversation on a fresh state and reports the six §28 metrics. No LLM anywhere.

**Tech Stack:** Python 3.11+, dataclasses, qdrant-client, existing v2 retrievers (`BalancedRetriever`, `DenseRetriever`), pytest, uv. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-09-11-v2-week5-context-design.md` (approved).

## Global Constraints

- `source_truth/` is read-only.
- No LLM-generated religious text. Previous LLM answers never become evidence; state persists IDs and user-authored text only.
- Resolver/rewriter are deterministic rules; keep the `Rewriter` protocol seam for a future LLM implementation (do not implement one).
- Default retriever behavior is unchanged except: `HitOrigin` gains `"fetch"` and `BalancedRetriever` gains `fetch_by_source_id()`. Kitab fusion, reranker, answers, and the FastAPI `/api/v1/ask` are W6–W8 (out of scope).
- Evidence-reference turns perform **no search**: resolve `last_evidence_ids` by reference type → re-fetch each ID. `last_evidence_ids` is unchanged by such a turn.
- Every other turn re-retrieves from the standalone question (or raw question when no rewrite).
- Commit style matches the repo: `feat(w5): …`, `test(w5): …`, `docs(w5): …`.
- Fast suite: `uv run pytest -q` (must stay green after every task). Slow tests: `$env:RUN_SLOW='1'; uv run pytest -q` (PowerShell).
- Leave the untracked/renamed W4.1 report (`docs/superpowers/reports/2026-09-07-week41-kitab-corpus-expansion-report.md`) out of W5 commits.

## File Structure

New files:

| File | Responsibility |
|---|---|
| `app/context/state.py` | `TurnRecord`, `ConversationState`, `ConversationStore` protocol, `JsonConversationStore` |
| `app/context/resolver.py` | `ResolutionOutcome`, `ContextResolver` (evidence ref → anaphoric → ellipsis → standalone/context switch) |
| `app/context/rewriter.py` | `RewriteResult`, `Rewriter` protocol, `RuleBasedRewriter`, `normalize_standalone` |
| `app/context/pipeline.py` | `TurnResult`, `ConversationPipeline` orchestrator |
| `evaluation/context_metrics.py` | Pure metric helpers for §28 context metrics |
| `scripts/evaluate_conversations.py` | Conversation eval CLI (mirrors `scripts/evaluate_retrieval.py`) |
| `tests/test_context_state.py` | Store/model tests |
| `tests/test_context_resolver.py` | Rule table tests |
| `tests/test_context_rewriter.py` | Template tests |
| `tests/test_context_pipeline.py` | Orchestration + integration tests |
| `tests/test_conversations_golden.py` | Golden schema/coverage/ID validation |
| `tests/test_context_metrics.py` | Metric helper tests |
| `tests/test_evaluate_conversations_cli.py` | Offline CLI helper tests |

Modified files:

| File | Change |
|---|---|
| `app/retrieval/base.py` | `HitOrigin` += `"fetch"` |
| `app/retrieval/balanced.py` | `fetch_by_source_id()`; exact loop refactored onto it |
| `app/rag/query_analyzer.py` | `subtopic`/`issue` widened to `str \| None`; subtopic matching; `load_topics` subtopic validation |
| `config/topics.json` | optional `subtopics` per topic; `bertaubat` added to `akhlak` |
| `evaluation/conversations.json` | refreshed golden set (schema + v2 template strings + topic keys) |
| `tests/test_balanced.py` | fetch tests |
| `tests/test_query_analyzer.py` | subtopic tests |

---

### Task 1: Direct fetch by source ID

**Files:**
- Modify: `app/retrieval/base.py:11`
- Modify: `app/retrieval/balanced.py` (add method; refactor exact loop at lines 76–90)
- Test: `tests/test_balanced.py` (append)

**Interfaces:**
- Consumes: `point_id(source_id)` (`app/indexing/indexer.py:23`), `RetrievalHit` (`app/retrieval/base.py:14`).
- Produces: `BalancedRetriever.fetch_by_source_id(source_id: str) -> RetrievalHit | None` returning `origin="fetch"`, `score=1.0`, `rank=0`, `payload` from the stored point. `HitOrigin = Literal["exact", "dense", "sparse", "fetch"]`. Task 6 (pipeline) and Task 9 (citation metric) call `fetch_by_source_id`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_balanced.py`:

```python
def test_fetch_by_source_id_returns_fetch_origin_hit(env):
    client, _ = env
    ret = BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",))
    hit = ret.fetch_by_source_id("quran:2:183")
    assert hit is not None
    assert hit.source_id == "quran:2:183"
    assert hit.origin == "fetch"
    assert hit.score == 1.0 and hit.rank == 0
    assert hit.payload["source_id"] == "quran:2:183"


def test_fetch_by_source_id_missing_returns_none(env):
    client, _ = env
    ret = BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",))
    assert ret.fetch_by_source_id("quran:114:999") is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_balanced.py -q`
Expected: FAIL — `AttributeError: 'BalancedRetriever' object has no attribute 'fetch_by_source_id'`.

- [ ] **Step 3: Implement**

In `app/retrieval/base.py` line 11 change:

```python
HitOrigin = Literal["exact", "dense", "sparse", "fetch"]
```

In `app/retrieval/balanced.py`, add this method to `BalancedRetriever` (place it directly above `search`):

```python
    def fetch_by_source_id(self, source_id: str) -> Optional[RetrievalHit]:
        records = self._client.retrieve(
            self._collection, ids=[point_id(source_id)], with_payload=True
        )
        if not records:
            return None
        return RetrievalHit(
            source_id=source_id,
            score=1.0,
            rank=0,
            origin="fetch",
            payload=dict(records[0].payload or {}),
        )
```

Replace the exact-detection loop in `search` (currently lines 76–89) with:

```python
        exact_hits: dict[str, RetrievalHit] = {}
        if self._exact is not None:
            for match in self._exact.detect(query):
                hit = self.fetch_by_source_id(match.source_id)
                if hit is None:
                    continue
                exact_hits.setdefault(
                    match.source_id,
                    RetrievalHit(
                        source_id=hit.source_id, score=1.0, rank=0,
                        origin="exact", payload=hit.payload,
                    ),
                )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_balanced.py -q`
Expected: PASS (all existing exact-hit tests still pass — they assert `origin == "exact"`).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/base.py app/retrieval/balanced.py tests/test_balanced.py
git commit -m "feat(w5): BalancedRetriever.fetch_by_source_id + fetch hit origin"
```

---

### Task 2: Subtopic lexicons + classifier issue population

**Files:**
- Modify: `config/topics.json` (full rewrite)
- Modify: `app/rag/query_analyzer.py`
- Test: `tests/test_query_analyzer.py` (append)

**Interfaces:**
- Consumes: existing `_keyword_hits` matching (Arabic substring, Latin `\b` word-boundary, case-insensitive).
- Produces: `QueryAnalysis.subtopic: str | None` and `QueryAnalysis.issue: str | None` (same key, both `None` when no subtopic hits). `load_topics` accepts optional `"subtopics"` per topic. Task 3 stores `classification.issue` as `active_issue`; Task 6 snapshots it into `TurnRecord`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_query_analyzer.py`:

```python
def test_subtopic_hit_populates_subtopic_and_issue():
    analysis = classify_query("Bagaimana hukum air sedikit terkena najis?", TOPICS)
    assert analysis.topic == "thaharah"
    assert (analysis.subtopic, analysis.issue) == ("water_impurity", "water_impurity")
    assert classify_query("Bagaimana tata cara berwudhu yang benar?", TOPICS).subtopic == "wudhu"
    assert classify_query("Apa itu tauhid dan apa dalilnya?", TOPICS).subtopic == "tawhid"
    assert classify_query("كيف يفرح الله بتوبة عبده؟", TOPICS).subtopic == "repentance"
    assert classify_query("Bagaimana adab berbakti kepada kedua orang tua?", TOPICS).subtopic == "parents"


def test_subtopic_absent_returns_none():
    analysis = classify_query("Bagaimana hukum shalat ketika musafir?", TOPICS)
    assert analysis.topic == "salat"
    assert analysis.subtopic is None and analysis.issue is None


def test_subtopic_first_match_order():
    topics = {"t": {"keywords": ["k"], "sources": ["quran"], "subtopics": {"a": ["x"], "b": ["y"]}}}
    assert classify_query("k x y", topics).subtopic == "a"


def test_bertaubat_hits_akhlak():
    assert classify_query("Bagaimana cara bertaubat dari dosa?", TOPICS).topic == "akhlak"


def test_load_topics_rejects_bad_subtopics(tmp_path):
    bad = tmp_path / "t1.json"
    bad.write_text(
        json.dumps({"salat": {"keywords": ["salat"], "sources": ["quran"], "subtopics": {}}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_topics(bad)
    bad2 = tmp_path / "t2.json"
    bad2.write_text(
        json.dumps({"salat": {"keywords": ["salat"], "sources": ["quran"], "subtopics": {"x": []}}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_topics(bad2)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_query_analyzer.py -q`
Expected: FAIL — subtopic is `None` for the new assertions; `bertaubat` does not classify.

- [ ] **Step 3: Rewrite `config/topics.json`**

```json
{
  "thaharah": {"keywords": ["wudhu", "wudu", "berwudhu", "najis", "bersuci", "thaharah", "الوضوء", "وضوء", "طهارة"], "sources": ["quran", "bukhari"], "subtopics": {"wudhu": ["wudhu", "wudu", "berwudhu", "الوضوء", "وضوء"], "water_impurity": ["air", "najis", "bersuci", "الماء", "النجاسة", "طهارة"], "tayamum": ["tayamum", "tayammum", "تيمم"]}},
  "salat": {"keywords": ["shalat", "sholat", "salat", "solat", "prayer", "iqamah", "berjamaah", "الصلاة", "صلاة"], "sources": ["quran", "bukhari"], "subtopics": {"prayer_steps": ["tata cara shalat", "tata cara salat", "cara shalat", "shalat yang benar", "صفة الصلاة"], "prayer_omission": ["meninggalkan shalat", "meninggalkan salat", "leave prayer", "ترك الصلاة"], "missed_rakat": ["rakaat", "raka'at", "rakat", "lupa jumlah", "ركعة", "ركعات"]}},
  "zakat": {"keywords": ["zakat", "zakah", "sedekah", "alms", "زكاة"], "sources": ["quran", "bukhari"], "subtopics": {"zakat_fitrah": ["zakat fitrah", "fitrah"], "zakat_recipients": ["golongan yang berhak", "berhak menerima", "penerima zakat", "mustahik", "asnaf", "المستحقين"], "zakat_currency": ["dibayar dengan uang", "uang", "currency", "mata uang", "بالنقود"]}},
  "sawm": {"keywords": ["puasa", "fasting", "sawm", "shiyam", "ramadhan", "صوم"], "sources": ["quran", "bukhari"], "subtopics": {"fast_invalidators": ["membatalkan puasa", "batal puasa", "invalidators", "مبطلات الصوم", "يفطر"], "forgetful_eating": ["makan karena lupa", "lupa makan", "forgetful", "أكل ناسيا"]}},
  "hajj": {"keywords": ["hajj", "haji", "pilgrimage", "umrah", "حج"], "sources": ["quran", "bukhari"], "subtopics": {"hajj_obligation": ["wajib", "kewajiban", "obligation", "شروط الحج"], "hajj_pillars": ["rukun haji", "rukun-rukun haji", "rukun", "rukun-rukun", "pillars of hajj", "أركان الحج"]}},
  "aqidah": {"keywords": ["tauhid", "iman", "syirik", "arkan", "rukun", "pillars", "faith", "أركان", "الإسلام"], "sources": ["quran", "bukhari"], "subtopics": {"tawhid": ["tauhid", "tawhid", "التوحيد", "أصول الدين"], "shirk": ["syirik", "shirk", "الشرك"]}},
  "muamalah": {"keywords": ["riba", "usury", "jual beli", "trade", "الربا"], "sources": ["quran", "bukhari"], "subtopics": {"riba": ["riba", "usury", "الربا"]}},
  "akhlak": {"keywords": ["taubat", "bertaubat", "tobat", "akhlak", "adab", "repentance", "توبة"], "sources": ["quran", "bukhari"], "subtopics": {"parents": ["orang tua", "kedua orang tua", "berbakti", "الوالدين", "birr al-walidayn"], "repentance": ["taubat", "bertaubat", "tobat", "repentance", "توبة"]}}
}
```

- [ ] **Step 4: Extend `app/rag/query_analyzer.py`**

Widen the dataclass fields (line 15–16):

```python
    subtopic: str | None = None
    issue: str | None = None
```

Add subtopic validation inside the per-topic loop of `load_topics`, after the `sources` check:

```python
        subtopics = entry.get("subtopics") if isinstance(entry, dict) else None
        if subtopics is not None:
            if not isinstance(subtopics, dict) or not subtopics:
                raise ValueError(f"topic {topic!r}: subtopics must be a non-empty object")
            for key, keywords in subtopics.items():
                if not isinstance(keywords, list) or not keywords or not all(
                    isinstance(k, str) and k.strip() for k in keywords
                ):
                    raise ValueError(
                        f"topic {topic!r} subtopic {key!r}: keywords must be a non-empty list of strings"
                    )
```

Add a helper below `_keyword_hits` and use it in `classify_query`:

```python
def _match_subtopic(query: str, subtopics: dict) -> str | None:
    for key, keywords in subtopics.items():
        for keyword in keywords:
            if _keyword_hits(query, keyword):
                return key
    return None


def classify_query(query: str, topics: dict[str, dict]) -> QueryAnalysis:
    for topic, entry in topics.items():
        for keyword in entry["keywords"]:
            if _keyword_hits(query, keyword):
                issue = _match_subtopic(query, entry.get("subtopics") or {})
                return QueryAnalysis(
                    intent="fiqh_question",
                    topic=topic,
                    subtopic=issue,
                    issue=issue,
                    source_preference=list(entry["sources"]),
                )
    return QueryAnalysis(intent="other", topic=None)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_query_analyzer.py -q && uv run pytest -q`
Expected: PASS — both new and existing analyzer tests green, whole fast suite green.

- [ ] **Step 6: Commit**

```bash
git add config/topics.json app/rag/query_analyzer.py tests/test_query_analyzer.py
git commit -m "feat(w5): subtopic lexicons populate Classifier subtopic/issue"
```

### Task 3: Conversation state + JSON store

**Files:**
- Create: `app/context/state.py`
- Test: `tests/test_context_state.py`

**Interfaces:**
- Consumes: nothing (leaf module).
- Produces: `TurnRecord`, `ConversationState` (fields exactly `version=1, conversation_id, active_topic, active_issue, active_sources, last_evidence_ids, turns`; `last_turn` property; `to_dict()`/`from_dict()`), `ConversationStore` protocol (`load`, `save`, `delete`, `list_conversations`), `JsonConversationStore(root="data/conversations")`. Tasks 4–6 import all of these.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_context_state.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_context_state.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.context.state'`.

- [ ] **Step 3: Implement `app/context/state.py`**

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_context_state.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/context/state.py tests/test_context_state.py
git commit -m "feat(w5): conversation state models + JSON store"
```

---

### Task 4: Context resolver

**Files:**
- Create: `app/context/resolver.py`
- Test: `tests/test_context_resolver.py`

**Interfaces:**
- Consumes: `ConversationState` (Task 3), `QueryAnalysis` (`app/rag/query_analyzer.py`), `normalize` helpers from own module.
- Produces: kind constants `KIND_FIRST_TURN/KIND_ANAPHORIC/KIND_EVIDENCE_REFERENCE/KIND_CONTEXT_SWITCH/KIND_STANDALONE`, reference constants `REFERENCE_HADIS/REFERENCE_AYAT/REFERENCE_GENERIC`, `ResolutionOutcome{is_follow_up, resolution_kind, reference_type, resolved_evidence_ids: tuple[str, ...], matched_cue}` and `ContextResolver.resolve(question, state, classification) -> ResolutionOutcome`. Tasks 5–6 consume all of these.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_context_resolver.py`:

```python
from app.context.resolver import (
    KIND_ANAPHORIC,
    KIND_CONTEXT_SWITCH,
    KIND_EVIDENCE_REFERENCE,
    KIND_FIRST_TURN,
    KIND_STANDALONE,
    REFERENCE_AYAT,
    REFERENCE_GENERIC,
    REFERENCE_HADIS,
    ContextResolver,
)
from app.context.state import ConversationState, TurnRecord
from app.rag.query_analyzer import QueryAnalysis


def _state(active_topic="thaharah", last=("bukhari:book-4:row-6", "quran:5:6")):
    return ConversationState(
        conversation_id="c",
        active_topic=active_topic,
        last_evidence_ids=list(last),
        turns=[
            TurnRecord(
                turn_index=1,
                question="Bagaimana hukum air sedikit terkena najis?",
                standalone_question=None,
                resolution_kind="first_turn",
                reference_type=None,
                evidence_ids=list(last),
                topic=active_topic,
            )
        ],
    )


def _fiqh(topic, query="q"):
    return QueryAnalysis(intent="fiqh_question", topic=topic, source_preference=["quran", "bukhari"])


def _other():
    return QueryAnalysis(intent="other", topic=None)


def test_first_turn_when_state_has_no_turns():
    empty = ConversationState(conversation_id="c")
    outcome = ContextResolver().resolve("Apa itu najis?", empty, _other())
    assert outcome.resolution_kind == KIND_FIRST_TURN
    assert outcome.is_follow_up is False and outcome.resolved_evidence_ids == ()


def test_hadis_reference_filters_to_bukhari():
    outcome = ContextResolver().resolve("Hadis yang tadi maksudnya apa?", _state(), _other())
    assert outcome.resolution_kind == KIND_EVIDENCE_REFERENCE
    assert outcome.reference_type == REFERENCE_HADIS
    assert outcome.resolved_evidence_ids == ("bukhari:book-4:row-6",)
    assert outcome.is_follow_up is True and outcome.matched_cue == "hadis"


def test_ayat_reference_filters_to_quran():
    outcome = ContextResolver().resolve("Ayat yang tadi, tolong jelaskan!", _state(), _other())
    assert outcome.reference_type == REFERENCE_AYAT
    assert outcome.resolved_evidence_ids == ("quran:5:6",)


def test_generic_reference_keeps_all_ids():
    outcome = ContextResolver().resolve("Yang tadi itu apa?", _state(), _other())
    assert outcome.resolution_kind == KIND_EVIDENCE_REFERENCE
    assert outcome.reference_type == REFERENCE_GENERIC
    assert outcome.resolved_evidence_ids == ("bukhari:book-4:row-6", "quran:5:6")


def test_deictic_too_far_does_not_match():
    far = "Hadis yang " + "sangat panjang " * 6 + "tadi"
    outcome = ContextResolver().resolve(far, _state(), _other())
    assert outcome.resolution_kind != KIND_EVIDENCE_REFERENCE


def test_punctuation_boundary_stops_deictic_window():
    question = "Hadis yang tadi. Ayat yang tadi apa maksudnya?"
    outcome = ContextResolver().resolve(question, _state(), _other())
    assert outcome.reference_type == REFERENCE_HADIS


def test_anaphoric_openers_id_and_en():
    resolver = ContextResolver()
    for question, cue in (
        ("Kalau airnya tidak berubah, bagaimana?", "kalau"),
        ("Bagaimana kalau airnya tidak berubah?", "bagaimana kalau"),
        ("What if the water is not available?", "what if"),
        ("And if the water is not available?", "and if"),
        ("ماذا لو انقطع الماء؟", "ماذا لو"),
    ):
        outcome = resolver.resolve(question, _state(), _fiqh("thaharah"))
        assert outcome.resolution_kind == KIND_ANAPHORIC, question
        assert outcome.matched_cue == cue
        assert outcome.is_follow_up is True


def test_ellipsis_short_question_is_anaphoric():
    outcome = ContextResolver().resolve("Dan berapa lama?", _state(), _other())
    assert outcome.resolution_kind == KIND_ANAPHORIC


def test_context_switch_when_topic_changes():
    outcome = ContextResolver().resolve(
        "Bagaimana hukum jual beli dengan riba?", _state(), _fiqh("muamalah")
    )
    assert outcome.resolution_kind == KIND_CONTEXT_SWITCH
    assert outcome.is_follow_up is False


def test_standalone_when_topic_matches_or_unknown():
    resolver = ContextResolver()
    assert resolver.resolve("Apa saja rukun-rukun haji?", _state(), _fiqh("thaharah")).resolution_kind == KIND_STANDALONE
    assert resolver.resolve("Apa saja rukun-rukun haji?", _state("hajj"), _fiqh("hajj")).resolution_kind == KIND_STANDALONE
    assert resolver.resolve("Ceritakan sejarah nabi", _state(), _other()).resolution_kind == KIND_STANDALONE
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_context_resolver.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.context.resolver'`.

- [ ] **Step 3: Implement `app/context/resolver.py`**

```python
from __future__ import annotations

import re
from dataclasses import dataclass

from app.context.state import ConversationState
from app.rag.query_analyzer import QueryAnalysis

KIND_FIRST_TURN = "first_turn"
KIND_ANAPHORIC = "anaphoric"
KIND_EVIDENCE_REFERENCE = "evidence_reference"
KIND_CONTEXT_SWITCH = "context_switch"
KIND_STANDALONE = "standalone"

REFERENCE_HADIS = "hadis"
REFERENCE_AYAT = "ayat"
REFERENCE_GENERIC = "generic"

_HADIS_CUES = ("hadis", "hadits", "hadith", "sunnah")
_AYAT_CUES = ("ayat", "ayah", "verse", "quran", "qur'an", "al-qur'an", "surat", "surah")
_DEICTIC = ("tadi", "tersebut", "itu", "barusan", "sebelumnya", "mentioned")
_GENERIC_CUES = ("yang tadi", "yg tadi", "tersebut tadi", "tadi itu")
_ANAPHORIC_ID = (
    "bagaimana kalau",
    "bagaimana jika",
    "kalau begitu",
    "bagaimana dengan",
    "dan jika",
    "kalau",
    "jika",
    "apabila",
    "lalu",
    "kemudian",
)
_ANAPHORIC_EN = ("what if", "and if", "how about", "what about", "if ", "then ")
_ANAPHORIC_AR = ("ماذا لو", "وإذا", "إذا", "ثم", "طيب")
_QUESTION_WORDS = (
    "apa", "bagaimana", "berapa", "siapa", "mengapa", "kenapa",
    "what", "how", "why", "which",
    "ما", "ماذا", "كيف", "لماذا",
)
_DEICTIC_WINDOW = 60
_BOUNDARY_RE = re.compile(r"[?!.,\n]")
_LEADING_STRIP = "\"'«»… \t"


@dataclass(frozen=True)
class ResolutionOutcome:
    is_follow_up: bool
    resolution_kind: str
    reference_type: str | None = None
    resolved_evidence_ids: tuple[str, ...] = ()
    matched_cue: str | None = None


def _has_latin_word(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def _deictic_after(question: str, position: int) -> str | None:
    window = question[position : position + _DEICTIC_WINDOW]
    boundary = _BOUNDARY_RE.search(window)
    if boundary is not None:
        window = window[: boundary.start()]
    for cue in _DEICTIC:
        if cue in window:
            return cue
    return None


def _match_evidence_reference(question: str) -> tuple[str | None, str | None]:
    lowered = question.lower()
    for reference_type, cues in (
        (REFERENCE_HADIS, _HADIS_CUES),
        (REFERENCE_AYAT, _AYAT_CUES),
    ):
        for cue in cues:
            match = re.search(rf"\b{re.escape(cue)}\b", lowered)
            if match is None:
                continue
            if _deictic_after(lowered, match.end()) is not None:
                return reference_type, cue
    for cue in _GENERIC_CUES:
        if cue in lowered:
            return REFERENCE_GENERIC, cue
    return None, None


def _match_anaphoric_opener(question: str) -> str | None:
    lowered = question.strip().lower().lstrip(_LEADING_STRIP)
    for cue in _ANAPHORIC_ID + _ANAPHORIC_EN + _ANAPHORIC_AR:
        if lowered.startswith(cue):
            return cue
    return None


def _has_question_word(question: str) -> bool:
    lowered = question.lower()
    return any(
        word in lowered if re.search(r"[\u0600-\u06FF]", word) else _has_latin_word(lowered, word)
        for word in _QUESTION_WORDS
    )


def _is_ellipsis(question: str, classification: QueryAnalysis) -> bool:
    if classification.topic is not None:
        return False
    if len(question.split()) > 4:
        return False
    return _has_question_word(question)


def _filter_ids(evidence_ids: list[str], reference_type: str | None) -> tuple[str, ...]:
    if reference_type == REFERENCE_HADIS:
        prefix = "bukhari:"
    elif reference_type == REFERENCE_AYAT:
        prefix = "quran:"
    else:
        prefix = ""
    return tuple(source_id for source_id in evidence_ids if source_id.startswith(prefix))


class ContextResolver:
    def resolve(
        self,
        question: str,
        state: ConversationState | None,
        classification: QueryAnalysis,
    ) -> ResolutionOutcome:
        if state is None or not state.turns:
            return ResolutionOutcome(False, KIND_FIRST_TURN)

        reference_type, cue = _match_evidence_reference(question)
        if reference_type is not None:
            return ResolutionOutcome(
                is_follow_up=True,
                resolution_kind=KIND_EVIDENCE_REFERENCE,
                reference_type=reference_type,
                resolved_evidence_ids=_filter_ids(state.last_evidence_ids, reference_type),
                matched_cue=cue,
            )

        cue = _match_anaphoric_opener(question)
        if cue is not None:
            return ResolutionOutcome(True, KIND_ANAPHORIC, matched_cue=cue)

        if _is_ellipsis(question, classification):
            return ResolutionOutcome(True, KIND_ANAPHORIC)

        if classification.topic is not None and classification.topic != state.active_topic:
            return ResolutionOutcome(False, KIND_CONTEXT_SWITCH)

        return ResolutionOutcome(False, KIND_STANDALONE)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_context_resolver.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/context/resolver.py tests/test_context_resolver.py
git commit -m "feat(w5): deterministic context resolver with typed evidence references"
```

---

### Task 5: Standalone question rewriter

**Files:**
- Create: `app/context/rewriter.py`
- Test: `tests/test_context_rewriter.py`

**Interfaces:**
- Consumes: `ConversationState` (Task 3), `ResolutionOutcome` + `KIND_ANAPHORIC` (Task 4).
- Produces: `RewriteResult{standalone_question, used_rule, confidence}`, `Rewriter` protocol (`rewrite(question, resolution, state, language)`), `RuleBasedRewriter`, `normalize_standalone(text)`. Task 6 consumes all; Task 8's metrics import `normalize_standalone`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_context_rewriter.py`:

```python
from app.context.resolver import (
    KIND_ANAPHORIC,
    KIND_CONTEXT_SWITCH,
    KIND_EVIDENCE_REFERENCE,
    KIND_FIRST_TURN,
    ResolutionOutcome,
)
from app.context.rewriter import RuleBasedRewriter, normalize_standalone
from app.context.state import ConversationState, TurnRecord


def _state(previous="Bagaimana hukum air sedikit terkena najis?"):
    return ConversationState(
        conversation_id="c",
        active_topic="thaharah",
        turns=[
            TurnRecord(
                turn_index=1,
                question=previous,
                standalone_question=None,
                resolution_kind="first_turn",
                reference_type=None,
            )
        ],
    )


def _anaphoric(cue=None):
    return ResolutionOutcome(True, KIND_ANAPHORIC, matched_cue=cue)


def test_id_template():
    result = RuleBasedRewriter().rewrite(
        "Kalau tidak berubah warna dan baunya?", _anaphoric("kalau"), _state(), "id"
    )
    assert result.standalone_question == (
        "Bagaimana hukum air sedikit terkena najis apabila tidak berubah warna dan baunya?"
    )
    assert result.used_rule == "id_apabila_condition"
    assert result.confidence == 1.0


def test_en_template():
    result = RuleBasedRewriter().rewrite(
        "What if the water is not available?",
        _anaphoric("what if"),
        _state("How should one perform wudu before prayer?"),
        "en",
    )
    assert result.standalone_question == (
        "How should one perform wudu before prayer if the water is not available?"
    )
    assert result.used_rule == "en_if_condition"


def test_ar_template():
    result = RuleBasedRewriter().rewrite(
        "ماذا لو انقطع الماء؟",
        _anaphoric("ماذا لو"),
        _state("ما هي صفة الوضوء الصحيح؟"),
        "ar",
    )
    assert result.standalone_question == "ما هي صفة الوضوء الصحيح إذا انقطع الماء؟"
    assert result.used_rule == "ar_iza_condition"


def test_previous_stem_cuts_at_conditional_marker():
    result = RuleBasedRewriter().rewrite(
        "Kalau tidak kuat?", _anaphoric("kalau"), _state("Bagaimana puasa jika sakit?"), "id"
    )
    assert result.standalone_question == "Bagaimana puasa apabila tidak kuat?"


def test_non_anaphoric_kinds_have_no_rewrite():
    rewriter = RuleBasedRewriter()
    for outcome in (
        ResolutionOutcome(False, KIND_FIRST_TURN),
        ResolutionOutcome(False, KIND_CONTEXT_SWITCH),
        ResolutionOutcome(True, KIND_EVIDENCE_REFERENCE, reference_type="hadis"),
    ):
        result = rewriter.rewrite("Hadis yang tadi maksudnya apa?", outcome, _state(), "id")
        assert result.standalone_question is None
        assert result.used_rule is None


def test_normalize_standalone():
    assert normalize_standalone("  Apa   ITU Tauhid?! ") == "apa itu tauhid"
    assert normalize_standalone("ما هي صفة الوضوء الصحيح إذا انقطع الماء؟") == (
        "ما هي صفة الوضوء الصحيح إذا انقطع الماء"
    )
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_context_rewriter.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.context.rewriter'`.

- [ ] **Step 3: Implement `app/context/rewriter.py`**

```python
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from app.context.resolver import KIND_ANAPHORIC, ResolutionOutcome
from app.context.state import ConversationState

_CONDITIONAL_MARKERS = ("kalau", "jika", "apabila", "if")
_TRAILING = "؟?!.,:; \t"


@dataclass(frozen=True)
class RewriteResult:
    standalone_question: str | None
    used_rule: str | None
    confidence: float


class Rewriter(Protocol):
    def rewrite(
        self,
        question: str,
        resolution: ResolutionOutcome,
        state: ConversationState | None,
        language: str,
    ) -> RewriteResult: ...


def _strip_trailing(text: str) -> str:
    return text.strip().rstrip(_TRAILING).strip()


def _prev_stem(previous: str) -> str:
    stem = _strip_trailing(previous)
    lowered = stem.lower()
    cut = len(stem)
    for marker in _CONDITIONAL_MARKERS:
        match = re.search(rf"\b{re.escape(marker)}\b", lowered)
        if match is not None:
            cut = min(cut, match.start())
    return _strip_trailing(stem[:cut])


def _strip_opener(question: str, cue: str | None) -> str:
    text = question.strip()
    if cue and text.lower().startswith(cue):
        text = text[len(cue) :]
    return _strip_trailing(text)


def normalize_standalone(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower()).rstrip("؟?!.").strip()


class RuleBasedRewriter:
    def rewrite(
        self,
        question: str,
        resolution: ResolutionOutcome,
        state: ConversationState | None,
        language: str,
    ) -> RewriteResult:
        if resolution.resolution_kind != KIND_ANAPHORIC:
            return RewriteResult(None, None, 1.0)
        if state is None or not state.turns:
            return RewriteResult(None, None, 0.0)
        condition = _strip_opener(question, resolution.matched_cue)
        stem = _prev_stem(state.turns[-1].question)
        if not condition or not stem:
            return RewriteResult(None, None, 0.0)
        if language == "en":
            template, rule = "{stem} if {condition}?", "en_if_condition"
        elif language == "ar":
            template, rule = "{stem} إذا {condition}؟", "ar_iza_condition"
        else:
            template, rule = "{stem} apabila {condition}?", "id_apabila_condition"
        return RewriteResult(template.format(stem=stem, condition=condition), rule, 1.0)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_context_rewriter.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/context/rewriter.py tests/test_context_rewriter.py
git commit -m "feat(w5): rule-based standalone question rewriter"
```

### Task 6: Conversation pipeline

**Files:**
- Create: `app/context/pipeline.py`
- Test: `tests/test_context_pipeline.py`

**Interfaces:**
- Consumes: `ContextResolver`/`ResolutionOutcome` (Task 4), `RuleBasedRewriter`/`Rewriter` (Task 5), `ConversationState`/`ConversationStore`/`TurnRecord` (Task 3), `classify_query`/`QueryAnalysis`, `detect_language`, `RetrievalHit`, and `BalancedRetriever.search`/`fetch_by_source_id` (Task 1).
- Produces: `TurnResult{conversation_id, turn_index, resolution_kind, detected_follow_up, standalone_question, reference_type, resolved_evidence_ids, evidence_ids, last_evidence_ids, classification, hits, elapsed_ms}` and `ConversationPipeline(retriever, store, topics, *, rewriter=None, top_k=10).ask(conversation_id, question, *, lang=None) -> TurnResult`. Task 9's CLI consumes both.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_context_pipeline.py`:

```python
from pathlib import Path

from qdrant_client import QdrantClient

from app.context.pipeline import ConversationPipeline
from app.context.state import ConversationState, JsonConversationStore, TurnRecord
from app.indexing.indexer import index_documents
from app.rag.query_analyzer import load_topics
from app.retrieval.base import RetrievalHit
from app.retrieval.balanced import BalancedRetriever
from app.retrieval.dense import DenseRetriever
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases
from tests.stubs import StubDense, StubSparse
from tests.test_balanced import _docs, _resolved

ROOT = Path(__file__).resolve().parents[1]
TOPICS = load_topics(ROOT / "config" / "topics.json")


def _hit(source_id, origin="dense"):
    return RetrievalHit(
        source_id=source_id, score=0.9, rank=0, origin=origin,
        payload={"source_id": source_id},
    )


class FakeRetriever:
    def __init__(self, hits_by_query=None, fetch=None):
        self.searches = []
        self.fetched = []
        self._hits_by_query = hits_by_query or {}
        self._fetch = fetch or {}

    def search(self, query, *, top_k=10):
        self.searches.append((query, top_k))
        return list(self._hits_by_query.get(query, []))

    def fetch_by_source_id(self, source_id):
        self.fetched.append(source_id)
        return self._fetch.get(source_id)


def _pipe(tmp_path, retriever):
    return ConversationPipeline(retriever, JsonConversationStore(tmp_path / "state"), TOPICS)


def test_first_turn_searches_raw_question_and_updates_state(tmp_path):
    question = "Bagaimana hukum air sedikit terkena najis?"
    retriever = FakeRetriever({question: [_hit("bukhari:book-4:row-105")]})
    result = _pipe(tmp_path, retriever).ask("c1", question)
    assert retriever.searches == [(question, 10)]
    assert retriever.fetched == []
    assert result.turn_index == 1
    assert result.resolution_kind == "first_turn"
    assert result.detected_follow_up is False
    assert result.standalone_question is None
    assert result.evidence_ids == ["bukhari:book-4:row-105"]
    assert result.last_evidence_ids == ["bukhari:book-4:row-105"]
    state = JsonConversationStore(tmp_path / "state").load("c1")
    assert state.active_topic == "thaharah"
    assert state.active_issue == "water_impurity"
    assert state.active_sources == ["quran", "bukhari"]
    assert state.turns[0].question == question


def test_anaphoric_rewrites_and_searches_standalone(tmp_path):
    first = "Bagaimana tata cara berwudhu yang benar?"
    standalone = "Bagaimana tata cara berwudhu yang benar apabila urutannya tidak berurutan?"
    retriever = FakeRetriever({first: [_hit("quran:5:6")], standalone: [_hit("bukhari:book-4:row-6")]})
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", "Kalau urutannya tidak berurutan?")
    assert retriever.searches[-1] == (standalone, 10)
    assert result.resolution_kind == "anaphoric"
    assert result.detected_follow_up is True
    assert result.standalone_question == standalone
    assert result.evidence_ids == ["bukhari:book-4:row-6"]


def test_evidence_reference_fetches_without_search(tmp_path):
    first = "Bagaimana tata cara berwudhu yang benar?"
    retriever = FakeRetriever(
        {first: [_hit("quran:5:6"), _hit("bukhari:book-4:row-6")]},
        fetch={"bukhari:book-4:row-6": _hit("bukhari:book-4:row-6", origin="fetch")},
    )
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", "Hadis yang tadi maksudnya apa?")
    assert retriever.searches == [(first, 10)]
    assert retriever.fetched == ["bukhari:book-4:row-6"]
    assert result.resolution_kind == "evidence_reference"
    assert result.reference_type == "hadis"
    assert result.resolved_evidence_ids == ["bukhari:book-4:row-6"]
    assert result.evidence_ids == ["bukhari:book-4:row-6"]
    assert result.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]


def test_evidence_reference_missing_id_is_dropped_but_resolution_kept(tmp_path):
    first = "Bagaimana tata cara berwudhu yang benar?"
    retriever = FakeRetriever({first: [_hit("bukhari:book-4:row-6")]})
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", "Hadis yang tadi maksudnya apa?")
    assert result.resolved_evidence_ids == ["bukhari:book-4:row-6"]
    assert result.evidence_ids == []
    assert result.last_evidence_ids == ["bukhari:book-4:row-6"]


def test_context_switch_replaces_topic_and_uses_raw_question(tmp_path):
    first = "Bagaimana hukum air sedikit terkena najis?"
    switch = "Bagaimana hukum riba dalam Islam?"
    retriever = FakeRetriever({first: [_hit("bukhari:book-4:row-105")], switch: [_hit("quran:2:275")]})
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", first)
    result = pipe.ask("c1", switch)
    assert result.resolution_kind == "context_switch"
    assert result.standalone_question is None
    assert retriever.searches[-1] == (switch, 10)
    state = JsonConversationStore(tmp_path / "state").load("c1")
    assert state.active_topic == "muamalah"
    assert state.active_sources == ["quran", "bukhari"]
    assert state.last_evidence_ids == ["quran:2:275"]


def test_turn_index_increments_across_calls(tmp_path):
    pipe = _pipe(tmp_path, FakeRetriever())
    assert pipe.ask("c1", "Apa itu najis?").turn_index == 1
    assert pipe.ask("c1", "Dan bagaimana bersucinya?").turn_index == 2


def test_anaphoric_fallback_to_raw_question_when_rewrite_unavailable(tmp_path):
    retriever = FakeRetriever()
    pipe = _pipe(tmp_path, retriever)
    pipe.ask("c1", "Kalau?")
    result = pipe.ask("c1", "Kalau tidak berubah?")
    assert result.resolution_kind == "anaphoric"
    assert result.standalone_question is None
    assert retriever.searches[-1] == ("Kalau tidak berubah?", 10)


def test_evidence_ids_capped_at_ten(tmp_path):
    hits = [_hit(f"quran:2:{i}") for i in range(1, 13)]
    retriever = FakeRetriever({"Apa itu najis?": hits})
    result = _pipe(tmp_path, retriever).ask("c1", "Apa itu najis?")
    assert result.evidence_ids == [f"quran:2:{i}" for i in range(1, 11)]
    assert result.last_evidence_ids == result.evidence_ids


def test_evidence_reference_fetch_path_integration(tmp_path):
    client = QdrantClient(":memory:")
    docs = _docs(tmp_path)
    index_documents(client, "w5col", docs, StubDense(), StubSparse())
    resolved = _resolved(tmp_path)
    exact = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    retriever = BalancedRetriever(
        client, "w5col",
        dense=DenseRetriever(client, "w5col", StubDense()),
        exact=exact,
        paths=("dense",),
    )
    bukhari_id = next(d.source_id for d in docs if d.source_id.startswith("bukhari:"))
    store = JsonConversationStore(tmp_path / "state")
    store.save(
        ConversationState(
            conversation_id="c1",
            active_topic="thaharah",
            last_evidence_ids=[bukhari_id],
            turns=[
                TurnRecord(
                    turn_index=1,
                    question="q",
                    standalone_question=None,
                    resolution_kind="first_turn",
                    reference_type=None,
                    evidence_ids=[bukhari_id],
                )
            ],
        )
    )
    pipe = ConversationPipeline(retriever, store, TOPICS)
    result = pipe.ask("c1", "Hadis yang tadi maksudnya apa?")
    assert result.resolved_evidence_ids == [bukhari_id]
    assert [hit.source_id for hit in result.hits] == [bukhari_id]
    assert result.hits[0].origin == "fetch"
    assert result.hits[0].payload["source_id"] == bukhari_id
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_context_pipeline.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.context.pipeline'`.

- [ ] **Step 3: Implement `app/context/pipeline.py`**

```python
from __future__ import annotations

import time
from dataclasses import dataclass, field

from app.context.resolver import (
    KIND_CONTEXT_SWITCH,
    KIND_EVIDENCE_REFERENCE,
    KIND_FIRST_TURN,
    ContextResolver,
)
from app.context.rewriter import Rewriter, RuleBasedRewriter
from app.context.state import ConversationState, ConversationStore, TurnRecord
from app.rag.query_analyzer import QueryAnalysis, classify_query
from app.retrieval.base import RetrievalHit
from app.retrieval.language import detect_language

MAX_EVIDENCE_IDS = 10


@dataclass
class TurnResult:
    conversation_id: str
    turn_index: int
    resolution_kind: str
    detected_follow_up: bool
    standalone_question: str | None
    reference_type: str | None
    resolved_evidence_ids: list[str]
    evidence_ids: list[str]
    last_evidence_ids: list[str]
    classification: QueryAnalysis
    hits: list[RetrievalHit] = field(default_factory=list)
    elapsed_ms: float = 0.0


def _dedupe(source_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for source_id in source_ids:
        if source_id not in seen:
            seen.add(source_id)
            unique.append(source_id)
    return unique


class ConversationPipeline:
    def __init__(
        self,
        retriever,
        store: ConversationStore,
        topics: dict[str, dict],
        *,
        rewriter: Rewriter | None = None,
        top_k: int = 10,
    ) -> None:
        self._retriever = retriever
        self._store = store
        self._topics = topics
        self._resolver = ContextResolver()
        self._rewriter = rewriter or RuleBasedRewriter()
        self._top_k = top_k

    def ask(self, conversation_id: str, question: str, *, lang: str | None = None) -> TurnResult:
        started = time.perf_counter()
        state = self._store.load(conversation_id)
        if state is None:
            state = ConversationState(conversation_id=conversation_id)
        classification = classify_query(question, self._topics)
        language = lang or detect_language(question)
        resolution = self._resolver.resolve(question, state, classification)
        rewrite = self._rewriter.rewrite(question, resolution, state, language)
        standalone_question = rewrite.standalone_question

        if resolution.resolution_kind == KIND_EVIDENCE_REFERENCE:
            hits: list[RetrievalHit] = []
            for source_id in resolution.resolved_evidence_ids:
                hit = self._retriever.fetch_by_source_id(source_id)
                if hit is None:
                    print(f"[context] evidence id not found: {source_id}")
                    continue
                hits.append(hit)
        else:
            hits = self._retriever.search(standalone_question or question, top_k=self._top_k)

        evidence_ids = _dedupe([hit.source_id for hit in hits])[:MAX_EVIDENCE_IDS]

        if resolution.resolution_kind in (KIND_FIRST_TURN, KIND_CONTEXT_SWITCH):
            state.active_topic = classification.topic
            state.active_issue = classification.issue
            state.active_sources = list(classification.source_preference or [])
        if resolution.resolution_kind != KIND_EVIDENCE_REFERENCE:
            state.last_evidence_ids = list(evidence_ids)
        state.turns.append(
            TurnRecord(
                turn_index=len(state.turns) + 1,
                question=question,
                standalone_question=standalone_question,
                resolution_kind=resolution.resolution_kind,
                reference_type=resolution.reference_type,
                evidence_ids=list(evidence_ids),
                topic=state.active_topic,
                issue=state.active_issue,
                sources=list(state.active_sources),
            )
        )
        self._store.save(state)
        return TurnResult(
            conversation_id=conversation_id,
            turn_index=len(state.turns),
            resolution_kind=resolution.resolution_kind,
            detected_follow_up=resolution.is_follow_up,
            standalone_question=standalone_question,
            reference_type=resolution.reference_type,
            resolved_evidence_ids=list(resolution.resolved_evidence_ids),
            evidence_ids=list(evidence_ids),
            last_evidence_ids=list(state.last_evidence_ids),
            classification=classification,
            hits=list(hits),
            elapsed_ms=(time.perf_counter() - started) * 1000,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_context_pipeline.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/context/pipeline.py tests/test_context_pipeline.py
git commit -m "feat(w5): conversation pipeline with state-aware retrieval"
```

---

### Task 7: Golden conversation set refresh

**Files:**
- Modify: `evaluation/conversations.json`
- Test: `tests/test_conversations_golden.py`

**Interfaces:**
- Consumes: `load_topics`; adapters `QuranAdapter`/`BukhariAdapter`/`IndexedBookAdapter` (same pattern as `tests/test_golden_set.py:44-58`). `expected_reference_type` values must match resolver constants `hadis`/`ayat`/`generic` and Task 8's `_REFERENCE_PREFIXES`.
- Produces: the golden file consumed by Task 9's CLI. Turn schema gains `expected_reference_type`; topic keys remapped to v2; conv-10 turn 2 standalone regenerated to the v2 EN template.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_conversations_golden.py`:

```python
import json
import os
from pathlib import Path

import pytest

from app.adapters.bukhari import BukhariAdapter
from app.adapters.indexed_book import IndexedBookAdapter
from app.adapters.quran import QuranAdapter
from app.rag.query_analyzer import load_topics

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "evaluation" / "conversations.json").read_text(encoding="utf-8"))
TOPICS = load_topics(ROOT / "config" / "topics.json")

TURN_KEYS = {
    "question", "expected_kind", "expected_follow_up", "expected_standalone",
    "expected_reference_type", "expected_evidence_ids", "expected_topic",
}
VALID_KINDS = {"first_turn", "anaphoric", "evidence_reference", "context_switch", "standalone"}
REFERENCE_PREFIXES = {"hadis": "bukhari:", "ayat": "quran:", "generic": ""}
EXPECTED_KIND_COUNTS = {
    "first_turn": 12, "anaphoric": 11, "evidence_reference": 6,
    "context_switch": 3, "standalone": 3,
}
KITAB_FILES = [
    "source_truth/kitab/Fathul_Qorib_bilingual_id_en_indexed.json",
    "source_truth/kitab/Fiqih_Empat_Mazhab_Muhammad_bin_Abdurrahman_ad_Dimasyqi_bilingual_id_en.json",
]


def _all_turns():
    return [turn for conv in GOLDEN for turn in conv["turns"]]


def test_schema_kinds_and_reference_type_rules():
    for turn in _all_turns():
        assert set(turn) == TURN_KEYS
        assert turn["expected_kind"] in VALID_KINDS
        assert isinstance(turn["expected_follow_up"], bool)
        if turn["expected_kind"] == "evidence_reference":
            assert turn["expected_reference_type"] in REFERENCE_PREFIXES
            prefix = REFERENCE_PREFIXES[turn["expected_reference_type"]]
            assert all(sid.startswith(prefix) for sid in turn["expected_evidence_ids"])
            assert turn["expected_standalone"] is None
        else:
            assert turn["expected_reference_type"] is None
        if turn["expected_kind"] == "anaphoric":
            assert turn["expected_standalone"] is not None
        else:
            assert turn["expected_standalone"] is None


def test_coverage_counts():
    assert len(GOLDEN) == 12
    turns = _all_turns()
    assert len(turns) == 35
    for kind, count in EXPECTED_KIND_COUNTS.items():
        assert sum(1 for turn in turns if turn["expected_kind"] == kind) == count
    assert {conv["language"] for conv in GOLDEN} == {"id", "en", "ar"}


def test_expected_topics_are_v2_keys():
    for turn in _all_turns():
        if turn["expected_topic"] is not None:
            assert turn["expected_topic"] in TOPICS


def test_expected_evidence_ids_exist_in_source_corpus():
    corpus_ids: set[str] = set()
    for lang in ("id", "en"):
        path = ROOT / f"source_truth/quran-uthmani-{lang}.json"
        corpus_ids.update(d.source_id for d in QuranAdapter(language=lang).iter_documents(path))
    corpus_ids.update(
        d.source_id for d in BukhariAdapter().iter_documents(ROOT / "source_truth/hadist/bukhari")
    )
    for kitab_file in KITAB_FILES:
        corpus_ids.update(d.source_id for d in IndexedBookAdapter().iter_documents(ROOT / kitab_file))
    for turn in _all_turns():
        missing = set(turn["expected_evidence_ids"]) - corpus_ids
        assert not missing, f"{turn['question']}: ids not in corpus: {sorted(missing)}"


@pytest.mark.slow
def test_expected_evidence_ids_exist_in_live_collection():
    from qdrant_client import QdrantClient

    client = QdrantClient(url=os.environ.get("QDRANT_URL", "http://localhost:6333"), timeout=10)
    collection = os.environ.get("W5_COLLECTION", "islamic-sources-v3-kitab")
    known: set[str] = set()
    offset = None
    while True:
        points, offset = client.scroll(
            collection, limit=1000, offset=offset, with_payload=["source_id"], with_vectors=False
        )
        known.update(p.payload["source_id"] for p in points if p.payload)
        if offset is None:
            break
    for turn in _all_turns():
        missing = set(turn["expected_evidence_ids"]) - known
        assert not missing, f"{turn['question']}: ids not in {collection}: {sorted(missing)}"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_conversations_golden.py -q`
Expected: FAIL — `expected_reference_type` missing from every turn (`set(turn) == TURN_KEYS`).

- [ ] **Step 3: Replace `evaluation/conversations.json`**

```json
[
  {
    "id": "conv-01-wudhu",
    "language": "id",
    "turns": [
      {"question": "Bagaimana tata cara berwudhu yang benar?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": "thaharah"},
      {"question": "Kalau urutannya tidak berurutan?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana tata cara berwudhu yang benar apabila urutannya tidak berurutan?", "expected_reference_type": null, "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": null},
      {"question": "Hadis yang tadi maksudnya apa?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_reference_type": "hadis", "expected_evidence_ids": ["bukhari:book-4:row-6"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-02-air-najis",
    "language": "id",
    "turns": [
      {"question": "Bagaimana hukum air sedikit terkena najis?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-4:row-105"], "expected_topic": "thaharah"},
      {"question": "Kalau tidak berubah warna dan baunya?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana hukum air sedikit terkena najis apabila tidak berubah warna dan baunya?", "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-4:row-105"], "expected_topic": null},
      {"question": "Hadis tadi apa bunyinya?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_reference_type": "hadis", "expected_evidence_ids": ["bukhari:book-4:row-105"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-03-puasa",
    "language": "id",
    "turns": [
      {"question": "Apa saja yang membatalkan puasa?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-30:row-40"], "expected_topic": "sawm"},
      {"question": "Kalau makan karena lupa?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Apa saja yang membatalkan puasa apabila makan karena lupa?", "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-30:row-40"], "expected_topic": null},
      {"question": "Hadis yang tadi, apa artinya?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_reference_type": "hadis", "expected_evidence_ids": ["bukhari:book-30:row-40"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-04-zakat",
    "language": "id",
    "turns": [
      {"question": "Berapa ukuran zakat fitrah yang harus dikeluarkan?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-24:row-103"], "expected_topic": "zakat"},
      {"question": "Kalau dibayar dengan uang?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Berapa ukuran zakat fitrah yang harus dikeluarkan apabila dibayar dengan uang?", "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-24:row-103"], "expected_topic": null},
      {"question": "Golongan yang berhak menerimanya siapa saja?", "expected_kind": "standalone", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:9:60"], "expected_topic": "zakat"}
    ]
  },
  {
    "id": "conv-05-zakat-riba",
    "language": "id",
    "turns": [
      {"question": "Siapa saja golongan yang berhak menerima zakat?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:9:60"], "expected_topic": "zakat"},
      {"question": "Bagaimana hukum riba dalam Islam?", "expected_kind": "context_switch", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:2:275"], "expected_topic": "muamalah"},
      {"question": "Kalau ribanya sudah berjalan bertahun-tahun?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana hukum riba dalam Islam apabila ribanya sudah berjalan bertahun-tahun?", "expected_reference_type": null, "expected_evidence_ids": ["quran:2:275"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-06-tauhid",
    "language": "id",
    "turns": [
      {"question": "Apa itu tauhid dan apa dalilnya?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:112:1", "quran:112:2", "quran:112:3", "quran:112:4", "quran:47:19"], "expected_topic": "aqidah"},
      {"question": "Kalau orang yang berbuat syirik bagaimana?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Apa itu tauhid dan apa dalilnya apabila orang yang berbuat syirik bagaimana?", "expected_reference_type": null, "expected_evidence_ids": ["quran:4:48"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-07-haji",
    "language": "id",
    "turns": [
      {"question": "Kapan ibadah haji menjadi wajib bagi seorang muslim?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:3:97"], "expected_topic": "hajj"},
      {"question": "Apa saja rukun-rukun haji?", "expected_kind": "standalone", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-25:row-109"], "expected_topic": "hajj"},
      {"question": "Hadis yang barusan maksudnya apa?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_reference_type": "hadis", "expected_evidence_ids": ["bukhari:book-25:row-109"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-08-shalat",
    "language": "id",
    "turns": [
      {"question": "Bagaimana tata cara shalat yang benar?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-10:row-28"], "expected_topic": "salat"},
      {"question": "Kalau lupa jumlah rakaat?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana tata cara shalat yang benar apabila lupa jumlah rakaat?", "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-10:row-109"], "expected_topic": null},
      {"question": "Apa hukum orang yang meninggalkan shalat?", "expected_kind": "standalone", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:74:43", "bukhari:book-9:row-30"], "expected_topic": "salat"},
      {"question": "Ayat yang tadi, tolong jelaskan!", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_reference_type": "ayat", "expected_evidence_ids": ["quran:74:43"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-09-taubat-zakat",
    "language": "id",
    "turns": [
      {"question": "Bagaimana cara bertaubat dari dosa?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:66:8", "quran:39:53"], "expected_topic": "akhlak"},
      {"question": "Kalau dosanya diulang lagi?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana cara bertaubat dari dosa apabila dosanya diulang lagi?", "expected_reference_type": null, "expected_evidence_ids": ["quran:66:8", "quran:39:53"], "expected_topic": null},
      {"question": "Berapa ukuran zakat fitrah yang harus dikeluarkan?", "expected_kind": "context_switch", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["bukhari:book-24:row-103"], "expected_topic": "zakat"}
    ]
  },
  {
    "id": "conv-10-en-wudu",
    "language": "en",
    "turns": [
      {"question": "How should one perform wudu before prayer?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": "thaharah"},
      {"question": "What if the water is not available?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "How should one perform wudu before prayer if the water is not available?", "expected_reference_type": null, "expected_evidence_ids": ["quran:5:6"], "expected_topic": null},
      {"question": "What does the hadith you mentioned mean?", "expected_kind": "evidence_reference", "expected_follow_up": true, "expected_standalone": null, "expected_reference_type": "hadis", "expected_evidence_ids": ["bukhari:book-4:row-6"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-11-ar-wudu",
    "language": "ar",
    "turns": [
      {"question": "ما هي صفة الوضوء الصحيح؟", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:5:6", "bukhari:book-4:row-6"], "expected_topic": "thaharah"},
      {"question": "ماذا لو انقطع الماء؟", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "ما هي صفة الوضوء الصحيح إذا انقطع الماء؟", "expected_reference_type": null, "expected_evidence_ids": ["quran:5:6"], "expected_topic": null}
    ]
  },
  {
    "id": "conv-12-adab-riba",
    "language": "id",
    "turns": [
      {"question": "Bagaimana adab berbakti kepada kedua orang tua?", "expected_kind": "first_turn", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:17:23", "bukhari:book-78:row-1"], "expected_topic": "akhlak"},
      {"question": "Kalau orang tua memerintahkan maksiat?", "expected_kind": "anaphoric", "expected_follow_up": true, "expected_standalone": "Bagaimana adab berbakti kepada kedua orang tua apabila orang tua memerintahkan maksiat?", "expected_reference_type": null, "expected_evidence_ids": ["quran:31:15"], "expected_topic": null},
      {"question": "Bagaimana hukum riba dalam Islam?", "expected_kind": "context_switch", "expected_follow_up": false, "expected_standalone": null, "expected_reference_type": null, "expected_evidence_ids": ["quran:2:275"], "expected_topic": "muamalah"}
    ]
  }
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_conversations_golden.py -q`
Expected: PASS (the slow live-collection test is skipped without `RUN_SLOW`).

- [ ] **Step 5: Commit**

```bash
git add evaluation/conversations.json tests/test_conversations_golden.py
git commit -m "feat(w5): refresh golden conversations for v2 context semantics"
```

---

### Task 8: Context metrics helpers

**Files:**
- Create: `evaluation/context_metrics.py`
- Test: `tests/test_context_metrics.py`

**Interfaces:**
- Consumes: `normalize_standalone` (Task 5).
- Produces: `RETRIEVAL_KINDS`, `expected_reference_ids(last_evidence_ids, reference_type) -> list[str]`, `evidence_reference_matches(resolved_ids, reference_type, previous_last_ids) -> bool`, `standalone_matches(actual, expected) -> bool`. Task 9's CLI imports these four.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_context_metrics.py`:

```python
from evaluation.context_metrics import (
    RETRIEVAL_KINDS,
    evidence_reference_matches,
    expected_reference_ids,
    standalone_matches,
)

LAST = ["quran:5:6", "bukhari:book-4:row-6", "quran:2:275"]


def test_retrieval_kinds_constant():
    assert RETRIEVAL_KINDS == {"first_turn", "anaphoric", "context_switch", "standalone"}


def test_expected_reference_ids_prefix_filter_preserves_order():
    assert expected_reference_ids(LAST, "hadis") == ["bukhari:book-4:row-6"]
    assert expected_reference_ids(LAST, "ayat") == ["quran:5:6", "quran:2:275"]
    assert expected_reference_ids(LAST, "generic") == LAST
    assert expected_reference_ids([], "hadis") == []


def test_evidence_reference_matches_is_order_insensitive_set_equality():
    assert evidence_reference_matches(["quran:2:275", "quran:5:6"], "ayat", LAST)
    assert not evidence_reference_matches(["quran:5:6"], "ayat", LAST)
    assert not evidence_reference_matches(["quran:5:6"], "hadis", LAST)
    assert evidence_reference_matches([], "hadis", [])
    assert not evidence_reference_matches([], "hadis", LAST)


def test_standalone_matches_normalizes_both_sides():
    assert standalone_matches("Apa ITU  najis?!", "apa itu najis")
    assert not standalone_matches(None, "apa itu najis")
    assert not standalone_matches("apa itu najis", None)
    assert not standalone_matches("apa itu air", "apa itu najis")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_context_metrics.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'evaluation.context_metrics'`.

- [ ] **Step 3: Implement `evaluation/context_metrics.py`**

```python
from __future__ import annotations

from app.context.rewriter import normalize_standalone

RETRIEVAL_KINDS = {"first_turn", "anaphoric", "context_switch", "standalone"}

_REFERENCE_PREFIXES = {"hadis": "bukhari:", "ayat": "quran:", "generic": ""}


def expected_reference_ids(last_evidence_ids: list[str], reference_type: str) -> list[str]:
    prefix = _REFERENCE_PREFIXES[reference_type]
    return [source_id for source_id in last_evidence_ids if source_id.startswith(prefix)]


def evidence_reference_matches(
    resolved_ids: list[str], reference_type: str, previous_last_ids: list[str]
) -> bool:
    return set(resolved_ids) == set(expected_reference_ids(previous_last_ids, reference_type))


def standalone_matches(actual: str | None, expected: str | None) -> bool:
    if actual is None or expected is None:
        return False
    return normalize_standalone(actual) == normalize_standalone(expected)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_context_metrics.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add evaluation/context_metrics.py tests/test_context_metrics.py
git commit -m "feat(w5): pure helpers for the six §28 context metrics"
```

### Task 9: Conversation eval CLI

**Files:**
- Create: `scripts/evaluate_conversations.py`
- Test: `tests/test_evaluate_conversations_cli.py`

**Interfaces:**
- Consumes: `ConversationPipeline` (Task 6), `JsonConversationStore` (Task 3), `load_topics`, `context_metrics` (Task 8), and `scripts/evaluate_retrieval.py` helpers `build_detector`, `build_retriever`, `_write_csv`; `translate_batch`/`GoogleTranslateTransformer` (`app/rag/translation.py`), `expand_query`/`load_synonyms` (`app/rag/terminology.py`), `load_registry` (`app/adapters/registry.py`).
- Produces: `scripts/evaluate_conversations.py` with offline-testable helpers `_validate`, `_slug`, `_collect_expected_ids`, `_collect_ar_texts`, `_collect_collection_ids`, `run_conversation_eval`, `compute_metrics`; outputs `{date}-{tag}-{slug}-summary.csv` and `{date}-{tag}-{slug}-per-turn.csv`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_evaluate_conversations_cli.py`:

```python
from scripts.evaluate_conversations import (
    _collect_ar_texts,
    _collect_expected_ids,
    _slug,
    _validate,
)


def _turn(**overrides):
    turn = {
        "question": "Q?",
        "expected_kind": "first_turn",
        "expected_follow_up": False,
        "expected_standalone": None,
        "expected_reference_type": None,
        "expected_evidence_ids": ["quran:1:1"],
        "expected_topic": "thaharah",
    }
    turn.update(overrides)
    return turn


def _conversation(**overrides):
    conv = {"id": "conv-x", "language": "id", "turns": [_turn()]}
    conv.update(overrides)
    return conv


def test_validate_accepts_good_conversation():
    assert _validate([_conversation()]) == []


def test_validate_rejects_missing_turn_key():
    conv = _conversation()
    del conv["turns"][0]["expected_reference_type"]
    assert any("missing" in error for error in _validate([conv]))


def test_validate_rejects_bad_kind():
    assert _validate([_conversation(turns=[_turn(expected_kind="banana")])])


def test_validate_rejects_anaphoric_without_standalone():
    assert _validate([_conversation(turns=[_turn(expected_kind="anaphoric")])])


def test_validate_rejects_reference_type_on_non_reference():
    assert _validate([_conversation(turns=[_turn(expected_reference_type="hadis")])])


def test_validate_rejects_reference_with_standalone():
    conv = _conversation(
        turns=[
            _turn(
                expected_kind="evidence_reference",
                expected_reference_type="hadis",
                expected_standalone="x",
            )
        ]
    )
    assert _validate([conv])


def test_slug_default():
    assert _slug("dense", "none", "off", "e5-base") == "dense"


def test_slug_anchor():
    assert _slug("dense", "en", "light", "bge-m3") == "dense-ar-en-normlight-bge3"


def test_collect_expected_ids_and_ar_texts():
    conv = _conversation(
        language="ar",
        turns=[
            _turn(question="س؟", expected_evidence_ids=["quran:1:1", "bukhari:1:1"]),
            _turn(
                question="س؟",
                expected_kind="anaphoric",
                expected_standalone="س؟ إذا",
            ),
        ],
    )
    assert _collect_expected_ids([conv]) == {"quran:1:1", "bukhari:1:1"}
    assert _collect_ar_texts([conv]) == ["س؟", "س؟ إذا"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_evaluate_conversations_cli.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.evaluate_conversations'`.

- [ ] **Step 3: Implement `scripts/evaluate_conversations.py`**

```python
"""Replay the golden conversation set through the context pipeline and report §28 metrics."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from functools import partial
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.adapters.registry import load_registry
from app.context.pipeline import ConversationPipeline
from app.context.state import JsonConversationStore
from app.rag.query_analyzer import load_topics
from app.rag.terminology import expand_query, load_synonyms
from app.rag.translation import GoogleTranslateTransformer, TranslationError, translate_batch
from evaluation.context_metrics import evidence_reference_matches, standalone_matches
from scripts.evaluate_retrieval import _write_csv, build_detector, build_retriever

DEFAULT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "islamic-sources-v3-kitab"
DEFAULT_CONVERSATIONS = "evaluation/conversations.json"
DEFAULT_TOPICS = "config/topics.json"
DEFAULT_SYNONYMS = "config/synonyms.json"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_OUT_DIR = "evaluation/results/v2/week5-context"
DEFAULT_STORE_DIR = "data/conversations"
DEFAULT_TOP_K = 10

_REQUIRED_TURN_KEYS = {
    "question",
    "expected_kind",
    "expected_follow_up",
    "expected_standalone",
    "expected_reference_type",
    "expected_evidence_ids",
    "expected_topic",
}
_VALID_KINDS = {"first_turn", "anaphoric", "evidence_reference", "context_switch", "standalone"}
_VALID_REFERENCE_TYPES = {"hadis", "ayat", "generic"}

_PER_TURN_FIELDS = [
    "conversation_id",
    "language",
    "turn_index",
    "question",
    "expected_kind",
    "actual_kind",
    "expected_follow_up",
    "detected_follow_up",
    "expected_standalone",
    "actual_standalone",
    "expected_reference_type",
    "actual_reference_type",
    "expected_evidence_ids",
    "resolved_evidence_ids",
    "evidence_ids",
    "last_evidence_ids",
    "previous_last_evidence_ids",
    "raw_question_recall",
]


def _validate(conversations: list[dict]) -> list[str]:
    errors: list[str] = []
    if not conversations:
        return ["no conversations"]
    for conv in conversations:
        cid = conv.get("id")
        if not isinstance(cid, str) or not cid:
            errors.append("conversation without a string id")
            continue
        if conv.get("language") not in ("id", "en", "ar"):
            errors.append(f"{cid}: language must be id/en/ar")
        turns = conv.get("turns")
        if not isinstance(turns, list) or not turns:
            errors.append(f"{cid}: turns must be a non-empty list")
            continue
        for index, turn in enumerate(turns, start=1):
            prefix = f"{cid} turn {index}"
            missing = _REQUIRED_TURN_KEYS - set(turn)
            if missing:
                errors.append(f"{prefix}: missing {sorted(missing)}")
                continue
            kind = turn["expected_kind"]
            if kind not in _VALID_KINDS:
                errors.append(f"{prefix}: invalid kind {kind!r}")
            if not isinstance(turn["expected_follow_up"], bool):
                errors.append(f"{prefix}: expected_follow_up must be bool")
            if kind == "evidence_reference":
                if turn["expected_reference_type"] not in _VALID_REFERENCE_TYPES:
                    errors.append(
                        f"{prefix}: bad reference type {turn['expected_reference_type']!r}"
                    )
                if turn["expected_standalone"] is not None:
                    errors.append(f"{prefix}: evidence reference must have null standalone")
            elif turn["expected_reference_type"] is not None:
                errors.append(f"{prefix}: reference type only valid on evidence_reference")
            if kind == "anaphoric" and not turn["expected_standalone"]:
                errors.append(f"{prefix}: anaphoric turn needs expected_standalone")
            if kind != "anaphoric" and turn["expected_standalone"] is not None:
                errors.append(f"{prefix}: only anaphoric turns carry expected_standalone")
            ids = turn["expected_evidence_ids"]
            if not isinstance(ids, list) or not all(isinstance(s, str) for s in ids):
                errors.append(f"{prefix}: expected_evidence_ids must be a list of strings")
    return errors


def _slug(mode: str, ar_translate: str, norm_ar: str, dense_model: str) -> str:
    parts = [mode.replace("+", "-")]
    if ar_translate != "none":
        parts.append(f"ar-{ar_translate}")
    if norm_ar != "off":
        parts.append(f"norm{norm_ar}")
    if dense_model != "e5-base":
        parts.append("bge3")
    return "-".join(parts)


def _collect_expected_ids(conversations: list[dict]) -> set[str]:
    return {
        source_id
        for conv in conversations
        for turn in conv["turns"]
        for source_id in turn["expected_evidence_ids"]
    }


def _collect_ar_texts(conversations: list[dict]) -> list[str]:
    texts: list[str] = []
    for conv in conversations:
        if conv["language"] != "ar":
            continue
        for turn in conv["turns"]:
            for text in (turn["question"], turn["expected_standalone"]):
                if text and text not in texts:
                    texts.append(text)
    return texts


def _collect_collection_ids(client: QdrantClient, collection: str) -> set[str]:
    known: set[str] = set()
    offset = None
    while True:
        points, offset = client.scroll(
            collection, limit=1000, offset=offset, with_payload=["source_id"], with_vectors=False
        )
        known.update(point.payload["source_id"] for point in points if point.payload)
        if offset is None:
            return known


def run_conversation_eval(
    retriever,
    store: JsonConversationStore,
    topics: dict[str, dict],
    conversations: list[dict],
    *,
    top_k: int = DEFAULT_TOP_K,
    conversation_id: str | None = None,
) -> list[dict]:
    rows: list[dict] = []
    for conv in conversations:
        if conversation_id and conv["id"] != conversation_id:
            continue
        store.delete(conv["id"])
        pipeline = ConversationPipeline(retriever, store, topics, top_k=top_k)
        for turn_index, turn in enumerate(conv["turns"], start=1):
            result = pipeline.ask(conv["id"], turn["question"], lang=conv["language"])
            raw_recall = None
            if result.resolution_kind == "anaphoric":
                raw_hits = retriever.search(turn["question"], top_k=top_k)
                raw_recall = set(turn["expected_evidence_ids"]) <= {h.source_id for h in raw_hits}
            rows.append(
                {
                    "conversation_id": conv["id"],
                    "language": conv["language"],
                    "turn_index": turn_index,
                    "question": turn["question"],
                    "expected_kind": turn["expected_kind"],
                    "actual_kind": result.resolution_kind,
                    "expected_follow_up": turn["expected_follow_up"],
                    "detected_follow_up": result.detected_follow_up,
                    "expected_standalone": turn["expected_standalone"],
                    "actual_standalone": result.standalone_question,
                    "expected_reference_type": turn["expected_reference_type"],
                    "actual_reference_type": result.reference_type,
                    "expected_evidence_ids": turn["expected_evidence_ids"],
                    "resolved_evidence_ids": result.resolved_evidence_ids,
                    "evidence_ids": result.evidence_ids,
                    "last_evidence_ids": result.last_evidence_ids,
                    "previous_last_evidence_ids": rows[-1]["last_evidence_ids"] if rows and rows[-1]["conversation_id"] == conv["id"] else [],
                    "raw_question_recall": raw_recall,
                    "elapsed_ms": result.elapsed_ms,
                }
            )
    return rows


def _rate(flags: list[bool]) -> tuple[int, int]:
    return sum(1 for flag in flags if flag), len(flags)


def compute_metrics(rows: list[dict], retriever) -> dict[str, tuple[int, int]]:
    follow_up = [row["detected_follow_up"] == row["expected_follow_up"] for row in rows]
    standalone = [
        standalone_matches(row["actual_standalone"], row["expected_standalone"])
        for row in rows
        if row["expected_standalone"]
    ]
    context_switch = [
        row["actual_kind"] == row["expected_kind"]
        for row in rows
        if row["expected_kind"] in ("context_switch", "standalone")
    ]
    reference = [
        row["actual_reference_type"] == row["expected_reference_type"]
        and evidence_reference_matches(
            row["resolved_evidence_ids"],
            row["expected_reference_type"],
            row["previous_last_evidence_ids"],
        )
        for row in rows
        if row["expected_kind"] == "evidence_reference"
    ]
    recall = [
        set(row["expected_evidence_ids"]) <= set(row["evidence_ids"])
        for row in rows
        if row["expected_kind"] != "evidence_reference"
    ]
    citation: list[bool] = []
    for row in rows:
        ids = (
            row["resolved_evidence_ids"]
            if row["expected_kind"] == "evidence_reference"
            else row["evidence_ids"]
        )
        for source_id in ids:
            hit = retriever.fetch_by_source_id(source_id)
            citation.append(hit is not None and hit.payload.get("source_id") == source_id)
    return {
        "follow_up_detection_accuracy": _rate(follow_up),
        "standalone_question_correctness": _rate(standalone),
        "context_switch_accuracy": _rate(context_switch),
        "evidence_reference_resolution_accuracy": _rate(reference),
        "recall_at_10_after_resolution": _rate(recall),
        "citation_correctness_per_turn": _rate(citation),
    }


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, list):
        return ";".join(str(item) for item in value)
    return value


def _summary_rows(metrics: dict[str, tuple[int, int]], config: dict[str, object]) -> list[dict]:
    rows = [
        {"metric": f"config.{key}", "ok": "", "total": "", "rate": value}
        for key, value in config.items()
    ]
    for name, (ok, total) in metrics.items():
        rows.append(
            {"metric": name, "ok": ok, "total": total, "rate": f"{ok / total:.3f}" if total else ""}
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("dense", "sparse", "dense+sparse"), default="dense")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--expansion", choices=("none", "sparse"), default="none")
    parser.add_argument("--ar-translate", choices=("none", "id", "en"), default="none")
    parser.add_argument("--norm-ar", choices=("off", "light", "full"), default="off")
    parser.add_argument("--dense-model", choices=("e5-base", "bge-m3"), default="e5-base")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--store-dir", default=DEFAULT_STORE_DIR)
    parser.add_argument("--conversations", default=DEFAULT_CONVERSATIONS)
    parser.add_argument("--topics", default=DEFAULT_TOPICS)
    parser.add_argument("--synonyms", default=DEFAULT_SYNONYMS)
    parser.add_argument("--conversation-id", default=None)
    parser.add_argument("--tag", default="w5")
    args = parser.parse_args(argv)

    if args.expansion == "sparse" and "sparse" not in args.mode:
        print("[eval] ERROR: --expansion sparse requires a sparse path in --mode")
        return 1

    conversations = json.loads(Path(args.conversations).read_text(encoding="utf-8"))
    errors = _validate(conversations)
    if errors:
        for error in errors:
            print(f"[eval] ERROR: {error}")
        return 1

    try:
        client = QdrantClient(url=args.url, timeout=5)
        known = _collect_collection_ids(client, args.collection)
    except (ApiException, OSError) as exc:
        print(f"[eval] ERROR: cannot use Qdrant collection {args.collection!r}: {exc}")
        return 1
    missing = _collect_expected_ids(conversations) - known
    if missing:
        print(
            f"[eval] ERROR: {len(missing)} expected ids missing from {args.collection}: "
            f"{sorted(missing)[:10]}"
        )
        return 1

    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)

    sparse_query_transformer = None
    if args.expansion == "sparse":
        sparse_query_transformer = partial(
            expand_query, synonyms=load_synonyms(Path(args.synonyms))
        )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    query_transformer = None
    if args.ar_translate != "none":
        ar_texts = _collect_ar_texts(conversations)
        try:
            translations = translate_batch(ar_texts, args.ar_translate)
        except TranslationError as exc:
            print(f"[eval] ERROR: translation failed: {exc}")
            return 1
        cache_path = (
            out_dir
            / f"{date.today().isoformat()}-{args.tag}-ar-translations-{args.ar_translate}.json"
        )
        cache_path.write_text(
            json.dumps(
                {
                    text: {"text": translated, "src": "ar", "dest": args.ar_translate}
                    for text, translated in translations.items()
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        query_transformer = GoogleTranslateTransformer(translations, args.ar_translate)

    retriever = build_retriever(
        client,
        args.collection,
        args.mode,
        detector,
        sparse_query_transformer=sparse_query_transformer,
        query_transformer=query_transformer,
        norm_ar=args.norm_ar,
        dense_model=args.dense_model,
    )
    topics = load_topics(Path(args.topics))
    store = JsonConversationStore(Path(args.store_dir))
    rows = run_conversation_eval(
        retriever, store, topics, conversations, top_k=args.top_k, conversation_id=args.conversation_id
    )
    metrics = compute_metrics(rows, retriever)

    slug = _slug(args.mode, args.ar_translate, args.norm_ar, args.dense_model)
    stamp = date.today().isoformat()
    summary_path = out_dir / f"{stamp}-{args.tag}-{slug}-summary.csv"
    per_turn_path = out_dir / f"{stamp}-{args.tag}-{slug}-per-turn.csv"
    _write_csv(
        summary_path,
        ["metric", "ok", "total", "rate"],
        _summary_rows(
            metrics,
            {
                "collection": args.collection,
                "mode": args.mode,
                "expansion": args.expansion,
                "ar_translate": args.ar_translate,
                "norm_ar": args.norm_ar,
                "dense_model": args.dense_model,
                "top_k": args.top_k,
            },
        ),
    )
    _write_csv(
        per_turn_path,
        [*_PER_TURN_FIELDS, "elapsed_ms"],
        [{key: _cell(value) for key, value in row.items()} for row in rows],
    )
    print(f"[eval] wrote {summary_path}")
    print(f"[eval] wrote {per_turn_path}")
    for name, (ok, total) in metrics.items():
        rate = f"{ok / total:.3f}" if total else "n/a"
        print(f"[eval] {name}: {ok}/{total} = {rate}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_evaluate_conversations_cli.py -q && uv run pytest -q`
Expected: PASS; whole fast suite green.

- [ ] **Step 5: Commit**

```bash
git add scripts/evaluate_conversations.py tests/test_evaluate_conversations_cli.py
git commit -m "feat(w5): conversation eval CLI for the six §28 metrics"
```

---

### Task 10: Run evals, write report, final review

**Files:**
- Create: `docs/superpowers/reports/2026-09-11-v2-week5-context-report.md`
- Create: `evaluation/results/v2/week5-context/{date}-w5-dense-summary.csv`, `{date}-w5-dense-per-turn.csv`, `{date}-w5-dense-ar-en-summary.csv`, `{date}-w5-dense-ar-en-per-turn.csv`, `{date}-w5-ar-translations-en.json`

**Interfaces:**
- Consumes: everything above. No downstream code depends on this task; it validates the week's deliverable.

- [ ] **Step 1: Verify the full fast suite and slow golden test**

Run: `uv run pytest -q`
Expected: PASS, no failures.

Run: `$env:RUN_SLOW='1'; uv run pytest tests/test_conversations_golden.py tests/test_retrieval_real.py -q` (Qdrant must be running with `islamic-sources-v3-kitab`)
Expected: PASS.

- [ ] **Step 2: Run both evaluation configurations**

Run: `uv run python scripts/evaluate_conversations.py --mode dense --ar-translate none`
Then: `uv run python scripts/evaluate_conversations.py --mode dense --ar-translate en`
Expected: both exit 0; four CSV files plus one MT cache JSON in `evaluation/results/v2/week5-context/`; console prints the six metrics.

- [ ] **Step 3: Inspect per-turn CSVs for surprises**

Open `evaluation/results/v2/week5-context/{date}-w5-dense-per-turn.csv` and check each `actual_kind` against `expected_kind`; confirm evidence-reference turns have `actual_standalone` empty and `resolved_evidence_ids ==` the filtered `previous_last_evidence_ids`. Record any mismatch for the report's limitations section.

- [ ] **Step 4: Write the report**

Create `docs/superpowers/reports/2026-09-11-v2-week5-context-report.md` with:

1. Goal and scope (context only; pedoman §§16.3–16.4, 24, 28).
2. Method: components, golden set refresh, mechanical evidence-reference semantics, the two runs, collection `islamic-sources-v3-kitab`.
3. Results table for both runs: the six metrics as ok/total/rate, plus per-language and per-kind breakdowns (at minimum evidence-reference and anaphoric turn results per run).
4. Comparison to v1 W5: side-by-side metric table with v1 values (follow-up 1.000, standalone 1.000, context switch 1.000, evidence-ref 0.000 under v1's flawed definition, recall@10 after resolution 0.345, citation 1.000) and an explanation of the metric change.
5. Deviations carried: D1 (ID template omits pedoman's "yang"), D6 (no condition reordering), D7-ish note that every turn now re-retrieves including evidence references (v2 behavior change vs v1: fetch-only was kept too — state exactly what the pipeline does).
6. Limitations: AR conversation sample n=2; mechanical evidence-ref metric depends on the previous turn's retrieval (informational); standalone correctness is exact-match after normalization.
7. W6 hand-off notes: kitab source cap, reranker, evidence builder; remaining recall failures observed in Step 3.

- [ ] **Step 5: Commit results and report**

```bash
git add evaluation/results/v2/week5-context docs/superpowers/reports/2026-09-11-v2-week5-context-report.md
git commit -m "docs(w5): context eval results and report"
```

- [ ] **Step 6: Final whole-week review**

Dispatch two review subagents over the full W5 diff (`git diff ca8852d..HEAD`): one spec-compliance reviewer against `docs/superpowers/specs/2026-09-11-v2-week5-context-design.md`, one code-quality reviewer. Fix accepted findings, re-run `uv run pytest -q`, and commit as `fix(w5): address final review findings` (or note "no findings" in the report and skip the commit).

---

## Plan Self-Review

**Spec coverage:**

| Spec section | Task |
|---|---|
| §3 component map + file list | Tasks 1–9 (file structure table) |
| §4 conversation state + store | Task 3 |
| §5 resolver rules | Task 4 |
| §6 rewriter + normalization + D1/D6 | Task 5 |
| §7 pipeline behavior + state update table | Task 6 |
| §8 subtopic lexicons | Task 2 |
| §9 golden refresh | Task 7 |
| §10 §28 metrics + mechanical evidence-ref | Tasks 8–9 |
| §11 eval CLI + flags + preflight | Task 9 |
| §12 testing plan | Tests in every task; slow live-collection test in Task 7 |
| §13 out of scope (kitab cap, answers, API) | Global Constraints |
| §14 risks (ar n=2, exact-match, empty mechanical metric) | Task 10 report limitations |

**Placeholder scan:** all steps carry concrete code/commands; no TBD/TODO. The only prose-only step is Task 10 Step 4 (report authoring), which enumerates the exact required contents.

**Type consistency:** `fetch_by_source_id` (T1) is consumed by T6/T9; `ResolutionOutcome.reference_type` (T4) flows into `TurnRecord.reference_type` (T3/T6); `rewrite.standalone_question` (T5) flows into `TurnResult.standalone_question` (T6) and `_PER_TURN_FIELDS` (T9); `context_metrics` names (T8) match `compute_metrics` keys (T9); golden `expected_reference_type` values (T7) match `_VALID_REFERENCE_TYPES` (T9) and `_REFERENCE_PREFIXES` (T8).

## Execution Handoff

Two options after this plan is approved:

1. **Subagent-driven (recommended):** dispatch a fresh subagent per task, two-stage review (spec compliance + code quality) between tasks.
2. **Inline execution:** execute tasks in this session with checkpoints via superpowers:executing-plans.

