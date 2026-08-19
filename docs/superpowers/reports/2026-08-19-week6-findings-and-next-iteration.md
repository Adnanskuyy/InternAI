# Week 6 Findings & Next-Iteration Roadmap

**Date:** 2026-08-19
**Scope:** Consolidated findings from the week 6 cross-encoder reranker evaluation, updated status of the standing weeks 1-5 findings, and a prioritized improvement roadmap for the next iteration/version.

---

## 1. What We Found (Week 6)

### 1.1 The reranker, used out-of-the-box, is a net negative

3-way A/B/C on the 25-question graded golden set (top-k 10, `islamic-sources` 19,749 points):

| run | recall@5 | recall@10 | MRR@5 | nDCG@5 | nDCG@10 |
|---|---|---|---|---|---|
| e5-base (base) | 0.554 | 0.702 | 0.960 | 0.528 | 0.570 |
| e5-base (expanded) | 0.518 | 0.650 | 0.940 | 0.499 | 0.536 |
| hybrid (BM25+RRF) | 0.368 | 0.510 | 0.615 | 0.315 | 0.376 |
| hybrid+rerank (cross-encoder) | 0.253 | 0.391 | 0.487 | 0.247 | 0.295 |

- **F5 (hybrid underperformance): NOT resolved, made worse.** Hybrid+rerank loses to dense on every metric (nDCG@10 0.295 vs 0.570; recall@10 0.391 vs 0.702).
- **F2 (near-dup crowding): NOT resolved.** Per-question movement is mixed and net-negative (Q13, Q21 improved vs hybrid; Q09 1→6, Q15 1→None regressed).
- **F3 (Arabic): WORSE.** Rerank collapses Arabic to recall@10 0.188 / MRR@5 0.250 vs dense 0.679 / 1.000.
- **Metric semantics note:** recall/MRR now count all graded ids (1/2/3), so these are not directly comparable to the binary weeks 3-4 numbers (dense recall@10 is 0.702 here vs 0.273 then — the graded set has ~3.2× more relevant docs per question).

### 1.2 Root cause: model fit, not a pipeline bug

Controlled scoring probes (committed in `evaluation/reports/2026-08-19-rerank-3way.md`):

1. **No Arabic capability.** Arabic query vs its correct Arabic verse scored **0.00004** in every configuration (ar-ar, ar-id, id-ar). The model is effectively blind to Arabic.
2. **Bag-of-words behavior on Indonesian.** For "Kapan ibadah haji menjadi wajib bagi seorang muslim?", the definitive `quran:3:97` scored **0.0125** while a surface-word-overlapping hadith scored **0.7545** — lexical overlap beats semantic relevance.
3. **Score compression.** Reranked scores cluster 0.93–1.0, so ordering is decided by tiny differences.
4. **Indonesian works per-pair** (correct wudu verse scored 0.998) — the aggregate regression comes from near-dup ranking by lexical overlap, not total failure.

**Why:** `BAAI/bge-reranker-base` is trained on English MS MARCO-style retrieval. The pedoman's actual instruction was to fine-tune the cross-encoder **on the graded set** — we used it out-of-the-box. The graded golden set (122 entries: 38 grade-3 / 51 grade-2 / 33 grade-1) now exists precisely to enable that step.

### 1.3 What shipped and works regardless

- `app/retrieval/reranker.py` — `Reranker` protocol + `CrossEncoderReranker` (lazy load, deterministic, empty-guard before load)
- `app/retrieval/reranked.py` — `RerankedRetriever` composable wrapper (opt-in; **not** wired into the conversation pipeline)
- `app/retrieval/metrics.py` — graded `ndcg_at_k`
- `evaluation/questions.json` — user-approved graded golden set (grades 1/2/3, `expected` unchanged)
- `scripts/evaluate_retrieval.py` — 3-way A/B/C mode, nDCG columns, per-language breakdown, UTF-8 console fix, `--rerank` warning
- Test suite: **174 passed, 0 failed** (7 Qdrant-dependent integration tests un-skipped with Qdrant up)

---

## 2. Standing Findings From Weeks 1-5 (Updated Status)

| # | Finding | Status after week 6 |
|---|---|---|
| F1 | Binary golden judgment understates topical relevance | **RESOLVED** — graded golden set + nDCG shipped (week 6) |
| F2 | Near-duplicate narration clusters crowd top-k | **OPEN** — reranker did not fix it; needs fine-tuning or a different model |
| F3 | Arabic 0/4; mixed-language `search_text` dilutes embeddings | **OPEN** — rerank made Arabic worse; structural fix still needed |
| F4 | Dictionary expansion degrades dense recall | **OPEN** — already confined to the sparse path; still untested at scale in V2 |
| F5 | Hybrid underperforms dense | **OPEN** — rerank worsened it; fusion tuning still needed |
| F6 | Golden set biased toward dense | **PARTIAL** — graded set helps; exact-reference queries still absent from the set |
| F7 | Plan-first execution works | **CONFIRMED** — week 6 ran the same SDD loop cleanly |

---

## 3. What to Improve Next Iteration / Version

Priorities updated for the post-week-6 state. Effort: L (hours) / M (days) / H (week+). Dense remains the default retriever until a rerank change flips the verdict.

### P0 — Attack the two structural gaps directly

**P0.1 — Fine-tune the cross-encoder on the graded golden set (pedoman's original plan).**
Problem: F2, F5. Out-of-the-box `bge-reranker-base` ranks by lexical overlap and cannot separate near-dups.
Change: fine-tune `BAAI/bge-reranker-base` (or `ms-marco-MiniLM`) on the 122-entry graded set as pairwise (query, positive) / (query, negative) examples; hold out ~5 questions for honest nDCG; train a handful of epochs on GPU; keep CPU inference at top-50 scale.
Impact: high — the graded set is exactly the signal the pedoman intended for this step. Risk: small dataset → overfit; mitigate with leave-one-out cross-validation and only shipping if hold-out nDCG@10 improves.
Effort: M.

**P0.2 — Arabic-capable retrieval (F3).**
Problem: Arabic 0/4 in every mode; `quran:5:6` never retrieved; rerank made it worse.
Change (two parallel tracks, cheapest first):
- *Language-aware rerank scoring:* when the query language is known (questions carry `language`), score Arabic queries against Arabic text, id/en against their own language, instead of always using the Indonesian translation. Isolates language mismatch from model capability in one day.
- *Per-language search fields:* split `search_text` into `ar`/`id`/`en` fields with per-field vectors; route queries by detected language (the week 5 classifier already detects id/en/ar). This is the structural fix and the highest-impact item.
Impact: high — directly attacks the single biggest retrieval gap.
Effort: M (routing) / M–H (per-language fields).

### P1 — Make hybrid actually beat dense

**P1.1 — Hybrid fusion tuning (F5).** Weighted fusion instead of pure RRF; query-length-aware weights (short query → dense); BM25 over translation-only fields instead of mixed AR+ID `search_text`; pre-RRF near-dup dedupe of hadith clusters (directly targets F2 at the source).
Effort: L–M. Impact: medium-high.

**P1.2 — GPU multi-embedder comparison (F3/F6).** Run e5-small / e5-large / LaBSE over the same graded set on the RTX 4050 — CPU cost was prohibitive before (82 min – 6 h). Finds the right embedder for Arabic before re-embedding.
Effort: L (GPU available). Impact: medium.

### P2 — Measurement & hygiene

**P2.1 — Eval CI + artifact pipeline.** Regression harness in CI (golden set + metric thresholds + statistical significance), one command producing all CSVs/reports; per-language gates.
Effort: M. Impact: medium.

**P2.2 — Add exact-reference queries to the golden set (F6).** The hybrid's headline feature (exact detection) is still invisible in the metrics. Add a handful of reference-style queries (e.g. "QS 5:6", "HR Bukhari 4") to make the graded set measure it.
Effort: L. Impact: medium.

**P2.3 — Hygiene backlog.** Pin `fastembed` (sparse vectors are version-dependent); near-dup corpus dedupe at indexing; console-encoding helper (now partially handled in the eval CLI).
Effort: L. Impact: low.

### Recommended sequencing for V2

1. **P0.1 fine-tune reranker** (needs only the graded set + GPU — highest leverage, matches the pedoman)
2. **P0.2 language-aware scoring** (one-day change, isolates the Arabic failure mode)
3. **P1.1 hybrid tuning** (fix the fusion that rerank couldn't rescue)
4. **P0.2b per-language fields** (structural Arabic fix) — run P2.1 CI harness first so every change is measured consistently
5. P2.2 and P2.3 as parallel cheap wins

**Guardrail:** keep **dense as default** until a rerank/fusion configuration demonstrably beats it on the graded set's nDCG@10.

---

## 4. Test Results

Full results: `evaluation/results/2026-08-19-week6-results.csv`
(Summary metrics, per-language metrics, per-question first-hit ranks, and test-suite counts. Per-question rows carry first-hit rank of the grade-3 `expected` ids; `None` = miss. Per-language rows carry recall@10 / MRR@5 / nDCG@10.)

- Fast test suite: **174 passed, 0 failed, 2 deselected** (slow), 7 Qdrant integration tests now running with Qdrant up.
- Headline numbers above (section 1.1) match the CSV exactly; every figure traces to the deterministic eval output and committed grades — no LLM-generated numbers.

## 5. Artifacts

- `docs/superpowers/specs/2026-08-19-islamic-rag-week6-reranker-design.md`
- `docs/superpowers/plans/2026-08-19-islamic-rag-week6-reranker.md`
- `docs/superpowers/reports/2026-08-19-week6-reranker-report.md` (eval verdicts)
- `evaluation/grades-proposal.md` (approved)
- `evaluation/reports/2026-08-19-rerank-3way.md` (per-question detail)
- `evaluation/results/2026-08-19-week6-results.csv` (test results)
- `evaluation/results/2026-08-19-hybrid-ab-summary.csv`
