# V2 Rebuild — 8-Week Milestone Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Re-implement the Islamic RAG system (Al-Qur'an Uthmani + Sahih al-Bukhari) from scratch on branch `v2-rebuild`, following the Pedoman (§29) strictly, informed by v1 findings, with a graded golden set and a measured-optional reranker.

**Architecture:** Raw read-only source truth → adapters → `NormalizedDocument` → Qdrant index (dense + sparse vectors) → exact + BM25 + vector retrieval → RRF fusion → (measured-optional) rerank → evidence → structured answer + claim/citation verification → FastAPI multi-turn API. Follow-up turns re-retrieve.

**Tech Stack:** Python 3.13 + uv, pydantic v2, pytest, Qdrant, sentence-transformers (E5 dense; change record 2026-08-31: fastembed cannot load `intfloat/multilingual-e5-base`), fastembed (BM25 sparse vectors), FastAPI/uvicorn, OpenAI-compatible LLM client, Docker. Handbook compiled with `latexmk -xelatex`.

## Global Constraints

- Raw `source_truth/` is **read-only** — never converted or rewritten (Pedoman §3).
- Every metric traces to committed CSVs + committed golden sets; **no LLM-generated religious text**; answers come only from evidence retrieved from JSON source truth.
- No `expected_source_id` that does not exist in the archive (§27).
- Bukhari `source_id` = `bukhari:book-{n}:row-{n}` (suffix-safe); raw reference preserved verbatim (§6, §9).
- Default retriever is dense until a rerank/fusion config beats it on graded nCDG@10 (v1 guardrail).
- 8-week ordering follows Pedoman §29 exactly (differs from v1 execution order).

---

## Week 0 (setup, before Week 1) — done

- [x] Branch `v2-rebuild` created; v1 implementation removed.
- [x] `docs/pedoman.md` (canonical Pedoman), spec, and this plan committed.
- [x] LaTeX handbook `docs/handbook/` (Technology / Implementation / Evaluation) written and compiled.
- [x] **W1–W2 pre-work:** upgrade `evaluation/questions.json` to graded relevance tiers (exact / topical near-dup / wrong) and add nDCG support to the metric layer — **before** retrieval work.

---

## Week 1 — Audit & Adapter (Pedoman §29 W1; §§2–10, 13–14)

**Deliverable:** raw validators, Quran/Bukhari adapters, source registry, validation CLI.

- [x] Task 1.1: Raw source validators — `validate_sources.py` (114 surahs / 6.236 ayat per Quran file; 97 Bukhari files / 7.277 records; required fields; unique source_ids). TDD.
- [x] Task 1.2: `NormalizedDocument` (pydantic) + `SourceAdapter` Protocol (§7, §13).
- [x] Task 1.3: `QuranAdapter` (§8) — safe `source_id` `quran:{surah}:{verse}`, reference `QS. {transliteration}[{id}]:{verse}`, metadata.
- [x] Task 1.4: `BukhariAdapter` (§9) — `bukhari:book-{n}:row-{n}`, suffix-safe (`690b` never integer-parsed), parsed refs kept as metadata only.
- [x] Task 1.5: `config/sources.json` registry (§14) — quran_id/quran_en/bukhari enabled; fathul_qarib/fathul_muin disabled stubs.
- [x] Task 1.6: Re-audit graded golden set (Week 0 pre-work) + regression test.

**Verification:** `uv run pytest`; `uv run python scripts/validate_sources.py` exit 0.

## Week 2 — Normalization & Index (Pedoman §29 W2; §§7, 11–12, 15)

**Deliverable:** search_text construction, Qdrant indexing (dense + sparse named vectors), build CLI.

- [x] Task 2.1: `search_text` per §11 (mixed AR/ID/EN per source; not in one field for Quran per v1 F3 — see decision note).
- [x] Task 2.2: Normalizer (`app/indexing/normalizer.py`) → `NormalizedDocument`.
- [x] Task 2.3: Embedding client (E5 multilingual, e.g. `intfloat/multilingual-e5-base`), chunk = 1 verse / 1 hadith record (no char-splitting of hadith, §12).
- [x] Task 2.4: Qdrant indexer — named `dense` + `sparse` vectors; source balancing; idempotent rebuild.
- [x] Task 2.5: `build_index.py` CLI (index build + validation of point counts).

**Decision note (from v1 F3):** split per-language search fields so Arabic/Indonesian/English queries can target the right field; route by detected language. This is part of retrieval (W3/W4), but the *index schema* is prepared here.

**Schema decision (2026-08-31):** Quran id/en docs are merged by `source_id` into one point carrying both translations (schema A); per-language named vectors (`dense`/`sparse` × `ar`/`id`/`en`) implemented now per v1 F3. See `docs/superpowers/specs/2026-08-31-week2-normalization-index-design.md`.

**Verification:** index contains 13.513 points (6.236 merged Quran ayat + 7.277 Bukhari) — one point per unique `source_id`, 6 named vectors (dense+sparse × ar/id/en); dense/sparse vectors match source text.

## Week 3 — Retrieval (Pedoman §29 W3; §§18–20, 27)

**Deliverable:** exact + BM25 + vector retrieval, source-balanced candidate pools.

- [x] Task 3.1: Exact reference detection (§18) — `QS 2:183`, `Al-Baqarah 183`, `HR Bukhari 5`, suffix-safe.
- [x] Task 3.2: BM25 (sparse) retrieval over clean lexical fields.
- [x] Task 3.3: Vector (dense) retrieval with per-language routing.
- [x] Task 3.4: Source balancing (§20) — quran top_k 15 / bukhari top_k 20.
- [x] Task 3.5: Retrieval eval harness + baseline run on graded golden set (recall@5/@10, MRR, nDCG@10, hit rate, precision@k, exact-reference accuracy — §27). **Baseline first, then optimize.**

## Week 4 — Query Understanding (Pedoman §29 W4; §16)

**Deliverable:** intent/topic classifier, terminology ID–AR synonyms, query expansion.

- [x] Task 4.1: Intent & topic classifier (§16.1).
- [x] Task 4.2: Terminology / synonym normalizer (§16.2) — verified dictionary preferred; expansion feeds **sparse** path only (v1 F4).
- [x] Task 4.3: Query expansion (ID + AR + optional EN), wired into retrieval.
- [x] Task 4.4: Per-language query routing (detect query language → target search field).
- [x] Task 4.5: A/B eval — baseline vs expanded vs routed, per-language metrics.

**Decision note (2026-09-03, user-approved; Task 6):** §16.2 attestation is harakat-insensitive (`_strip_harakat`, Unicode Mn) — plain dictionary variants attest against the fully diacritized Uthmani corpus. Unattested variants deleted, `judgement day` → `day of judgement`; committed `config/synonyms.json` (20 groups, all attested) is authoritative. Known effect, measured in the W4 A/B: plain-Arabic variants are BM25-inert vs the diacritized index (fastembed tokenizes harakat, zero token overlap) — see the Week 4 report.

**Plan-sync note (2026-09-03, Task 4 deviations):** plan text synced to implementation — `load_registry(config, root)` argument order (was swapped in the plan snippet) and the `filterwarnings` origin `qdrant_client.qdrant_remote` (commit d7a6688).

## Week 5 — Context (Pedoman §29 W5; §§16.3–16.4, 24)

**Deliverable:** conversation state, follow-up resolver, standalone question generator.

- [ ] Task 5.1: Conversation state (§16.3) — conversation_id, active topic/issue/sources, last_evidence_ids.
- [ ] Task 5.2: Context resolver — resolves follow-ups ("hadis yang tadi") to `last_evidence_ids` (§24).
- [ ] Task 5.3: Standalone question generator (§16.4) — turn → standalone query, then re-retrieve.
- [ ] Task 5.4: Context + follow-up eval (§28) — detection accuracy, standalone correctness, context-switch accuracy, resolution accuracy, recall@10 after resolution, citation correctness per turn.

## Week 6 — Reranking & Evidence (Pedoman §29 W6; §§19, 21)

**Deliverable:** RRF/weighted fusion, measured-optional reranker, Evidence Object with raw_locator.

- [x] Task 6.1: Candidate fusion / RRF (§19).
- [x] Task 6.2: Evidence Object + raw_locator (§21) — traceable to raw file.
- [x] Task 6.3: Reranker — implement optional cross-encoder path; **measured against dense baseline on graded nDCG@10** (v1 guardrail). If it does not beat dense, keep dense default and document.
- [x] Task 6.4: Fusion tuning (query-length-aware weights) — only if it beats pure RRF / dense.

**Decision note (2026-09-14):** Guardrail held — dense stays the default retriever. C (RRF) ≤ A (dense) on every language (id 0.227 vs 0.247, en 0.150 vs 0.263, ar 0.016 = A); Task 6.4 fusion tuning skipped since RRF itself adds no gain over dense. D (RRF+rerank) beats A only on en (nDCG@10 0.382 vs 0.263) but loses on id (0.204 vs 0.247, recall@10 0.303 vs 0.371) — reranker shipped as opt-in only, per-language routing (en → rerank) out of scope pending user approval. Evidence Object shipped (§21): every evidence carries a non-empty `raw_locator.file` (merged Quran rows store the id+en locator list). Known carry-overs: ar recall@10 = 0.000 in all four modes (sparse returned empty retrieved lists for Q36–Q38, Q40, Q41), F2 near-dup status on the v2 corpus carried from W5. See the Week 6 report.

## Week 7 — Answer & Verification (Pedoman §29 W7; §§22–23, 26)

**Deliverable:** structured answer, claim verifier, citation validator, refusal rules.

**Decision note (2026-12-12):** All five tasks shipped via a 3-wave swarm
(6 workers on opencode-go/deepseek-v4.1-flash; orchestrator verified each
wave against the fast suite before committing). Contracts first
(`llm.py`, `answer_models.py`), then the capability gate with refined §26
semantics — refuse only when the question names kitab sources and NONE
named is enabled (v1 refused on any mention; golden-set Q28 disproves
that) — then generator / citation validator / claim verifier, then
pipeline composition + `ask_cli.py`. Fast suite 381 passed, 12
deselected (baseline 284). Live spot-check: Q27 refusal verified against
live Qdrant with NO LLM call, naming Fathul Mu'in; the full-generation
attempt was blocked by endpoint token-quota exhaustion (429,
355.8M/350M monthly) — documented in the W7 report §3, CLI failed fast
per §6.

- [x] Task 7.1: Answer generator with strict rules (§22) — answer only from evidence, no fabrication, state limitations.
- [x] Task 7.2: Structured output (§23) — summary, sections with evidence_ids, conclusion, confidence, limitations.
- [x] Task 7.3: Claim verifier — LLM-verified claims vs evidence; never infer from absence of retrieval (§22.5).
- [x] Task 7.4: Citation validator — citations must reference `evidence_id`.
- [x] Task 7.5: Source-capability handling (§26) — refused/unavailable source responses (fathul_qarib/muin disabled).

## Week 8 — API & Evaluation (Pedoman §29 W8; §§25, 28)

**Deliverable:** FastAPI multi-turn API, full metrics suite, regression tests, Docker packaging.

- [x] Task 8.1: FastAPI `POST /api/v1/ask` (conversation_id, question, options.sources) + `/health` (§25). (commits `159eec3`, `a915a72`; live-verified on deepseek-v4.1-flash 2026-12-18: /health 200, 422 validation, LLM-path 200)
- [x] Task 8.2: Multi-turn test through the API (retrieval re-run per turn). (live: turn 2 resolved as `evidence_reference`/`hadis`, reused turn 1's hadith evidence ids; store record `data/conversations/w8-smoke-multi.json`)
- [x] Task 8.3: Answer-quality eval harness — citation correctness, claim support rate, refusal correctness, recall@10, per-question + summary CSV, committed gates. (full 41-row baseline on deepseek-v4.1-flash, 35 min; gates committed from measurements `faba5c9`)
- [x] Task 8.4: Regression suite (`uv run pytest` fast + slow markers). (fast 456 passed offline; slow 12/12 against live Qdrant; stale pre-kitab expectations fixed `a6ed725`)
- [x] Task 8.5: Dockerfile + docker-compose.yml (qdrant + api). (`docker compose config` validated; image build documented-skip: multi-GB torch cu128 pull)
- [x] Task 8.6: Final 8-week report + v2 findings / next-iteration roadmap. (`2026-12-13-v2-week8-api-evaluation-report.md`)

---

## Per-week workflow (all weeks)

Each week follows the v1-proven cycle: **spec** (`docs/superpowers/specs/YYYY-MM-DD-…-design.md`) → **plan** (`docs/superpowers/plans/YYYY-MM-DD-….md`) → **TDD build** (failing test → minimal impl → pass → commit) → **report** (`docs/superpowers/reports/YYYY-MM-DD-….md`). Every task ends with a testable deliverable and a commit.

## Definition of Done (Pedoman §30, carried over)

- [ ] Raw source truth not modified.
- [ ] Validators recognize 114 surahs / 6.236 ayat per Quran file; 97 Bukhari files / 7.277 records.
- [ ] All normalized documents have unique `source_id` + `raw_locator`.
- [ ] Bukhari suffix references (`690b`) never lost to integer parsing.
- [ ] Exact, BM25, vector, fusion, reranker all run (rerank optional per guardrail).
- [ ] Indonesian–Arabic synonyms + query expansion run.
- [ ] Follow-ups become standalone questions and re-retrieve.
- [ ] All claims have evidence traceable to the raw file.
- [ ] Unavailable sources produce a stated limitation, not fabricated content.
- [ ] Adding Fathul Qarib/Fathul Mu'in requires only adapter + registry after raw files arrive.