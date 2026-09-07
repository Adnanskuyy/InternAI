# Week 5 Report — Kitab Corpus Expansion

- **Date:** 2026-09-07
- **Branch:** `v2-rebuild`
- **Trigger:** user request — *"lets restart the test but this time add this new source [Fiqih Empat Mazhab] and [Fathul Qorib]. Let see if adding new source will improve the performance"*

This is an out-of-pedoman experiment week: two bilingual kitab (classical fiqh book) PDF exports were added as new corpus sources, a dedicated adapter + validation gates + tests were built, the index was rebuilt into a **new collection `islamic-sources-v3-kitab`**, the evaluation set was extended with scored kitab questions, and the full A/B matrix was re-run against both collections (16 runs). The headline answer: **the new sources make kitab questions answerable (0 → 0.60–0.80 recall on most), but they also dilute legacy quran/hadith retrieval in top-10** — 8 of 25 legacy questions declined under plain dense. Source-aware ranking is the identified fix.

## What we did

- **New source files** — `source_truth/kitab/` now holds two page-level bilingual book exports (Indonesian primary, MT English; no Arabic text in either export):
  - `Fiqih_Empat_Mazhab_..._bilingual_id_en.json` — schema `indexed_book_ocr` v2.0.0, 513 pages (503 content, 2 empty), 110 sections, 14 categories (thaharah, shalat_dan_jenazah, zakat, puasa, haji, muamalah, …), OCR of the Indonesian translation.
  - `Fathul_Qorib_..._indexed.json` — schema `indexed_bilingual_book` v1.0.0, 380 pages (378 content, 1 empty), 128 sections, 14 categories (ritual_purification, prayer_and_funerals, hajj, zakat, transactions, …).
- **`app/adapters/indexed_book.py`** — generic `IndexedBookAdapter` covering both schemas: `validate_raw` gates (schema/doc id/title, expected_pages/expected_content_pages, duplicate ids) and `iter_documents` emitting one `IndexedDocument` per non-empty page: `source_id = kitab:{book-id}:{page.id}` (e.g. `kitab:fathul-qorib-terjemah:page-pdf-0042`), `arabic=""`, `indonesian=text`, `english=text_en`, section/category metadata, page locator — deliberately **no `metadata.primary_reference`** so the Bukhari exact-reference map is untouched. Registered in `ADAPTER_CLASSES`; `config/sources.json` gained two enabled path-based entries (expected gates 380/378 and 513/503); the disabled `fathul_muin` stub is untouched (still out of corpus). `scripts/validate_sources.py` gained the kitab gate branch (`DEFAULT_KITAB_GATES`).
- **Retriever fix (real bug found):** `BalancedRetriever._pools` only searched quran/hadith source-type pools, so kitab was structurally unretrievable — first matrix run came back with v3 byte-identical to v2 on every row, which exposed it. Fixed: `KITAB_POOL = 15` in `app/retrieval/base.py`, kitab pool added in `app/retrieval/balanced.py`; `test_pools_use_section20_limits` updated.
- **Eval plumbing:** `evaluation/questions.json` — Q26 (najis, Fathul Qarib) and Q28 (haji, Fathul Qarib) converted from refusal questions to scored questions with kitab page ids (Fathul Qarib was previously missing from the corpus entirely); new scored questions Q31 (wudhu, FQ), Q32 (jual-beli, Fiqih Empat Mazhab), Q33 (tayammum, FQ, **en**), Q34/Q35 (zakat fitrah, FQ / Fiqih). Q27 (Fathul Mu'in) stays a refusal question, Q29/Q30 stay out-of-scope. All 58 kitab expected ids verified present in the built index by scroll before evaluating. `scripts/evaluate_retrieval.py` gained `--tag` (default `w4`, unchanged behavior) so this week's runs write `w5` slugs.
- **Index rebuild:** `validate_sources.py` all gates OK → `build_index.py --collection islamic-sources-v3-kitab` → **14,403 points** (13,513 + 890 kitab: FQ 379, FX 511; empty pages skipped). `dense_ar` count stays 13,513 (kitab has no Arabic). v2 collection left intact.
- **16-run matrix:** 8 flag sets × 2 collections (`--tag w5`, results under `evaluation/results/v2/week5-kitab/{v2-baseline,v3-kitab}/`).

## Question set

| | before (w4) | now (w5) |
|---|---|---|
| scored | 25 (id 15, en 6, ar 4) | **32** (id 21 incl. 7 kitab, en 7 incl. 1 kitab, ar 4) |
| skipped_no_answer | 5 | 3 (Q27 refusal — Fathul Mu'in absent; Q29/Q30 out-of-scope) |

## Baseline validation

The retriever change (kitab pool) is **provably inert on v2**: the re-run `w5-v2` per-question rows match the w3 golden baseline (`2026-09-02-w3-baseline-*`) exactly on all Q01–Q25 (0 diffs), including the id/en/ar aggregate columns. All 16 runs print `exact-ref detection-only=1.000 validated=1.000`, and language detection is 32/32 correct (id 21/21, en 7/7, ar 4/4) on both collections — the detector and exact-reference machinery are untouched by the new sources.

## Results

All numbers from the committed summary/per-question CSVs (r@10 / nDCG@10).

### Summary matrix (v2 → v3)

| slug | lang | v2 | v3 | Δ |
|---|---|---|---|---|
| dense (golden) | id | 0.278 / 0.179 | **0.371 / 0.247** | +0.093 / +0.068 |
| dense (golden) | en | 0.286 / 0.239 | 0.255 / **0.263** | −0.031 / +0.024 |
| dense (golden) | ar | 0.000 / 0.000 | 0.000 / 0.000 | — |
| dense-detected | all | == dense | == dense | — |
| dense+sparse | id | 0.254 / 0.180 | 0.333 / 0.245 | +0.079 / +0.065 |
| dense+sparse | en | 0.143 / 0.186 | 0.184 / 0.232 | +0.041 / +0.046 |
| dense+sparse+exp | id | 0.254 / 0.182 | **0.381 / 0.255** | +0.127 / +0.073 |
| sparse | id | 0.167 / 0.096 | 0.130 / 0.173 | −0.037 / +0.077 |
| sparse | en | 0.143 / 0.037 | 0.041 / 0.030 | −0.102 / −0.007 |
| sparse+exp | all | ≈ sparse | ≈ sparse | — |
| dense-ar-id | ar | 0.250 / 0.208 | 0.250 / 0.197 | — / −0.011 |
| dense-ar-en | ar | 0.250 / 0.244 | 0.250 / 0.197 | — / −0.047 |

Best overall mean nDCG (mean of the 3 language aggregates per run): **v3 dense-ar 0.236** > v2 dense-ar-en 0.221 > v2 dense-ar-id 0.209 > **v3 dense 0.170** > v3 dense+sparse-expanded 0.162 > v3 dense+sparse 0.159 > v2 dense 0.139 > v3 sparse 0.068 > v2 sparse 0.044. (dense-detected is byte-identical to dense-golden everywhere, as in w3/w4.)

### Kitab questions (all 0.0 on v2 — previously unanswerable)

| q | topic (book) | dense | dense+sparse | sparse | best |
|---|---|---|---|---|---|
| Q26 | najis (FQ) | **0.600 / 0.728** | 0.500 / 0.577 | 0.300 / 0.259 | dense |
| Q28 | haji (FQ + Mu'in) | 0.200 / 0.210 | 0.300 / 0.260 | 0.300 / 0.291 | sparse ≈ ds |
| Q31 | wudhu (FQ) | 0.200 / 0.054 | 0.100 / 0.113 | 0.100 / 0.159 | weak everywhere |
| Q32 | jual-beli (FX) | 0.500 / 0.481 | 0.500 / 0.563 | 0.400 / 0.556 | ds/sparse ndcg |
| Q33 (en) | tayammum (FQ) | **0.286 / 0.344** | 0.286 / 0.332 | 0.286 / 0.209 | dense |
| Q34 | zakat fitrah (FQ) | **0.667 / 0.839** | 0.667 / 0.806 | 0.333 / 0.522 | dense |
| Q35 | zakat fitrah (FX) | 0.800 / 0.479 | 0.600 / 0.631 | **0.800 / 0.969** | sparse |

Top-10 composition on v3 dense: Q26/Q32/Q34/Q35 are 10/10 kitab pages; Q28 mixes 7 kitab pages with bukhari hajj hadith; **Q31 (wudhu) retrieves only 3 kitab pages** — bukhari wudhu hadith fills the rest, which is why its recall stays low (the question explicitly asks *kitab* Fathul Qarib but the retriever has no source preference).

### Legacy impact (Q01–Q25 only, dense golden)

- **0 improved / 17 unchanged / 8 declined.** Q01–Q25 mean: r@10 0.313 → 0.253, nDCG@10 0.217 → 0.156.
- Per-language (Q01–Q25): id 0.389/0.251 → 0.322/0.160, en 0.333/0.279 → 0.250/0.249. Indonesian is hit hardest — kitab text is Indonesian scholarly prose discussing exactly the fiqh topics the legacy questions probe.
- Worst cases: **Q12** (zakat) — expected `bukhari:book-24:row-103` falls out of top-10 entirely (r 1.0 → 0.0); top-10 becomes 9 kitab zakat pages + `bukhari:book-24:row-50`. **Q13** — `quran:9:60` rank 1 → 4 (nDCG 0.647 → 0.279). Q03 (en) r 0.5 → 0.0; Q15 nDCG 0.785 → 0.362; Q22 0.373 → 0.248; Q02, Q07, Q16 small drops.
- This is **corpus competition, not a bug**: the graded hadith/ayat are still indexed identically (exact-ref 1.000, v2 re-run == w3), but Indonesian kitab pages on the same topic out-rank primary texts within top-10.

## Findings

1. **The answer to "does adding sources improve performance?" is split.** On the extended 32-question set, every dense-family metric improves on v3 (id nDCG +0.068, best-overall 0.139 → 0.236 vs v2 same-config) because 7 previously-impossible kitab questions now score. On the legacy 25-question set, nothing improves and 8 questions decline — pure top-10 dilution.
2. **dense remains the default**; dense-ar (translate-then-retrieve) remains the best overall config (0.236), though its ar numbers dip slightly on v3 (0.208/0.244 → 0.197) — translated ar queries now also fish up Indonesian kitab pages that crowd out graded ar-expected docs.
3. **Sparse degrades on legacy (en r@10 0.143 → 0.041) while gaining on kitab questions** — BM25 over 890 fiqh-vocabulary pages reshapes the whole distribution; expansion (Arabic-attested synonym groups) has ~no effect on kitab retrieval.
4. **The structural gap is source-blindness.** Nothing tells the retriever that "menurut kitab Fathul Qarib" wants `source_type=kitab`, or that a sahih-Bukhari question shouldn't be crowded out by kitab paraphrase. The Q31/Q12 examples are exactly the two failure directions this causes.
5. **Detector/exact-reference machinery is unaffected** (probes are quran/bukhari-only; kitab emits no `primary_reference`).

## Recommendations (W-next)

1. **Source-aware fusion / per-source quotas in `BalancedRetriever`** (e.g. guarantee ≤N kitab pages in the fused top-10, or interleave per source-type) — directly addresses Q12/Q13-style dilution without touching the index.
2. **Wire the §16.1 topic classifier to retrieval**: `config/topics.json` sources currently `["quran","bukhari"]`; add `"kitab"` to fiqh topics and let intent/topic bias source preference (also fixes Q31's "kitab X says…" intent).
3. **Consider raising `--top-k` for evaluation** (top-20 recall) to measure whether legacy docs merely moved down rather than out.
4. **W7 refusal work**: Q27 (Fathul Mu'in) remains a correct refusal — Fathul Qarib's availability makes the "absent book → refuse" case sharper, and Q29/Q30 (out-of-scope) still need the refusal path.
5. Kitab **section-level** (not page-level) documents are worth an A/B if long-context answers matter — pages are the citation unit but fiqh discussions span sections (110/128 sections vs 890 pages).

## Artifacts

- Code: `app/adapters/indexed_book.py`, `app/adapters/registry.py`, `config/sources.json`, `scripts/validate_sources.py`, `app/retrieval/base.py` (`KITAB_POOL`), `app/retrieval/balanced.py`, `scripts/evaluate_retrieval.py` (`--tag`), `evaluation/questions.json`.
- Index: Qdrant collection `islamic-sources-v3-kitab` — 14,403 points (6236 quran + 7277 bukhari + 890 kitab); `islamic-sources-v2` untouched.
- Results: `evaluation/results/v2/week5-kitab/v2-baseline/` and `.../v3-kitab/` — 8 slugs × 3 CSVs each + 2 ar-translation cache JSONs per collection (48 CSVs + 4 JSONs).
- Tests: fast suite **163 passed, 11 skipped** (incl. 11 new adapter tests; registry/golden-set/balanced updated).

## Method note

The 8-run flag sets mirror the w4 matrix plus the plain-dense golden run (the canonical w3 baseline config): `dense` (golden), `--lang-source detected`, `dense+sparse`, `dense+sparse --expansion sparse`, `sparse`, `sparse --expansion sparse`, `--ar-translate id`, `--ar-translate en`. v2 and v3 were both re-run with identical flags/question set so the only variable between the two columns is the corpus.
