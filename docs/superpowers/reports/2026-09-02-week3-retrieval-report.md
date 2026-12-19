# Week 3 Report — Retrieval

- **Date:** 2026-09-02
- **Branch:** `v2-rebuild`
- **Spec:** [docs/superpowers/specs/2026-09-02-week3-retrieval-design.md](../specs/2026-09-02-week3-retrieval-design.md)
- **Plan:** [docs/superpowers/plans/2026-09-02-week3-retrieval.md](../plans/2026-09-02-week3-retrieval.md)

Pedoman §29 Week 3 (Retrieval) is complete. All tasks (3.1-3.5) were executed subagent-driven with per-task code review, and closed with a real-index smoke suite, a committed baseline eval run, and this report. Two review-loop fix rounds happened during Tasks 1-9, plus one real-corpus fix round in the closing Task 10 — details in Findings. This report summarizes what was done, results, findings, decisions, and what comes next.

## What we did

Scope: the §27 metric layer (mrr, hit_rate, precision@k, exact-reference accuracy, recall k<=0 guard), the query-side `query: ` E5 prefix, exact reference detection (§18: numeric, surah-name incl. Arabic, Bukhari primary, suffix-safe), routed dense retrieval over the `dense_{lang}` named vectors, BM25 sparse retrieval over `sparse_{lang}`, the BalancedRetriever facade (§20 pools, exact prepend, transformer hook, dedupe), the exact-reference probe set, and the retrieval eval CLI with committed CSV artifacts. 20 commits on `v2-rebuild`:

```
c86c018 test(w3): real-index retrieval smoke + committed baseline CSVs
44bd714 docs(w3): sync alias-conflict semantics in plan (task 10 deviation)
b30273e fix(w3): exclude ambiguous surah-name aliases (real-corpus 'bukit' 15/52 collision)
aaef610 docs(w3): add missing json import to eval CLI plan text (task 9 fix)
f4d9293 fix(w3): add missing json import to eval CLI
24284b2 feat(w3): retrieval eval CLI (per-language §27 metrics, exact-ref probes, CSV artifacts)
4f53df7 feat(w3): exact-reference probe set (v1 F6) with corpus validation test
5b3cd29 docs(w3): sync balanced dedupe seeding in plan (task 7 fix)
1e90305 fix(w3): seed balanced dedupe with exact hits + overlap regression test
cfc5cf3 docs(w3): fix transformer test replace pattern in plan (task 7 deviation)
cb6a6fc feat(w3): BalancedRetriever facade (§20 pools, exact prepend, transformer hook, dedupe)
7650f95 feat(w3): BM25 sparse retriever over sparse_{lang} named vectors
033f464 docs(w3): fix misleading suffix-safety comment in exact.py plan text
b8449dc feat(w3): dense retriever with per-language routing over dense_{lang} named vectors
10c7e62 docs(w3): sync plan normalizer separator to implemented '-' (task 4 deviation)
75348ea feat(w3): exact reference detection §18 (numeric, surah-name, bukhari primary, suffix-safe)
fc2cd27 feat(w3): RetrievalHit + §20 pool constants + minimal language router
cdeb4a8 feat(w3): query-side 'query: ' E5 prefix via STDense.embed_queries + protocol
e32e214 feat(w3): §27 metrics (mrr, hit_rate, precision@k, exact-ref accuracy) + recall k<=0 guard
ee30bee docs(w3): strengthen balanced lang-fallback test (recorded pool calls)
```

Components delivered:

- **`evaluation/metrics.py`** (Task 1) — added `mrr`, `hit_rate`, `precision_at_k`, `exact_reference_accuracy`; `k <= 0` guard on `recall_at_k` (W1 carry-over closed).
- **`app/indexing/embedding.py`** (Task 2) — `STDense.embed_queries` applies the `query: ` E5 prefix on the query side; W2 owns `passage: ` on documents.
- **`app/retrieval/base.py`, `language.py`** (Task 3) — `RetrievalHit` (source_id, score, rank, origin, payload); §20 pool constants (quran 15 / hadith 20); minimal script-range language router (`ar`/`id`/`en`).
- **`app/retrieval/exact.py`** (Task 4, amended Task 10) — `ExactDetector` with numeric (`QS 2:183`, `QS 2 ayat 183`), surah-name (`Al-Baqarah 183`, `البقرة 183`; `-` separator normalization), and Bukhari primary patterns (`HR Bukhari 5`, suffix-safe `690b`); alias maps built from the corpus; a name mapping to several surahs is **excluded** from the map (never guessed) — deviation 2026-09-02, see Finding 2.
- **`app/retrieval/dense.py`** (Task 5) — `DenseRetriever` routes queries to `dense_{lang}` via the router, applies `embed_queries`, optional source filter.
- **`app/retrieval/sparse.py`** (Task 6) — `BM25Retriever` over the `sparse_{lang}` named vectors (fastembed BM25, IDF).
- **`app/retrieval/balanced.py`** (Task 7) — `BalancedRetriever` facade: exact hits validated against the index and prepended at rank 0, per-type pools (quran 15 / hadith 20) fetched per path, dense/sparse interleave, dedupe seeded with exact hits (fix round), optional `query_transformer` hook (W4's translation experiment plugs in here).
- **`evaluation/reference_queries.json`** (Task 8) — 11 exact-ref probes (9 positive incl. Arabic name and suffix `690b`; 2 negative: out-of-range `QS 2:999`, bare `Bukhari`).
- **`scripts/evaluate_retrieval.py`** (Task 9) — eval CLI: per-language §27 metrics (recall@5/@10, mrr@10, ndcg@10, hit_rate@10, precision@5), exact-ref probes with index validation, three UTF-8 CSVs under `evaluation/results/` with date prefix.
- **`tests/test_retrieval_real.py`** (Task 10) — slow smoke (RUN_SLOW=1) against the real server: exact detection resolves and validates against the real index; routed dense search returns hits with `reference` payloads.

## Results

- **Fast suite:** `uv run pytest` -> 108 passed, 10 skipped (slow-gated), ~6 s; no model downloads, no server needed. The one warning is the pre-existing `qdrant_client` version-check warning (tracked in the ledger).
- **Slow smoke:** `$env:RUN_SLOW='1'; uv run pytest tests/test_retrieval_real.py -v` -> 2 passed in ~28 s (E5-base loaded from local cache; Qdrant at `http://localhost:6333`, collection `islamic-sources-v2`, 13,513 points).
- **Baseline eval:** `uv run python scripts/evaluate_retrieval.py` -> exit 0, mode=dense, 25 questions scored, 5 skipped (refusal/out-of-scope -> W7). Three CSVs committed: `2026-09-02-w3-baseline-summary.csv`, `-per-question.csv`, `-exact-ref.csv`. Console summary verbatim:

  ```
  [eval] mode=dense collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.000 ndcg@10=0.000 mrr@10=0.000 questions=4
  [eval] en: recall@10=0.333 ndcg@10=0.279 mrr@10=0.215 questions=6
  [eval] id: recall@10=0.389 ndcg@10=0.251 mrr@10=0.272 questions=15
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

- **Baseline per-language table** (from the committed summary CSV; values rounded to 3 decimals — unrounded values in the CSV):

  | language | questions | recall@5 | recall@10 | mrr@10 | ndcg@10 | hit_rate@10 | precision@5 |
  |----------|-----------|----------|-----------|--------|---------|-------------|-------------|
  | id       | 15        | 0.322    | 0.389     | 0.272  | 0.251   | 0.467       | 0.080       |
  | en       | 6         | 0.167    | 0.333     | 0.215  | 0.279   | 0.500       | 0.033       |
  | ar       | 4         | 0.000    | 0.000     | 0.000  | 0.000   | 0.000       | 0.000       |

- **Exact-reference accuracy (§27):** detection-only on positive probes 9/9 = 1.000; validated (all 11 probes incl. negatives) 11/11 = 1.000 — `QS 2:999` is detected as a string reference but correctly rejected by index validation; bare `Bukhari` produces no false match; `البقرة 183` resolves against the real archive (fixtures store the Arabic name reversed — fast tests assert the fixture form, the slow smoke asserts the real form).
- **Raw-source integrity:** `git status --short source_truth/` empty — corpus untouched; the read-only contract held.

## Findings

1. **The direct-ar row is the weakest and is recorded as such: 0.000 on every metric across its 4 questions.** All four ar rows (Q04, Q08, Q17, Q25) are all-zero in the per-question CSV. This is the honest baseline the Week 4 translation experiment (mentor's suggestion) will be compared against. For context against v1 F3 ("Arabic 0/4; mixed-language search_text dilutes embeddings"): per-language named vectors plus query routing — this week's structural fix — did not by itself close the Arabic gap. Examples from the CSV: Q17 (expects `bukhari:book-2:row-1`) retrieved ten Quran hits and no hadith; Q08 (expects `quran:74:43`) retrieved nine Quran ayat and one hadith, none of them the expected source.
2. **The slow smoke caught a real-corpus incompatibility the fast fixtures could not represent.** `build_surah_aliases` raised on the real registry: the Kemenag Indonesian translation names different surahs identically — `Bukit` covers both 15 (Al-Hijr) and 52 (At-Tur); `hari kiamat` covers 56 and 101; `terbelah` covers 82 and 84 (verified in `source_truth/quran-uthmani-id.json`). The Task 4 conflict guard was correct to refuse a silent wrong mapping, but raising crashed the whole alias build. Fix (b30273e, plan synced 44bd714): a name mapping to several surahs is ambiguous and is excluded from the alias map entirely — exact resolution never guesses. Same pattern as W2, where the slow suite caught the dense-encoder incompatibility.
3. **Exact-reference detection (§18) is perfect on the probe set, including the Arabic surah name against the real archive** — 9/9 positives detected, 11/11 validated; negatives handled by design (detection is pure string->id; index validation rejects non-existent points). Suffix safety (`690b` -> `bukhari:book-10:row-85`) held against real data.
4. **Hits are present but ranked deep — hit_rate vs MRR gap.** id hit_rate@10 0.467 / en 0.500, but mrr@10 only 0.272 / 0.215. Evidence from the per-question CSV: Q01's `bukhari:book-4:row-6` at rank 4 (mrr 0.25), Q12's `bukhari:book-24:row-103` at rank 6 (mrr 0.167), Q18's `bukhari:book-1:row-1` at rank 3, Q22's `quran:2:275` at rank 3. Rank-0 exact prepends cannot help topical (non-reference) questions; ranking quality is the lever W4/W6 attack (routing A/B, synonyms into sparse only, later fusion/rerank).
5. **The baseline is dense-only by design.** The eval CLI defaults to `mode=dense` (v1 guardrail: dense stays default until a fusion/rerank config beats it on graded nDCG@10). BM25 sparse (7650f95) and the balanced facade (cb6a6fc) shipped and are smoke-covered, but `--mode sparse` / `--mode dense+sparse` A/B numbers are deliberately left to W4's Task 4.5 rather than mixed into this baseline.
6. **Review-loop and fix rounds: three this week.** Task 7 (1 fix round): dedupe was not seeded with exact hits, so an exact match could reappear in the merged pool — fixed with an overlap regression test (1e90305). Task 9 (1 fix round): missing `import json` in the eval CLI (f4d9293). Task 10 (real-corpus fix round): the ambiguous-alias exclusion (b30273e, Finding 2). All clean after fix; all plan text synced.

## Decisions

- **Dense-only baseline is the W3 reference point.** Per the v1 guardrail, the default retriever stays dense; improvements must beat this baseline on graded nDCG@10 to change the default.
- **The ar row (0.000) stands as the direct-ar baseline** for the W4 translation experiment via `BalancedRetriever`'s `query_transformer` hook — no tuning was applied to it this week.
- **Ambiguous surah names are excluded from the alias map** (deviation 2026-09-02; commits b30273e/44bd714) — a shared translation name (e.g. `Bukit` = surah 15 and 52) is not resolvable exactly, by design.
- **Baseline artifacts are committed CSVs** (`evaluation/results/2026-09-02-w3-baseline-*.csv`, UTF-8, date-prefixed); every number in this report traces to them.
- **Exact-ref accuracy is reported two ways** per §27: detection-only over positive probes, and validated over all probes (positives resolve in the index; negatives are rejected).

## Next: Week 4

- **Intent & topic classifier** (§16.1) and **query expansion** (ID + AR + optional EN) wired into retrieval.
- **Terminology / synonym normalizer** (§16.2) — verified dictionary preferred; expansion feeds the **sparse** path only (v1 F4).
- **Per-language query routing A/B** (Tasks 4.4-4.5): baseline vs expanded vs routed, per-language metrics — the eval CLI and this baseline are the comparison points (`--mode` A/B included).
- **Arabic translation experiment** via the `query_transformer` hook (mentor's suggestion): translate direct-ar queries and compare against the 0.000 direct-ar baseline row.

### Carry-overs (deferred minors from the review loops + final review)

Deferred minors are tracked in the SDD ledger and carried forward. The final-review fix wave (commits 311da4d/26dfcc6/2be9638) already closed: eval filenames now carry the mode slug, metric labels derive from `--top-k`, the transformer's returned language is re-validated at the facade, the empty-expected skip filter is a tested pure helper, and the brief-verbatim dead imports/vars are gone. The ones still open, with their natural homes:

- Leading-zero references (`QS 02:183`) are not canonicalized — validation rejects them; 2-line fix + test recommended early W4 (Task 4 deferral).
- Excluded ambiguous surah-name aliases are silent at runtime — a `logging.warning` listing dropped keys would restore the old guard's loudness; pair with an ambiguous-name fall-through probe (e.g. `Bukit 15`) in the probe set (Task 10 deferral).
- `dense_en`/`dense_ar` query paths are unexercised in fast tests; the slow smoke covers dense-id only — fold at least one ar and one en query into the W4 smoke so "routing regressed" is separable from "model quality is poor" (Task 5/7 deferral).
- The eval CLI builds the corpus alias maps twice per run (retriever + probes) — build the detector once and pass it in (Task 9 deferral).
- Exact hits are not deduped among themselves (a query repeating the same reference yields duplicate rank-0 hits; only exact-vs-pool overlap is deduped) (Task 7 deferral).
- Pristine-output goal: one pre-existing `qdrant_client` version-check warning in the fast suite (Task 1 deferral).
- Structural, project-wide (deferred to a housekeeping pass, not W3-specific): CWD-relative data loads mirror the W2 `test_golden_set.py` convention; `ROUTABLE_LANGS` duplicates `LANGS`; `RetrievalHit.origin` is `str` not `Literal`; the Arabic-detection regex covers only U+0600–U+06FF.
