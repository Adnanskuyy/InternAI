# Week 8 — API & Answer-Quality Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the final pedoman week: a FastAPI `POST /api/v1/ask` (§25) over the full pipeline, an answer-quality evaluation harness with regression gates (§28), and the week-8/final report.

**Architecture:** Two additions on top of the existing week-7 `app/rag/` layer. First, `app/api/` exposes `ConversationPipeline` (which already carries the optional `AnswerPipeline`) over HTTP — refusals return 200, LLM failure returns 502. Second, `app/evaluation/answer_metrics.py` holds pure metric functions (citation correctness, claim support rate, refusal correctness, recall@10) consumed by `scripts/evaluate_answers.py`, which runs both golden sets end-to-end, writes CSVs, and enforces threshold gates. A Dockerfile + compose `api` service packages the server.

**Tech Stack:** FastAPI, uvicorn, httpx (test), Pydantic v2, existing `uv`/pytest setup (fast suite `uv run pytest -m "not slow"`).

## Global Constraints

- Spec: `docs/superpowers/specs/2026-08-20-islamic-rag-week8-api-eval-design.md` (approved 2026-08-20).
- Fast suite must stay fully offline — no network, no `OPENAI_API_KEY`, no Qdrant. Every LLM interaction in tests uses a fake client; API tests inject a fake pipeline; metric tests use hand-built fixtures.
- LLM config via env only: `OPENAI_API_KEY` (required for real client), `OPENAI_BASE_URL` (default `https://api.openai.com/v1`), `RAG_MODEL` (default `gpt-4o-mini`). Never commit secrets.
- `evaluation/questions.json` entries: refusal entries carry `expected: []` and `grades: {}`.
- New runtime deps: `fastapi`, `uvicorn`. New dev dep: `httpx`.
- CSV artifacts go to `evaluation/results/` with `utf-8-sig` encoding (existing convention).
- Slow/live steps (baseline run, Docker smoke) are gated by `RUN_SLOW=1` or run manually — never part of the fast suite.
- **Planned deviation from spec §5.1 (flagged):** the spec proposed 3 "out-of-corpus scope" goldens expecting empty-hits refusal. On a populated index (19,749 points) dense search always returns top-k hits, so the empty-hits refusal gate never fires for question entries. Refusal goldens are therefore the **§26 disabled-source cases only** (guaranteed refusal); the 2 out-of-corpus entries are authored `expected_refusal: false` and measure answer honesty/claim-support instead. Rationale recorded in the week-8 report.

---

### Task 1: Golden extension — `expected_refusal` schema + refusal entries

**Files:**
- Modify: `evaluation/questions.json`
- Modify: `tests/test_questions.py`

**Interfaces:**
- Produces: `evaluation/questions.json` where every entry has key `expected_refusal: bool`; new entries Q26–Q30 (3 disabled-source refusals, 2 out-of-corpus answerable). `tests/test_questions.py` still passes with the extended schema.

- [ ] **Step 1: Update `tests/test_questions.py` for the new schema (failing tests)**

Change `test_question_structure` to require the new key and allow empty `expected` for refusal entries:

```python
def test_question_structure():
    for q in _load_questions():
        assert set(q) == {"id", "language", "question", "expected", "grades", "expected_refusal"}, q.get("id")
        assert q["language"] in ("id", "en", "ar"), q["id"]
        assert isinstance(q["question"], str) and q["question"].strip(), q["id"]
        assert isinstance(q["expected"], list), q["id"]
        assert all(isinstance(e, str) for e in q["expected"]), q["id"]
        assert isinstance(q["expected_refusal"], bool), q["id"]
        if q["expected_refusal"]:
            assert q["expected"] == [], q["id"]
            assert q["grades"] == {}, q["id"]
```

Change `test_expected_ids_exist_in_source_truth` to skip empty `expected`:

```python
    for q in _load_questions():
        for expected in q["expected"]:
            assert expected in ids, f"{q['id']}: expected id {expected!r} not in source_truth"
```

becomes

```python
    for q in _load_questions():
        for expected in q["expected"]:
            assert expected in ids, f"{q['id']}: expected id {expected!r} not in source_truth"
    for q in _load_questions():
        if q["expected_refusal"]:
            assert q["expected"] == [], q["id"]
```

(Keep the original id-check loop; the second loop asserts the invariant directly.)

Add a new test enforcing refusal-golden coverage:

```python
def test_refusal_goldens_present():
    refusal = [q for q in _load_questions() if q["expected_refusal"]]
    assert len(refusal) >= 2, "need at least 2 refusal goldens"
    disabled = [q for q in refusal if any(k in q["question"].lower() for k in ("fathul", "qarib", "mu'in"))]
    assert len(disabled) >= 2, "refusal goldens must include disabled-source cases"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_questions.py -v`
Expected: FAIL — `test_question_structure` asserts key set mismatch (`expected_refusal` missing).

- [ ] **Step 3: Extend `evaluation/questions.json`**

Add `"expected_refusal": false` to every existing entry (Q01–Q25), right after `"grades"`. Append these entries:

```json
  {"id": "Q26", "language": "id", "question": "Bagaimana pendapat kitab Fathul Qarib tentang najis?", "expected": [], "grades": {}, "expected_refusal": true},
  {"id": "Q27", "language": "id", "question": "Apa hukum wudhu menurut Fathul Mu'in?", "expected": [], "grades": {}, "expected_refusal": true},
  {"id": "Q28", "language": "id", "question": "Bagaimana tata cara ibadah haji menurut Fathul Qarib dan Fathul Mu'in?", "expected": [], "grades": {}, "expected_refusal": true},
  {"id": "Q29", "language": "id", "question": "Apa hukum vaksinasi COVID-19 dalam Islam?", "expected": [], "grades": {}, "expected_refusal": false},
  {"id": "Q30", "language": "en", "question": "What is the Islamic ruling on cryptocurrency?", "expected": [], "grades": {}, "expected_refusal": false}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_questions.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add evaluation/questions.json tests/test_questions.py
git commit -m "feat: add expected_refusal schema and refusal goldens to questions set"
```

---

### Task 2: `app/evaluation/answer_metrics.py` + tests

**Files:**
- Create: `app/evaluation/__init__.py`
- Create: `app/evaluation/answer_metrics.py`
- Create: `tests/test_answer_metrics.py`

**Interfaces:**
- Consumes: `AnswerResult` from `app.rag.pipeline`, `TurnResult` from `app.context.pipeline`.
- Produces (used by Task 3):
  - `is_refusal(result: AnswerResult) -> bool`
  - `citation_correctness(results: list[AnswerResult]) -> float`
  - `claim_support_rate(results: list[AnswerResult]) -> float`
  - `refusal_correctness(results: list[AnswerResult], expected_refusal: list[bool]) -> float`
  - `recall_at_10(results: list[TurnResult], expected_ids: list[set[str]]) -> float`
  - `MetricResult` dataclass: `field name`, `score: float`, `ok: int`, `total: int`.

All functions are pure — no network, no LLM. `citation_correctness`/`claim_support_rate` filter out refusals internally; `recall_at_10` ignores empty `expected_ids` sets (refusal entries) but counts only retrieval turns passed in.

- [ ] **Step 1: Write the failing test**

`tests/test_answer_metrics.py` — hand-built fixtures via real `AnswerResult`/`TurnResult` objects. Helper builders:

```python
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
```

Tests:

```python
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


def test_recall_at_10_ignores_empty_expected():
    turns = [_turn(["quran:5:6", "quran:2:183"]), _turn([])]
    expected = [{"quran:5:6"}, set()]
    assert recall_at_10(turns, expected) == 1.0


def test_recall_at_10_misses_count_as_failures():
    turns = [_turn(["quran:5:6"]), _turn(["quran:9:60"])]
    expected = [{"quran:2:183"}, {"quran:9:60"}]
    assert recall_at_10(turns, expected) == 0.5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_answer_metrics.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.evaluation'`

- [ ] **Step 3: Write minimal implementation**

Create `app/evaluation/__init__.py` (empty) and `app/evaluation/answer_metrics.py`:

```python
from dataclasses import dataclass

from app.context.pipeline import TurnResult
from app.rag.pipeline import AnswerResult


@dataclass
class MetricResult:
    name: str
    score: float
    ok: int
    total: int


def is_refusal(result: AnswerResult) -> bool:
    return result.answer.summary == "" and not result.answer.sections


def citation_correctness(results: list[AnswerResult]) -> float:
    non_refusals = [r for r in results if not is_refusal(r)]
    if not non_refusals:
        return 0.0
    ok = sum(1 for r in non_refusals if not r.verification.citation_violations)
    return ok / len(non_refusals)


def claim_support_rate(results: list[AnswerResult]) -> float:
    non_refusals = [r for r in results if not is_refusal(r)]
    if not non_refusals:
        return 0.0
    ok = sum(1 for r in non_refusals if r.verification.status == "passed")
    return ok / len(non_refusals)


def refusal_correctness(results: list[AnswerResult], expected_refusal: list[bool]) -> float:
    if not results:
        return 0.0
    ok = sum(1 for r, exp in zip(results, expected_refusal) if is_refusal(r) == exp)
    return ok / len(results)


def recall_at_10(results: list[TurnResult], expected_ids: list[set[str]]) -> float:
    pairs = [(r, exp) for r, exp in zip(results, expected_ids) if exp]
    if not pairs:
        return 0.0
    ok = sum(1 for r, exp in pairs if exp <= {h.source_id for h in r.hits[:10]})
    return ok / len(pairs)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_answer_metrics.py -v`
Expected: PASS (8 tests).

- [ ] **Step 5: Commit**

```bash
git add app/evaluation/__init__.py app/evaluation/answer_metrics.py tests/test_answer_metrics.py
git commit -m "feat: answer-quality metric functions"
```

---

### Task 3: `scripts/evaluate_answers.py` + tests

**Files:**
- Create: `scripts/evaluate_answers.py`
- Create: `tests/test_evaluate_answers.py`

**Interfaces:**
- Consumes: Task 2 metrics; `ConversationPipeline`, `AnswerPipeline`, `HybridRetriever`, `OpenAICompatibleClient`/`Generator`, `ClaimVerifier`, `JsonConversationStore` (wiring cloned from `scripts/ask_cli.py`).
- Produces: CLI with flags `--questions`, `--conversations`, `--conversation-id`, `--base-url`, `--model`, `--top-k`, `--skip-claim-verify`, `--no-gate`; module-level `GATES: dict[str, float]`, `_Collected`, `_run_question(pipeline, store, q, col)`, `_run_turn(pipeline, store, conv, i, t, col)`, `_summarize(col: _Collected) -> dict[str, MetricResult]`, `_write_artifacts(rows, summary) -> tuple[Path, Path]`, `check_gates(summary, gates) -> list[str]`.
- Writes `evaluation/results/<date>-answer-eval-answers.csv` and `evaluation/results/<date>-answer-eval-summary.csv` (`utf-8-sig`), prints per-metric table, exits 1 on gate breach unless `--no-gate`.

Metric semantics (mirroring `evaluate_conversations.py`):
- For the **question set**: each entry runs in a fresh conversation id `eval-q-<id>` (store deleted first). Recall pairs use `expected` ids for non-refusal entries; every question's `TurnResult.answer` feeds citation/claim/refusal metrics (`expected_refusal` from the golden).
- For the **conversation set**: turns run sequentially per conversation (store deleted first). Recall pairs use `expected_evidence_ids` **only for retrieval-kind turns** (`first_turn`, `anaphoric`, `context_switch`, `standalone`); citation/claim/refusal use `expected_refusal: false` for every turn.
- `--skip-claim-verify` builds the `AnswerPipeline` with a no-op verifier returning `status="passed"`; claim-support is then trivially 1.0 and the report notes it was run in skip mode.

- [ ] **Step 1: Write the failing test**

`tests/test_evaluate_answers.py` — load the script module (pattern from `tests/test_evaluate_conversations.py`):

```python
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
```

Tests:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_evaluate_answers.py -v`
Expected: FAIL with `ModuleNotFoundError` (script missing) or `AttributeError` on `_MOD._run_question`.

- [ ] **Step 3: Write the script**

`scripts/evaluate_answers.py` — wiring section identical to `scripts/ask_cli.py` (Qdrant client, `HybridRetriever`, `AnswerPipeline`, `ConversationPipeline`); keep LLM construction gated behind a helper so `--skip-claim-verify` works:

```python
#!/usr/bin/env python3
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
from app.context.rewriter import RuleBasedRewriter
from app.context.state import JsonConversationStore
from app.evaluation.answer_metrics import MetricResult, (
    citation_correctness,
    claim_support_rate,
    is_refusal,
    recall_at_10,
    refusal_correctness,
)
from app.indexing.embedding import MultilingualE5Embedder
from app.rag.answer import OpenAICompatibleGenerator
from app.rag.llm import OpenAICompatibleClient
from app.rag.pipeline import AnswerPipeline
from app.rag.verifier import ClaimVerifier, VerificationReport
from app.retrieval.bm25 import BM25Tokenizer
from app.retrieval.exact import ExactDetector
from app.retrieval.expansion import SynonymExpander
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.models import MODEL_CATALOG

GATES = {
    "citation_correctness": 0.95,
    "claim_support_rate": 0.75,
    "refusal_correctness": 0.90,
    "recall_at_10": 0.25,
}
METRIC_NAMES = tuple(GATES)
RETRIEVAL_KINDS = {"first_turn", "anaphoric", "context_switch", "standalone"}


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _validate_questions(questions) -> bool:
    ok = True
    for q in questions:
        for field in ("id", "language", "question", "expected", "expected_refusal"):
            if field not in q:
                print(f"error: question missing field {field!r}", file=sys.stderr)
                ok = False
        if q.get("expected_refusal") and q.get("expected"):
            print(f"error: {q.get('id')!r} expected_refusal but has expected ids", file=sys.stderr)
            ok = False
    return ok


def _validate_conversations(convs) -> bool:
    ok = True
    for c in convs:
        if not all(f in c for f in ("id", "language", "turns")):
            ok = False
    return ok


def _build_answerer(*, base_url, model, skip_claim_verify):
    if skip_claim_verify:
        class _NoopVerifier:
            def verify(self, question, evidence, answer):
                return VerificationReport(status="passed", citation_violations=[], unsupported_claims=[])
        return AnswerPipeline(OpenAICompatibleGenerator(OpenAICompatibleClient.from_env(base_url=base_url, model=model)), _NoopVerifier())
    llm = OpenAICompatibleClient.from_env(base_url=base_url, model=model)
    return AnswerPipeline(OpenAICompatibleGenerator(llm), ClaimVerifier(llm))


class _Collected:
    def __init__(self):
        self.turns = []
        self.answers = []
        self.expected_ids = []
        self.expected_refusal = []
        self.recall_eligible = []
        self.rows = []


def _summarize(col: _Collected) -> dict[str, MetricResult]:
    summary = {}
    total = len([a for a in col.answers if not is_refusal(a)])
    score = citation_correctness(col.answers)
    summary["citation_correctness"] = MetricResult("citation_correctness", score, round(score * total), total)
    score = claim_support_rate(col.answers)
    summary["claim_support_rate"] = MetricResult("claim_support_rate", score, round(score * total), total)
    total = len(col.answers)
    score = refusal_correctness(col.answers, col.expected_refusal)
    summary["refusal_correctness"] = MetricResult("refusal_correctness", score, round(score * total), total)
    recall_turns = [t for t, e in zip(col.turns, col.recall_eligible) if e]
    recall_expected = [exp for exp, e in zip(col.expected_ids, col.recall_eligible) if e]
    total = len(recall_turns)
    score = recall_at_10(recall_turns, recall_expected)
    summary["recall_at_10"] = MetricResult("recall_at_10", score, round(score * total), total)
    return summary


def _run_question(pipeline, store, q, col: _Collected):
    cid = f"eval-q-{q['id']}"
    store.delete(cid)
    turn = pipeline.ask(cid, q["question"])
    col.turns.append(turn)
    col.answers.append(turn.answer)
    col.expected_ids.append(set(q["expected"]))
    col.expected_refusal.append(q["expected_refusal"])
    col.recall_eligible.append(bool(q["expected"]))
    col.rows.append(_row(q["id"], turn, q["language"], expected_refusal=q["expected_refusal"],
                         expected_ids=q["expected"], recall_eligible=bool(q["expected"])))


def _run_turn(pipeline, store, conv, i, t, col: _Collected):
    turn = pipeline.ask(conv["id"], t["question"])
    col.turns.append(turn)
    col.answers.append(turn.answer)
    col.expected_ids.append(set(t["expected_evidence_ids"]))
    col.expected_refusal.append(False)
    eligible = t["expected_kind"] in RETRIEVAL_KINDS and bool(t["expected_evidence_ids"])
    col.recall_eligible.append(eligible)
    col.rows.append(_row(f"{conv['id']}:{i}", turn, conv["language"], expected_refusal=False,
                         expected_ids=t["expected_evidence_ids"], recall_eligible=eligible))


def _write_artifacts(rows: list[dict], summary: dict[str, MetricResult]) -> tuple[Path, Path]:
    stamp = date.today().isoformat()
    answers_path = PROJECT_ROOT / "evaluation" / "results" / f"{stamp}-answer-eval-answers.csv"
    summary_path = PROJECT_ROOT / "evaluation" / "results" / f"{stamp}-answer-eval-summary.csv"
    answers_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else []
    with answers_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    with summary_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["section", "label", "value"])
        for name in METRIC_NAMES:
            m = summary[name]
            writer.writerow(["metrics", name, f"{m.score:.3f}"])
            writer.writerow(["metrics", f"{name} ok/total", f"{m.ok}/{m.total}"])
    return answers_path, summary_path
```

`_row` helper:

```python
def _row(item_id, turn, language, *, expected_refusal, expected_ids, recall_eligible):
    answer = turn.answer
    return {
        "id": item_id,
        "language": language,
        "question": answer.question if answer else "",
        "expected_refusal": expected_refusal,
        "actual_refusal": is_refusal(answer),
        "citation_violations": "|".join(answer.verification.citation_violations),
        "verification_status": answer.verification.status,
        "unsupported_claims": "|".join(answer.verification.unsupported_claims),
        "confidence": answer.confidence,
        "recall_eligible": recall_eligible,
        "expected_ids": "|".join(expected_ids),
        "hit_ids": "|".join(h.source_id for h in turn.hits),
        "elapsed_ms": f"{turn.elapsed_ms:.1f}" if turn.elapsed_ms else "",
    }
```

`check_gates` and `main`:

```python
def check_gates(summary: dict[str, MetricResult], gates: dict[str, float]) -> list[str]:
    return [f"{name}: {summary[name].score:.3f} < {gate}" for name, gate in gates.items()
            if summary[name].score < gate]


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate end-to-end answer quality.")
    parser.add_argument("--questions", type=Path, default=PROJECT_ROOT / "evaluation" / "questions.json")
    parser.add_argument("--conversations", type=Path, default=PROJECT_ROOT / "evaluation" / "conversations.json")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--store-dir", type=Path, default=PROJECT_ROOT / "data" / "conversations")
    parser.add_argument("--conversation-id", default=None, help="run only this conversation")
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--skip-claim-verify", action="store_true")
    parser.add_argument("--no-gate", action="store_true", help="report but do not enforce thresholds")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    collection = qdrant_cfg["collection"]
    production_key = next(k for k, v in MODEL_CATALOG.items() if v.model_id == qdrant_cfg["embedding_model"])
    retriever = HybridRetriever(
        client, collection=collection,
        embedder=MultilingualE5Embedder(model_name=qdrant_cfg["embedding_model"]),
        spec=MODEL_CATALOG[production_key],
        sparse_encoder=BM25Tokenizer(),
        detector=ExactDetector.from_index(client, collection),
        expander=SynonymExpander(args.synonyms),
    )
    try:
        answerer = _build_answerer(base_url=args.base_url, model=args.model, skip_claim_verify=args.skip_claim_verify)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    store = JsonConversationStore(args.store_dir)
    pipeline = ConversationPipeline(
        store=store, retriever=retriever,
        classifier=LexiconClassifier(), resolver=ContextResolver(),
        rewriter=RuleBasedRewriter(), answerer=answerer,
    )

    questions = _read_json(args.questions)
    convs = _read_json(args.conversations)
    if args.conversation_id:
        convs = [c for c in convs if c["id"] == args.conversation_id]
        if not convs:
            print(f"error: conversation {args.conversation_id!r} not found", file=sys.stderr)
            return 1
    if not _validate_questions(questions) or not _validate_conversations(convs):
        return 1

    col = _Collected()
    if args.conversation_id:
        for conv in convs:
            for i, t in enumerate(conv["turns"]):
                _run_turn(pipeline, store, conv, i, t, col)
    else:
        for q in questions:
            _run_question(pipeline, store, q, col)
        for conv in convs:
            for i, t in enumerate(conv["turns"]):
                _run_turn(pipeline, store, conv, i, t, col)

    summary = _summarize(col)
    print("\nAnswer quality metrics:")
    print(f"  {'metric':<28} {'score':>8}  {'ok/total':>12}")
    for name in METRIC_NAMES:
        m = summary[name]
        print(f"  {name:<28} {m.score:>8.3f}  {m.ok:>4}/{m.total:<4}")

    answers_path, summary_path = _write_artifacts(col.rows, summary)
    print(f"\nanswers written: {answers_path}")
    print(f"summary written: {summary_path}")

    if not args.no_gate:
        breaches = check_gates(summary, GATES)
        if breaches:
            print("\nGate breaches:", file=sys.stderr)
            for b in breaches:
                print(f"  {b}", file=sys.stderr)
            return 1
        print("\nAll gates passed.")
    return 0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_evaluate_answers.py -v`
Expected: PASS (6 tests). Then run the whole fast suite:

Run: `uv run pytest -m "not slow" -q`
Expected: PASS, 0 failed.

- [ ] **Step 5: Commit**

```bash
git add scripts/evaluate_answers.py tests/test_evaluate_answers.py
git commit -m "feat: end-to-end answer-quality evaluation CLI with gates"
```

---

### Task 4: Baseline run + commit thresholds

**Files:**
- Modify: `scripts/evaluate_answers.py` (only if a gate value needs adjusting)
- Create: `evaluation/results/<date>-answer-eval-answers.csv`, `<date>-answer-eval-summary.csv` (generated)

**Interfaces:**
- Consumes: `scripts/evaluate_answers.py` from Task 3; live Qdrant (`docker compose up -d qdrant`); a real OpenAI-compatible endpoint with `OPENAI_API_KEY`.

**Requires live infra (RUN_SLOW / manual).** This is the one task that needs the real LLM + indexed Qdrant. Steps:

- [ ] **Step 1: Start infra**

Run: `docker compose up -d qdrant` and verify the `islamic-sources` collection is present (`uv run python scripts/evaluate_retrieval.py --help` prints without error; or `curl http://localhost:6333/collections`).

- [ ] **Step 2: Run the baseline evaluation**

Run: `uv run python scripts/evaluate_answers.py`
Expected: prints the four metrics; exit 0 if all gates pass, 1 listing breaches. CSVs written to `evaluation/results/`.

- [ ] **Step 3: Record baseline + adjust gates if needed**

If a metric breaches its proposed gate but the failure is a documented, expected ceiling (e.g. claim support below 0.75 due to weak retrieval evidence — the known week-6 Arabic/recall findings), lower that gate to the baseline value with a one-line comment citing the reason, then re-run to confirm exit 0. If a metric fails for a fixable bug, do NOT lower the gate — fix the bug in a follow-up commit before re-running.

- [ ] **Step 4: Commit thresholds and artifacts**

```bash
git add scripts/evaluate_answers.py evaluation/results/
git commit -m "feat: commit answer-eval baseline and regression thresholds"
```

---

### Task 5: FastAPI service (`app/api/`) + tests

**Files:**
- Create: `app/api/__init__.py`
- Create: `app/api/schemas.py`
- Create: `app/api/app.py`
- Modify: `pyproject.toml` (add `fastapi`, `uvicorn` to `dependencies`; add `httpx` to dev group)
- Create: `tests/test_api.py`

**Interfaces:**
- Consumes: `ConversationPipeline` (has `.ask(conversation_id, question) -> TurnResult` and `.retriever` with `.client`/`.collection`), `AnswerGenerationError` from `app.rag.llm`.
- Produces: `create_app(pipeline: ConversationPipeline) -> FastAPI` with `POST /api/v1/ask` (body `AskRequest`) and `GET /health`; used by Task 6.

- [ ] **Step 1: Add dependencies and write the failing test**

Modify `pyproject.toml`:

```toml
dependencies = [
    "fastapi>=0.115",
    "fastembed>=0.6",
    "openai>=1.0,<4",
    "pydantic>=2.13.4",
    "qdrant-client>=1.12",
    "sentence-transformers>=3.0",
    "torch",
    "uvicorn>=0.30",
]

[dependency-groups]
dev = [
    "httpx>=0.27",
    "pytest>=9.1.1",
]
```

Then run `uv sync` so `fastapi`/`uvicorn`/`httpx` resolve before tests run.

`tests/test_api.py`:

```python
import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.context.classifier import Classification
from app.context.pipeline import TurnResult
from app.rag.answer import StructuredAnswer
from app.rag.evidence import Evidence
from app.rag.llm import AnswerGenerationError
from app.rag.pipeline import AnswerResult
from app.rag.verifier import VerificationReport
from app.retrieval.retriever import RetrievalHit


def _answer_result():
    return AnswerResult(
        conversation_id="c", question="q", language="id",
        answer=StructuredAnswer(summary="S", sections=[], conclusion="C"),
        evidences=[Evidence(evidence_id="EV-001", source_id="quran:5:6", source_type="quran",
                            source_name="n", reference="r", arabic="a", indonesian="i",
                            english=None, score=0.9, raw_locator={})],
        confidence="high", limitations=[],
        verification=VerificationReport(status="passed", citation_violations=[], unsupported_claims=[]),
    )


def _turn(conversation_id="api-default"):
    return TurnResult(
        conversation_id=conversation_id, turn_index=0, resolution_kind="first_turn",
        detected_follow_up=False, standalone_question=None,
        classification=Classification(intent="question", topic=None, subtopic=None, issue=None, source_preference="any"),
        evidence_ids=["quran:5:6"], resolved_evidence_ids=[], hits=[], elapsed_ms=1.0,
        answer=_answer_result(),
    )


class _FakePipeline:
    def __init__(self, *, fail=False):
        self.calls = []
        self.fail = fail
        self.client = _FakeClient()
        self.collection = "islamic-sources"

    def ask(self, conversation_id, question):
        self.calls.append((conversation_id, question))
        if self.fail:
            raise AnswerGenerationError("boom")
        return _turn(conversation_id)

    @property
    def retriever(self):
        return self


class _FakeClient:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = 0

    def get_collections(self):
        self.calls += 1
        if not self.ok:
            raise RuntimeError("qdrant down")


def test_ask_happy_path():
    pipeline = _FakePipeline()
    client = TestClient(create_app(pipeline))
    resp = client.post("/api/v1/ask", json={"question": "Bagaimana wudhu?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["conversation_id"] == "api-default"
    assert body["resolution_kind"] == "first_turn"
    assert body["answer"]["answer"]["summary"] == "S"
    assert body["answer"]["confidence"] == "high"


def test_ask_defaults_conversation_id_and_persists_call():
    pipeline = _FakePipeline()
    client = TestClient(create_app(pipeline))
    client.post("/api/v1/ask", json={"question": "q1"})
    client.post("/api/v1/ask", json={"question": "q2", "conversation_id": "c2"})
    assert pipeline.calls == [("api-default", "q1"), ("c2", "q2")]


def test_ask_llm_error_returns_502():
    pipeline = _FakePipeline(fail=True)
    client = TestClient(create_app(pipeline))
    resp = client.post("/api/v1/ask", json={"question": "q"})
    assert resp.status_code == 502


def test_ask_empty_question_returns_422():
    client = TestClient(create_app(_FakePipeline()))
    resp = client.post("/api/v1/ask", json={"question": ""})
    assert resp.status_code == 422


def test_health_ok():
    client = TestClient(create_app(_FakePipeline()))
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "qdrant": True, "collection": "islamic-sources"}


def test_health_degraded_returns_503():
    pipeline = _FakePipeline()
    pipeline.client.ok = False
    client = TestClient(create_app(pipeline))
    resp = client.get("/health")
    assert resp.status_code == 503
```

Note: `_FakePipeline` returns itself from `.retriever` via property and holds `.client`/`.collection` — matching what `create_app` needs.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.api'`.

- [ ] **Step 3: Write minimal implementation**

`app/api/__init__.py` — empty.

`app/api/schemas.py`:

```python
from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: str | None = None
```

`app/api/app.py`:

```python
from fastapi import FastAPI, HTTPException

from app.api.schemas import AskRequest
from app.context.pipeline import ConversationPipeline, TurnResult
from app.rag.llm import AnswerGenerationError


def create_app(pipeline: ConversationPipeline) -> FastAPI:
    app = FastAPI(title="Islamic RAG API", version="1.0.0")
    app.state.pipeline = pipeline

    @app.post("/api/v1/ask", response_model=TurnResult)
    def ask(req: AskRequest) -> TurnResult:
        conversation_id = req.conversation_id or "api-default"
        try:
            return pipeline.ask(conversation_id, req.question)
        except AnswerGenerationError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/health")
    def health() -> dict:
        try:
            pipeline.retriever.client.get_collections()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=503, detail=f"Qdrant unreachable: {exc}") from exc
        return {"status": "ok", "qdrant": True, "collection": pipeline.retriever.collection}

    return app
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_api.py -v`
Expected: PASS (6 tests). Then:

Run: `uv run pytest -m "not slow" -q`
Expected: PASS, 0 failed.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock app/api/__init__.py app/api/schemas.py app/api/app.py tests/test_api.py
git commit -m "feat: FastAPI /api/v1/ask and /health endpoints"
```

---

### Task 6: Run script + Docker packaging + smoke test

**Files:**
- Create: `scripts/run_api.py`
- Create: `Dockerfile`
- Modify: `docker-compose.yml`

**Interfaces:**
- Consumes: `create_app` (Task 5), the pipeline wiring pattern from `scripts/ask_cli.py`.
- Produces: `scripts/run_api.py` entrypoint; `api` compose service reachable at `http://localhost:8000`.

- [ ] **Step 1: Write the run script**

`scripts/run_api.py` — build the same pipeline as `ask_cli.py`, add a `QDRANT_URL` env override so the container can point at the compose `qdrant` host:

```python
#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn
from qdrant_client import QdrantClient

from app.api.app import create_app
from app.context.classifier import LexiconClassifier
from app.context.pipeline import ConversationPipeline
from app.context.resolver import ContextResolver
from app.context.rewriter import RuleBasedRewriter
from app.context.state import JsonConversationStore
from app.indexing.embedding import MultilingualE5Embedder
from app.rag.answer import OpenAICompatibleGenerator
from app.rag.llm import OpenAICompatibleClient
from app.rag.pipeline import AnswerPipeline
from app.rag.verifier import ClaimVerifier
from app.retrieval.bm25 import BM25Tokenizer
from app.retrieval.exact import ExactDetector
from app.retrieval.expansion import SynonymExpander
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.models import MODEL_CATALOG

import json


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Islamic RAG HTTP API.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--store-dir", type=Path, default=PROJECT_ROOT / "data" / "conversations")
    args = parser.parse_args()

    cfg = json.loads(args.qdrant_config.read_text(encoding="utf-8"))
    url = os.environ.get("QDRANT_URL", cfg["url"])
    client = QdrantClient(url=url, timeout=30)
    client.get_collections()
    collection = cfg["collection"]
    production_key = next(k for k, v in MODEL_CATALOG.items() if v.model_id == cfg["embedding_model"])
    retriever = HybridRetriever(
        client, collection=collection,
        embedder=MultilingualE5Embedder(model_name=cfg["embedding_model"]),
        spec=MODEL_CATALOG[production_key],
        sparse_encoder=BM25Tokenizer(),
        detector=ExactDetector.from_index(client, collection),
        expander=SynonymExpander(args.synonyms),
    )
    llm = OpenAICompatibleClient.from_env()
    answerer = AnswerPipeline(OpenAICompatibleGenerator(llm), ClaimVerifier(llm))
    store = JsonConversationStore(args.store_dir)
    pipeline = ConversationPipeline(
        store=store, retriever=retriever,
        classifier=LexiconClassifier(), resolver=ContextResolver(),
        rewriter=RuleBasedRewriter(), answerer=answerer,
    )
    uvicorn.run(create_app(pipeline), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Write the Dockerfile**

`Dockerfile`:

```dockerfile
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY config ./config
COPY scripts ./scripts

EXPOSE 8000

CMD ["uv", "run", "--no-dev", "python", "scripts/run_api.py"]
```

- [ ] **Step 3: Update docker-compose.yml**

```yaml
services:
  qdrant:
    image: qdrant/qdrant:latest
    container_name: qdrant-islamic-rag
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - qdrant_storage:/qdrant/storage

  api:
    build: .
    container_name: islamic-rag-api
    ports:
      - "8000:8000"
    depends_on:
      - qdrant
    environment:
      QDRANT_URL: http://qdrant:6333
      OPENAI_API_KEY: ${OPENAI_API_KEY}
      OPENAI_BASE_URL: ${OPENAI_BASE_URL:-https://api.openai.com/v1}
      RAG_MODEL: ${RAG_MODEL:-gpt-4o-mini}
    volumes:
      - rag_data:/app/data

volumes:
  qdrant_storage:
  rag_data:
```

- [ ] **Step 4: Smoke test the API (live, manual)**

1. `docker compose up -d --build`
2. `curl -s http://localhost:8000/health` → `{"status":"ok","qdrant":true,"collection":"islamic-sources"}`
3. `curl -s -X POST http://localhost:8000/api/v1/ask -H "Content-Type: application/json" -d '{"question":"Bagaimana tata cara wudhu?"}'` → 200, body has `answer.answer.summary` non-empty.
4. `curl -s -X POST http://localhost:8000/api/v1/ask -H "Content-Type: application/json" -d '{"question":"Bagaimana menurut Fathul Mu'in soal ini?"}'` → 200 with empty `answer.answer.sections` and a limitation naming Fathul Mu'in.
5. `docker compose stop qdrant` then `curl -s http://localhost:8000/health` → 503. `docker compose start qdrant` to restore.

- [ ] **Step 5: Fast suite + commit**

Run: `uv run pytest -m "not slow" -q`
Expected: PASS, 0 failed.

```bash
git add scripts/run_api.py Dockerfile docker-compose.yml
git commit -m "feat: Docker packaging and run script for the RAG API"
```

---

### Task 7: Week 8 / final report

**Files:**
- Create: `docs/superpowers/reports/2026-08-20-week8-final-report.md`

**Interfaces:**
- Consumes: Task 4 baseline metrics + gates, Task 5/6 API, all prior weeks' findings.

- [ ] **Step 1: Write the report**

Follow the week-7 report style. Content:

- **Scope:** pedoman §29 week 8 (final): FastAPI §25 + answer-quality eval §28 + deployment packaging.
- **What shipped:** `app/api/` (ask + health), `scripts/run_api.py`, Dockerfile + compose `api` service, `app/evaluation/answer_metrics.py`, `scripts/evaluate_answers.py`, `expected_refusal` golden extension (Q26–Q30).
- **Test results:** fast suite count (`uv run pytest -m "not slow"`), 0 failed; API tests offline via injected fake pipeline.
- **Evaluation results:** table of the four metrics from the Task 4 baseline run with ok/total; per-language breakdown from the summary CSV; interpretation (citation correctness expected ~1.0 since deterministic; claim support vs week-7 verifier; refusal correctness on the §26 gate; recall@10 against the week-4/5 baseline floor of ~0.25).
- **Committed gates:** list with rationale; note any adjustment made in Task 4 and why (e.g. claim-support ceiling from weak retrieval evidence, per week-6 findings).
- **Deviations:** the §5.1 empty-hits-refusal assumption → out-of-corpus goldens authored `expected_refusal: false`; the empty-hits refusal gate is unreachable on a populated index.
- **8-week wrap-up:** one-line status per week (1–2 indexing, 3 retrieval eval, 4 hybrid, 5 context, 6 rerank, 7 answer+verify, 8 API+eval), the open findings (F2/F3/F5 → V2 roadmap in `docs/superpowers/reports/2026-08-19-week6-findings-and-next-iteration.md`), and the recommended V2 sequence.
- **No LLM-generated numbers** statement: every metric traces to the committed CSVs and golden sets.

- [ ] **Step 2: Verify and commit**

Run: `uv run pytest -m "not slow" -q` (confirm still green).

```bash
git add docs/superpowers/reports/2026-08-20-week8-final-report.md
git commit -m "docs: week 8 final report"
```