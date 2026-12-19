# Week 4 — Query Understanding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver Pedoman §29 W4 (§16): §16.1 rule-based intent/topic classifier, §16.2 corpus-verified synonym dictionary with sparse-only query expansion, per-language routing A/B, and the mentor-directed py-googletrans Arabic translation experiment — measured against the W3 baseline in a 7-run A/B matrix, after closing all W3 carry-overs.

**Architecture:** New `app/rag/` package of pure, single-purpose modules (`query_analyzer`, `terminology`, `translation`); `BalancedRetriever` gains a `sparse_query_transformer` hook so expansion text reaches only the BM25 path (v1 F4 made structurally impossible); the W3 all-paths `query_transformer` stays for translation; the eval CLI gains composable flags and every run commits UTF-8 CSV artifacts.

**Tech Stack:** Python 3.13 + uv, pydantic v2, pytest, Qdrant (local shim in fast tests), googletrans 4.0.2 (`httpx[http2]`), existing fastembed/E5/W3 retrieval modules unchanged.

**Spec:** `docs/superpowers/specs/2026-09-03-week4-query-understanding-design.md`

## Global Constraints

- `source_truth/` is read-only — never modified (§3). `git status --short source_truth/` must stay empty.
- No LLM-generated religious text; translation output is query-side only, never answer content.
- Default retriever stays dense unless a config beats it on graded nDCG@10 (v1 guardrail).
- Bukhari references stay string keys — never integer-parse (`690b`).
- Expansion feeds the sparse path only — never dense.
- Exact detection runs on the original query text, before any transformation.
- Console output ASCII-only (cp1252 console garbles Arabic); all artifacts UTF-8.
- Test commands: `uv run pytest` (fast, offline); `RUN_SLOW=1` gates real-index tests; no network in the fast suite.
- Commit style: `feat(w4): …` / `test(w4): …` / `docs(w4): …` / `chore(w4): …`, one commit per task.
- W3 baseline to beat/compare (committed CSVs `evaluation/results/2026-09-02-w3-baseline-dense-*.csv`): id r@10 0.389 / nDCG 0.251 / MRR 0.272; en 0.333 / 0.279 / 0.215; ar 0.000 all metrics.

---

### Task 1: Exact-module carry-overs — leading-zero refs, ambiguous-alias warning, `Bukit 15` probe

**Files:**
- Modify: `app/retrieval/exact.py:11-21` (regex capture normalization), `app/retrieval/exact.py:30-42` (alias builder logging)
- Modify: `evaluation/reference_queries.json` (append probe)
- Test: `tests/test_exact.py`, `tests/test_reference_queries.py`

**Interfaces:**
- Consumes: existing `ExactDetector.detect(query) -> list[ExactMatch]`, `build_surah_aliases_from_pairs(pairs) -> dict[str, int]`.
- Produces: `QS 02:183`-style queries now resolve to `quran:2:183` (int-normalized, suffix-free Quran numeric paths only); `build_surah_aliases_from_pairs` emits one `logging.warning` listing dropped ambiguous keys. Later tasks (CLI detector-once, A/B runs) depend on unchanged `ExactDetector`/`build_surah_aliases` signatures.

- [ ] **Step 1: Write failing tests**

In `tests/test_exact.py`, add to the imports at top:

```python
import logging
```

Append at the end of the file:

```python
def test_leading_zero_references_canonicalized(tmp_path):
    det = _detector(tmp_path)
    assert _ids(det.detect("QS 02:183")) == ["quran:2:183"]
    assert _ids(det.detect("QS. 02:183")) == ["quran:2:183"]
    assert _ids(det.detect("Surah 02 ayat 083")) == ["quran:2:83"]
    assert _ids(det.detect("Al-Baqarah 083")) == ["quran:2:83"]


def test_ambiguous_alias_build_warns(caplog):
    with caplog.at_level(logging.WARNING, logger="app.retrieval.exact"):
        build_surah_aliases_from_pairs([("Sapi", 2), ("Sapi", 3), ("Sapi", 2)])
    assert any("sapi" in r.message and "dropped" in r.message for r in caplog.records)


def test_ambiguous_name_does_not_resolve(tmp_path):
    resolved = _resolved(tmp_path)
    aliases = build_surah_aliases_from_pairs([("Bukit", 15), ("Bukit", 52), ("Sapi", 2)])
    det = ExactDetector(aliases, build_bukhari_primary(resolved))
    assert det.detect("Bukit 15") == []  # ambiguous: falls through to semantic retrieval
```

Append to `tests/test_reference_queries.py`:

```python
def test_ambiguous_fallthrough_probe_present():
    bukit = [p for p in PROBES if p["query"] == "Bukit 15"]
    assert len(bukit) == 1
    assert bukit[0]["negative"] is True and bukit[0]["expected_source_id"] == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_exact.py -k "leading_zero or ambiguous_alias_build or ambiguous_name" tests/test_reference_queries.py::test_ambiguous_fallthrough_probe_present -v`
Expected: FAIL — `QS 02:183` yields `quran:02:183`; no warning recorded; probe missing.

- [ ] **Step 3: Implement**

In `app/retrieval/exact.py` add at the top (after `import re`):

```python
import logging

logger = logging.getLogger(__name__)
```

Replace the numeric `ExactMatch` construction so the surah/verse are int-normalized (both `_NUMERIC_RE` and `_NUMERIC_AYAT_RE` blocks) and the name path normalizes the verse:

```python
        numeric = [
            ExactMatch(f"quran:{int(s)}:{int(v)}", m.group(0), KIND_QURAN_NUMERIC)
            for m in _NUMERIC_RE.finditer(query)
            for s, v in [m.groups()]
        ]
        numeric += [
            ExactMatch(f"quran:{int(s)}:{int(v)}", m.group(0), KIND_QURAN_NUMERIC)
            for m in _NUMERIC_AYAT_RE.finditer(query)
            for s, v in [m.groups()]
        ]
```

```python
                if surah is not None:
                    matches.append(
                        ExactMatch(f"quran:{surah}:{int(m.group(2))}", m.group(0), KIND_QURAN_NAME)
                    )
```

Replace `build_surah_aliases_from_pairs` with the logging version (same conflict semantics, one warning per build):

```python
def build_surah_aliases_from_pairs(pairs) -> dict[str, int]:
    aliases: dict[str, int | None] = {}
    for name, surah_id in pairs:
        key = _normalize_name(name)
        if key in aliases and aliases[key] != surah_id:
            # Real corpora share translation names across surahs (e.g. the
            # Indonesian "Bukit" covers both 15 Al-Hijr and 52 At-Tur). A name
            # mapping to several surahs is ambiguous and is excluded entirely:
            # exact resolution must never guess between conflicting ids.
            aliases[key] = None
            continue
        aliases.setdefault(key, surah_id)
    dropped = sorted(k for k, v in aliases.items() if v is None)
    if dropped:
        logger.warning("surah aliases dropped (ambiguous, never guessed): %s", dropped)
    return {k: v for k, v in aliases.items() if v is not None}
```

Append the probe to `evaluation/reference_queries.json` (before the closing `]`, with a comma after the R11 line):

```json
  {"id": "R12", "query": "Bukit 15", "expected_source_id": "", "kind": "negative", "negative": true}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_exact.py tests/test_reference_queries.py -v`
Expected: PASS (all, including the pre-existing tests — `Bukhari 690b` suffix safety unaffected because Bukhari refs stay string keys).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/exact.py evaluation/reference_queries.json tests/test_exact.py tests/test_reference_queries.py
git commit -m "feat(w4): leading-zero ref canonicalization + ambiguous-alias warning + Bukit 15 probe"
```

---

### Task 2: base/language carry-overs — `origin` Literal, `ROUTABLE_LANGS` alias, full Arabic regex

**Files:**
- Modify: `app/retrieval/base.py`, `app/retrieval/language.py:3`, `tests/test_golden_set.py:9` (same regex constant)
- Test: `tests/test_language.py`

**Interfaces:**
- Consumes: `LANGS = ("ar", "id", "en")` from `app/indexing/indexer.py:19` (no import cycle — indexer does not import retrieval).
- Produces: `ROUTABLE_LANGS` in `base.py` is now `LANGS` (single source of truth; all existing importers in `dense.py`/`sparse.py`/`balanced.py` keep working unchanged); `RetrievalHit.origin` is typed `Literal["exact","dense","sparse"]`; `detect_language` recognizes Arabic-Extended-A and presentation-form blocks.

- [ ] **Step 1: Write failing tests**

Append to `tests/test_language.py`:

```python
def test_extended_arabic_blocks_detected():
    assert detect_language("\u08A0\u0640 test") == "ar"      # Arabic Extended-A
    assert detect_language("\uFDF2 test") == "ar"            # presentation forms (ligature)
    assert detect_language("\uFE8D\uFE8E test") == "ar"      # presentation forms (isolated forms)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_language.py::test_extended_arabic_blocks_detected -v`
Expected: FAIL — `"id"` returned for U+08A0/U+FDF2 inputs.

- [ ] **Step 3: Implement**

`app/retrieval/base.py` becomes:

```python
from dataclasses import dataclass, field
from typing import Literal

from app.indexing.indexer import LANGS

QURAN_POOL = 15
HADITH_POOL = 20
ROUTABLE_LANGS = LANGS

HitOrigin = Literal["exact", "dense", "sparse"]


@dataclass
class RetrievalHit:
    source_id: str
    score: float
    rank: int
    origin: HitOrigin
    payload: dict = field(default_factory=dict)
```

In `app/retrieval/language.py` replace line 3:

```python
ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
```

In `tests/test_golden_set.py` replace line 9 with the same pattern:

```python
ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_language.py tests/test_golden_set.py tests/test_dense.py tests/test_sparse.py tests/test_balanced.py -v`
Expected: PASS — type alias keeps `dense`/`sparse`/`balanced` tests green (string literals satisfy the Literal).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/base.py app/retrieval/language.py tests/test_golden_set.py tests/test_language.py
git commit -m "refactor(w4): origin Literal, ROUTABLE_LANGS aliases LANGS, full Arabic regex blocks"
```

---

### Task 3: BalancedRetriever — exact self-dedupe + sparse-only expansion hook (Task 4.3)

**Files:**
- Modify: `app/retrieval/balanced.py` (ctor + search)
- Test: `tests/test_balanced.py`

**Interfaces:**
- Consumes: existing `FakePoolRetriever`, `_hit` helpers in `tests/test_balanced.py`; W3 `query_transformer` hook (unchanged).
- Produces (used by Tasks 7 and 9): `BalancedRetriever(..., sparse_query_transformer: Callable[[str], str] | None = None)` — expanded text reaches only `BM25Retriever.search`; dense and exact keep the original query text. Default `None` is byte-identical W3 behavior.

- [ ] **Step 1: Write failing tests**

Append to `tests/test_balanced.py`:

```python
def test_exact_hits_deduped_among_themselves(env):
    client, _ = env

    class DoubleDetector:
        @staticmethod
        def detect(query):
            return [
                type("M", (), {"source_id": "quran:2:183", "kind": "x", "matched_text": "q"})(),
                type("M", (), {"source_id": "quran:2:183", "kind": "x", "matched_text": "q"})(),
            ]

    fake = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=DoubleDetector(), paths=("dense",))
    hits = ret.search("QS 2:183", lang="id")
    assert [h.source_id for h in hits] == ["quran:2:183"]  # single rank-0 hit
    assert hits[0].rank == 0


def test_sparse_transformer_expands_sparse_only(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(
        client, "w3col", dense=dense, sparse=sparse, paths=("dense", "sparse"),
        sparse_query_transformer=lambda q: q + " variants",
    )
    ret.search("wudhu niat", lang="id")
    assert {c["query"] for c in dense.calls} == {"wudhu niat"}
    assert {c["query"] for c in sparse.calls} == {"wudhu niat variants"}


def test_sparse_transformer_default_identity(env):
    client, _ = env
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), sparse=sparse,
                            paths=("dense", "sparse"))
    ret.search("wudhu", lang="id")
    assert {c["query"] for c in sparse.calls} == {"wudhu"}


def test_sparse_transformer_receives_post_transformer_text(env):
    client, _ = env

    def all_paths_transformer(query, lang):
        return "translated text", "en"

    received = []
    ret = BalancedRetriever(
        client, "w3col", dense=FakePoolRetriever({}),
        sparse=FakePoolRetriever({}), paths=("dense", "sparse"),
        query_transformer=all_paths_transformer,
        sparse_query_transformer=lambda q: (received.append(q), q.upper())[1],
    )
    ret.search("wudhu", lang="ar")
    assert received == ["translated text"]  # expansion applies to post-translation text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_balanced.py -k "deduped_among or sparse_transformer" -v`
Expected: FAIL — duplicate exact hits returned; `sparse_query_transformer` is an unexpected keyword argument.

- [ ] **Step 3: Implement**

In `app/retrieval/balanced.py`:

Add the ctor parameter (after `query_transformer`):

```python
        sparse_query_transformer: Optional[Callable[[str], str]] = None,
```

and store it:

```python
        self._sparse_transformer = sparse_query_transformer
```

Replace the exact-hit block in `search()` with a self-deduped build (preserves first-occurrence order):

```python
        exact_hits: dict[str, RetrievalHit] = {}
        if self._exact is not None:
            for match in self._exact.detect(query):
                records = self._client.retrieve(
                    self._collection, ids=[point_id(match.source_id)], with_payload=True
                )
                for record in records:
                    exact_hits.setdefault(
                        match.source_id,
                        RetrievalHit(
                            source_id=match.source_id, score=1.0, rank=0,
                            origin="exact", payload=dict(record.payload),
                        ),
                    )
        hits = list(exact_hits.values())
```

After the W3 transformer block (`text, lang = self._transformer(query, lang) ...`), add:

```python
        sparse_text = self._sparse_transformer(text) if self._sparse_transformer is not None else text
```

and use it in the sparse branch of the pool loop:

```python
            if "sparse" in self._paths:
                sparse_ranked.extend(
                    self._sparse.search(sparse_text, lang=lang, source_filter=pool_filter, limit=pool)
                )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_balanced.py -v`
Expected: PASS (all pre-existing balanced tests too).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/balanced.py tests/test_balanced.py
git commit -m "feat(w4): sparse-only expansion hook + exact self-dedupe in BalancedRetriever"
```

---

### Task 4: Eval CLI close-out — detector built once, pristine fast suite, ar/en smoke

**Files:**
- Modify: `scripts/evaluate_retrieval.py:76-88,113-131` (detector refactor), `pyproject.toml:22-24`, `tests/test_retrieval_real.py` (append)
- Test: `tests/test_evaluate_cli.py`

**Interfaces:**
- Produces (used by Tasks 7 and 9): `build_detector(resolved) -> ExactDetector`; `build_retriever(client, collection, mode, detector, *, sparse_query_transformer=None) -> BalancedRetriever`; `run_probe_eval(client, collection, detector) -> list[dict]`. `main()` builds `resolved`/`detector` once and shares them.
- Produces: pristine fast suite — zero warnings (qdrant version-check suppressed).

- [ ] **Step 1: Refactor the detector lifecycle in `scripts/evaluate_retrieval.py`**

Replace `build_retriever` and `run_probe_eval` with:

```python
def build_detector(resolved) -> ExactDetector:
    return ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))


def build_retriever(
    client: QdrantClient,
    collection: str,
    mode: str,
    detector: ExactDetector,
    *,
    sparse_query_transformer=None,
) -> BalancedRetriever:
    dense = STDense() if "dense" in mode else None
    sparse = FastembedBM25() if "sparse" in mode else None
    return BalancedRetriever(
        client, collection,
        dense=DenseRetriever(client, collection, dense) if dense else None,
        sparse=BM25Retriever(client, collection, sparse) if sparse else None,
        exact=detector,
        paths=tuple(mode.split("+")),
        sparse_query_transformer=sparse_query_transformer,
    )
```

```python
def run_probe_eval(client: QdrantClient, collection: str, detector: ExactDetector) -> list[dict]:
    probes = json.loads(Path("evaluation/reference_queries.json").read_text(encoding="utf-8"))
    from app.indexing.indexer import point_id

    results = []
    for probe in probes:
        matches = {m.source_id for m in detector.detect(probe["query"])}
        resolved_ids = set()
        for sid in matches:
            if client.retrieve(collection, ids=[point_id(sid)], with_payload=False):
                resolved_ids.add(sid)
        positive = not probe["negative"]
        detected = (probe["expected_source_id"] in matches) if positive else bool(matches)
        validated = (probe["expected_source_id"] in resolved_ids) if positive else not resolved_ids
        results.append({**probe, "detected": detected, "validated": validated})
    return results
```

In `main()`, replace the `run_retrieval_eval` / `run_probe_eval` call block with (the full `main` rewrite happens in Task 7 — here only wire the detector through; `run_retrieval_eval` gains a `detector` parameter it forwards to `build_retriever`):

```python
def run_retrieval_eval(
    client: QdrantClient, collection: str, mode: str, top_k: int, detector: ExactDetector
) -> tuple[list[dict], int]:
    questions = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
    retriever = build_retriever(client, collection, mode, detector)
    scored, skipped = _select_scored(questions)
    rows: list[dict] = []
    for q in scored:
        hits = retriever.search(q["question"], lang=q["language"], top_k=top_k)
        rows.append({
            "id": q["id"], "language": q["language"],
            "question": q["question"],
            "retrieved": [h.source_id for h in hits],
            "expected": q["expected"], "grades": q["grades"],
        })
    return rows, skipped
```

```python
    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)
    rows, skipped = run_retrieval_eval(client, args.collection, args.mode, args.top_k, detector)
    probes = run_probe_eval(client, args.collection, detector)
```

- [ ] **Step 2: Add the CLI guard test (failing first)**

Append to `tests/test_evaluate_cli.py`:

```python
def test_build_detector_once_convention():
    # regression guard: probe eval and retrieval share one detector instance
    import inspect
    from scripts import evaluate_retrieval as cli
    src = inspect.getsource(cli.main) + inspect.getsource(cli.run_retrieval_eval)
    assert "build_detector(" in src
    assert src.count("build_surah_aliases(") == 0  # aliases built only inside build_detector
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `uv run pytest tests/test_evaluate_cli.py::test_build_detector_once_convention -v`
Expected: PASS only after Step 1 — if run before Step 1, `build_detector` is absent. (Execute Steps 1-3 together; the test pins the refactor.)

- [ ] **Step 4: Suppress the qdrant version-check warning**

In `pyproject.toml`, extend the pytest section:

```toml
[tool.pytest.ini_options]
pythonpath = ["."]
markers = ["slow: long-running tests gated by RUN_SLOW=1"]
filterwarnings = ["ignore::UserWarning:qdrant_client.qdrant_remote"]
```

Identify the warning's true origin if the filter misses it:

Run: `uv run pytest -W error::UserWarning -x -q`
Expected (if filter wrong): the failing test names the module raising the warning — adjust the module part of the filter to that module.

- [ ] **Step 5: Add ar/en real-index smoke queries**

Append to `tests/test_retrieval_real.py`:

```python
def test_routed_dense_search_en_and_ar_paths(client):
    from app.retrieval.balanced import BalancedRetriever
    from app.retrieval.dense import DenseRetriever
    from app.indexing.embedding import STDense

    retriever = BalancedRetriever(
        client, COLLECTION, dense=DenseRetriever(client, COLLECTION, STDense()),
        paths=("dense",),
    )
    en_hits = retriever.search("How should one perform wudu before prayer?", lang="en", top_k=5)
    assert en_hits and all(h.payload.get("reference") for h in en_hits)
    ar_hits = retriever.search("ما هي فرائض الوضوء؟", lang="ar", top_k=5)
    assert ar_hits and all(h.payload.get("reference") for h in ar_hits)
```

(Slow-gated; verified in Task 10 against the running server.)

- [ ] **Step 6: Run the fast suite and confirm pristine output**

Run: `uv run pytest -q`
Expected: all pass, and the summary shows no warnings (e.g. `1 passed, 128 passed` with no `warnings` section).

- [ ] **Step 7: Commit**

```bash
git add scripts/evaluate_retrieval.py pyproject.toml tests/test_retrieval_real.py tests/test_evaluate_cli.py
git commit -m "chore(w4): detector built once in eval CLI, pristine fast suite, ar/en smoke"
```

---

### Task 5: §16.1 intent & topic classifier (Task 4.1)

**Files:**
- Create: `app/rag/__init__.py` (empty), `app/rag/query_analyzer.py`, `config/topics.json`
- Test: `tests/test_query_analyzer.py`

**Interfaces:**
- Produces (used by Task 7's CLI wiring): `QueryAnalysis(intent: str, topic: str | None, subtopic: None, issue: None, source_preference: list[str] | None)` with `.as_dict() -> dict`; `load_topics(path: Path) -> dict[str, dict]` (loud `ValueError` on bad schema); `classify_query(query: str, topics: dict[str, dict]) -> QueryAnalysis`.

- [ ] **Step 1: Write `config/topics.json`**

```json
{
  "thaharah": {"keywords": ["wudhu", "wudu", "berwudhu", "najis", "bersuci", "thaharah", "الوضوء", "وضوء", "طهارة"], "sources": ["quran", "bukhari"]},
  "salat": {"keywords": ["shalat", "sholat", "salat", "solat", "prayer", "iqamah", "berjamaah", "الصلاة", "صلاة"], "sources": ["quran", "bukhari"]},
  "zakat": {"keywords": ["zakat", "zakah", "sedekah", "alms", "زكاة"], "sources": ["quran", "bukhari"]},
  "sawm": {"keywords": ["puasa", "fasting", "sawm", "shiyam", "ramadhan", "صوم"], "sources": ["quran", "bukhari"]},
  "hajj": {"keywords": ["hajj", "haji", "pilgrimage", "umrah", "حج"], "sources": ["quran", "bukhari"]},
  "aqidah": {"keywords": ["tauhid", "iman", "syirik", "arkan", "rukun", "pillars", "faith", "أركان", "الإسلام"], "sources": ["quran", "bukhari"]},
  "muamalah": {"keywords": ["riba", "usury", "jual beli", "trade", "الربا"], "sources": ["quran", "bukhari"]},
  "akhlak": {"keywords": ["taubat", "tobat", "akhlak", "adab", "repentance", "توبة"], "sources": ["quran", "bukhari"]}
}
```

- [ ] **Step 2: Write the failing tests — create `tests/test_query_analyzer.py`**

```python
import json
from pathlib import Path

import pytest

from app.rag.query_analyzer import QueryAnalysis, classify_query, load_topics

TOPICS = load_topics(Path("config/topics.json"))


def test_topics_shape():
    assert set(TOPICS) == {"thaharah", "salat", "zakat", "sawm", "hajj", "aqidah", "muamalah", "akhlak"}
    for entry in TOPICS.values():
        assert entry["keywords"] and set(entry["sources"]) <= {"quran", "bukhari"}


def test_analysis_matches_pedoman_161_shape():
    analysis = classify_query("Bagaimana cara wudhu yang benar?", TOPICS)
    d = analysis.as_dict()
    assert set(d) == {"intent", "topic", "subtopic", "issue", "source_preference"}


def test_indonesian_keyword_hits_topic():
    analysis = classify_query("Bagaimana hukum shalat ketika musafir?", TOPICS)
    assert analysis.intent == "fiqh_question"
    assert analysis.topic == "salat"
    assert analysis.source_preference == ["quran", "bukhari"]


def test_arabic_keyword_hits_topic():
    assert classify_query("ما هي فرائض الوضوء؟", TOPICS).topic == "thaharah"
    assert classify_query("ما حكم ترك الصلاة؟", TOPICS).topic == "salat"
    assert classify_query("ما هي أركان الإسلام؟", TOPICS).topic == "aqidah"
    assert classify_query("كيف يفرح الله بتوبة عبده؟", TOPICS).topic == "akhlak"


def test_english_keyword_hits_topic():
    analysis = classify_query("What are the five pillars of Islam?", TOPICS)
    assert analysis.topic == "aqidah"


def test_word_boundary_no_false_positive():
    assert classify_query(" embark on a journey", TOPICS).topic is None  # no 'riba' inside other words
    analysis = classify_query("The caravan did trade in goods", TOPICS)
    assert analysis.topic == "muamalah"  # 'trade' matches standalone by word boundary


def test_no_hit_defaults_to_other():
    analysis = classify_query("hello world", TOPICS)
    assert analysis.intent == "other"
    assert analysis.topic is None
    assert analysis.subtopic is None and analysis.issue is None


def test_first_topic_in_file_order_wins():
    # 'wudhu' is listed under thaharah only; ordering matters when keywords overlap.
    assert classify_query("wudhu", TOPICS).topic == "thaharah"


def test_load_topics_rejects_bad_schema(tmp_path):
    bad = tmp_path / "topics.json"
    bad.write_text(json.dumps({"salat": {"keywords": [], "sources": ["quran"]}}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_topics(bad)
    bad2 = tmp_path / "topics2.json"
    bad2.write_text(json.dumps({"salat": {"keywords": ["salat"], "sources": ["bible"]}}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_topics(bad2)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/test_query_analyzer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag'`.

- [ ] **Step 4: Implement — create `app/rag/__init__.py` (empty) and `app/rag/query_analyzer.py`**

```python
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

VALID_SOURCES = ("quran", "bukhari")


@dataclass(frozen=True)
class QueryAnalysis:
    intent: str
    topic: str | None
    subtopic: None = None
    issue: None = None
    source_preference: list[str] | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def load_topics(path: Path) -> dict[str, dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"topics file must be a non-empty object: {path}")
    for topic, entry in data.items():
        keywords = entry.get("keywords") if isinstance(entry, dict) else None
        sources = entry.get("sources") if isinstance(entry, dict) else None
        if not isinstance(keywords, list) or not keywords or not all(
            isinstance(k, str) and k.strip() for k in keywords
        ):
            raise ValueError(f"topic {topic!r}: keywords must be a non-empty list of strings")
        if not isinstance(sources, list) or not all(s in VALID_SOURCES for s in sources):
            raise ValueError(f"topic {topic!r}: sources must be a list drawn from {VALID_SOURCES}")
    return data


def _keyword_hits(query: str, keyword: str) -> bool:
    if ARABIC_RE.search(keyword):
        return keyword in query
    return re.search(rf"\b{re.escape(keyword)}\b", query, re.I) is not None


def classify_query(query: str, topics: dict[str, dict]) -> QueryAnalysis:
    for topic, entry in topics.items():
        for keyword in entry["keywords"]:
            if _keyword_hits(query, keyword):
                return QueryAnalysis(
                    intent="fiqh_question",
                    topic=topic,
                    source_preference=list(entry["sources"]),
                )
    return QueryAnalysis(intent="other", topic=None)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_query_analyzer.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/rag/__init__.py app/rag/query_analyzer.py config/topics.json tests/test_query_analyzer.py
git commit -m "feat(w4): §16.1 rule-based intent & topic classifier with config/topics.json"
```

---

### Task 6: §16.2 terminology normalizer + verified dictionary (Task 4.2)

> **Decision note (2026-09-03, controller-approved amendment):** the literal attestation rule proved unsatisfiable against the real corpus (Uthmani Arabic is fully diacritized; dictionary variants are plain). Per user decision, the attestation test strips Unicode combining marks (Mn, _strip_harakat in tests/test_terminology.py) from the corpus blob before matching - harakat-insensitive attestation. Unattested variants were deleted (wudhlu, blution, saum, sawm, shiyam, du'a, polytheism) and judgement day replaced with day of judgement; the authoritative dictionary state is the committed config/synonyms.json (20 groups, all attested). Known finding: plain-Arabic variants are BM25-inert vs the diacritized index (fastembed tokenization) - measured by the A/B, reported in W4.

**Files:**
- Create: `app/rag/terminology.py`
- Modify: `config/synonyms.json` (extend 14 → 20 groups)
- Test: `tests/test_terminology.py` (includes the corpus-attestation test)

**Interfaces:**
- Consumes: `QuranAdapter(language=lang).iter_documents(path)`, `BukhariAdapter().iter_documents(path)` (test_golden_set.py pattern).
- Produces (used by Task 7): `load_synonyms(path: Path) -> dict[str, list[str]]` (loud `ValueError` on bad schema); `expand_query(query: str, synonyms: dict[str, list[str]]) -> str` (appends deduped variants of matched canonical terms; original wording untouched).

- [ ] **Step 1: Write the failing tests — create `tests/test_terminology.py`**

```python
import json
from pathlib import Path

import pytest

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter
from app.rag.terminology import expand_query, load_synonyms

SYNONYMS = load_synonyms(Path("config/synonyms.json"))


def test_synonyms_shape():
    assert "wudhu" in SYNONYMS and "وضوء" in SYNONYMS["wudhu"]
    for canonical, variants in SYNONYMS.items():
        assert canonical == canonical.strip() and canonical
        assert isinstance(variants, list) and variants
        assert len(variants) == len(set(variants)), f"{canonical}: duplicate variants"


def _corpus_blob() -> str:
    parts: list[str] = []
    for lang in ("id", "en"):
        path = Path(f"source_truth/quran-uthmani-{lang}.json")
        for doc in QuranAdapter(language=lang).iter_documents(path):
            parts.append(doc.arabic)
            parts.append(doc.indonesian or "")
            parts.append(doc.english or "")
    for doc in BukhariAdapter().iter_documents(Path("source_truth/hadist/bukhari")):
        parts.append(doc.arabic)
        parts.append(doc.indonesian or "")
    return "\n".join(parts).lower()


def test_every_variant_is_corpus_attested():
    blob = _corpus_blob()
    for canonical, variants in SYNONYMS.items():
        for variant in variants:
            assert variant.lower() in blob, f"{canonical}: variant not in corpus: {variant}"


def test_expand_appends_variants_of_matched_canonical():
    out = expand_query("Bagaimana hukum wudhu?", {"wudhu": ["wudu", "وضوء"]})
    assert out.startswith("Bagaimana hukum wudhu?")
    assert "wudu" in out and "وضوء" in out


def test_expand_word_boundary_only():
    out = expand_query("embark on the journey", {"riba": ["usury"]})
    assert out == "embark on the journey"


def test_expand_skips_variants_already_in_query():
    out = expand_query("wudhu wudu", {"wudhu": ["wudu", "وضوء"]})
    assert out.count("wudu") == 1


def test_expand_no_match_unchanged():
    assert expand_query("hello world", {"wudhu": ["wudu"]}) == "hello world"


def test_expand_dedupes_across_groups():
    out = expand_query("wudhu puasa", {"wudhu": ["wudu"], "puasa": ["wudu", "صوم"]})
    assert out.count("wudu") == 1


def test_load_synonyms_rejects_bad_schema(tmp_path):
    bad = tmp_path / "s.json"
    bad.write_text(json.dumps({"wudhu": "not-a-list"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_synonyms(bad)
    bad2 = tmp_path / "s2.json"
    bad2.write_text(json.dumps({"wudhu": ["wudu", ""]}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_synonyms(bad2)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_terminology.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.rag.terminology'` (and `load_synonyms` missing for the module-level `SYNONYMS`).

- [ ] **Step 3: Implement — create `app/rag/terminology.py`**

```python
import json
import re
from pathlib import Path


def load_synonyms(path: Path) -> dict[str, list[str]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"synonyms file must be a non-empty object: {path}")
    for canonical, variants in data.items():
        if not isinstance(canonical, str) or not canonical.strip():
            raise ValueError(f"synonym key must be a non-empty string, got {canonical!r}")
        if not isinstance(variants, list) or not all(
            isinstance(v, str) and v.strip() for v in variants
        ):
            raise ValueError(f"synonym {canonical!r}: variants must be a list of non-empty strings")
    return data


def expand_query(query: str, synonyms: dict[str, list[str]]) -> str:
    appended: list[str] = []
    lowered = query.lower()
    for canonical, variants in synonyms.items():
        if re.search(rf"\b{re.escape(canonical)}\b", query, re.I):
            for variant in variants:
                if variant.lower() in lowered or variant in appended:
                    continue
                appended.append(variant)
    return f"{query} {' '.join(appended)}" if appended else query
```

- [ ] **Step 4: Extend `config/synonyms.json` to the verified dictionary**

Write the full new content (14 existing groups kept, 6 new groups added, two existing groups gain one attested variant each):

```json
{
  "wudhu": ["wudu", "wudhlu", "وضوء", "ablution"],
  "shalat": ["salat", "salah", "solat", "صلاة", "prayer"],
  "puasa": ["saum", "sawm", "shiyam", "صوم", "fasting"],
  "zakat": ["zakah", "زكاة"],
  "hajj": ["haji", "حج"],
  "shahada": ["syahadat", "syahadah", "شهادة"],
  "doa": ["dua", "du'a", "دعاء"],
  "nabi": ["prophet", "rasul", "نبي"],
  "malaikat": ["angels", "ملائكة"],
  "surga": ["jannah", "paradise", "جنة"],
  "neraka": ["hell", "jahannam", "جهنم"],
  "kiamat": ["hari akhir", "judgement day", "قيامة"],
  "halal": ["حلال"],
  "haram": ["dilarang", "forbidden", "حرام"],
  "riba": ["usury", "ربا"],
  "najis": ["unclean", "نجس"],
  "taubat": ["repentance", "توبة"],
  "thaharah": ["purification", "طهارة"],
  "syirik": ["polytheism", "شرك"],
  "iman": ["faith", "إيمان"]
}
```

- [ ] **Step 5: Run the attestation test and fix unattested variants**

Run: `uv run pytest tests/test_terminology.py -v`
Expected: if any variant is not corpus-attested, the test names it (`{canonical}: variant not in corpus: {variant}`). For each failure, find an attested alternative with this diagnostic (UTF-8 console):

```powershell
$env:PYTHONIOENCODING='utf-8'; uv run python -c "import sys; sys.path.insert(0, '.'); from tests.test_terminology import _corpus_blob; blob = _corpus_blob(); print([t for t in ['ablution', 'prayer', 'fasting', 'usury', 'unclean', 'repentance', 'purification', 'polytheism', 'faith'] if t.lower() in blob])"
```

Edit `config/synonyms.json` replacing each failing variant with an attested alternative (or deleting the variant if none exists — never keep an unattested entry; the existing 14 v1 groups' variants are pre-existing and may also fail: replace them the same way). Re-run until green.
Expected: PASS.

- [ ] **Step 6: Run the full fast suite**

Run: `uv run pytest -q`
Expected: PASS, no warnings.

- [ ] **Step 7: Commit**

```bash
git add app/rag/terminology.py config/synonyms.json tests/test_terminology.py
git commit -m "feat(w4): §16.2 terminology expander + corpus-verified synonym dictionary (20 groups)"
```

---

### Task 7: Eval CLI flags — lang-source routing A/B, expansion wiring, classifier columns (Tasks 4.4 + 4.5 scaffolding)

**Files:**
- Modify: `scripts/evaluate_retrieval.py` (flags, pure helpers, per-question columns, slug)
- Test: `tests/test_evaluate_cli.py`

**Interfaces:**
- Consumes: Task 3 `sparse_query_transformer` hook; Task 4 `build_detector`/`build_retriever(client, collection, mode, detector, *, sparse_query_transformer=None)`; Task 5 `classify_query`, `load_topics`; Task 6 `load_synonyms`, `expand_query`.
- Produces (used by Task 9): `compose_slug(mode: str, lang_source: str, expansion: str, ar_translate: str) -> str`; `detection_by_language(rows: list[dict]) -> dict[str, float]`; `routing_lang(question: str, golden: str, lang_source: str) -> str`; `run_retrieval_eval(client, collection, mode, top_k, detector, *, lang_source="golden", sparse_query_transformer=None, topics=None) -> tuple[list[dict], int]` — rows carry `detected_lang`, `intent`, `topic`.
- Produces: W4 artifact naming `{date}-w4-{slug}-summary.csv` / `-per-question.csv` / `-exact-ref.csv`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_evaluate_cli.py`:

```python
def test_compose_slug_combinations():
    from scripts.evaluate_retrieval import compose_slug
    assert compose_slug("dense", "golden", "none", "none") == "dense"
    assert compose_slug("dense", "detected", "none", "none") == "dense-detected"
    assert compose_slug("dense+sparse", "golden", "sparse", "none") == "dense-sparse-expanded"
    assert compose_slug("sparse", "golden", "sparse", "none") == "sparse-expanded"
    assert compose_slug("dense", "golden", "none", "id") == "dense-ar-id"
    assert compose_slug("dense", "detected", "sparse", "en") == "dense-detected-expanded-ar-en"


def test_routing_lang_modes():
    from scripts.evaluate_retrieval import routing_lang
    assert routing_lang("What are the five pillars of Islam?", "en", "golden") == "en"
    assert routing_lang("What are the five pillars of Islam?", "id", "detected") == "en"
    assert routing_lang("ما هي فرائض الوضوء؟", "ar", "detected") == "ar"


def test_detection_by_language():
    from scripts.evaluate_retrieval import detection_by_language
    rows = [
        {"language": "id", "detected_lang": "id"},
        {"language": "id", "detected_lang": "id"},
        {"language": "en", "detected_lang": "id"},
    ]
    assert detection_by_language(rows) == {"en": 0.0, "id": 1.0}


def test_main_rejects_expansion_without_sparse_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--expansion", "sparse", "--mode", "dense"])
    assert exc.value.code == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_evaluate_cli.py -k "compose_slug or routing_lang or detection_by_language or expansion_without" -v`
Expected: FAIL — `ImportError: cannot import name 'compose_slug'`.

- [ ] **Step 3: Implement the pure helpers**

Add to `scripts/evaluate_retrieval.py` (near the top, after `MODES`):

```python
LANG_SOURCES = ("golden", "detected")
EXPANSIONS = ("none", "sparse")
AR_TRANSLATE = ("none", "id", "en")
DEFAULT_TOPICS = "config/topics.json"
DEFAULT_SYNONYMS = "config/synonyms.json"


def compose_slug(mode: str, lang_source: str, expansion: str, ar_translate: str) -> str:
    parts = [mode.replace("+", "-")]
    if lang_source == "detected":
        parts.append("detected")
    if expansion == "sparse":
        parts.append("expanded")
    if ar_translate != "none":
        parts.append(f"ar-{ar_translate}")
    return "-".join(parts)


def routing_lang(question: str, golden: str, lang_source: str) -> str:
    from app.retrieval.language import detect_language
    return detect_language(question) if lang_source == "detected" else golden


def detection_by_language(rows: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for lang in sorted({r["language"] for r in rows}):
        subset = [r for r in rows if r["language"] == lang]
        out[lang] = sum(1 for r in subset if r["detected_lang"] == r["language"]) / len(subset)
    return out
```

- [ ] **Step 4: Implement the flag plumbing in `run_retrieval_eval` and `main`**

Replace `run_retrieval_eval` (from Task 4) with:

```python
def run_retrieval_eval(
    client: QdrantClient,
    collection: str,
    mode: str,
    top_k: int,
    detector: ExactDetector,
    *,
    lang_source: str = "golden",
    sparse_query_transformer=None,
    topics: dict | None = None,
) -> tuple[list[dict], int]:
    from app.rag.query_analyzer import classify_query
    from app.retrieval.language import detect_language

    questions = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
    retriever = build_retriever(
        client, collection, mode, detector,
        sparse_query_transformer=sparse_query_transformer,
    )
    scored, skipped = _select_scored(questions)
    rows: list[dict] = []
    for q in scored:
        detected = detect_language(q["question"])
        analysis = classify_query(q["question"], topics) if topics else None
        hits = retriever.search(
            q["question"], lang=routing_lang(q["question"], q["language"], lang_source), top_k=top_k
        )
        rows.append({
            "id": q["id"], "language": q["language"], "detected_lang": detected,
            "intent": analysis.intent if analysis else "", "topic": analysis.topic if analysis else "",
            "question": q["question"],
            "retrieved": [h.source_id for h in hits],
            "expected": q["expected"], "grades": q["grades"],
        })
    return rows, skipped
```

In `main()`: add the arguments after `--top-k`:

```python
    parser.add_argument("--lang-source", choices=LANG_SOURCES, default="golden")
    parser.add_argument("--expansion", choices=EXPANSIONS, default="none")
    parser.add_argument("--ar-translate", choices=AR_TRANSLATE, default="none")
```

add the guard right after `args = parser.parse_args(argv)`:

```python
    if args.expansion == "sparse" and "sparse" not in args.mode:
        parser.error("--expansion sparse requires --mode to include sparse")
```

extend the detector block from Task 4 with the transformer wiring:

```python
    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)
    sparse_query_transformer = None
    if args.expansion == "sparse":
        from functools import partial

        from app.rag.terminology import expand_query, load_synonyms

        synonyms = load_synonyms(Path(DEFAULT_SYNONYMS))
        sparse_query_transformer = partial(expand_query, synonyms=synonyms)
    from app.rag.query_analyzer import load_topics

    topics = load_topics(Path(DEFAULT_TOPICS))  # classifier columns recorded in every run
    rows, skipped = run_retrieval_eval(
        client, args.collection, args.mode, args.top_k, detector,
        lang_source=args.lang_source,
        sparse_query_transformer=sparse_query_transformer,
        topics=topics,
    )
    probes = run_probe_eval(client, args.collection, detector)
```

replace the slug line:

```python
    tag = date.today().isoformat()
    slug = compose_slug(args.mode, args.lang_source, args.expansion, args.ar_translate)
```

and update all three artifact filenames to the W4 pattern — `f"{tag}-w4-{slug}-summary.csv"`, `f"{tag}-w4-{slug}-per-question.csv"`, `f"{tag}-w4-{slug}-exact-ref.csv"` (the exact-ref block is otherwise unchanged). Update the per-question CSV row dict + fieldnames to carry the new columns:

```python
        ["id", "language", "detected_lang", "intent", "topic", "retrieved", "expected", *names],
        [
            {"id": r["id"], "language": r["language"], "detected_lang": r["detected_lang"],
             "intent": r["intent"], "topic": r["topic"],
             "retrieved": " ".join(r["retrieved"]), "expected": " ".join(r["expected"]),
             **_score_row(r["retrieved"], r["expected"], r["grades"], args.top_k)}
            for r in rows
        ],
```

replace the parser description with `"Week 4 query-understanding evaluation (§16, §27)"` and append the detection-accuracy console lines after the per-language loop:

```python
    if args.lang_source == "detected":
        for lang, acc in detection_by_language(rows).items():
            print(f"[eval] detection-accuracy {lang}: {acc:.3f}")
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_evaluate_cli.py -v`
Expected: PASS (existing CLI tests included — `--help` still exits 0; unknown mode still exit 2).

- [ ] **Step 6: Run the full fast suite**

Run: `uv run pytest -q`
Expected: PASS, no warnings.

- [ ] **Step 7: Commit**

```bash
git add scripts/evaluate_retrieval.py tests/test_evaluate_cli.py
git commit -m "feat(w4): eval CLI lang-source/expansion flags, classifier columns, w4 slug naming"
```

---

### Task 8: py-googletrans translation module (mentor experiment core)

**Files:**
- Modify: `pyproject.toml` (dependency), run `uv add googletrans`
- Create: `app/rag/translation.py`
- Test: `tests/test_translation.py`

**Interfaces:**
- Produces (used by Task 9): `TranslationError(Exception)`; `translate_batch(texts: list[str], dest: str, *, service_url: str | None = "translate.googleapis.com", translator=None) -> dict[str, str]` (bulk, one async session, `src="ar"` explicit; wraps failures in `TranslationError`; `translator` parameter injects a test double); `GoogleTranslateTransformer(cache: dict[str, str], dest: str)` — sync callable `(text, lang) -> (text, lang)`; non-ar passthrough; ar cache miss → `TranslationError`.
- Dependency contract: `googletrans==4.0.2` (sole dep `httpx[http2]>=0.27.2`), imported lazily inside the module so the fast suite never imports it.

- [ ] **Step 1: Add the dependency**

Run: `uv add googletrans`
Expected: lock updated; `pyproject.toml` gains `"googletrans>=4.0.2"`.

- [ ] **Step 2: Write the failing tests — create `tests/test_translation.py`**

```python
import pytest

from app.rag.translation import GoogleTranslateTransformer, TranslationError, translate_batch


class FakeResult:
    def __init__(self, origin: str, text: str):
        self.origin = origin
        self.text = text


class FakeTranslator:
    """Async-context-manager double mirroring googletrans 4.x: __aenter__ lifecycle,
    await translate(texts, src=..., dest=...) -> list of results (or single result)."""

    def __init__(self, results: list[FakeResult], fail: bool = False):
        self._results = results
        self._fail = fail
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def translate(self, texts, src=None, dest=None):
        self.calls.append({"texts": list(texts), "src": src, "dest": dest})
        if self._fail:
            raise RuntimeError("HTTP 5xx: banned")
        if isinstance(texts, str):
            return next(r for r in self._results if r.origin == texts)
        return [r for r in self._results if r.origin in texts]


AR_QUERY = "ما هي فرائض الوضوء؟"


def test_translate_batch_bulk_and_src_explicit():
    fake = FakeTranslator([FakeResult(AR_QUERY, "What are the obligations of wudu?")])
    out = translate_batch([AR_QUERY], "en", service_url=None, translator=fake)
    assert out == {AR_QUERY: "What are the obligations of wudu?"}
    assert fake.calls[0]["src"] == "ar" and fake.calls[0]["dest"] == "en"


def test_translate_batch_empty_is_noop():
    assert translate_batch([], "en", service_url=None, translator=FakeTranslator([])) == {}


def test_translate_batch_wraps_failures():
    fake = FakeTranslator([], fail=True)
    with pytest.raises(TranslationError, match="banned"):
        translate_batch([AR_QUERY], "en", service_url=None, translator=fake)


def test_transformer_non_ar_passthrough():
    t = GoogleTranslateTransformer({}, "id")
    assert t("Bagaimana cara wudhu?", "id") == ("Bagaimana cara wudhu?", "id")


def test_transformer_ar_uses_cache_and_returns_dest():
    t = GoogleTranslateTransformer({AR_QUERY: "Apa saja kewajiban wudhu?"}, "id")
    assert t(AR_QUERY, "ar") == ("Apa saja kewajiban wudhu?", "id")


def test_transformer_ar_cache_miss_raises():
    t = GoogleTranslateTransformer({}, "id")
    with pytest.raises(TranslationError, match="no cached translation"):
        t(AR_QUERY, "ar")
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/test_translation.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.rag.translation'`.

- [ ] **Step 4: Implement — create `app/rag/translation.py`**

```python
import asyncio

_SERVICE_URL = "translate.googleapis.com"


class TranslationError(Exception):
    pass


def _default_translator(service_url: str | None):
    from googletrans import Translator

    return Translator(service_urls=[service_url]) if service_url else Translator()


async def _translate_all(texts: list[str], dest: str, translator) -> dict[str, str]:
    async with translator as t:
        results = await t.translate(texts, src="ar", dest=dest)
    return {r.origin: r.text for r in results}


def translate_batch(
    texts: list[str],
    dest: str,
    *,
    service_url: str | None = _SERVICE_URL,
    translator=None,
) -> dict[str, str]:
    if not texts:
        return {}
    tr = translator if translator is not None else _default_translator(service_url)
    try:
        return asyncio.run(_translate_all(texts, dest, tr))
    except Exception as exc:
        raise TranslationError(f"googletrans translation failed: {exc}") from exc


class GoogleTranslateTransformer:
    """Sync query_transformer: ar queries are replaced by their pre-translated text."""

    def __init__(self, cache: dict[str, str], dest: str):
        self._cache = dict(cache)
        self._dest = dest

    def __call__(self, text: str, lang: str) -> tuple[str, str]:
        if lang != "ar":
            return text, lang
        if text not in self._cache:
            raise TranslationError(f"no cached translation for query: {text[:80]!r}")
        return self._cache[text], self._dest
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_translation.py -v`
Expected: PASS (no network — the fake double is injected).

- [ ] **Step 6: Commit**

```bash
git add app/rag/translation.py tests/test_translation.py pyproject.toml uv.lock
git commit -m "feat(w4): py-googletrans adapter — bulk translate_batch + cached sync transformer"
```

---

### Task 9: Eval CLI `--ar-translate` — cache JSON artifact + transformer wiring (Task 4.5 ar runs)

**Files:**
- Modify: `scripts/evaluate_retrieval.py` (translation wiring + artifact)
- Test: `tests/test_evaluate_cli.py`

**Interfaces:**
- Consumes: Task 8 `translate_batch`, `GoogleTranslateTransformer`; Task 7 `run_retrieval_eval(..., lang_source=...)`.
- Produces: `collect_ar_texts(rows: list[dict]) -> list[str]` (queries whose routing language is ar); `--ar-translate {none,id,en}` runs translate the ar queries in one bulk call, wire the transformer as `query_transformer`, and commit `evaluation/results/{date}-w4-ar-translations-{dest}.json` with `src`/`dest` provenance.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_evaluate_cli.py`:

```python
def test_collect_ar_texts_by_lang_source():
    from scripts.evaluate_retrieval import collect_ar_texts
    questions = [
        {"question": "ما هي فرائض الوضوء؟", "language": "ar"},
        {"question": "Bagaimana cara wudhu?", "language": "id"},
        {"question": "What are the five pillars of Islam?", "language": "en"},
    ]
    golden = collect_ar_texts(questions, "golden")
    assert golden == ["ما هي فرائض الوضوء؟"]
    detected = collect_ar_texts(questions, "detected")
    assert "What are the five pillars of Islam?" not in detected
    assert golden[0] in detected  # ar detected by script regardless of mode


def test_main_rejects_bad_ar_translate(monkeypatch):
    with pytest.raises(SystemExit) as exc:
        main(["--ar-translate", "fr"])
    assert exc.value.code == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_evaluate_cli.py -k "collect_ar_texts or bad_ar_translate" -v`
Expected: FAIL — `ImportError: cannot import name 'collect_ar_texts'` (the `--ar-translate fr` case already exits 2 via choices; it pins the contract).

- [ ] **Step 3: Implement**

Add the helper to `scripts/evaluate_retrieval.py`:

```python
def collect_ar_texts(questions: list[dict], lang_source: str) -> list[str]:
    from app.retrieval.language import detect_language

    texts: list[str] = []
    for q in questions:
        lang = routing_lang(q["question"], q["language"], lang_source)
        if lang == "ar" and q["question"] not in texts:
            texts.append(q["question"])
    return texts
```

In `main()`, extend the Task 7 wiring between `detector = build_detector(resolved)` and the `run_retrieval_eval` call:

```python
    query_transformer = None
    if args.ar_translate != "none":
        from app.rag.translation import GoogleTranslateTransformer, TranslationError, translate_batch

        questions_all = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
        ar_texts = collect_ar_texts(_select_scored(questions_all)[0], args.lang_source)
        try:
            translations = translate_batch(ar_texts, args.ar_translate)
        except TranslationError as exc:
            print(f"[eval] ERROR: {exc}")
            return 1
        cache_path = Path(args.out_dir) / f"{date.today().isoformat()}-w4-ar-translations-{args.ar_translate}.json"
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps(
                {q: {"text": t, "src": "ar", "dest": args.ar_translate} for q, t in translations.items()},
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )
        print(f"[eval] ar-translations: wrote {len(translations)} entries -> {cache_path}")
        query_transformer = GoogleTranslateTransformer(translations, args.ar_translate)
```

Extend the two Task 4/7 signatures to carry the all-paths transformer (replace the shown lines with these exact versions):

```python
def build_retriever(
    client: QdrantClient,
    collection: str,
    mode: str,
    detector: ExactDetector,
    *,
    sparse_query_transformer=None,
    query_transformer=None,
) -> BalancedRetriever:
    dense = STDense() if "dense" in mode else None
    sparse = FastembedBM25() if "sparse" in mode else None
    return BalancedRetriever(
        client, collection,
        dense=DenseRetriever(client, collection, dense) if dense else None,
        sparse=BM25Retriever(client, collection, sparse) if sparse else None,
        exact=detector,
        paths=tuple(mode.split("+")),
        sparse_query_transformer=sparse_query_transformer,
        query_transformer=query_transformer,
    )
```

```python
def run_retrieval_eval(
    client: QdrantClient,
    collection: str,
    mode: str,
    top_k: int,
    detector: ExactDetector,
    *,
    lang_source: str = "golden",
    sparse_query_transformer=None,
    query_transformer=None,
    topics: dict | None = None,
) -> tuple[list[dict], int]:
```

with the retriever construction inside it becoming:

```python
    retriever = build_retriever(
        client, collection, mode, detector,
        sparse_query_transformer=sparse_query_transformer,
        query_transformer=query_transformer,
    )
```

and the `main()` call site passing `query_transformer=query_transformer` alongside the existing Task 7 keyword arguments. The `TranslationError` path exits 1 with the cause printed — no silent fallback (a failed ar run must never be mistaken for a measured result).

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_evaluate_cli.py -v`
Expected: PASS.

- [ ] **Step 5: Run the full fast suite**

Run: `uv run pytest -q`
Expected: PASS, no warnings, no network.

- [ ] **Step 6: Commit**

```bash
git add scripts/evaluate_retrieval.py tests/test_evaluate_cli.py
git commit -m "feat(w4): --ar-translate wiring with committed MT cache artifacts"
```

---

### Task 10: A/B runs, real-index smoke, artifacts, report, plan close-out (Task 4.5 + verification)

**Files:**
- Create: `evaluation/results/2026-09-03-w4-*-summary.csv`, `-per-question.csv`, `-exact-ref.csv` (7 runs), `2026-09-03-w4-ar-translations-{id,en}.json`
- Create: `docs/superpowers/reports/2026-09-03-week4-query-understanding-report.md`
- Modify: `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (W4 checkboxes)

**Interfaces:**
- Consumes: all prior tasks; Qdrant server at `http://localhost:6333` with collection `islamic-sources-v2`; network access for the two `--ar-translate` runs.

- [ ] **Step 1: Real-index smoke**

Run: `$env:RUN_SLOW='1'; uv run pytest tests/test_retrieval_real.py -v`
Expected: PASS — exact detection, id/en/ar dense routing (Task 4 smoke queries included) against the real server.

- [ ] **Step 2: Run the 7-run A/B matrix** (each must exit 0; console summaries are ASCII)

```powershell
uv run python scripts/evaluate_retrieval.py --lang-source detected                      # dense-detected
uv run python scripts/evaluate_retrieval.py --mode sparse                               # sparse
uv run python scripts/evaluate_retrieval.py --mode dense+sparse                         # dense-sparse
uv run python scripts/evaluate_retrieval.py --mode sparse --expansion sparse            # sparse-expanded
uv run python scripts/evaluate_retrieval.py --mode dense+sparse --expansion sparse      # dense-sparse-expanded
uv run python scripts/evaluate_retrieval.py --ar-translate id                           # dense-ar-id
uv run python scripts/evaluate_retrieval.py --ar-translate en                           # dense-ar-en
```

Expected: 21 CSVs + 2 translation-cache JSONs under `evaluation/results/`. For the ar runs: id/en rows match the W3 baseline (passthrough sanity check); ar rows change. Record the per-language console summaries verbatim.

- [ ] **Step 3: Verify integrity**

Run: `git status --short source_truth/` (must be empty) and `uv run pytest -q` (fast suite green).

- [ ] **Step 4: Write the report**

Create `docs/superpowers/reports/2026-09-03-week4-query-understanding-report.md` following the W3 report structure: What we did (commit list), Results (fast/slow suite, the comparison table below filled from the committed summary CSVs, detection accuracy per language, ar translation verdict vs the 0.000 baseline), Findings (including whether any config beats dense on graded nDCG@10 — guardrail), Decisions (carry-over resolutions, synonym fixes from Task 6's attestation loop), Next: Week 5. Required comparison table skeleton (fill all cells from the CSVs, 3 decimals):

```markdown
| run                | id r@10 | id nDCG@10 | en r@10 | en nDCG@10 | ar r@10 | ar nDCG@10 |
|--------------------|---------|------------|---------|------------|---------|------------|
| w3 baseline (dense)|         |            |         |            | 0.000   | 0.000      |
| dense-detected     |         |            |         |            |         |            |
| sparse             |         |            |         |            |         |            |
| dense-sparse       |         |            |         |            |         |            |
| sparse-expanded    |         |            |         |            |         |            |
| dense-sparse-expanded |      |            |         |            |         |            |
| dense-ar-id        |         |            |         |            |         |            |
| dense-ar-en        |         |            |         |            |         |            |
```

- [ ] **Step 5: Tick the 8-week plan checkboxes**

In `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md`, mark Tasks 4.1–4.5 `- [x]`, appending any task-level deviations as decision notes (same style as W2/W3 entries).

- [ ] **Step 6: Commit**

```bash
git add evaluation/results/ docs/superpowers/reports/2026-09-03-week4-query-understanding-report.md docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md
git commit -m "docs(w4): 7-run A/B artifacts, MT caches, week 4 report + plan checkboxes"
```

---

## Task dependency graph

```
Task 1 (exact carry-overs) ──┐
Task 2 (base/language) ──────┼──> Task 3 (balanced hook) ──> Task 7 (CLI flags) ──> Task 9 (ar-translate) ──> Task 10 (A/B + report)
Task 4 (CLI close-out) ──────┘
Task 5 (classifier) ─────────────> Task 7
Task 6 (terminology) ────────────> Task 7
Task 8 (translation module) ─────> Task 9
```

Tasks 1, 2, 4, 5, 6, 8 are independent of each other and could run in parallel; 3 → 7 → 9 → 10 are strictly sequential.
