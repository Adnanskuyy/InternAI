# V2 Week 8 Plan — API & Evaluation

**Spec:** `docs/superpowers/specs/2026-12-13-v2-week8-api-evaluation-design.md`
**Branch:** `v2-rebuild` · **Baseline:** 381 passed, 12 deselected (2026-12-13)
**Model-of-record:** local ollama `qwen3.5:4b` (user-approved 2026-12-13)

## Wave 1 (parallel)

- [x] Task 8.1a: `app/evaluation/answer_metrics.py` + tests — spec §5.1
      (`MetricResult`, `is_refusal`, `citation_correctness`,
      `claim_support_rate`, `refusal_correctness`, `recall_at_10`).
      (commit `8085ae1`, 22 tests)
- [x] Task 8.1b: `app/api/` (schemas, convert, app factory) +
      `ConversationPipeline.ask(sources=...)` + tests — spec §5.2–§5.3.
      (commit `159eec3`, 14 tests; live Phase A smoke 2026-12-13: /health 200,
      unknown-source 422, Q27 §26 refusal 200 with no LLM call)

## Wave 2 (parallel)

- [x] Task 8.3a: `scripts/evaluate_answers.py` + tests — spec §5.4
      (subset flags, error resilience, `--resume`, CSVs, PROPOSED gates).
      (commit `ec93a9f`, 22 tests; plus `OPENAI_TIMEOUT_S` support `6e5269a`
      — SDK default 600s times out mid-generation on local ollama)
- [x] Task 8.5a: `scripts/run_api.py` + `Dockerfile` + `docker-compose.yml` +
      tests — spec §5.5–§5.6. (commit `a915a72`, 9 tests, `docker compose
      config` validated)

## Wave 3 (orchestrator — live, no children)

- [x] Task 8.1c: live API smoke — verified on deepseek-v4.1-flash
      2026-12-18: `/health` 200, unknown-source 422, Q27 §26-refusal 200
      (no LLM), full LLM-path answer 200 in 74 s. (Local-ollama timing made
      this impossible before the model-of-record switch.)
- [x] Task 8.2: multi-turn through the API — turn 2 resolved as
      `evidence_reference`/`hadis`, reusing turn 1's hadith ids (§24);
      verified live, 29 s.
- [x] Task 8.3b: **completed via the API model-of-record** (user decision
      after the local run was aborted twice at 16–103 min/row): full 41-row
      run on deepseek-v4.1-flash in 35 min, zero errors. The local
      qwen3.5:4b partial (34/41) stays committed as the offline/demo
      datapoint.
- [x] Task 8.3c: gates committed from the measured baseline with rationale
      (`faba5c9`): citation 0.95 / claim 0.75 held; refusal 0.90→0.70 and
      recall 0.25→0.10 with the per-miss decomposition (report §3/§5).
- [x] Task 8.4: fast 456 passed offline; `RUN_SLOW=1` suite **12/12** against
      live Qdrant after the stale pre-kitab fix (`a6ed725`);
      `islamic-sources-v2` restored to its pre-kitab 13,513-point state.
- [x] Task 8.5b: `docker compose config` validated; image build documented
      as skipped (multi-GB torch cu128 pull) — report §6.
- [x] Task 8.6: final report + roadmap committed
      (`2026-12-13-v2-week8-api-evaluation-report.md`).

## Standing constraints

- Workers never run git; orchestrator commits per task with
  `feat(w8):` / `test(w8):` / `fix(w8):` / `docs(w8):`.
- Fast tests offline: no network, Qdrant, model downloads, API keys.
- Golden question strings used VERBATIM as test inputs.
- No retrieval changes (W6 guardrail). No pydantic outside `app/api/schemas.py`.
- Every metric states its model-of-record; a documented skip is a
  deliverable, a silent one is a lie.
