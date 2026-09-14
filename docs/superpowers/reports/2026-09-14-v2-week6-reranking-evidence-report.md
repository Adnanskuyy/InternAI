# Week 6 Report — Reranking & Evidence

**Dates:** 2026-09-14 · **Branch:** `v2-rebuild` · **Spec:** `docs/superpowers/specs/2026-09-14-v2-week6-reranking-evidence-design.md` · **Plan:** `docs/superpowers/plans/2026-09-14-v2-week6-reranking-evidence.md` · **Milestone:** `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (§Week 6)

## 1. What we did

Pedoman §29 Week 6 (Reranking & Evidence; §§19, 21) implemented end to end, TDD, per-task review:

1. **RRF fusion in `BalancedRetriever`** (§19) — `fusion="rrf"` (default when both paths present, `rrf_k=60`) fuses dense + sparse rankings per source-balanced pool; legacy `fusion="interleave"` kept for compatibility.
2. **Evidence Object** (§21) — `app/rag/evidence.py`: `Evidence` dataclass + `build_evidences(hits, limit=10)` mapping payload → `evidence_id` (`EV-001`…), `source_id`, `source_type`, `source_name`, `reference`, `arabic`, `indonesian` (english fallback), `score`, `raw_locator`; wired into `ConversationPipeline.ask()` (`TurnResult.evidences`), every evidence traceable to the raw file.
3. **Opt-in cross-encoder reranker** — `CrossEncoderReranker` (`BAAI/bge-reranker-base`, lazy `sentence_transformers.CrossEncoder` load) + `RerankedRetriever` wrapper (§19 measured-optional).
4. **Eval CLI flags** — `scripts/evaluate_retrieval.py --fusion {none,rrf,interleave}` and `--rerank [MODEL]` for the 4-way matrix.
5. **4-way retrieval matrix** — A dense / B sparse / C dense+sparse RRF / D C+rerank on `islamic-sources-v3-kitab`, 38 graded questions (3 skipped refusal/out-of-scope → W7), 12 committed CSVs.
6. **Guardrail evaluation** (v1 rule: default retriever must be the measured best on graded nDCG@10) + this report + milestone sync.

Code commits this week (base `113301e`): `fe71411` RRF fusion, `91b7dbd` Evidence Object, `e1dc76d` reranker + wrapper, `a4231d0` eval CLI flags, `1501d26` 4-way matrix artifacts.

## 2. Metric table (per language, from summary CSVs)

Source: `evaluation/results/v2/week6/2026-09-14-w6-*-summary.csv` (A dense / B sparse / C dense+sparse RRF / D C+rerank, `BAAI/bge-reranker-base`).

### nDCG@10

| Lang | A dense | B sparse | C rrf | D rrf+rerank |
|---|---|---|---|---|
| id | **0.247** | 0.173 | 0.227 | 0.204 |
| en | 0.263 | 0.030 | 0.150 | **0.382** |
| ar | 0.016 | 0.000 | 0.016 | 0.021 |

### Recall@10

| Lang | A dense | B sparse | C rrf | D rrf+rerank |
|---|---|---|---|---|
| id | **0.371** | 0.130 | 0.319 | 0.303 |
| en | 0.255 | 0.041 | 0.184 | **0.378** |
| ar | 0.000 | 0.000 | 0.000 | 0.000 |

### MRR@10

| Lang | A dense | B sparse | C rrf | D rrf+rerank |
|---|---|---|---|---|
| id | 0.278 | 0.202 | 0.279 | 0.280 |
| en | 0.306 | 0.036 | 0.214 | **0.464** |
| ar | 0.000 | 0.000 | 0.000 | 0.000 |

Guardrail probe metrics: `exact-ref detection-only (positive probes) = 1.000`, `validated (all probes) = 1.000` on all four runs — exact-reference guardrail intact.

## 3. Guardrail verdict — dense default KEPT

- **C (RRF) ≤ A (dense) on every language:** id 0.227 vs 0.247, en 0.150 vs 0.263, ar 0.016 = 0.016. RRF adds no gain over dense.
- **D (RRF+rerank) > A only on en** (nDCG@10 0.382 vs 0.263, recall@10 0.378 vs 0.255, MRR@10 0.464 vs 0.306) **but < A on id** (0.204 vs 0.247; recall@10 0.303 vs 0.371 — reranking actively hurts id recall). The ar delta (0.021 vs 0.016) is noise given 0.000 recall everywhere.
- **Decision:** rerank **not adoptable as global default**; dense stays default. Per-language routing (en → rerank) is a candidate but **out of scope pending user approval**.

## 4. Task 6.4 decision — fusion tuning SKIPPED

Guardrail precondition ("only if it beats pure RRF / dense") not met: C (RRF) ≤ A (dense) on every language, so query-length-aware weight tuning starts from a baseline that never wins. **Skipped with documented reason**; no tuned fusion was attempted.

## 5. Evidence Object confirmation — spot-check against live Qdrant

REPL assertion through `BalancedRetriever.fetch_by_source_id` (`http://localhost:6333`, collection `islamic-sources-v3-kitab`, status green), 3 sample hits → `build_evidences([hit])`:

- `quran:2:183` → `raw_locator` = merged id+en list (`quran-uthmani-id.json`, `quran-uthmani-en.json`), indonesian non-empty
- `bukhari:book-1:row-1` → `raw_locator.file = bukhari_1.json`, indonesian non-empty
- `kitab:fathul-qorib-terjemah:page-pdf-0023` → `raw_locator.file = Fathul_Qorib_bilingual_id_en_indexed.json`, indonesian non-empty

Output: `SPOT-CHECK OK: 3/3 raw_locator.file non-empty, indonesian (or english fallback) non-empty`.

**Fix found by the spot-check:** live merged-Quran payloads store `raw_locator` as a **list** (id + en locators); `build_evidences` did `dict(raw_locator)` which crashed with `ValueError: dictionary update sequence element #0 has length 3; 2 is required`. Fixed (`_normalize_raw_locator` wraps lists as `{"items": [...]}` + `Evidence.has_raw_file()`) with TDD tests (`test_build_evidences_accepts_list_raw_locator`, `test_has_raw_file`); every evidence still carries a non-empty `raw_locator.file` across dict and list shapes.

## 6. Carry-over findings

- **Arabic rows carry near-zero signal this week:** ar recall@10 = 0.000 in **all four modes** (nDCG@10 ≤ 0.021). Sparse mode returned **empty retrieved lists** for ar queries Q36–Q38, Q40, Q41 (fastembed BM25 + harakat-insensitive synonyms vs diacritized index, W4 known effect). ar questions may need query-side Arabic handling; out of scope.
- **F2 near-dup status on the v2 corpus** carried from W5: near-duplicate graded rows still inflate/deflate exact-match metrics; unchanged this week.
- **Sparse (B) is dramatically weak on en** (nDCG@10 0.030): the RRF blend inherits this drag — the main reason C < A on en/id.
- **Kitab dilution** (W5 finding 5.4) persists in dense top-10; fusion/rerank did not lift it this week.

## 7. Next week — W7 answer & verification

Structured answer from evidence only (§22), structured output (§23), claim verifier vs evidence (never infer from retrieval absence), citation validator (`evidence_id` back-references), source-capability handling for disabled sources (§26). The Evidence Object + citation-metric groundwork from W5/W6 is the scoring base.

## 8. Artifacts

- `evaluation/results/v2/week6/2026-09-14-w6-{dense,sparse,dense-sparse-rrf,dense-sparse-rrf-rerank}-{summary,per-question,exact-ref}.csv` (12 files, commit `1501d26`)
- Code: `fe71411`, `91b7dbd`, `e1dc76d`, `a4231d0`; spec `113301e`
- Golden set: `evaluation/questions.json`; CLI: `scripts/evaluate_retrieval.py --tag w6`
- Working detail: `.superpowers/sdd/2026-09-14-v2-week6-reranking-evidence/` (task reports; git-ignored scratch)

## 9. Method note

Fast suite at report time: `uv run pytest -m "not slow" -q` → **282 passed, 12 deselected** (slow marker registered in `pyproject.toml`, gated by `RUN_SLOW=1`). Eval CLI defaults: `--collection islamic-sources-v3-kitab`, `--top-k 10`, `--tag w6`, `--lang-source golden`, `--expansion none`, `--ar-translate none`, `--norm-ar off`, `--dense-model e5-base`; run D loaded dense (199 weights) + reranker (201 weights) from HF cache (no new download).
