# Week 6 Report: Cross-Encoder Reranker + Graded Golden Set

**Date:** 2026-08-19
**Status:** Complete — negative result, infrastructure shipped, dense remains default

## Summary

| run | recall@5 | recall@10 | MRR@5 | nDCG@5 | nDCG@10 |
|---|---|---|---|---|---|
| e5-base (base) | 0.554 | 0.702 | 0.960 | 0.528 | 0.570 |
| e5-base (expanded) | 0.518 | 0.650 | 0.940 | 0.499 | 0.536 |
| hybrid (BM25+RRF) | 0.368 | 0.510 | 0.615 | 0.315 | 0.376 |
| hybrid+rerank (cross-encoder) | 0.253 | 0.391 | 0.487 | 0.247 | 0.295 |

Run: `uv run python scripts/evaluate_retrieval.py --mode both --rerank` against the production `islamic-sources` collection (19,749 points). Full report: `evaluation/reports/2026-08-19-rerank-3way.md`.

**Note on metric semantics:** recall/MRR now count all graded ids (grade 1/2/3) rather than only the old binary `expected` set, so these numbers are not directly comparable to weeks 3-4 reports (e.g. dense recall@10 is 0.702 here vs 0.273 in the binary eval — the graded set contains ~3.2× more relevant docs per question).

## Per-language means

| language (n) | run | recall@10 | MRR@5 | nDCG@10 |
|---|---|---|---|---|
| id (15) | dense | 0.741 | 0.933 | 0.603 |
| id (15) | hybrid | 0.500 | 0.563 | 0.354 |
| id (15) | hybrid+rerank | 0.433 | 0.411 | 0.285 |
| en (6) | dense | 0.619 | 1.000 | 0.556 |
| en (6) | hybrid | 0.564 | 0.792 | 0.496 |
| en (6) | hybrid+rerank | 0.422 | 0.833 | 0.448 |
| ar (4) | dense | 0.679 | 1.000 | 0.467 |
| ar (4) | hybrid | 0.467 | 0.542 | 0.276 |
| ar (4) | hybrid+rerank | 0.188 | 0.250 | 0.102 |

## Verdicts

### F5 (hybrid underperformance) — NOT resolved; reranking made it worse
Hybrid+rerank is worse than hybrid alone and worse than dense on **every** metric (recall@10 0.391 vs dense 0.702; nDCG@10 0.295 vs 0.570; MRR@5 0.487 vs 0.960). The success criterion "hybrid+rerank ≥ dense baseline" **failed**.

### F2 (near-dup crowding) — NOT resolved
Per-question first-hit ranks show mixed, net-negative movement. Some questions improved under rerank relative to hybrid (Q03 None→2, Q13 3→2, Q21 5→1), but others regressed hard (Q09 1→6, Q15 1→None, Q22 9→5 vs dense 3). The reranker does not separate near-duplicates better than the raw hybrid; its compressed scores (0.93–1.0) leave ordering dominated by surface-word overlap.

### F3 (Arabic 0/4) — WORSE with rerank
Dense achieves r10 0.679 / MRR 1.000 on Arabic (via the mrr it finds grade docs), but rerank collapses it to 0.188 / 0.250. `BAAI/bge-reranker-base` has essentially no Arabic capability.

## Diagnosis (probes, not pipeline bugs)

Controlled scoring probes with the cross-encoder confirmed a **model-fit** problem, not an implementation defect:

1. **No Arabic capability.** Arabic query "ما هي فرائض الوضوء؟" vs its correct verse (Arabic text) scored **0.00004** — near zero in every configuration (ar-ar, ar-id, id-ar). The model is effectively blind to Arabic.
2. **Bag-of-words behavior on Indonesian.** For "Kapan ibadah haji menjadi wajib bagi seorang muslim?", the definitive `quran:3:97` ("...kewajiban manusia terhadap Allah adalah melaksanakan ibadah haji...") scored **0.0125** while a surface-word-overlapping hadith ("haji", "Nabi") scored **0.7545**. The model rewards lexical overlap, not semantic relevance.
3. **Score compression.** Reranked runs show all scores clustered 0.93–1.0, so final ordering is determined by tiny differences.
4. **Indonesian does work per-pair.** An Indonesian query vs the correct Indonesian wudu verse scored **0.998** — the model does understand Indonesian well on individual pairs; the aggregate regression comes from ranking near-dups by lexical overlap, not from a total failure.

**Root cause:** `bge-reranker-base` is trained on English MS MARCO-style retrieval. The pedoman's actual instruction was to use a cross-encoder **fine-tuned on the graded set** — we used the model out-of-the-box. The graded golden set (this week's Task 4 deliverable, 122 graded entries across 25 questions) is precisely the training signal needed for that fine-tuning step, which is a natural week-7 iteration.

## What shipped and works (all committed, tests green)

- `app/retrieval/reranker.py` — `Reranker` protocol + `CrossEncoderReranker` (lazy load, deterministic, stable sort)
- `app/retrieval/reranked.py` — `RerankedRetriever` composable wrapper (empty-candidate short-circuit so no pointless model load)
- `app/retrieval/metrics.py` — graded `ndcg_at_k`
- `evaluation/questions.json` — graded golden set (38 grade-3 / 51 grade-2 / 33 grade-1), approved by user
- `scripts/evaluate_retrieval.py` — 3-way A/B/C mode with nDCG columns, per-language breakdown, UTF-8 console robustness fix
- Fast suite: 174 passed (7 Qdrant-dependent integration tests now un-skipped with Qdrant up)

## Retrospective

**What worked:** the graded golden set (proper measurement infrastructure — nDCG finally able to see partial relevance), the pluggable reranker architecture, and the 3-way eval harness. The reranker stage is correctly built and tested; it is simply pointed at the wrong model for this domain.

**What didn't:** out-of-the-box `bge-reranker-base` on a trilingual Islamic corpus. Reranking made every metric worse, and Arabic collapsed.

**Recommendations for week 7:**
1. **Fine-tune the cross-encoder on the graded set** (the pedoman's original plan). The 122-entry graded set is small but is a legitimate start; augment with the 12-conversation golden set's turns.
2. **Or choose a genuinely multilingual/Arabic-capable reranker** (e.g. a cross-encoder with Arabic coverage) and re-run the same 3-way eval before committing to fine-tuning.
3. **Add language-aware scoring:** when the query language is known (it is — questions carry `language`), score Arabic queries against Arabic text rather than the Indonesian translation, and similarly for id/en. This isolates language mismatch from model capability.
4. Keep **dense as the default retriever**; rerank stays an opt-in stage until a model change flips the verdict.

## Artifacts

- `docs/superpowers/specs/2026-08-19-islamic-rag-week6-reranker-design.md`
- `docs/superpowers/plans/2026-08-19-islamic-rag-week6-reranker.md`
- `evaluation/grades-proposal.md` (approved)
- `evaluation/reports/2026-08-19-rerank-3way.md`
- `evaluation/results/2026-08-19-hybrid-ab-summary.csv`
