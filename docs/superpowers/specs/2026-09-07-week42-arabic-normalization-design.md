# Week 4.2 — Arabic Normalization + Embedding Upgrade (A+C)

- **Date:** 2026-09-07
- **Branch:** `v2-rebuild`
- **Predecessors:** Week 4 (query understanding) → Week 4.1 (kitab corpus expansion, `islamic-sources-v3-kitab`, 14,403 points)
- **Out-of-pedoman experiment week** (like Week 4.1), triggered by mentor feedback that Week 4 results were "not impressive" and Arabic remained the weakest leg.

## Goal

Make Arabic retrieval fundamentally work at the vector level instead of relying solely on the `--ar-translate` machine-translation workaround. Research (arXiv 2506.06339 Arabic embedding study; QIAS 2025 Islamic-QA winner pipeline; arabic-rag-qa reference repo) converged on one dominant factor: **Arabic-aware normalization applied identically at index time and query time**. The project's own Week 4 evidence matches this exactly — Qur'an index text is fully-vocalized Uthmani script while user queries are plain Arabic, embedding them into different vector regions and making synonym expansion inert on the sparse path.

## Success gates

1. Arabic r@10 ≥ 0.50 on the expanded Arabic eval set, **without** machine translation.
2. Winning config must not regress legacy id/en beyond noise (±0.02 nDCG@10 vs current best).
3. bge-m3 adopted only if it beats e5-base by ≥3-5% nDCG@10 on the same normalized index.
4. Every decision backed by a committed CSV artifact from the ablation matrix.
5. Full test suite green.

## Scope (user-approved)

- Arabic normalizer (two tiers)
- bge-m3 swap, behind the §gate 3
- Expanded Arabic eval set (4 → ~10 questions)
- **Out of scope:** cross-encoder reranker (v1 Week 6 found it net-negative; revisit separately), source-aware fusion for kitab dilution (Week 4.1 finding — separate work item), Fathul Mu'in (data still pending), LLM/answer generation.

## Approach (A + C combined)

Option A = normalizer as a hard pipeline stage (index + query, dense light-tier, BM25 full-tier).
Option C = parallel ablation harness — build the eval set + matrix runner first, then run the matrix and let the numbers pick the winning config.

Rationale for combining: normalization changes stored vectors, so a re-index is required either way; paying it once while also swapping the dense model means every config lands in the same matrix and the comparison stays fair. Ablating one variable at a time satisfies the research guidance and gives mentor-facing numbers.

## Design

### 1. Evaluation set expansion

`evaluation/questions.json` Arabic set grows 4 → ~10:

- Keep the existing 4 Arabic questions verbatim (never edit graded goldens retroactively).
- Add plain-MSA variants of Qur'an-topic questions (how users type today, no Uthmani diacritics).
- Add colloquial-influenced (Indonesian-Arabic speech) phrasings probing hadith topics.
- Golden ids resolved by scrolling the built index (same pattern as kitab questions Q26–Q35 in Week 4.1).
- Target: ~10 ar questions total; the exact topics mirror the existing id/en distribution (thaharah, salat, zakat, sawm, hajj covered).

### 2. Arabic normalizer (`app/indexing/arabic_normalizer.py`)

Two pure functions (no I/O, fully unit-tested):

```python
def light(text: str) -> str: ...
def full(text: str) -> str: ...
```

- `light`: strip harakat (U+064B–065F, U+0610–061A Quranic marks, U+0670 superscript alef), shadda, Quranic pause signs, tatweel (U+0640); unify أ إ آ ٱ → ا, ة → ه, ى → ي, ؤ → و, ئ → ي; NFKC normalize; collapse whitespace. Used for **both** the dense vectors of Arabic text (`search_ar`) and Arabic queries.
- `full`: `light` + tokenization-friendly split (BM25 path only).

Wiring points:

- `app/indexing/normalizer.py` — apply `light` when constructing `search_ar` for quran (bukhari Arabic is mostly unvocalized already but normalizing it is safe and identical).
- `app/indexing/embedding.py` — apply `light` to the query in `embed_query` when detected lang = ar.
- `app/retrieval/balanced.py` — the existing `sparse_query_transformer` hook applies `full` on the sparse path.
- `config/qdrant.json` gains `arabic_normalization: true` so the ablation can run with it off; default `false` until adoption is decided, keeping the current index reproducible.

### 3. Embedding swap (bge-m3) behind the gate

- Add `BAAI/bge-m3` (1024-dim, dense + native sparse weights, 8192 ctx) as an alternative to `intfloat/multilingual-e5-base` in `app/indexing/embedding.py` (e5's `passage:`/`query:` prefixes do not apply to bge-m3 — bge-m3 must be embedded WITHOUT prefixes).
- Collection names stay parametrized (`build_index.py --collection`); every matrix run builds its own collection so `islamic-sources-v3-kitab` is never clobbered.
- Matrix runs go over the **v3 14,403-point corpus** (quran + bukhari + 890 kitab pages) so Week 4.1's kitab competition is included in the numbers.

### 4. Ablation matrix

Over the 32-question set (7 kitab + 25 legacy), per collection/config:

| axis | values |
|---|---|
| normalization | off, tier-1 (light) |
| dense model | e5-base (768), bge-m3 (1024) |
| ar query mode | plain (normalized), ar-translate (workaround anchor) |

Anchors included per run set: current best config `dense + ar-translate en` (w4 best, overall 0.236 on v3).

Adoption logic:

- Pick the config meeting **all** of: ≥3-5% nDCG@10 gain vs e5-base on the same normalization tier, ar r@10 ≥ 0.50 without translate, legacy id/en within noise.
- Falls back to e5-base + normalization if bge-m3 does not clear its gate; falls back to today's `--ar-translate en` behavior as last resort if normalization alone doesn't hit the ar target (translation stays available but is no longer the headline).

### 5. Testing

- `tests/test_arabic_normalizer.py`: harakat stripping, variant unification (أ→ا etc.), tatweel removal, NFKC, whitespace collapse, idempotency (`light(light(x)) == light(x)`), and diacritized-vs-plain equality (`light("مُحَمَّد") == light("محمد")`).
- Query-side and index-side application covered by extending existing embedding/normalizer tests (fake-language routing where needed).
- No adapter changes this week; registry untouched.
- Fast suite expected green before/after; new tests added alongside.

## Artifacts & naming

- Code: `app/indexing/arabic_normalizer.py` (new), `app/indexing/normalizer.py`, `app/indexing/embedding.py`, `app/retrieval/balanced.py`, `config/qdrant.json`, `evaluation/questions.json`, `scripts/build_index.py` (model flag), `scripts/evaluate_retrieval.py` (normalization flag).
- Results: `evaluation/results/v2/w42-*` via the existing `--tag` plumbing, committed as CSVs like previous weeks.
- Report: `docs/superpowers/reports/2026-09-07-week42-arabic-normalization-report.md` (written at week end).

## Risks

- bge-m3 download (~2.3GB) / first-load slowness on Windows; indexed per-collection so experiments are isolated.
- Normalizing away diacritics could theoretically hurt (they carry meaning in rare cases) — mitigated by the A/B (norm off) rows.
- Kitab (Indonesian-only, no Arabic) is unaffected by Arabic normalization; this is by design but worth stating in the report so the "why didn't kitab change" question has an answer.
- Sparse path may still lose to dense post-fix; that is an acceptable outcome — the goal is removing the *symmetry bug*, not forcing hybrid to win.
