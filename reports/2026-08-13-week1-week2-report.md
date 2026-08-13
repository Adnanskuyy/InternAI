# InternAI — Week 1 & Week 2 Session Report

**Date:** 2026-08-13
**Project:** Islamic RAG system ("Pedoman RAG Dalil Islam") — 8-week roadmap
**Weeks covered:** Week 1 (Audit & Adapters), Week 2 (Normalization & Index)
**Branch:** `main` (commits `fc9d2cc`..`37a1d8d`)

---

## 1. Overview

This session completed the first two weeks of the roadmap for an Islamic
question-answering RAG system that answers only from retrieved source truth
(Quran ID/EN + Sahih al-Bukhari). The pipeline so far:

```
raw source_truth/  ->  adapters  ->  normalized docs  ->  Qdrant index
(read-only)            (validate)     (payload contract)   (19,749 points)
```

All work was executed via Subagent-Driven Development: one fresh implementer
per task, independent spec + quality review per task, and a final
whole-branch review before merge.

## 2. What Was Done

### Week 1 — Audit & Adapters
- Copied source truth (read-only by convention) into `source_truth/`:
  - `quran-uthmani-id.json` (114 surahs, 6,236 verses)
  - `quran-uthmani-en.json` (same, English)
  - `hadist/bukhari/bukhari_1..97.json` (7,277 records)
- `app/models/document.py` — `NormalizedDocument` (pydantic v2)
- `app/adapters/` — `SourceAdapter` protocol + `QuranAdapter` (id/en) +
  `BukhariAdapter`
  - Bukhari reference parsing keeps the letter-suffixed numbers
    (e.g. `690b`) as strings — never lost to int parsing
  - `source_id` formats: `quran:2:183`, `bukhari:book-30:row-106`
- `config/sources.json` — source registry (quran_id, quran_en, bukhari
  enabled; fathul_qarib / fathul_muin disabled, ready for future adapters)
- `scripts/validate_sources.py` — CLI validator (exit 0 = pass)
- 22 tests passing; validator verified 6,236 / 6,236 / 7,277 docs and
  unique source_ids

### Week 2 — Normalization & Index
- **Qdrant** (Docker, self-hosted): collection `islamic-sources`,
  768-dim, cosine, keyword payload indexes on `source_type` / `source_key`
- **Embedding:** `intfloat/multilingual-e5-base` (local, GPU — CUDA
  verified on RTX 4050; `torch 2.11.0+cu128` via uv index pin)
- `app/indexing/embedding.py` — `Embedder` protocol, lazy
  `SentenceTransformer` load, `FakeEmbedder` for offline tests,
  E5 `passage:` / `query:` prefix helpers
- `app/indexing/normalizer.py` — `build_payload()` with exact key order
  and `raw_locator` (audit trail back to raw file)
- `app/indexing/indexer.py` — deterministic point IDs, collection
  management, per-source validate-then-index, idempotent upserts
- `app/registry.py` + `app/adapters/factory.py` — shared source/adapter
  selection (validator refactored onto them)
- `scripts/build_index.py` — CLI with totals guard
- 35 tests passing (2 slow-gated)

**Real build executed and independently verified:**
- 19,749 points, dim 768, cosine
- Per-source counts: quran_id 6,236 / quran_en 6,236 / bukhari 7,277
- Spot-check: `QS. Al-Baqarah [2]:183` — reference and raw_locator exact
- Idempotent re-run → count unchanged

## 3. Findings from Live Demo

Semantic search demo against the built index:

| Query | Result |
|---|---|
| `apa hukum puasa di bulan ramadhan?` (ID) | ✅ Strong — top hits are relevant Bukhari fasting hadiths, scores ~0.85 |
| `ayat tentang larangan riba` (ID) | ⚠️ Relevant hadiths, but the actual Quran riba verses did not rank top-3 |
| `ما حكم الربا؟` (AR) | ❌ Weak — irrelevant verses (lightning, Pharaoh), scores ~0.77; the Al-Baqarah 275-279 riba verses did not surface |

**Conclusions:**
1. Multilingual-e5 handles Indonesian well; short Arabic questions are the
   weak spot for pure vector search.
2. One source can dominate results — hadith mentions crowd out the Quran
   verses themselves.
3. Both gaps are exactly what Week 3 exists to fix: hybrid retrieval
   (exact + BM25 + vector), RRF fusion, and balanced per-source retrieval
   (pedoman §17, §20).

**Tooling notes:** Windows console (cp1252) cannot print Arabic —
`PYTHONIOENCODING=utf-8` required. HF Hub warns without `HF_TOKEN`.

## 4. Improvements for V2 / Next Iteration

Sourced from the whole-branch code review (deferred minors) and demo.

### Retrieval quality (planned for Weeks 3-6)
- **Hybrid retrieval**: exact reference lookup + BM25 + vector, fused with
  RRF (pedoman §17)
- **Balanced per-source retrieval**: quran top_k=15 / bukhari top_k=20 so
  one source never dominates (§20)
- **Query expansion**: Indonesian + Arabic (pedoman §18) — expected to
  help the Arabic gap directly
- **Reranker** on fused candidates (§17)
- **Arabic-tuned embedding option**: consider an AraBERT-family model for
  Arabic queries if e5 remains weak after hybrid
- **Evaluation harness**: Recall@5/10, MRR, Hit Rate, Exact Reference
  Accuracy with a golden set using real source_ids (§27-28)

### Performance
- **Batch embed + upsert in `Indexer.build`** — currently one model call
  + one HTTP request per document (19,749 each). Batch per `batch_size`;
  fixes progress semantics too. Should be Week 3's first task.

### Robustness & hygiene
- Pin `torch` with a bound (lockfile pins 2.11.0+cu128 today; bound
  prevents silent float on next `uv lock`)
- Pin the Qdrant image tag (currently `latest`)
- Consolidate path resolution into `app/registry.py` (currently
  duplicated + CWD-relative in `indexer.py`)
- Wire or remove the dead `distance` knob (cosine is hardcoded)
- Fix `stats.total` staleness on `rebuild=False`
- Add fast idempotency test (build twice → count unchanged; DoD item)
- Add `source_type` payload-filter test (index exists, untested)
- Make test collection cleanup failure-safe (`try/finally`)
- Resolve spec drift: spec documents a `--dump` flag that was never
  implemented — implement or strike
- Fix pre-existing `ResourceWarning` (unclosed file) in
  `tests/test_bukhari_adapter.py` (Week 1 file)

### Roadmap (Weeks 4-8)
- Query understanding: intent/topic classifier, terminology/synonym
  normalizer (§16, §18)
- Conversation state + follow-up resolution + standalone question
  rewriter (§16, §24)
- Evidence objects, claim verifier, citation validator (§21-22)
- Answer generation with local Ollama + structured output (§22-23)
- FastAPI endpoint `POST /api/v1/ask` (§25)
- Fathul Qarib / Fathul Mu'in adapters once kitab archives are available
  (registry + adapter only — the expandable mechanism is in place)
