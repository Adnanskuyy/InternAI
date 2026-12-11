# InternAI — Islamic RAG over Quran, Hadith, and Kitab Sources

Hybrid retrieval (dense + sparse + exact) with evidence-traceable
answers: every retrieved passage carries a locator back to its raw
source file, so an answer can always be audited against the texts
it came from.

**Status:** branch `v2-rebuild` · Week 6 (reranking & evidence)
complete · Week 7 (answer & verification) is next.

## What it does

- Indexes Islamic sources (Quran, Hadith, and kitab works) into
  Qdrant with both dense and sparse representations.
- Retrieves with a source-balanced hybrid path: dense E5 embeddings,
  sparse BM25, exact-reference lookup, and synonym expansion,
  fused with Reciprocal Rank Fusion (RRF, `rrf_k=60`).
- Offers an opt-in cross-encoder reranker
  (`BAAI/bge-reranker-base`, lazily loaded) behind a retriever
  wrapper; measured in Week 6 and **not** adopted as the global
  default (see results below).
- Wraps every hit in an **Evidence Object**: `build_evidences()`
  in `app/rag/evidence.py` assigns `EV-001…` IDs and always
  carries a non-empty `raw_locator.file` traceable to the raw
  source files (dict and list payload shapes). Wired into
  `ConversationPipeline.ask()` as `TurnResult.evidences`.
- Ships evaluation CLIs that reproduce the Week 6 four-way
  retrieval matrix (dense / sparse / RRF / RRF+rerank) per language.

## How it works

```
user query
  -> context resolver / rewriter / conversation state
  -> three retrieval paths over Qdrant (collection islamic-sources-v3-kitab)
       dense: multilingual E5 embeddings (fastembed)
       sparse: BM25 (fastembed) + exact-reference + synonym expansion
       (exact/synonym lookup resolves references like "QS 2:183")
  -> RRF fusion (BalancedRetriever, fusion="rrf" default, rrf_k=60;
     legacy interleave kept for compatibility)
  -> optional rerank (CrossEncoderReranker + RerankedRetriever, opt-in)
  -> Evidence Objects (build_evidences -> EV-001…, raw_locator.file)
  -> ConversationPipeline.ask() -> TurnResult.evidences
```

## Week 6 results — four-way retrieval matrix

Collection `islamic-sources-v3-kitab`, 38 graded questions
(21 id, 7 en, 10 ar; 3 refusal/out-of-scope questions skipped to
Week 7). A = dense, B = sparse, C = dense+sparse RRF,
D = C + rerank (`BAAI/bge-reranker-base`).

### nDCG@10

| Lang | A dense | B sparse | C RRF | D RRF+rerank |
|------|---------|----------|-------|--------------|
| id   | 0.247   | 0.173    | 0.227 | 0.204        |
| en   | 0.263   | 0.030    | 0.150 | 0.382        |
| ar   | 0.016   | 0.000    | 0.016 | 0.021        |

### Recall@10 and MRR@10 (A vs D)

| Lang | Recall@10 A | Recall@10 D |
|------|-------------|-------------|
| id   | 0.371       | 0.303       |
| en   | 0.255       | 0.378       |
| ar   | 0.000       | 0.000       |

MRR@10 (en): A 0.306 / D 0.464.

Guardrail probes: exact-reference detection 1.000 and validated
1.000 on all four runs.

**Guardrail verdict:** C (RRF) ≤ A (dense) on every language, and
D (RRF+rerank) beats A only on en but loses on id, so rerank is
not adopted as the global default and dense stays the default;
per-language routing (en → rerank) is a candidate but out of scope
pending approval.

Because the guardrail precondition (beat dense / pure RRF) was not
met, fusion tuning was skipped with a documented reason — no tuned
fusion was attempted (Week 6 report §4).

## Honest caveats

- **Arabic is near-zero this week:** ar recall@10 = 0.000 in all
  four modes (nDCG@10 ≤ 0.021). Arabic questions likely need
  query-side Arabic handling; out of scope for Week 6.
- **Sparse is dramatically weak on English** (nDCG@10 0.030) and
  drags the RRF blend below dense on en/id — the main reason
  C < A.
- **Kitab dilution persists:** kitab passages still crowd the
  dense top-10; fusion and reranking did not lift this in Week 6.
- Near-duplicate graded rows in the v2 corpus still affect
  exact-match metrics (carried over from Week 5).

## Repository layout

- `app/` — application code: `rag/` (retrieval, evidence),
  `retrieval/`, `context/`, `api/`, `indexing/`, `models/`,
  `adapters/`
- `scripts/` — `build_index.py` (build the Qdrant index),
  `evaluate_retrieval.py` (retrieval eval; `--fusion` and
  `--rerank` flags reproduce the Week 6 matrix),
  `evaluate_conversations.py`, `validate_sources.py`
- `evaluation/` — golden question set and results, including
  `evaluation/results/v2/week6/` (12 committed CSVs)
- `config/` — configuration
- `docs/superpowers/reports/` — weekly reports; the source of
  every number above is
  `docs/superpowers/reports/2026-09-14-v2-week6-reranking-evidence-report.md`

## Stack

Python >= 3.12, uv-managed. FastAPI + Uvicorn, Pydantic, OpenAI
client; fastembed 0.8.0 (BM25 sparse + multilingual-e5 dense),
qdrant-client, sentence-transformers, torch (cu128 index).

## Running the tests

As reported at Week 6 report time:

```
uv run pytest -m "not slow" -q
```

Reported result (Week 6 report §9): 282 passed, 12 deselected.
Slow tests are gated behind `RUN_SLOW=1`.

## Seeing it in action

There is no interactive ask-CLI on this branch yet. The honest
demo is the evaluation walkthrough: run
`scripts/evaluate_retrieval.py` with `--fusion` / `--rerank` flags
to reproduce the matrix above, and read the Week 6 report for the
evidence spot-check showing every evidence object tracing back to
its raw file.

## Further reading

- `docs/superpowers/reports/2026-09-14-v2-week6-reranking-evidence-report.md`
  — Week 6 reranking & evidence report (metrics, guardrail
  verdict, evidence confirmation)
- `evaluation/results/v2/week6/` — the summary, per-question, and
  exact-reference CSVs behind the tables above
