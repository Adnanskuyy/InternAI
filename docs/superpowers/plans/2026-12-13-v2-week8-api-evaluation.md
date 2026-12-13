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

- [ ] Task 8.1c: live API smoke — `docker start qdrant-islamic-rag
      ollama-islamic-rag`, `uv run python scripts/run_api.py`, curl
      `/health` + `POST /api/v1/ask` (normal, refusal Q27, `options.sources`
      unknown id → 422).
- [ ] Task 8.2: multi-turn through the API — two POSTs, same
      `conversation_id`; second turn resolves as follow-up; retrieval
      re-runs (§24). Offline test already covers it; verify live once.
- [ ] Task 8.3b: **PARTIAL — parked 2026-12-13 per user decision.** Subset
      run done (Q01,Q03,Q26,Q27,Q29,Q30) + first full-run rows → **9/41 rows
      scored** (CSVs committed under `evaluation/results/v2/week8/`). The
      full run was cancelled: measured cost on `qwen3.5:4b` is 16–103 min per
      question (2 LLM calls each), projecting 20h+ for 41 rows. Resume
      anytime with `uv run python -m scripts.evaluate_answers --resume`
      (+ `OPENAI_TIMEOUT_S=1800`, ollama + Qdrant started); errored/incomplete
      rows re-run automatically.
- [ ] Task 8.3c: commit final gate thresholds from the baseline with
      rationale (spec D6).
- [ ] Task 8.4: regression suite — fast suite green offline (**453 passed,
      12 deselected**); `RUN_SLOW=1` suite ran against live Qdrant: 10
      passed, 2 stale pre-kitab expectations in `test_build_real.py` FIXED
      (`a6ed725` — 14,403 corpus truth + scratch collection; live re-run of
      the fixed tests still pending); also note the failed run had rebuilt
      `islamic-sources-v2` in place — restoring it to the pre-kitab 13,513
      state is queued.
- [ ] Task 8.5b: `docker compose config` validation; note on the GB-scale
      image build (torch cu128) — build only if time permits, else
      documented skip.
- [ ] Task 8.6: final 8-week report + v2 findings / next-iteration roadmap;
      tick master plan; README status + honest caveats.

## Standing constraints

- Workers never run git; orchestrator commits per task with
  `feat(w8):` / `test(w8):` / `fix(w8):` / `docs(w8):`.
- Fast tests offline: no network, Qdrant, model downloads, API keys.
- Golden question strings used VERBATIM as test inputs.
- No retrieval changes (W6 guardrail). No pydantic outside `app/api/schemas.py`.
- Every metric states its model-of-record; a documented skip is a
  deliverable, a silent one is a lie.
