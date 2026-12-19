# Week 6 Plan: Reranking & Evidence (RRF Fusion, Evidence Object, Measured Reranker)

Spec-to-be (after plan-mode exit): `docs/superpowers/specs/2026-09-14-v2-week6-reranking-evidence-design.md`
All content below is the approved design; on exit it gets written to the spec path, committed, then implemented via writing-plans.

## Context

Weeks 1–5 of the v2 rebuild are complete. Week 5 delivered the conversation
pipeline (`app/context/pipeline.py`), state store, follow-up resolver, rule-based
rewriter, and the §28 context metrics. The default retriever is dense-only
`BalancedRetriever` with `paths=("dense",)`; sparse (BM25) exists but the two
paths are merged by naive round-robin `_interleave` when both are active — no
fusion scoring. There is no Evidence Object yet: hits are raw
`RetrievalHit(source_id, score, rank, origin, payload)`.

v1 built Week 6 once (spec `2026-08-19-islamic-rag-week6-reranker-design.md`,
report `2026-08-19-week6-findings-and-next-iteration.md`): out-of-the-box
`BAAI/bge-reranker-base` was a net negative (hybrid+rerank nDCG@10 0.295 vs
dense 0.570) and the v2 rebuild carries a standing guardrail — dense stays the
default until a rerank/fusion configuration beats it on graded nDCG@10.
W4.2's source-aware kitab fusion recommendation is deferred (user decision,
not this week's scope).

Scope: pedoman §29 Week 6 — candidate fusion (§19), Evidence Object with
raw_locator (§21), optional measured reranker, fusion tuning only if it wins.
Tasks 6.1–6.4 as planned; kitab fusion stays deferred.

Standing constraints: `source_truth/` read-only; no LLM-generated religious
text; fast tests need no network or model download (fake rerankers).

## Decisions

| Topic | Decision | Rationale |
|---|---|---|
| Scope | Tasks 6.1–6.4 as planned; kitab fusion stays deferred | User decision; keeps the milestone boundary |
| Fusion placement | RRF inside `BalancedRetriever`; `_interleave` kept as opt-in legacy mode | User decision; one code path, no new layers |
| Evidence placement | `app/rag/evidence.py`; built in `ConversationPipeline` from final hits | User decision; retrieval layer stays raw |
| Reranker model | `BAAI/bge-reranker-base`, opt-in, measured honestly | User decision; v1-proven code, guardrail enforced |
| Eval matrix | 4-way A/B/C/D (dense / sparse / RRF / RRF+rerank) on graded golden set | User decision; fresh verdict on the v2 corpus |
| Guardrail | Dense remains default; rerank/fusion adopted only if it beats dense on nDCG@10 | v1 F2/F5 finding; v2 rebuild decision (2026-08-27) |
| Fusion tuning (6.4) | Query-length-aware weights only if C or D beats A; otherwise skipped with documented reason | Milestone plan Task 6.4 wording |

## Architecture

### `app/retrieval/balanced.py` — RRF fusion (Task 6.1)

- New constructor kwargs: `rrf_k: int = 60`, `fusion: str | None = None`
  (`"rrf"` / `"interleave"` / None).
- `fusion=None` auto-resolves: `"rrf"` when both dense and sparse paths are
  active, single-path passthrough otherwise. Existing `paths=("dense",)` default
  is byte-identical to W5 behavior.
- When both paths active: per-source-pool ranked lists (dense + sparse) as
  today → RRF score `d = Σ 1/(rrf_k + rank_i)` over each list the document
  appears in → stable sort by `(-score, source_id)` → exact hits still pinned
  first (excluded from fusion) → ranks reassigned 1..n → truncate top_k.
- `fusion="interleave"` preserves the current round-robin merge for A/B.
- `TurnResult`, `ConversationPipeline`, state: untouched.

### `app/rag/evidence.py` — Evidence Object (Task 6.2)

- `@dataclass Evidence`: `evidence_id`, `source_id`, `source_type`,
  `source_name`, `reference`, `arabic`, `indonesian`, `score`,
  `raw_locator: dict`.
- `build_evidences(hits) -> list[Evidence]`: reads payload keys
  (`source_id`, `source_type`, `source_name`, `reference`, `arabic`,
  `indonesian` with `english` fallback, `raw_locator`); assigns EV-001..N
  after truncation to `MAX_EVIDENCE_IDS`; missing payload fields default to
  empty string / `{}` (payload written by our indexer is trusted).
- `ConversationPipeline`: `TurnResult.evidences: list[Evidence]` built from
  the turn's final hits. State schema untouched this week.
- raw_locator contract per §21: quran → `file`, `surah_id`, `verse_id`;
  bukhari → `file`, `row_no`. Verified by unit test against sample payloads,
  not re-authored.

### `app/retrieval/reranker.py` + `app/retrieval/reranked.py` — Task 6.3

Ported from v1 (proven, test patterns included):

- `Reranker` protocol: `is_ready() -> bool`,
  `rerank(query: str, hits: list[RetrievalHit], *, top_k: int) -> list[RetrievalHit]`.
- `CrossEncoderReranker(model_name="BAAI/bge-reranker-base", device=None)`:
  lazy load via `sentence_transformers.CrossEncoder`; scores `(query,
  rerank_text(hit))` pairs; stable sort desc; ranks reassigned 1..n; empty
  hits or `top_k <= 0` → `[]`.
- `rerank_text(hit)`: indonesian → english → arabic fallback.
- `RerankedRetriever(base, reranker=None, candidate_k=50)`: wraps any
  retriever; fetch `candidate_k`, rerank to top_k; no reranker → passthrough
  slice. Opt-in only — **not** wired into the conversation pipeline.

### Eval — `scripts/evaluate_retrieval.py`

- New flags: `--fusion rrf|interleave`, `--rerank [model_name]`.
- 4-way matrix on the graded golden set, per-language breakdown:
  - **A** dense (baseline, default)
  - **B** sparse
  - **C** RRF (dense+sparse fused)
  - **D** RRF + rerank
- Primary metric: nDCG@10 (§27 graded tiers). Guardrail verdict recorded in
  the W6 report.
- Artifacts committed to `evaluation/results/`.

## Error handling

- Missing/empty payload fields in evidence build → empty-string defaults, no
  exception (trusted payloads).
- Reranker load failure surfaces at first `rerank` call (lazy), not import.
- `fetch_by_source_id` miss → hit skipped with printed warning (W5 behavior,
  unchanged).

## Testing

- Fast tests: fake rerankers only; no network, no model download.
- `tests/test_balanced.py` extends: RRF score math on fixed ranks, k
  parameter, tie-break determinism, exact-pin behavior, interleave legacy
  mode, dense-only unchanged.
- `tests/test_evidence.py`: EV id assignment after truncation, field
  extraction incl. english fallback, empty-field defaults, raw_locator
  contract (quran + bukhari samples).
- `tests/test_reranker.py`, `tests/test_reranked.py`: port v1 cases
  (ordering, top_k guards, lazy readiness, passthrough).
- Eval smoke: CLI flags parse; real runs marked slow.

## Out of scope

- Kitab source-aware fusion (W4.2 deferral) — future week.
- Fine-tuning the reranker on the graded set (v1 roadmap P0.1) — only if the
  measured verdict motivates it.
- Wiring rerank/fusion into `ConversationPipeline` defaults — only on a
  winning guardrail verdict.
