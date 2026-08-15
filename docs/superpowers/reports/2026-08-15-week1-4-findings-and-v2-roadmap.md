# Weeks 1–4 Findings & V2 Improvement Roadmap

**Date:** 2026-08-15
**Branch:** `main`
**Status:** Consolidated retrospective (weeks 1–4) + forward-looking V2 roadmap

---

## 1. Context

Weeks 1–4 of the pedoman roadmap are complete. The system built so far:

| Week | Deliverable |
|---|---|
| 1 | Source-truth audit, Quran/Bukhari adapters, registry, validation |
| 2 | Normalization (universal payload schema), Qdrant index (19,749 points, e5-base 768-dim), build CLI |
| 3 | Retrieval eval: golden question set (25 Qs, 15 ID / 6 EN / 4 AR), recall@k/MRR@k, synonym dictionary + query expansion, eval CLI (honored the mentor's 6-task eval request ahead of pedoman order) |
| 4 | Pedoman §18–20: exact reference detection, BM25 sparse vectors, RRF hybrid fusion, source balancing (quran 15 / bukhari 20), production migration without dense re-embedding, A/B eval CLI |

Standing rules honored throughout: **raw source truth is read-only**, all answers come exclusively from JSON source truth, and **no LLM generates any religious text** — deterministic retrieval + reports only.

Test suite: **92 passed, 2 deselected** (`uv run pytest -m "not slow"`); slow full-build suite 2 passed.

---

## 2. Results (All Numbers)

### 2.1 Retrieval quality on the 25-question golden set (top-k = 10)

| Run | recall@5 | recall@10 | MRR@5 |
|---|---|---|---|
| Week 3 dense e5-base baseline | 0.253 | 0.273 | 0.261 |
| Week 4 e5-base (base) — reproduces week 3 exactly | 0.253 | 0.273 | 0.261 |
| Week 4 e5-base (expanded) | 0.240 | 0.260 | 0.253 |
| Week 4 hybrid (BM25+RRF) | 0.213 | 0.253 | 0.191 |

Per-language hit rate (≥1 expected ID in top-10):

| Language | base | expanded | hybrid |
|---|---|---|---|
| Indonesian | 7/15 | 6/15 | 6/15 |
| English | 2/6 | 2/6 | 2/6 |
| Arabic | 0/4 | 0/4 | 0/4 |

### 2.2 Exact reference detection (week 4, pedoman §18)

All 6 smoke probes rank-0: `QS 2:183`, `Al-Baqarah 183`, `Surah 5 ayat 6`, `QS. 5.6`, `HR Bukhari 5`, `Bukhari 1`. Includes surah-name aliases (transliteration, Arabic, Indonesian translations) built from corpus payloads, and suffix-safety (never parses `690b` or 4-digit verses).

### 2.3 Infrastructure

- Production collection migrated to named vectors (`dense` + `sparse`) with 19,749 points, status green; dense vectors copied, **zero re-embedding**; pre-migration snapshot (149 MB) taken and stored outside the container.
- Qdrant-native hybrid in one fused query (4 prefetches → RRF), no second service, no GPU needed.

---

## 3. Findings (Evidence-Backed)

### F1 — Exact-ID golden judgment understates topical relevance (weeks 3–4)
Most dense "misses" are topically correct same-book hadiths in tight clusters (~0.85 similarity) that merely differ from the expected `book:N:row:M`. The current binary hit/miss metric cannot express "right topic, different narration".

### F2 — Near-duplicate narration clusters crowd the top-k
Sahih Bukhari contains repeated narrations of the same hadith across books. These near-duplicates dominate top-10 in both dense and hybrid modes and fragment the BM25 signal, pushing the golden row out of the window.

### F3 — Mixed-language `search_text` dilutes the embedding (quran:5:6 never retrieved)
Quran search text embeds Arabic + Indonesian (+ English for EN adapter) in one field. For wudu queries, `quran:5:6` was **never retrieved in any mode across weeks 3–4**. Arabic queries are 0/4 across every mode — the single biggest structural retrieval gap.

### F4 — Dictionary expansion degrades dense recall (−0.013 recall@5)
Reproduced twice (weeks 3 and 4). Expansion is still valuable for lexical retrieval, but it must not feed the dense path in V2. It already only feeds the sparse path in the hybrid retriever.

### F5 — Hybrid underperforms dense on this golden set
BM25 on short Indonesian queries pulls generic verse mentions ("wudhu" in unrelated verses) that crowd the fused top-k (hybrid recall@10 −0.020, MRR@5 −0.070 vs base). The one clear lexical win: Q09 ("tata cara puasa Ramadhan") — `quran:2:185` moved rank 5 → 1 because BM25 matched "Ramadhan" directly. Verdict: exact detection is the week 4 win; lexical fusion needs tuning before it lifts recall.

### F6 — Golden set bias toward dense
The 25 questions were authored when only dense retrieval existed; none contain explicit references by design, so the hybrid's headline feature (exact detection) is invisible in the metrics, validated only by smoke probes + unit tests.

### F7 — Process: plan-first execution works
8 SDD tasks, 11 commits, per-task reviews, 1 final-review fix wave (2 Important findings caught: wrong-verse fabrication `Al-Baqarah 1834` → `quran:2:183`, missing `QS 2 ayat 183` pattern). Final reviewer empirically verified migration safety by reproducing the week 3 baseline exactly — proving the migrated dense vectors are intact.

---

## 4. V2 Improvement Roadmap (Prioritized)

V2 = the next iteration after weeks 1–8 are complete. Priorities derive from F1–F7. Effort: L (hours) / M (days) / H (week+). Impact judged against the two current structural gaps: near-dup crowding and Arabic.

| # | Improvement | Problem addressed | Proposed fix | Effort | Impact |
|---|---|---|---|---|---|
| 1 | **Graded relevance golden set** | F1, F6 | Replace binary expected-IDs with graded tiers (exact ID / topical near-dup / wrong) + judge-free rubric; report nDCG alongside recall@k | M | High — every metric becomes honest |
| 2 | **Cross-encoder reranker** | F2, F5 | Pedoman W6 reranker: rerank fused candidates with a small cross-encoder (e.g. `cross-encoder/ms-marco-MiniLM`) trained/fine-tuned on the graded set; CPU-viable at top-50 scale | M | High — separates near-dups from distractors |
| 3 | **Per-language search fields + query routing** | F3 | Split `search_text` into per-language fields (`ar`, `id`, `en`) with per-field vectors (or per-language collections); route queries by detected language; Arabic queries query the AR field | M–H | High — attacks the 0/4 Arabic gap and quran:5:6 dilution |
| 4 | **Query preprocessing** | F3, F5 | Arabic normalization (tashkeel, hamza, `ال` variants), transliteration-aware matching, strip boilerplate ("apa hukum…") before embedding | L–M | Med |
| 5 | **Hybrid tuning** | F5 | Weighted fusion instead of pure RRF; query-length-aware weights (short query → favor dense); BM25 over cleaner fields (translation-only) instead of the mixed AR+ID search_text; pre-RRF near-dup dedupe of hadith clusters | L–M | Med |
| 6 | **GPU 4-model comparison** | F3, F6 | Run e5-small / e5-large / LaBSE over the same golden set on any GPU (CPU cost was prohibitive: ~82 min – 6 h) | L (needs GPU) | Med — right embedder for Arabic |
| 7 | **Eval CI + artifact pipeline** | F1, F7 | Regression harness in CI (golden set + metric thresholds), per-language metrics, statistical significance, CSV/report generation from one command | M | Med |
| 8 | **W5–W8 context metrics feeding V2** | (forward) | Follow-up detection accuracy, standalone-question correctness, citation correctness per turn — measure the full pipeline, not just retrieval, before V2 re-architecture | M | Med |
| 9 | **Fathul Qarib / Fathul Mu'in adapters** | (roadmap) | When the archives arrive: new adapters via the existing registry, kitab pools join source balancing without touching the main pipeline (pedoman §20, §26) | L–M | Med |
| 10 | **Hygiene backlog** | F7 | Pin `fastembed` (sparse vectors are version-dependent), near-dup corpus dedupe at indexing, `_upsert_chunk` flush fast-test, `except ValueError: pass` review, console encoding helper | L | Low |

**Recommended V2 sequencing:** 1 → 3 → 2 → 5 (metrics first, then Arabic, then reranking, then fusion tuning), with 4 and 10 as parallel cheap wins.

---

## 5. Appendix — Artifacts

| Artifact | Path |
|---|---|
| Week 1–2 report | `docs/superpowers/reports/2026-08-13-week1-week2-report.md` |
| Week 3 eval report | `docs/superpowers/reports/2026-08-13-week3-retrieval-eval-report.md` |
| Week 4 hybrid report | `docs/superpowers/reports/2026-08-14-week4-hybrid-retrieval-report.md` |
| Week 4 spec / plan | `docs/superpowers/specs/2026-08-14-islamic-rag-week4-hybrid-retrieval-design.md`, `docs/superpowers/plans/2026-08-14-hybrid-retrieval.md` |
| A/B per-question detail | `evaluation/reports/2026-08-14-e5-base-both-compare.md` |
| A/B summary / hit rows | `evaluation/results/2026-08-14-hybrid-ab-summary.csv`, `evaluation/results/2026-08-14-e5-base-hits.csv` |
| Golden questions | `evaluation/questions.json` |
| Commit chain (weeks 4) | `ca165a7 → 845d998 → c255627 → 948dd85 → 6f7fcb4 → 0fb7a85 → 1bc8474 → a96562c → f579107 → e4ea3fe → c6bdc3c` |

**No LLM used** — every number above traces to committed CSVs and deterministic eval output.

---

*Prepared as the consolidated weeks 1–4 retrospective with the V2 improvement roadmap. Next per pedoman: W5 context (conversation state, follow-up resolver, standalone question generator).*
