# Week 6 Reranker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a cross-encoder reranking stage (`BAAI/bge-reranker-base`) over fused hybrid candidates, plus a graded golden set with nDCG metrics and a 3-way A/B/C eval run.

**Architecture:** A `Reranker` protocol + `CrossEncoderReranker` (mirroring the `Embedder` pattern in `app/indexing/embedding.py`) composed via a `RerankedRetriever` wrapper over `HybridRetriever`. The eval CLI gains a third run (hybrid+rerank), nDCG@5/@10 columns, and per-language breakdowns. Reranker is NOT wired into the week 5 conversation pipeline.

**Tech Stack:** Python 3.12+, uv, sentence-transformers (`CrossEncoder`), qdrant-client, pytest (fast tests; real-model runs via manual CLI invocation).

## Global Constraints

- Raw `source_truth/` is read-only; answers come exclusively from JSON source truth.
- No LLM generates religious text — deterministic retrieval and reranking only.
- Fast tests must require NO network access and NO model download; use fake rerankers.
- Real-model eval runs via `uv run python scripts/evaluate_retrieval.py` (Qdrant must be up).
- Cross-encoder input text: first available of `hit.indonesian`, `hit.english`, `hit.arabic`.
- Grade tiers: 3 = exact/definitive, 2 = highly relevant, 1 = topically related, 0 = irrelevant (implicit for unlisted).
- Existing 150 fast tests must stay green.

---

### Task 1: `ndcg_at_k` metric

**Files:**
- Modify: `app/retrieval/metrics.py`
- Test: `tests/test_metrics.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `ndcg_at_k(ranked: list[str], grades: dict[str, int], k: int) -> float` — graded DCG/IDCG with `log2(rank + 1)` discount; IDCG computed over the top-`k` ideal gains; empty `grades` → `0.0`; `idcg == 0` → `0.0`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_metrics.py`:

```python
from app.retrieval.metrics import ndcg_at_k


def test_ndcg_at_k_perfect_ranking_is_1():
    ranked = ["q1", "q2", "q3"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 3) == 1.0


def test_ndcg_at_k_worst_ranking_is_below_1():
    ranked = ["q3", "q2", "q1"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 3) < 1.0
    assert ndcg_at_k(ranked, grades, 3) > 0.0


def test_ndcg_at_k_missing_docs_gain_zero():
    ranked = ["q1", "q2"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 2) == 1.0


def test_ndcg_at_k_empty_grades_zero():
    assert ndcg_at_k(["q1"], {}, 5) == 0.0


def test_ndcg_at_k_all_irrelevant_zero():
    assert ndcg_at_k(["x", "y"], {"q1": 3}, 5) == 0.0


def test_ndcg_at_k_truncated_by_k():
    ranked = ["q1", "q2", "q3"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    assert ndcg_at_k(ranked, grades, 2) == 1.0


def test_ndcg_at_k_known_value():
    ranked = ["q1", "q3", "q2"]
    grades = {"q1": 3, "q2": 2, "q3": 1}
    dcg = 3 / 1 + 1 / 2 + 2 / 3  # log2(2)=1, log2(3)=1.585, log2(4)=2
    idcg = 3 / 1 + 2 / 2 + 1 / 3
    assert abs(ndcg_at_k(ranked, grades, 3) - dcg / idcg) < 1e-9
```

Note: `log2(2) = 1`, `log2(3) ≈ 1.58496`, `log2(4) = 2`. Expected nDCG ≈ 0.7550.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_metrics.py::test_ndcg_at_k_known_value -v`
Expected: FAIL with `ImportError: cannot import name 'ndcg_at_k'` (or AttributeError).

- [ ] **Step 3: Implement `ndcg_at_k`**

Add to `app/retrieval/metrics.py`:

```python
import math


def ndcg_at_k(ranked: list[str], grades: dict[str, int], k: int) -> float:
    if not grades:
        return 0.0
    dcg = 0.0
    for rank, source_id in enumerate(ranked[:k], start=1):
        gain = grades.get(source_id, 0)
        if gain > 0:
            dcg += gain / math.log2(rank + 1)
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = 0.0
    for rank, gain in enumerate(ideal, start=1):
        if gain > 0:
            idcg += gain / math.log2(rank + 1)
    if idcg == 0.0:
        return 0.0
    return dcg / idcg
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_metrics.py -v`
Expected: all PASS (new + 8 existing metric tests).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/metrics.py tests/test_metrics.py
git commit -m "feat: add graded ndcg_at_k metric"
```

---

### Task 2: `Reranker` protocol + `CrossEncoderReranker`

**Files:**
- Create: `app/retrieval/reranker.py`
- Test: `tests/test_reranker.py`

**Interfaces:**
- Consumes: `RetrievalHit` from `app/retrieval/retriever.py` (fields `indonesian`, `english`, `arabic`, `rank`, `score`, `source_id`).
- Produces:
  - `class Reranker(Protocol)` with `is_ready(self) -> bool` and `rerank(self, query: str, hits: list[RetrievalHit], *, top_k: int) -> list[RetrievalHit]`.
  - `class CrossEncoderReranker` — `__init__(self, model_name: str = "BAAI/bge-reranker-base", *, device: str | None = None)`; lazy model load in `_load()` via `sentence_transformers.CrossEncoder(model_name, device=device)`; `rerank` scores `(query, text)` pairs with `model.predict(pairs)`, sorts by score descending (stable), returns `top_k` hits with `rank` reassigned 1..n and `score` = raw model score; empty hits or `top_k <= 0` → `[]`.
  - Module-level `rerank_text(hit: RetrievalHit) -> str` returning `hit.indonesian or hit.english or hit.arabic`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_reranker.py`:

```python
from dataclasses import replace

from app.retrieval.reranker import CrossEncoderReranker, Reranker, rerank_text
from app.retrieval.retriever import RetrievalHit


def _hit(source_id: str, *, indonesian: str | None = None, english: str | None = None, arabic: str | None = None) -> RetrievalHit:
    return RetrievalHit(
        rank=1, score=0.1, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="ref",
        arabic=arabic or "", indonesian=indonesian, english=english,
        metadata={}, raw_locator={},
    )


def test_rerank_text_prefers_indonesian():
    hit = _hit("quran:5:6", indonesian="Wahai orang beriman", english="O believers", arabic="يَا أَيُّهَا")
    assert rerank_text(hit) == "Wahai orang beriman"


def test_rerank_text_falls_back_english_then_arabic():
    hit = _hit("quran:5:6", english="O believers", arabic="يَا أَيُّهَا")
    assert rerank_text(hit) == "O believers"
    hit2 = _hit("quran:5:6", arabic="يَا أَيُّهَا")
    assert rerank_text(hit2) == "يَا أَيُّهَا"


class _DeterministicCrossEncoder:
    def __init__(self, scores_by_text: dict[str, float]):
        self.scores_by_text = scores_by_text

    def predict(self, pairs):
        return [self.scores_by_text[pair[1]] for pair in pairs]


class _FakeModelLoader:
    def __init__(self, model):
        self.model = model
        self.loads = 0

    def __call__(self):
        self.loads += 1
        return self.model


def test_cross_encoder_reranks_and_reassigns_ranks(monkeypatch):
    hits = [_hit("a", indonesian="first"), _hit("b", indonesian="second"), _hit("c", indonesian="third")]
    fake = _FakeModelLoader(_DeterministicCrossEncoder({"first": 0.2, "second": 0.9, "third": 0.5}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    reranker = CrossEncoderReranker()
    result = reranker.rerank("query", hits, top_k=3)
    assert [h.source_id for h in result] == ["b", "c", "a"]
    assert [h.rank for h in result] == [1, 2, 3]
    assert [h.score for h in result] == [0.9, 0.5, 0.2]
    assert fake.loads == 1


def test_cross_encoder_truncates_to_top_k(monkeypatch):
    hits = [_hit("a", indonesian="first"), _hit("b", indonesian="second")]
    fake = _FakeModelLoader(_DeterministicCrossEncoder({"first": 0.2, "second": 0.9}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    result = CrossEncoderReranker().rerank("query", hits, top_k=1)
    assert [h.source_id for h in result] == ["b"]
    assert result[0].rank == 1


def test_cross_encoder_empty_hits(monkeypatch):
    fake = _FakeModelLoader(_DeterministicCrossEncoder({}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    assert CrossEncoderReranker().rerank("query", [], top_k=5) == []


def test_cross_encoder_zero_top_k(monkeypatch):
    fake = _FakeModelLoader(_DeterministicCrossEncoder({}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    hits = [_hit("a", indonesian="first")]
    assert CrossEncoderReranker().rerank("query", hits, top_k=0) == []


def test_is_ready_before_and_after_load(monkeypatch):
    fake = _FakeModelLoader(_DeterministicCrossEncoder({}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    reranker = CrossEncoderReranker()
    assert not reranker.is_ready()
    reranker.rerank("q", [], top_k=5)
    assert reranker.is_ready()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_reranker.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.retrieval.reranker'`.

- [ ] **Step 3: Implement `reranker.py`**

Create `app/retrieval/reranker.py`:

```python
from dataclasses import replace
from typing import Protocol

from app.retrieval.retriever import RetrievalHit


def rerank_text(hit: RetrievalHit) -> str:
    return hit.indonesian or hit.english or hit.arabic


class Reranker(Protocol):
    def is_ready(self) -> bool: ...

    def rerank(self, query: str, hits: list[RetrievalHit], *, top_k: int) -> list[RetrievalHit]: ...


class CrossEncoderReranker:
    def __init__(self, model_name: str = "BAAI/bge-reranker-base", *, device: str | None = None):
        self.model_name = model_name
        self.device = device
        self._model = None

    def is_ready(self) -> bool:
        return self._model is not None

    def rerank(self, query, hits, *, top_k):
        if not hits or top_k <= 0:
            return []
        model = self._load()
        pairs = [(query, rerank_text(hit)) for hit in hits]
        scores = model.predict(pairs)
        ordered = sorted(zip(scores, hits), key=lambda pair: pair[0], reverse=True)
        return [
            replace(hit, rank=rank, score=float(score))
            for rank, (score, hit) in enumerate(ordered[:top_k], start=1)
        ]

    def _load(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name, device=self.device)
        return self._model
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_reranker.py -v`
Expected: all PASS (7 tests, no model download).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/reranker.py tests/test_reranker.py
git commit -m "feat: add cross-encoder reranker stage"
```

---

### Task 3: `RerankedRetriever` wrapper

**Files:**
- Create: `app/retrieval/reranked.py`
- Test: `tests/test_reranked.py`

**Interfaces:**
- Consumes: `Reranker` (protocol) and any base retriever with `search(query: str, *, top_k: int) -> list[RetrievalHit]`.
- Produces: `class RerankedRetriever` — `__init__(self, base, reranker=None, *, candidate_k: int = 50)`; `search(self, query, *, top_k=10)` fetches `candidate_k` from base, then if `reranker` is not None returns `reranker.rerank(query, candidates, top_k=top_k)`, else returns `candidates[:top_k]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_reranked.py`:

```python
from dataclasses import replace

from app.retrieval.reranked import RerankedRetriever
from app.retrieval.retriever import RetrievalHit


def _hit(source_id: str, rank: int) -> RetrievalHit:
    return RetrievalHit(
        rank=rank, score=0.1, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="ref",
        arabic="", indonesian=None, english=None, metadata={}, raw_locator={},
    )


class _Base:
    def __init__(self, hits):
        self.hits = hits
        self.last_top_k = None

    def search(self, query, *, top_k):
        self.last_top_k = top_k
        return self.hits[:top_k]


class _RecordingReranker:
    def __init__(self, order: list[str]):
        self.order = order
        self.last_query = None
        self.last_top_k = None

    def rerank(self, query, hits, *, top_k):
        self.last_query = query
        self.last_top_k = top_k
        by_id = {h.source_id: h for h in hits}
        result = []
        for rank, source_id in enumerate(self.order[:top_k], start=1):
            if source_id in by_id:
                result.append(replace(by_id[source_id], rank=rank, score=0.9))
        return result


def test_reranked_fetches_candidate_k_and_reranks_to_top_k():
    base = _Base([_hit(f"id{i}", i) for i in range(1, 51)])
    reranker = _RecordingReranker([f"id{i}" for i in range(50, 0, -1)])
    retriever = RerankedRetriever(base, reranker, candidate_k=50)
    hits = retriever.search("q", top_k=10)
    assert base.last_top_k == 50
    assert reranker.last_query == "q"
    assert reranker.last_top_k == 10
    assert len(hits) == 10
    assert [h.source_id for h in hits] == [f"id{i}" for i in range(50, 40, -1)]
    assert [h.rank for h in hits] == list(range(1, 11))


def test_reranked_default_candidate_k_is_50():
    base = _Base([_hit("a", 1)])
    retriever = RerankedRetriever(base, _RecordingReranker(["a"]))
    assert retriever.candidate_k == 50
    retriever.search("q", top_k=5)
    assert base.last_top_k == 50


def test_reranked_passthrough_without_reranker():
    base = _Base([_hit("a", 1), _hit("b", 2), _hit("c", 3)])
    retriever = RerankedRetriever(base, reranker=None, candidate_k=50)
    hits = retriever.search("q", top_k=2)
    assert [h.source_id for h in hits] == ["a", "b"]
    assert [h.rank for h in hits] == [1, 2]
    assert base.last_top_k == 50


def test_reranked_empty_base():
    base = _Base([])
    retriever = RerankedRetriever(base, _RecordingReranker([]))
    assert retriever.search("q", top_k=10) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_reranked.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.retrieval.reranked'`.

- [ ] **Step 3: Implement `reranked.py`**

Create `app/retrieval/reranked.py`:

```python
from app.retrieval.retriever import RetrievalHit


class RerankedRetriever:
    def __init__(self, base, reranker=None, *, candidate_k: int = 50):
        self.base = base
        self.reranker = reranker
        self.candidate_k = candidate_k

    def search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]:
        candidates = self.base.search(query, top_k=self.candidate_k)
        if self.reranker is None:
            return candidates[:top_k]
        return self.reranker.rerank(query, candidates, top_k=top_k)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_reranked.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/reranked.py tests/test_reranked.py
git commit -m "feat: add RerankedRetriever wrapper"
```

---

### Task 4: Graded golden set schema + draft grade proposals

**Files:**
- Modify: `evaluation/questions.json`
- Create: `evaluation/grades-proposal.md`
- Test: `tests/test_questions.py`

**Interfaces:**
- Consumes: existing `expected` lists (25 questions).
- Produces: optional `grades` field per question: `{"source_id": grade}` with grades in `{1, 2, 3}`; `evaluation/grades-proposal.md` with per-question grade rationale for user review.

**Important:** This task has a HUMAN REVIEW GATE. The draft proposals are written to `grades-proposal.md`; the user must approve them before the `grades` field is committed into `questions.json`.

- [ ] **Step 1: Run existing test to confirm baseline**

Run: `uv run pytest tests/test_questions.py -v`
Expected: all PASS (baseline).

- [ ] **Step 2: Read the test file**

Read `tests/test_questions.py` to see what invariants the loader/test enforces on `questions.json` (schema fields, expected-ids format).

- [ ] **Step 3: Draft grade proposals**

Analyze each of the 25 questions against the source truth and prior retrieval results, then create `evaluation/grades-proposal.md` with this structure per question:

```markdown
## Q01 (id) — <question>

- grade 3: `quran:5:6` — exact/definitive answer
- grade 2: <source_id> — <one-line justification>
- grade 1: <source_id> — <one-line justification>
- grade 0 (unlisted): all other candidates
```

Rules for drafting:
- All existing `expected` entries become grade 3.
- Add grade-2/1 candidates ONLY where source truth clearly supports them (same topic, partial support). Do not invent entries.
- Grade 0 is implicit (everything unlisted); do not enumerate.

- [ ] **Step 4: Human review gate**

Present `evaluation/grades-proposal.md` to the user. Do NOT commit `questions.json` changes until the user approves the grade assignments.

- [ ] **Step 5: Add `grades` to questions.json (after approval)**

For each question, add a `grades` object mirroring the approved proposal (grade-3 for expected entries, plus approved 2/1 entries):

```json
{"id": "Q01", "language": "id", "question": "...", "expected": ["quran:5:6", "bukhari:book-4:row-6"], "grades": {"quran:5:6": 3, "bukhari:book-4:row-6": 3, "...": 2}}
```

- [ ] **Step 6: Add schema validation test**

Append to `tests/test_questions.py` (adapt to the file's existing style):

```python
def test_all_grades_are_valid():
    for q in _load_questions():
        grades = q.get("grades")
        if grades is None:
            continue
        assert set(grades.values()) <= {1, 2, 3}
        assert set(grades) >= set(q["expected"])
```

Use the same loader/imports the existing test file uses.

- [ ] **Step 7: Run tests to verify they pass**

Run: `uv run pytest tests/test_questions.py -v`
Expected: all PASS.

- [ ] **Step 8: Commit**

```bash
git add evaluation/questions.json evaluation/grades-proposal.md tests/test_questions.py
git commit -m "feat: graded golden set with nDCG tiers"
```

---

### Task 5: Eval CLI 3-way mode (dense / hybrid / hybrid+rerank)

**Files:**
- Modify: `scripts/evaluate_retrieval.py`

**Interfaces:**
- Consumes: `RerankedRetriever` (`app/retrieval/reranked.py`), `CrossEncoderReranker` (`app/retrieval/reranker.py`), `ndcg_at_k` (`app/retrieval/metrics.py`).
- Produces:
  - New CLI flag `--rerank` (store_true) and `--rerank-model` (default `"BAAI/bge-reranker-base"`).
  - Third run key `("hybrid-rerank", "base")` when `--rerank` and hybrid mode active.
  - Summary tuples grow from 3 to 5 values: `(recall@5, recall@10, mrr@5, ndcg@5, ndcg@10)`.
  - nDCG columns in terminal summary, markdown report, and CSV; per-language breakdown printed in terminal and written to report.
  - Grades per question: `q.get("grades")` or derived from `expected` (all grade 3).

- [ ] **Step 1: Run the CLI help to verify baseline**

Run: `uv run python scripts/evaluate_retrieval.py --help`
Expected: prints existing args (no `--rerank` yet).

- [ ] **Step 2: Extend `_metrics_for` to graded metrics**

Replace the current `_metrics_for` with:

```python
def _metrics_for(hits, grades: dict[str, int], top_k: int) -> tuple[float, float, float, float, float]:
    ranked = [h.source_id for h in hits]
    return (
        recall_at_k(ranked, set(grades), 5),
        recall_at_k(ranked, set(grades), top_k),
        mrr_at_k(ranked, set(grades), 5),
        ndcg_at_k(ranked, grades, 5),
        ndcg_at_k(ranked, grades, top_k),
    )
```

Update the import line to include `ndcg_at_k`.

- [ ] **Step 3: Add `--rerank` / `--rerank-model` args**

Add after the `--batch-size` argument:

```python
    parser.add_argument("--rerank", action="store_true",
                        help="add a hybrid+rerank run using a cross-encoder")
    parser.add_argument("--rerank-model", default="BAAI/bge-reranker-base")
```

- [ ] **Step 4: Build the reranked retriever**

After `hybrid_retriever` is constructed (and only when `include_hybrid`), add:

```python
    reranked_retriever = None
    if include_hybrid and args.rerank:
        from app.retrieval.reranked import RerankedRetriever
        from app.retrieval.reranker import CrossEncoderReranker

        reranked_retriever = RerankedRetriever(
            hybrid_retriever,
            CrossEncoderReranker(model_name=args.rerank_model),
            candidate_k=50,
        )
```

- [ ] **Step 5: Add the run to the runs list**

After the existing `runs.append(("hybrid", "base"))`:

```python
    if include_hybrid and args.rerank:
        runs.append(("hybrid-rerank", "base"))
```

- [ ] **Step 6: Compute grades per question and handle the new run**

In the run loop, replace the `expected`-based metrics with grades-based:

```python
    for q in questions:
        grades = {sid: 3 for sid in q["expected"]}
        q["_grades"] = grades
```

Before the run loop (after questions are loaded/validated), merge the optional `grades` field:

```python
    for q in questions:
        grades = q.get("grades") or {sid: 3 for sid in q["expected"]}
        q["_grades"] = grades
        unknown = [sid for sid in grades if sid not in known_ids]
        if unknown:
            print(f"warning: {q['id']}: graded ids missing from index: {', '.join(unknown)}")
```

Then in the run loop, handle the new key and pass grades:

```python
        for q in questions:
            if key == "hybrid":
                hits_by_q[q["id"]] = hybrid_retriever.search(q["question"], top_k=args.top_k)
            elif key == "hybrid-rerank":
                hits_by_q[q["id"]] = reranked_retriever.search(q["question"], top_k=args.top_k)
            else:
                ...
        ...
        rows = [_metrics_for(hits_by_q[q["id"]], q["_grades"], args.top_k) for q in questions]
```

- [ ] **Step 7: Update summary consumers**

- `summaries[(key, variant)]` becomes the 5-tuple from `_metrics_for`.
- `_print_terminal`: extend header to `recall@5`, `recall@10`, `MRR@5`, `nDCG@5`, `nDCG@10`; unpack 5 values; add a per-language section:

```python
    print("\nPer-language means:")
    for language in ("id", "en", "ar"):
        subset = [q for q in questions if q["language"] == language]
        if not subset:
            continue
        parts = [f"{language} (n={len(subset)})"]
        for key, variant in runs:
            values = [
                _metrics_for(results[(key, variant)][q["id"]], q["_grades"], args.top_k)
                for q in subset
            ]
            n = len(values)
            means = tuple(sum(v[i] for v in values) / n for i in range(5))
            label = "hybrid-rerank" if key == "hybrid-rerank" else _run_label(key, variant)
            parts.append(f"{label}: r10={means[1]:.3f} mrr={means[2]:.3f} ndcg10={means[4]:.3f}")
        print("  " + " | ".join(parts))
```

- `_write_report`: table header becomes `| run | recall@5 | recall@10 | MRR@5 | nDCG@5 | nDCG@10 |`; unpack 5 values; add a per-language subsection; in the per-question loop, update `Expected:` line to also print grades.
- `_run_label`: handle the new key:

```python
def _run_label(key: str, variant: str) -> str:
    if key == "hybrid":
        return "hybrid (BM25+RRF)"
    if key == "hybrid-rerank":
        return "hybrid+rerank (cross-encoder)"
    if variant == "expanded":
        return f"{key} (expanded)"
    return f"{key} (base)"
```

- CSV block: extend the rows written per run to include nDCG@5 and nDCG@10 values.

- [ ] **Step 8: Verify the CLI parses and runs without Qdrant errors**

Run: `uv run python scripts/evaluate_retrieval.py --mode both --rerank --help`
Expected: help printed, includes `--rerank` and `--rerank-model`.

Then run the fast validation path (no real model):

Run: `uv run python scripts/evaluate_retrieval.py --mode dense --models e5-small --expansion none --top-k 5`
Expected: succeeds against local Qdrant (or fails only at the Qdrant connectivity check — acceptable if Qdrant is down; do NOT run the rerank path here since it needs Qdrant).

- [ ] **Step 9: Run the full fast test suite**

Run: `uv run pytest -m "not slow" -q`
Expected: all 150+ tests PASS (now including the new reranker/reranked/metrics tests).

- [ ] **Step 10: Commit**

```bash
git add scripts/evaluate_retrieval.py
git commit -m "feat: 3-way A/B/C eval with nDCG and per-language breakdown"
```

---

### Task 6: Real-model eval run + week 6 report

**Files:**
- Create: `docs/superpowers/reports/2026-08-19-week6-reranker-report.md`

**Interfaces:**
- Consumes: the updated `scripts/evaluate_retrieval.py` with `--rerank`.

**Environment prerequisites:**
- Qdrant running (`docker compose up -d`).
- First run downloads `BAAI/bge-reranker-base` (~1.1GB) to the HuggingFace cache.

- [ ] **Step 1: Confirm Qdrant is reachable**

Run: `uv run python -c "from qdrant_client import QdrantClient; QdrantClient(url='http://localhost:6333', timeout=5).get_collections()"`
Expected: no exception.

- [ ] **Step 2: Run the 3-way eval with reranking**

Run: `uv run python scripts/evaluate_retrieval.py --mode both --rerank --report evaluation/reports/2026-08-19-rerank-3way.md`
Expected: summary table with 5 metric columns for dense (base), hybrid, and hybrid+rerank; per-language breakdowns; report written.

- [ ] **Step 3: Capture results**

Record from terminal + report:
- recall@5 / recall@10 / MRR@5 / nDCG@5 / nDCG@10 for all three runs.
- Per-language (id/en/ar) recall@10, MRR@5, nDCG@10.
- Per-question first-hit ranks; note which questions improved/regressed under reranking.
- Arabic verdict (did any Arabic question retrieve anything?).

- [ ] **Step 4: Write the week 6 report**

Create `docs/superpowers/reports/2026-08-19-week6-reranker-report.md` with:
- Summary table (all three runs, 5 metrics).
- Per-language table.
- F2 verdict: did near-dup crowding measurably drop (golden docs re-entering top-10)?
- F5 verdict: does hybrid+rerank beat dense on recall@10 and nDCG@10?
- F3 verdict: Arabic behavior (measured, with recommendation).
- Retrospective: what worked, what didn't, notes for week 7 (pipeline integration).

- [ ] **Step 5: Commit**

```bash
git add evaluation/reports/2026-08-19-rerank-3way.md docs/superpowers/reports/2026-08-19-week6-reranker-report.md
git commit -m "docs: week 6 reranker evaluation report"
```

---

## Self-Review Notes

- Spec coverage: reranker module (T2), wrapper (T3), graded set + proposal + review gate (T4), metrics (T1), CLI 3-way + nDCG + per-language (T5), real run + report (T6). Out-of-scope items (pipeline wiring, Arabic fix, F4) deliberately absent.
- Type consistency: `ndcg_at_k(ranked, grades, k)` defined in T1 and used identically in T5; `Reranker.rerank(query, hits, *, top_k)` defined in T2, consumed in T3/T5; `RerankedRetriever(base, reranker, *, candidate_k=50)` defined in T3, used in T5.
- Determinism: `CrossEncoderReranker` uses stable sort on raw scores; same inputs → same output.
