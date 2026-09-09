# Week 4.2 Report — Arabic Normalization + Embedding Upgrade

- **Date:** 2026-09-09
- **Branch:** `v2-rebuild`
- **Spec:** [docs/superpowers/specs/2026-09-07-week42-arabic-normalization-design.md](../specs/2026-09-07-week42-arabic-normalization-design.md)
- **Plan:** [docs/superpowers/plans/2026-09-07-week42-arabic-normalization.md](../plans/2026-09-07-week42-arabic-normalization.md)
- **Predecessors:** Week 4 (query understanding) → Week 4.1 (kitab corpus expansion, `islamic-sources-v3-kitab`, 14,403 points)

Week 4.2 (out-of-pedoman experiment week, second round) is complete: the Arabic-aware normalizer landed at both pipeline ends, bge-m3 became a benchmark-gated alternative dense encoder, the Arabic eval set grew 4 → 10 questions, and a 16-run ablation matrix (4 collections × 4 Week-4-standard eval flag sets) was run over the v3 corpus. **Headline: explicit non-adoption.** The best machine-translation-free config (`bge-m3` + light normalization at both ends) lifts direct-Arabic retrieval from 0.000 to **r@10 0.183 / nDCG@10 0.148** — real progress, but the spec's ≥0.50 gate fails by ~2.7×, bge-m3 collapses the en leg, and no candidate stays within ±0.02 nDCG of the incumbent on the legacy subset. **Week 4 defaults stay** (dense e5-base; `--ar-translate en` for ar); the "normalize at both ends" direction is recorded as a validated-but-unfinished learning for a future dedicated-Arabic-encoder revisit.

## What we did

Six commits on `v2-rebuild`, executed task-by-task per the plan (Tasks 1–8):

```
ef27923 docs(w42): W4.2 ablation matrix artifacts (16 runs, 4 collections)
5f1c7c9 test(w42): expand evaluation/questions.json (+6 ar questions Q36-Q41)
74f9fe9 feat(w42): BGE3Dense encoder + --dense-model on build/eval (bge-m3, no prefixes)
5f095ab feat(w42): --norm-ar query-side embedding/sparse normalization by lang=ar
40bd8e5 feat(w42): --normalize-ar index-side (search_ar light tier)
62387ef feat(w42): arabic normalizer light/full with unicode-range tests
```

- **`app/indexing/arabic_normalizer.py`** (Task 1) — pure `light()` (strips harakat U+064B–065F incl. shadda, Quranic marks U+0610–061A/U+06D6–06ED, superscript alef U+0670, tatweel; unifies أ إ آ ٱ → ا, ة → ه, ى → ي, ؤ → و, ئ → ي; NFKC; whitespace collapse; idempotent) and `full()` (light + standalone Arabic-stopword token removal for the BM25 path), plus exported `AR_DIACRITICS_PATTERN`. ~20 unit tests.
- **Index-side wiring** (Task 2) — `normalize_sources(resolved, normalize_ar=False)`; `build_index.py --normalize-ar` applies `light` to `search_ar` in both emit sites (`_indexed`, `_merge_quran`). Defaults untouched: `test_search_ar_raw_by_default` asserts byte-raw `search_ar` when off.
- **Query-side wiring** (Task 3) — `DenseRetriever(norm_ar=...)` applies `light(query)` only when `lang=="ar"` and tier `light`; `BM25Retriever` accepts the `full` tier the same way; `evaluate_retrieval.py --norm-ar {off,light,full}` (default `off`) threads it; `compose_slug` appends `-normlight` only when non-off, so Week 4 slug formats are reproduced verbatim at defaults.
- **`BGE3Dense` + `--dense-model {e5-base,bge-m3}`** (Task 4) — bge-m3 (1024-dim) with **no** input prefixes on either side (e5's `passage:`/`query:` prefixes do not apply); vector size flows from the encoder (`dense.dim`); index time reads the model from the flag. bge-m3's native sparse was **deliberately deferred** (plan Task 5): the matrix keeps fastembed BM25 everywhere so the sparse leg stays comparable across models.
- **Eval-set expansion** (Task 6) — Q36–Q41 appended to `evaluation/questions.json` (all `ar`, colloquial/Gulf-Levantine phrasings like "ايشي", "اشلون", "ليش"), with goldens **copied from twin legacy questions** (Q36←Q01, Q37←Q02, Q38←Q05, Q39←Q12 family, Q40←Q09, Q41←Q28's bukhari grades) so cross-language scores stay comparable. Q01–Q35 untouched (frozen).
- **Smoke build + 16-run matrix** (Tasks 7/7b) — a bge-m3+normalization smoke collection validated the untested paths on 2026-09-08 (lazy load, both-ends normalization, kitab exclusion from ar vectors), then the full 4×4 matrix ran on 2026-09-09: collections `islamic-sources-w42-{base-e5-noff, base-e5-nlight, bge-noff, bge-nlight}` (each 14,403 points: 6,236 quran + 7,277 bukhari + 890 kitab), each evaluated with `dense`, `dense+sparse`, `sparse`, and `dense --ar-translate en` — 16 runs, 16 committed CSV triplets + README + console.log + the 10-entry MT cache under `evaluation/results/v2/w42-matrix/`. The runner is a PowerShell port (`docs/superpowers/plans/tasks/w42-matrix.ps1`) of the plan's bash loop (no WSL on the host).

## Question set

| | Week 4 | Week 4.1 | now (W4.2) |
|---|---|---|---|
| scored | 25 (id 15, en 6, ar 4) | 32 (+7 kitab) | **38** (+6 ar Q36–Q41) |
| skipped_no_answer | 5 | 3 | 3 (Q27 refusal, Q29/Q30 out-of-scope) |
| ar scored | 4 | 4 | **10** (4 legacy + 6 colloquial) |

Every run evaluates 38 scored questions: id 21 (15 legacy + 6 kitab), en 7 (6 legacy + Q33 kitab), ar 10. The colloquial twins mirror legacy topics (thaharah ×2, salat, zakat, sawm, hajj) with copied grade dicts.

## Baseline validation

No default-run drift. The matrix `dense` run on `islamic-sources-w42-base-e5-noff` is the Week-4 default config (dense e5-base, normalization off) rebuilt on identical corpus content:

- **Summary rows byte-identical to the Week 4.1 golden dense run** (`2026-09-07-w5-dense-summary.csv`): id 0.371/0.247 (21 questions) and en 0.255/0.263 (7 questions) match to full float precision. The ar row differs only because the ar set grew 4 → 10: nDCG 0.016 vs 0.000 (Q37/Q40 pick up graded partial credit at r@10 0.000).
- **Per-question rows: 29/32 shared scored questions byte-identical**; Q04, Q17, Q18 differ only in equal-score neighbor swaps inside the `retrieved` list (e.g. `quran:23:5`/`quran:70:29` trading ranks 5–6) with **zero metric impact** — dense cosine tie jitter, not drift.
- Claim backed by the plan's Task 2 default test (`test_search_ar_raw_by_default` — `search_ar` stays byte-raw at defaults) plus the full-suite gate.
- **Legacy-subset reproduction:** filtering `per-question.csv` rows on the Q01–Q25 id range (Week 4.1's method — the summary CSV mixes kitab questions Q26–Q35 in, so wholesale aggregates are not legacy-comparable) reproduces exactly the Week 4.1 report's legacy-impact numbers for the default config: id 0.322/0.160, en 0.250/0.249. Week 4's wholesale numbers (id 0.389/0.251, en 0.333/0.279) sit on the 13.5k-point pre-kitab corpus and are therefore **not** compared directly anywhere below; all legacy comparisons use the Q01–Q25 filter.
- **Repeatability across independent builds:** the w42-smoke leg (`2026-09-08-w42-dense-normlight-bge3-*`, built into `islamic-sources-w42-smoke` the day before) is **byte-identical on all three CSVs** (summary, per-question, exact-ref) to the matrix's `dense-normlight-bge3` run on `islamic-sources-w42-bge-nlight` — same recipe, different day, different collection, identical bytes. The bge-m3+normalization pipeline is fully deterministic on this corpus.
- **Exact-reference machinery (§27):** all 16 runs print `exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000` in the committed `console.log` — detection and validation are untouched by normalization, model swap, or translation. (Quoted from console.log per convention; the 12-row exact-ref CSVs mix negative-probe semantics and are not recomputed here.)

## Results matrix

All numbers from the committed CSVs (r@10 / nDCG@10, 3 decimals). "Legacy" = Q01–Q25 subset re-derived from per-question rows (id 15, en 6, ar 4); "overall" = unweighted mean nDCG@10 over all 38 scored rows (Week-4 guardrail convention).

### 12 runs without `--ar-translate` (the gate table)

| run (collection × flags) | ar r@10 | ar nDCG | legacy id r@10 | legacy id nDCG | legacy en r@10 | legacy en nDCG | legacy overall nDCG | overall nDCG |
|---|---|---|---|---|---|---|---|---|
| dense (e5 noff) | 0.000 | 0.016 | 0.322 | 0.160 | 0.250 | 0.249 | 0.156 | 0.189 |
| dense-sparse (e5 noff) | 0.000 | 0.016 | 0.289 | 0.147 | 0.167 | 0.215 | 0.140 | 0.182 |
| sparse (e5 noff) | 0.000 | 0.000 | 0.033 | 0.059 | 0.000 | 0.000 | 0.035 | 0.101 |
| dense-normlight (e5) | 0.050 | 0.029 | 0.322 | 0.160 | 0.250 | 0.249 | 0.156 | 0.193 |
| dense-sparse-normlight (e5) | 0.050 | 0.028 | 0.289 | 0.147 | 0.167 | 0.215 | 0.140 | 0.185 |
| sparse-normlight (e5) | 0.000 | 0.022 | 0.033 | 0.059 | 0.000 | 0.000 | 0.038 | 0.107 |
| dense-bge3 (bge noff) | 0.100 | 0.056 | 0.289 | 0.150 | 0.167 | 0.146 | 0.144 | 0.177 |
| dense-sparse-bge3 (bge noff) | 0.100 | 0.049 | 0.289 | 0.145 | 0.167 | 0.134 | 0.135 | 0.177 |
| sparse-bge3 | 0.000 | 0.000 | 0.033 | 0.059 | 0.000 | 0.000 | 0.035 | 0.101 |
| **dense-normlight-bge3** | **0.183** | **0.148** | 0.289 | 0.150 | 0.167 | 0.146 | 0.162 | **0.201** |
| dense-sparse-normlight-bge3 | 0.183 | 0.141 | 0.289 | 0.145 | 0.167 | 0.134 | 0.155 | **0.201** |
| sparse-normlight-bge3 | 0.000 | 0.025 | 0.033 | 0.059 | 0.000 | 0.000 | 0.038 | 0.108 |

### 4 translation anchors (`--mode dense --ar-translate en`)

| run | ar r@10 | ar nDCG | legacy overall nDCG | overall nDCG |
|---|---|---|---|---|
| dense-ar-en (e5 noff) | **0.193** | 0.128 | **0.1875** | **0.219** |
| dense-ar-en-normlight (e5) | 0.193 | 0.128 | 0.1875 | 0.219 |
| dense-ar-en-bge3 | 0.173 | **0.151** | 0.149 | 0.202 |
| dense-ar-en-normlight-bge3 | 0.173 | 0.151 | 0.149 | 0.202 |

Sanity holds: every `--ar-translate` run's id/en rows are byte-identical to its no-MT sibling (the transformer touches ar-routed queries only), e.g. dense-ar-en keeps id 0.371/0.247, en 0.255/0.263.

Overall ranking (best first): dense-ar-en (e5) 0.219 > dense-ar-en-bge3 0.202 > dense-normlight-bge3 = dense-sparse-normlight-bge3 0.201 > dense-normlight 0.193 > dense 0.189 > dense-sparse-normlight 0.185 > dense-sparse 0.182 > dense-bge3 = dense-sparse-bge3 0.177 > sparse-normlight-bge3 0.108 > sparse-normlight 0.107 > sparse = sparse-bge3 0.101.

## Findings

1. **Gate (a) fails decisively: best MT-free Arabic recall is 0.183 vs the required 0.50.** The ranking of the no-MT ar legs is exactly the "more Arabic-aware machinery, better ar" ladder: e5 noff 0.000 → e5 + both-ends light 0.050 → bge-m3 noff 0.100 → **bge-m3 + both-ends light 0.183** (0.148 nDCG). Each ingredient adds a step; neither gets close to the gate on 10 questions. 0.183 = Q17 (1.0) + Q39 (0.5) + Q40 (0.33) — three of ten questions, of which only one is a legacy question.

   **Q41 structural-zero caveat:** one of those ten ar questions is unreachable on the no-MT legs by construction — Q41's goldens are exclusively kitab pages, and kitab points carry empty `search_ar` → no ar dense/sparse vector (`app/indexing/indexer.py` skips empty fields). On the reachable 9 the best no-MT r@10 is ≈0.203, so the miss-by-~2.7× framing above includes one structurally zero question. MT-anchored runs hit Q41 only because `--ar-translate en` reroutes ar queries as `en`, which kitab pages do have vectors for.
2. **The normalized-bge direct-ar run is now competitive with — and on nDCG better than — the translation workaround.** dense-normlight-bge3 ar nDCG 0.148 beats the Week-4 default anchor dense-ar-en (e5) at 0.128, and its Q17 ranks the graded docs at nDCG 0.93 — the best ar row anywhere in the matrix (translation's best Q17 is 0.79). Error profiles are complementary: normalization hits Q39/Q40 (colloquial zakat/sawm), MT hits Q36/Q41 (wudhu/hajj); only Q17 moves under both. Translation still wins r@10 (0.193 vs 0.183) and carries bge+MT to the best ar nDCG overall (0.151).
3. **bge-m3 is not a drop-in dense default (gate b fails on the default tier):** on the normalization-off tier it *regresses* vs e5-base (dense overall 0.177 vs 0.189, −6.4% relative; dense-sparse −2.9%), and its en leg collapses — full-set en nDCG 0.263 → 0.141, en r@10 0.255 → 0.163; legacy en nDCG 0.249 → 0.146. Its only wins appear on the normalization-light tier (+0.008 dense / +0.016 dense-sparse overall = +4.4% / +8.6% relative), and those are bought by the same en collapse. There is no tier where bge-m3 improves id/en; its value is confined to the ar slice.
4. **Legacy guardrail (gate c): the incumbent configs are the legacy best, and every candidate regresses beyond ±0.02.** Best legacy overall nDCG among all 16 runs = 0.1875 (dense-ar-en, byte-tied with dense-ar-en-normlight) — i.e. the Week-4 default itself. bge candidates sit −0.025…−0.053 below it (legacy en nDCG 0.249 → 0.134–0.146). e5-normlight's legacy id/en rows are byte-identical to the default (normalization touches `search_ar`/ar queries only, so it is id/en-inert by construction — trivial gate-c pass under the id/en-only reading) — but its legacy ar rows still miss Q17, and gate (a) fails regardless.
5. **Index-side-only normalization already un-breaks the Week 4 sparse inertness finding — microscopically.** W4 Finding 3: plain-Arabic dictionary variants had zero overlap with the diacritized BM25 index. The normlight index is built from `light(search_ar)`, so unnormalized ar queries now overlap: sparse-normlight ar nDCG 0.022 vs 0.000 (Q04 0.08, Q37 0.14 — graded partial credit, still r@10 0.000). The `full` tier (stopword removal) on BM25 queries was never exercised in this matrix (`--norm-ar light` gives BM25 `off` by design) — that is the untested next step.
6. **The sparse leg is model-invariant as designed.** e5 and bge sparse rows are byte-identical on the noff tier (fastembed BM25 everywhere — the bge native-sparse deferral holds). On the normlight tier they differ only in one colloquial-ar partial-credit row (Q37 nDCG 0.145 vs 0.173, ar aggregate 0.022 vs 0.025) — BM25 tie jitter, no recall impact.
7. **Colloquial Arabic is the remaining wall.** Q37/Q38 (Gulf/Levantine spellings) never reach r@10 > 0 in any of the 16 runs; Q04/Q08/Q25 (legacy ar, non-Q17) also stay 0.000 across every config, MT included — consistent with Week 4, where only Q17 of 4 legacy ar questions ever hit. Normalization fixed vector *symmetry*, not *semantic* coverage of dialect or of graded-bukhari ar phrasing.
8. **Kitab dilution (Week 4.1 finding #1) is untouched**, as predicted by the spec's risk note: kitab docs have no Arabic, so normalization is inert on them; the legacy id/en declines that motivated source-aware fusion (legacy id nDCG 0.251 → 0.160 vs the w4-era corpus) are identical in this matrix's default rows.

## Adoption decision

**Explicit non-adoption — the third spec §Design-4 outcome applies.** All four gates, verbatim from the spec's success gates:

| gate | criterion | verdict | evidence |
|---|---|---|---|
| a | ar r@10 ≥ 0.50 without `--ar-translate` | **FAIL** | best 0.183 (dense-normlight-bge3); miss by 0.317 |
| b | bge-m3 ≥ e5-base by ≥3–5% nDCG@10 on same tier | **FAIL on noff tier; PASS-on-paper on nlight tier (rejected — gate (a) failed and en collapsed)** | noff tier: −6.4% (dense); nlight tier: +4.4% dense / +8.6% dense-sparse — only wins are on the tier whose premise (gate a) failed, bought by an en collapse (0.263 → 0.141) |
| c | legacy id/en within ±0.02 nDCG of current best | **FAIL (candidates)** | best legacy = incumbent dense-ar-en 0.1875; bge candidates −0.025…−0.053; e5-normlight id/en byte-identical to default (trivial pass) but fails (a) |
| d | full test suite green | **PASS** | `uv run pytest -q` → 190 passed, 11 skipped in 6.39 s |

Per the plan's adoption logic: since gate (a) fails, neither the "adopt all" branch nor the "normalization-only" branch (which itself requires (a)+(c)) can fire. **Consequences:**

- No default changes: dense model stays `intfloat/multilingual-e5-base`, `--norm-ar off`, `--normalize-ar off`, `--ar-translate en` remains the ar preprocessing default. `config/qdrant.json` untouched (no adoption commit).
- Week 4.2 is recorded as a **negative result with evidence**: the researched direction ("normalize identically at index and query time") is directionally validated — each added ingredient (light tier, bge-m3) bought a real ar step (0.000 → 0.050 → 0.100 → 0.183 r@10; ar nDCG 0.148 already beats the e5 MT anchor's 0.128) — but the 0.50 target needs more than these levers on this corpus/model pair.
- The spec file is finalized and not retro-edited; this report is the record of the gate outcomes.

## Recommendations (W-next)

1. **Source-aware fusion for kitab dilution (Week 4.1 finding #1) — the top structural item, fits Week 5's officially-scheduled scope.** Per-source quotas / interleave in `BalancedRetriever` (e.g. cap kitab pages in the fused top-10) addresses the largest measured loss in this matrix too: legacy id nDCG 0.160 vs the w4-era 0.251, worth far more nDCG than anything on this week's axes.
2. **Sparse tier + reranker revisit:** the index-side-only result (Finding 5) says the symmetry bug is half-fixed at the BM25 level — next step is `full`-tier normalized BM25 queries (stopword-stripped) plus normalized sparse fusion, and separately re-trialing the reranker on top of the fused list (v1 W6 found it net-negative on raw dense; the fused list is a different input).
3. **Arabic leg needs a different lever, not more of the same:** carry forward the "normalize at both ends" learning and revisit with (i) a dedicated Arabic encoder (Arabic-pretrained embedding model) or (ii) query-side ar→en normalization *inside* the pipeline rather than as an eval flag. Meanwhile keep `--ar-translate en` as default. Before re-gating, grow the ar set: 10 questions with 0.183 r@10 ≈ 2 questions' worth of movement — the gate number is noisy at this size. Design rule for the expansion: no-MT-leg ar golden questions must have goldens with non-empty `search_ar` (quran/bukhari); record kitab-golden ar questions as structural zeros if kept.
4. **bge-m3 only behind per-language routing:** a config like ar→(bge + normlight), id/en→e5-base could combine Finding 2's ar nDCG win with Finding 3's en preservation — but that is a routing/architecture change with its own regression surface, not a default flip; park it until the ar set grows.
5. **W7 refusal work unchanged:** Q27/Q29/Q30 behavior is byte-identical across all 16 runs (skip paths untouched); Fathul Mu'in data still pending.

## Artifacts

- **Code:** `app/indexing/arabic_normalizer.py`, `app/indexing/normalizer.py`, `app/indexing/embedding.py` (`BGE3Dense`), `app/retrieval/dense.py`, `app/retrieval/sparse.py`, `scripts/build_index.py`, `scripts/evaluate_retrieval.py` (`--norm-ar`, `--dense-model`), `evaluation/questions.json` (Q36–Q41), `tests/test_arabic_normalizer.py`, `tests/test_query_normalization.py`, `tests/test_bge_dense.py` (+ normalizer search_ar tests).
- **Index:** Qdrant collections `islamic-sources-w42-{base-e5-noff, base-e5-nlight, bge-noff, bge-nlight}` — 14,403 points each; `islamic-sources-v2` and `islamic-sources-v3-kitab` untouched.
- **Results:** `evaluation/results/v2/w42-matrix/` — 16 CSV triplets (`2026-09-09-w42-{slug}-{summary,per-question,exact-ref}.csv`), `README.md` (matrix definition), `console.log` (captured stdout, incl. all 16 sanity lines), `2026-09-09-w42-ar-translations-en.json` (10-entry MT cache); `evaluation/results/v2/w42-smoke/` — 1 triplet (2026-09-08).
- **Runner:** `docs/superpowers/plans/tasks/w42-matrix.ps1` (PowerShell port of the plan's bash matrix loop).
- **Tests:** fast suite **190 passed, 11 skipped** in 6.39 s (was 163 passed / 11 skipped before W4.2; +6 eval-set, +normalizer/query/model tests).

## Method note

- **Aggregates** come from each run's committed `summary.csv` (language rows: ar 10 / en 7 / id 21 questions). **Legacy-subset numbers** are recomputed by filtering `per-question.csv` on the Q01–Q25 id range (15 id + 6 en + 4 ar rows), exactly mirroring the Week 4.1 report's method — summary aggregates mix kitab questions Q26–Q35 and are not legacy-comparable. **Overall nDCG** is the unweighted mean nDCG@10 over all 38 scored per-question rows (the Week-4 guardrail convention), not the mean of language aggregates.
- **Sanity lines are quoted from the committed `console.log`** (`exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000`, 16/16 runs); the 12-row `exact-ref.csv` per-row `detected` column mixes negative-probe semantics and is deliberately not recomputed.
- **Byte-identity claims** were checked programmatically against the Week 4.1 golden dense artifacts (`2026-09-07-w5-dense-*.csv`) and the smoke triplets, as documented under Baseline validation. Dense tie jitter (3 equal-score neighbor swaps in `retrieved`, zero metric impact) is the only difference.
- **bge-m3 operations:** builds/evals require `HF_HUB_OFFLINE=1` (SentenceTransformer hub quirk) and `--batch-size 8` (6 GB GPU WDDM VRAM thrash lessons from the first builds); bge-m3 model cache ~2.3 GB. The matrix runner is `w42-matrix.ps1` because the host has no WSL (the plan's bash loop was ported verbatim to PowerShell).
- **Dates:** smoke leg ran 2026-09-08 (pre-rebuild validation), matrix ran 2026-09-09; the README header carries the plan date (2026-09-07) for week identification. Slug grammar: `-normlight` = normalization on at both ends (index build + `--norm-ar light` eval), `-bge3` = dense model bge-m3; sparse-only legs are fastembed-BM25-only regardless of the dense-model flag (slug keeps the suffix for run accounting).
- The derivation one-off for this report's tables was throwaway (temp dir, not committed); every number above traces to the committed CSVs.
