# Week 3 Design: Retrieval Evaluation & Model Comparison

Date: 2026-08-13
Status: Approved (design sections 1 & 2 + implementation plan, user-approved 2026-08-13)

## Context

Week 2 delivered the Qdrant index: 19,749 normalized documents (6,236 quran_id +
6,236 quran_en + 7,277 bukhari) embedded with `intfloat/multilingual-e5-base`,
upserted into collection `islamic-sources` with the payload contract. Mentor
feedback for Week 3: do not jump to LLM answer generation — first prove that
retrieval itself is correct:

1. Create 20–30 sample questions.
2. For each question, show top 5–10 retrieval results with source, reference,
   text/translation, and similarity score.
3. Check that the relevant verses/hadiths appear in the top results.
4. Compare the embedding models tested; note which retrieves best.
5. Start adding synonyms/query expansion (wudhu/wudu/وضوء, shalat/salat/صلاة, ...).
6. No LLM-generated religious text — every result must come from the JSON
   source truth.

## Decisions

| Topic | Decision | Rationale |
|---|---|---|
| Architecture | Approach A: per-model Qdrant collections + eval CLI | Reuses Week 2 `Indexer`; exercises the real production retrieval path; extends naturally to hybrid/BM25 later |
| Model set | `e5-small`, `e5-base` (baseline), `e5-large`, `labse` | e5 family compares scale; LaBSE is a different family, strong AR/ID/EN cross-lingual; user only tested e5-base so far |
| Collection naming | Reuse `islamic-sources` when model == configured production model; else `islamic-sources-<key>` | Avoids embedding e5-base twice (production collection already exists) |
| Relevance judgment | Annotate expected `source_id`s per question (golden set); compute recall@k / MRR@k automatically + manual spot-check via printed top-k | Quantitative model comparison for the mentor (task 4) + eyeball review (task 3) |
| Relevance matching | Match on payload `source_id`, ignoring `source_key` | quran_id and quran_en share `source_id` values (same verse, two languages); a hit should count once |
| Query expansion | Dictionary-based variant expansion (`config/synonyms.json`); append variant terms to the query before embedding; measure A/B with/without | Simple, cheap, matches mentor examples; multi-query fusion deferred to hybrid phase |
| Question language | Mix: ~15 Indonesian, ~6 English, ~4 Arabic | Tests cross-lingual retrieval; justified by user choice |
| Report | Markdown report per run + terminal per-question listing | Reviewable artifact for the mentor; no LLM involvement anywhere |

## Architecture

### `app/retrieval/models.py` — model catalog

- `@dataclass ModelSpec: model_id: str, dim: int, query_prefix: str | None`
- `MODEL_CATALOG: dict[str, ModelSpec]`:

| key | model_id | dim | query prefix |
|---|---|---|---|
| `e5-small` | `intfloat/multilingual-e5-small` | 384 | `query: ` |
| `e5-base` | `intfloat/multilingual-e5-base` | 768 | `query: ` |
| `e5-large` | `intfloat/multilingual-e5-large` | 1024 | `query: ` |
| `labse` | `sentence-transformers/LaBSE` | 768 | none |

### `app/retrieval/metrics.py` — evaluation metrics

- `recall_at_k(ranked: list[str], expected: set[str], k: int) -> float` —
  `len(unique hits among first k) / len(expected)`; a hit is `ranked[i] in expected`
  (source_ids), deduplicated so quran_id + quran_en of the same verse count once.
- `mrr_at_k(ranked, expected, k) -> float` — `1 / rank` of the first hit; 0 if none.

### `app/retrieval/expansion.py` + `config/synonyms.json`

- `config/synonyms.json`: object `{canonical: [variants...]}`. Initial groups:
  wudhu (wudu, وضوء, wudhlu), shalat (salat, salah, صلاة, solat), puasa (saum,
  sawm, صوم), zakat (zakah, زكاة), hajj (haji, حج), and other common Islamic
  terms (expanded as needed after first eval).
- `SynonymExpander`: `expand(query: str) -> str` — tokenize on whitespace; for
  each token matching a canonical or any variant (case-insensitive), append the
  canonical + all other variants not already present in the query (deduped,
  original query kept intact). Returns the expanded string.

### `app/retrieval/retriever.py` — Qdrant retriever

- `class Retriever`:
  - `__init__(self, client, *, collection: str, embedder, spec: ModelSpec)`
  - `search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]` —
    applies `spec.query_prefix` if set, embeds, calls
    `client.query_points(collection_name=..., query=<vector>, limit=top_k,
    with_payload=True)`, returns hits.
- `@dataclass RetrievalHit`: `rank, score, source_key, source_id, source_type,
  source_name, reference, arabic, indonesian, english, metadata, raw_locator`
  — all fields copied from the Qdrant payload (source truth only).

### `scripts/evaluate_retrieval.py` — CLI

- Flags: `--questions` (default `evaluation/questions.json`), `--models`
  (comma list of catalog keys, default `e5-base,e5-small,e5-large,labse`),
  `--top-k` (default 10), `--compare-expansion` (default on: run base + expanded
  per question), `--report` (default
  `evaluation/reports/YYYY-MM-DD-<models>-expansion.md`), `--rebuild`,
  `--batch-size`.
- Flow:
  1. Connect to Qdrant (`config/qdrant.json`); fail with clear message + exit 1
     if unreachable.
  2. For each requested model: resolve collection name (production model reuses
     `islamic-sources`; others `islamic-sources-<key>`); if missing (or
     `--rebuild`), build it with the Week 2 `Indexer` (full 19,749 docs).
     Warn — don't crash — if a collection exists with the wrong point count.
  3. Load questions; validate structure; warn about expected ids absent from the
     index (they can never be retrieved — would silently zero out recall).
  4. For each question: embed query (per-model prefix), search top-k, record
     hits. With `--compare-expansion`, also run the expanded query.
  5. Compute per-model metrics (recall@5, recall@10, MRR@5) for base and
     expanded runs; print per-question listings; write the Markdown report.
- Terminal + report listing format per question (mentor task 2): rank, score,
  source_name, reference, text snippet (arabic/indonesian/english as available).
- No LLM calls anywhere; all displayed text from payloads.

### `evaluation/questions.json` — the golden set

- Array of 25 objects: `{"id": "Q01", "language": "id|en|ar",
  "question": "...", "expected": ["quran:5:6", "bukhari:book-10:row-85"]}`.
- Topics spread across wudhu, shalat, puasa, zakat, haji, shahada, ethics,
  family law; covers both quran and hadith sources.
- Expected ids are best-effort drafted by searching `source_truth/` during
  implementation; the user reviews them before the first full eval run (they
  are the ground truth for tasks 3–4).

### Report format (`evaluation/reports/`)

```markdown
# Retrieval Evaluation — 2026-08-13
Models: e5-base, e5-large, labse | top-k: 10 | expansion: compared

| model | recall@5 | recall@10 | MRR@5 |
|---|---|---|---|
| e5-base (base query)  | ... | ... | ... |
| e5-base (expanded)    | ... | ... | ... |

## Q01 [ID] "Bagaimana cara berwudhu yang benar?"
Expected: quran:5:6, bukhari:book-10:row-85
### e5-base (expanded)
1. 0.782 | quran_id | QS. Al-Ma'idah [5]:6 | snippet...
```

## Error handling

- Qdrant unreachable → clear error + exit 1 (same style as `build_index.py`).
- Unknown model key → error listing the catalog keys.
- Expected source_ids not in the index → warning at start (recall impossible for
  them); eval continues.
- Empty/whitespace question → validation error in `tests/test_questions.py`.

## Testing

- `tests/test_metrics.py`: recall/mrr with hand-crafted rankings (hit at rank
  3, multiple expected, quran_id/quran_en dedupe, no hits).
- `tests/test_expansion.py`: variant append (wudhu → wudu وضوء), dedupe, case
  insensitivity, Arabic tokens, no-op for unknown words.
- `tests/test_retriever.py`: unit (prefix policy applied per spec, fake
  embedder) + integration (real Qdrant, skip when down): upsert points, search,
  verify rank/score/payload fields.
- `tests/test_questions.py` (fast): questions file has 20–30 entries, each with
  id/language/question/expected; expected ids exist in `source_truth` (via
  adapters).
- `tests/test_model_catalog.py`: keys/dims/prefixes sane; production model key
  present.
- CLI smoke: `scripts/evaluate_retrieval.py --help`.

## Risks

- 3 new model downloads: e5-small ~470 MB, e5-large ~2.2 GB, LaBSE ~1.8 GB.
  One-time; embedding 19,749 docs per model is a few minutes on the RTX 4050.
- Golden answers drafted by the assistant may be wrong/incomplete — mitigated
  by the user review gate on `questions.json` before the first full run.
- Qdrant/Docker must be running for every step after unit tests.

## Definition of Done (Week 3)

- Qdrant up; collections built for the chosen models, 19,749 points each.
- `evaluation/questions.json` (≥20 questions, user-reviewed) and
  `config/synonyms.json` in place.
- `scripts/evaluate_retrieval.py` prints per-question top-k (source, reference,
  text/translation, similarity score) and writes the Markdown report with the
  model comparison + expansion A/B tables.
- `pytest` green (fast always; Qdrant integration when daemon up).
- Mentor tasks 1–6 covered; retrieval only, no LLM generation.
