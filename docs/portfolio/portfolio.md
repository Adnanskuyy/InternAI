# InternAI — Portfolio

## Snapshot

- **Solo build, 8-week v2 rebuild** of an Islamic RAG system over Quran, Hadith, and classical kitab sources (Indonesian, English, Arabic).
- **Stack:** Python (uv), Qdrant, fastembed E5 + BM25, sentence-transformers cross-encoder reranker.
- **Branch:** `v2-rebuild` (this pack describes v2 only). Code available on request.

## What it does

- Answers questions grounded in a versioned Islamic-sources corpus, keeping retrieval and answer generation inspectable.
- Handles multi-turn follow-ups: classifies intent, rewrites the question with conversation context, and resolves references before retrieving.
- Returns evidence objects with stable IDs (`EV-001`…) and a raw locator tracing every item back to its source file.
- Evaluates retrieval offline by language (id / en / ar) with nDCG@10, Recall@10, and MRR@10, and keeps the measured-best retriever as the default.

## Pipeline (text form)

```
User question
  -> ConversationPipeline: classifier -> rewriter -> resolver -> state
  -> BalancedRetriever: dense (E5) + sparse (BM25), RRF fusion (rrf_k=60; legacy interleave retained)
  -> optional CrossEncoderReranker (BAAI/bge-reranker-base, opt-in only)
  -> build_evidences(limit=10) -> Evidence objects (EV-001…, raw_locator back to raw files)
  -> answer & verification (W7, in progress)
```

## Engineering highlights

- **Hybrid retrieval + RRF:** `BalancedRetriever` fuses dense and sparse rankings per source-balanced pool with reciprocal rank fusion (`rrf_k=60`); legacy interleave fusion is kept for compatibility.
- **Evidence Object traceability:** `build_evidences(limit=10)` maps hits to evidence with `evidence_id` (`EV-001`…), source fields, and `raw_locator`. Every evidence carries a non-empty `raw_locator.file` traceable to the raw source files; both dict and list payload shapes are handled (W6 spot-check: 3/3 OK against the live index).
- **Conversation context:** classifier / rewriter / resolver / state pipeline so follow-ups ("what about the next verse?") retrieve against a resolved, standalone question.
- **Measured-default discipline:** retrieval choices are decided by a graded-question matrix and a guardrail rule — the default must be the measured best — not by intuition. Eval CLI: `scripts/evaluate_retrieval.py --fusion/--rerank`.

## Evaluation — Week 6 four-way matrix

Corpus `islamic-sources-v3-kitab`; 38 graded questions (3 skipped refusal/out-of-scope, deferred to W7). A = dense, B = sparse, C = RRF, D = RRF + rerank.

**nDCG@10**

| Lang | A dense | B sparse | C RRF | D RRF+rerank |
|---|---|---|---|---|
| id | 0.247 | 0.173 | 0.227 | 0.204 |
| en | 0.263 | 0.030 | 0.150 | 0.382 |
| ar | 0.016 | 0.000 | 0.016 | 0.021 |

Also: Recall@10 — id A 0.371 vs D 0.303; en A 0.255 vs D 0.378. MRR@10 — en A 0.306 vs D 0.464. Guardrail exact-ref detection/validated = 1.000 on all four runs.

**Verdict:** RRF ≤ dense on every language; rerank wins only on English and actively hurts Indonesian recall → rerank was **not adopted as the global default**; dense stays the default. Sources sit in `evaluation/results/v2/week6/*-summary.csv`; full write-up in the W6 reranking-and-evidence report.

**Honest caveats**

- Arabic Recall@10 is 0.000 in all modes — Arabic retrieval carries near-zero signal this week and needs query-side handling (out of scope for W6).
- Sparse retrieval is weak on English (nDCG@10 0.030), which drags the RRF blend below dense.
- Kitab dilution persists in dense top-10; neither fusion nor rerank lifted it this week.

Reported test status at W6: 282 passed, 12 deselected (fast suite, as reported at the time — not re-run for this pack).

## Key decisions

- **Reranker rejected as global default on measured evidence:** D beats A only on en (nDCG@10 0.382 vs 0.263) but loses on id (recall@10 0.303 vs 0.371). Per-language routing (en → rerank) is a candidate pending approval, out of scope for now.
- **Fusion tuning skipped (W6 §4):** the precondition — beat pure RRF/dense — was not met (C ≤ A on every language), so no tuned fusion was attempted.

## Status / next

- **Now:** W6 complete — RRF fusion, Evidence Object, opt-in reranker, eval matrix, guardrail verdict.
- **Next (W7):** answer & verification — structured answer from evidence only, claim verification against evidence, citation validation via evidence references.
