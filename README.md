# InternAI — Islamic RAG over Quran, Hadith, and Kitab Sources

Hybrid retrieval (dense + sparse + exact) with evidence-traceable
answers: every retrieved passage carries a locator back to its raw
source file, and every generated answer is citation-checked and
claim-verified, so it can always be audited against the texts it
came from.

**Status:** branch `v2-rebuild` · Week 8 (API & evaluation) complete ·
8-week plan done — see `docs/superpowers/reports/2026-12-13-v2-week8-api-evaluation-report.md`.

## What it does

- Indexes Islamic sources (Quran, Hadith, and kitab works) into
  Qdrant with both dense and sparse representations.
- Retrieves with a source-balanced hybrid path: dense E5 embeddings,
  sparse BM25, exact-reference lookup, and synonym expansion,
  fused with Reciprocal Rank Fusion (RRF, `rrf_k=60`).
- Offers an opt-in cross-encoder reranker
  (`BAAI/bge-reranker-base`, lazily loaded) behind a retriever
  wrapper; measured in Week 6 and **not** adopted as the global
  default (see results below).
- Wraps every hit in an **Evidence Object**: `build_evidences()`
  in `app/rag/evidence.py` assigns `EV-001…` IDs and always
  carries a non-empty `raw_locator.file` traceable to the raw
  source files (dict and list payload shapes). Wired into
  `ConversationPipeline.ask()` as `TurnResult.evidences`.
- **Generates verified answers (Week 7):** a §26 source-capability
  gate refuses questions that need unavailable kitab sources (e.g.
  Fathul Mu'in) **without calling the LLM**; a §22-strict generator
  composes §23 JSON answers only from the evidence; a deterministic
  citation validator plus an LLM claim verifier (§22.5) give every
  answer a status (passed / failed / inconclusive) and a
  deterministic confidence — never LLM self-grading.
- Ships evaluation CLIs that reproduce the Week 6 four-way retrieval
  matrix (dense / sparse / RRF / RRF+rerank) per language, and
  `scripts/ask_cli.py` for one-shot / interactive verified answers.

## How it works

```
user query
  -> context resolver / rewriter / conversation state
  -> three retrieval paths over Qdrant (collection islamic-sources-v3-kitab)
       dense: multilingual E5 embeddings (fastembed)
       sparse: BM25 (fastembed) + exact-reference + synonym expansion
       (exact/synonym lookup resolves references like "QS 2:183")
  -> RRF fusion (BalancedRetriever, fusion="rrf" default, rrf_k=60;
     legacy interleave kept for compatibility)
  -> optional rerank (CrossEncoderReranker + RerankedRetriever, opt-in)
  -> Evidence Objects (build_evidences -> EV-001…, raw_locator.file)
  -> AnswerPipeline (app/rag/pipeline.py, Week 7):
       §26 capability gate (refusal names the missing source, no LLM call)
       §22 answer generator (JSON-only, temperature 0, one retry)
       deterministic citation validator (unknown EV id / uncited section)
       LLM claim verifier (§22.5; degrades to inconclusive, never raises)
       status/confidence assembly -> §23 AnswerResult
  -> ConversationPipeline.ask() -> TurnResult.evidences + TurnResult.answer
```

## Week 6 results — four-way retrieval matrix

Collection `islamic-sources-v3-kitab`, 38 graded questions
(21 id, 7 en, 10 ar; 3 refusal/out-of-scope questions skipped to
Week 7). A = dense, B = sparse, C = dense+sparse RRF,
D = C + rerank (`BAAI/bge-reranker-base`).

### nDCG@10

| Lang | A dense | B sparse | C RRF | D RRF+rerank |
|------|---------|----------|-------|--------------|
| id   | 0.247   | 0.173    | 0.227 | 0.204        |
| en   | 0.263   | 0.030    | 0.150 | 0.382        |
| ar   | 0.016   | 0.000    | 0.016 | 0.021        |

### Recall@10 and MRR@10 (A vs D)

| Lang | Recall@10 A | Recall@10 D |
|------|-------------|-------------|
| id   | 0.371       | 0.303       |
| en   | 0.255       | 0.378       |
| ar   | 0.000       | 0.000       |

MRR@10 (en): A 0.306 / D 0.464.

Guardrail probes: exact-reference detection 1.000 and validated
1.000 on all four runs.

**Guardrail verdict:** C (RRF) ≤ A (dense) on every language, and
D (RRF+rerank) beats A only on en but loses on id, so rerank is
not adopted as the global default and dense stays the default;
per-language routing (en → rerank) is a candidate but out of scope
pending approval.

Because the guardrail precondition (beat dense / pure RRF) was not
met, fusion tuning was skipped with a documented reason — no tuned
fusion was attempted (Week 6 report §4).

## Week 8 results — answer-quality baseline

Model-of-record: **deepseek-v4.1-flash** via the opencode-go relay
(`OPENAI_BASE_URL=https://opencode.ai/zen/go/v1`, routed with the
`OPENAI_SESSION_ID` header). Full 41-question golden set, dense
retrieval, checked claim verification — one continuous 35-minute run
(2026-12-18). CSVs: `evaluation/results/v2/week8/`.

| metric | score | gate (committed) | verdict |
|---|---|---|---|
| citation_correctness | **1.000** (28/28 answered rows, zero violations) | ≥ 0.95 | pass |
| claim_support_rate | **0.786** (22 passed / 28 answered) | ≥ 0.75 | pass |
| refusal_correctness | **0.707** (29/41) | ≥ 0.70 | pass |
| recall_at_10 (strict) | 0.132 (5 full hits, 10 partial) | ≥ 0.10 | pass |

- **The refusal mechanism is 100% correct:** Q27 (Fathul Mu'in, §26
  gate) refuses exactly, with no LLM call. All 12 refusal-correctness
  misses decompose into retrieval-side causes — 8 Arabic rows with
  zero retrieval (the standing W6 finding), Q09/Q19 with thin
  retrieval, and Q29/Q30 (out-of-corpus; see open question below).
- **A second, local-hardware baseline exists:** qwen3.5:4b on ollama
  scored 34/41 rows at 16–103 min/question (CSVs alongside), with a
  ~9% malformed-JSON failure rate that vanishes on the API model.
  Local ollama stays the offline/demo configuration.
- FastAPI `POST /api/v1/ask` + `/health` verified live end-to-end,
  including multi-turn: a follow-up turn resolves as
  `evidence_reference` and reuses the prior turn's hadith evidence
  (§24).

## Honest caveats

- **Q29/Q30 out-of-corpus semantics is an open product decision:** the
  golden authored them as `expected_refusal: false` (v1-era assumption
  that the model would answer from tangential evidence), but BOTH
  measured models — qwen3.5:4b and deepseek-v4.1-flash — return the
  §22-rule-4 insufficiency shape instead, which is what the Pedoman
  itself mandates over fabrication. Revising the golden (and its
  `fathul`-naming invariant test) is queued as a decision item.
- **Arabic retrieval is near-zero, now with downstream proof:** ar
  recall@10 = 0.000 in all four W6 modes, and in the W8 answer eval
  8 of 10 Arabic rows received no relevant evidence and honestly
  refused. Query-side Arabic handling is the top retrieval roadmap
  item.
- **Claim verification is LLM-based** and degrades to
  `inconclusive` when the verifier is unreachable; the
  deterministic citation validator is the hard gate, and confidence
  is a deterministic mapping from the verification outcome. On the
  local 4b the verifier mostly returned `inconclusive`; on
  deepseek-v4.1-flash it passes 22/28.
- **Sparse is dramatically weak on English** (nDCG@10 0.030) and
  drags the RRF blend below dense on en/id — the main reason
  C < A.
- **Kitab dilution persists:** kitab passages still crowd the
  dense top-10 (Q26 reached 6/10 expected ids); the strict
  all-or-nothing recall@10 in the answer eval is the wrong lens for
  it — the W5/W6 graded harness remains the retrieval guardrail.
- Near-duplicate graded rows in the v2 corpus still affect
  exact-match metrics (carried over from Week 5).

## Repository layout

- `app/` — application code: `rag/` (retrieval, evidence, and the
  Week 7 answer layer: `llm`, `answer_models`, `capability`,
  `answer`, `citation`, `verifier`, `pipeline`),
  `retrieval/`, `context/`, `api/`, `indexing/`, `models/`,
  `adapters/`
- `scripts/` — `build_index.py` (build the Qdrant index),
  `evaluate_retrieval.py` (retrieval eval; `--fusion` and
  `--rerank` flags reproduce the Week 6 matrix),
  `evaluate_conversations.py`, `validate_sources.py`,
  `ask_cli.py` (Week 7: one-shot / interactive verified answers)
- `evaluation/` — golden question set and results, including
  `evaluation/results/v2/week6/` (12 committed CSVs)
- `config/` — configuration (`sources.json` `enabled` flags are
  the §26 capability truth)
- `docs/superpowers/reports/` — weekly reports; the source of
  the answer-layer claims above is
  `docs/superpowers/reports/2026-12-12-v2-week7-answer-verification-report.md`

## Stack

Python >= 3.12, uv-managed. FastAPI + Uvicorn, Pydantic, OpenAI
client; fastembed 0.8.0 (BM25 sparse + multilingual-e5 dense),
qdrant-client, sentence-transformers, torch (cu128 index).

## Running the tests

As reported at Week 7 report time:

```
uv run pytest -m "not slow" -q
```

Reported result (Week 7 report §2): 381 passed, 12 deselected.
Slow tests are gated behind `RUN_SLOW=1`.

## Seeing it in action

`scripts/ask_cli.py` (Week 7) is the end-to-end demo — needs Qdrant
running (docker container `qdrant-islamic-rag`) and an
OpenAI-compatible endpoint in the environment (`OPENAI_API_KEY`,
`OPENAI_BASE_URL`, `RAG_MODEL`):

```
uv run python scripts/ask_cli.py --question "Apa hukum wudhu menurut Fathul Mu'in?"
uv run python scripts/ask_cli.py --question "Apa saja yang membatalkan wudhu?"
```

Live-verified (Week 7 report §3): the first command hits the §26
capability gate and refuses **without any LLM call**, naming
Fathul Mu'in as unavailable. The second exercises the full §22
generation + verification path. The Week 6 retrieval matrix is
still reproducible via `scripts/evaluate_retrieval.py` with
`--fusion` / `--rerank`.

## Further reading

- `docs/superpowers/reports/2026-12-12-v2-week7-answer-verification-report.md`
  — Week 7 answer & verification report (modules, live refusal
  spot-check, quota-blocked generation attempt, TDD notes)
- `docs/superpowers/reports/2026-09-14-v2-week6-reranking-evidence-report.md`
  — Week 6 reranking & evidence report (metrics, guardrail
  verdict, evidence confirmation)
- `evaluation/results/v2/week6/` — the summary, per-question, and
  exact-reference CSVs behind the tables above
