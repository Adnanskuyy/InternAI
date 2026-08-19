# Week 6 Design: Cross-Encoder Reranker + Graded Golden Set

**Date:** 2026-08-19
**Status:** Approved (in conversation)

## Goal

Rerank fused hybrid candidates with a multilingual cross-encoder (`BAAI/bge-reranker-base`), and measure the improvement honestly using a graded-relevance golden set and nDCG metrics.

## Problem Statement

Weeks 1-5 are complete on `main` (150 fast tests passing). Two structural retrieval problems remain:

- **F2 (near-dup crowding):** near-duplicate hadith clusters crowd golden rows out of top-10.
- **F5 (hybrid underperformance):** BM25+RRF hybrid (recall@10 0.253) underperforms dense-only (recall@10 0.273).
- **F1 (binary golden set):** the binary relevant/not judgment understates topical relevance; reranker gains would be masked.
- **F3 (Arabic 0/4):** Arabic queries retrieve nothing in all modes.

Week 6 (pedoman §17/W6, V2 roadmap items #1 and #2) attacks F1, F2, F5.

## Scope

- Cross-encoder reranking of fused hybrid candidates at top-50 scale, CPU-viable, GPU-accelerated when available (RTX 4050).
- Graded-relevance golden set (grades 3/2/1/0) with nDCG@5/nDCG@10 metrics.
- 3-way A/B/C evaluation: dense vs hybrid vs hybrid+rerank.
- Reranker is a composable stage, NOT wired into the week 5 conversation pipeline (deferred to week 7).

## Out of Scope

- Arabic retrieval fix (F3) — measured and analyzed, but no dedicated Arabic handling this week.
- Dictionary/expansion degradation fix (F4).
- Conversation pipeline integration of reranking.
- Any LLM generation of religious text — deterministic retrieval only.

## Architecture

### Component 1: `app/retrieval/reranker.py`

- `Reranker` protocol mirroring the existing `Embedder` protocol pattern in `app/indexing/embedding.py`.
- Signature: `rerank(query: str, hits: list[RetrievalHit], *, top_k: int) -> list[RetrievalHit]`.
- `CrossEncoderReranker` implementation using `sentence_transformers.CrossEncoder("BAAI/bge-reranker-base")`.
  - `sentence-transformers>=3.0` already in dependencies.
  - Model loads lazily on first call (first call downloads to HuggingFace cache).
  - Scores `(query, text)` pairs where `text` is the first available of `indonesian`, `english`, then `arabic` (fallback chain matching the current eval report default; Indonesian translation is the primary surface).
  - Reorders hits, reassigns `rank` (contiguous 1..n) and `score` (raw model score).
  - Deterministic: same model + inputs produce same order.
  - Device auto-selected (GPU if available, else CPU).

### Component 2: `RerankedRetriever` wrapper

- New wrapper composing over any base retriever exposing `search(query, *, top_k)`.
- `RerankedRetriever(base, reranker, *, candidate_k: int = 50)`:
  - Fetches `candidate_k` (default 50) from base retriever.
  - Reranks with the `Reranker`, truncates to requested `top_k`.
  - When `reranker is None`, passes through base results unchanged (enables the 3-way A/B without code duplication).

### Component 3: Graded golden set

- `evaluation/questions.json` gains an optional `grades` field per question: `{"source_id": grade}`.
- Grade tiers:
  - `3` = exact/definitive answer (definitive verdict for the question)
  - `2` = highly relevant (directly answers the question)
  - `1` = topically related (same topic, partial support)
  - `0` = irrelevant (not listed — implicit)
- Existing `expected` lists are kept for backward compatibility and map to grade-3 entries.
- Draft grades proposed by analysis of source truth + retrieval results, reviewed and approved by the user before commit (`evaluation/grades-proposal.md`).

### Component 4: Metrics

- `ndcg_at_k(ranked: list[str], grades: dict[str, int], k: int) -> float` added to `app/retrieval/metrics.py`.
- Graded gains (3/2/1), standard DCG with `log2(rank + 1)` discount, IDCG from ideal ordering.
- Empty grades → 0.0. Missing docs → gain 0.

### Component 5: Eval CLI

- `scripts/evaluate_retrieval.py` extended:
  - New `--rerank` mode producing a third run: hybrid+rerank.
  - Summary table gains nDCG@5 and nDCG@10 columns.
  - Per-language (id/en/ar) sub-summaries for recall@10, MRR@5, nDCG@10.
  - Markdown report and CSV output extended accordingly.
  - Real-model runs happen via manual invocation (Qdrant must be up; model downloads on first run).

## Data Flow

1. Query arrives at `RerankedRetriever`.
2. Base retriever (`HybridRetriever` with RRF) returns top-50 fused candidates.
3. `CrossEncoderReranker` scores each `(query, text)` pair.
4. Hits reordered by descending score; ranks reassigned 1..n; truncated to `top_k` (10).
5. Evaluation: nDCG@k / recall@k / MRR@k computed against graded golden set per mode (dense, hybrid, hybrid+rerank).

## Error Handling

- Model load failure (no network / corrupt cache): raise informative error mentioning `HF_HOME`/cache and retry.
- Empty candidate list → empty result (no-op).
- Missing grades for a question → nDCG treated as 0.0 for that question; warning printed during eval.
- Qdrant unreachable: existing CLI error path already handles this.

## Testing

- Unit tests with a fake `Reranker` (deterministic reorder) — no model download, no network, fast.
- `RerankedRetriever` tests: fetch-50→rerank→top-10; passthrough with `reranker=None`; contiguous ranks; empty input.
- `ndcg_at_k` tests: perfect ranking → 1.0; known partial ordering → exact value; empty grades → 0.0.
- Real-model runs gated behind the existing `slow` marker / `RUN_SLOW=1` convention (manual invocation; not part of the 150 fast tests).

## Success Criteria

- Hybrid+rerank nDCG@10 and recall@10 ≥ dense baseline (F5 resolved: reranked hybrid finally beats dense).
- Near-dup crowding measurably reduced: golden docs displaced from top-10 re-enter in reranked runs (F2).
- Arabic questions show improvement or a clear verdict in the report (F3 measured).
- All 150 existing fast tests remain green.

## Deliverables

- `app/retrieval/reranker.py`, `app/retrieval/reranked.py`
- `tests/test_reranker.py`
- `app/retrieval/metrics.py` (ndcg_at_k)
- `evaluation/questions.json` (grades field)
- `evaluation/grades-proposal.md` (review artifact)
- `scripts/evaluate_retrieval.py` (3-way mode)
- `docs/superpowers/reports/2026-08-19-week6-reranker-report.md`

## Constraints

- Raw source truth read-only; answers exclusively from JSON source truth.
- No LLM-generated religious text — deterministic retrieval only.
- Follow existing code patterns (protocols, dataclasses, CLI structure).
- Existing tests stay green; new fast tests require no network/model download.
