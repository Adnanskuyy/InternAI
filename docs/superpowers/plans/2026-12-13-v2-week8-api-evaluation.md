# V2 Week 8 Plan — API & Evaluation

**Spec:** `docs/superpowers/specs/2026-12-13-v2-week8-api-evaluation-design.md`
**Branch:** `v2-rebuild` · **Baseline:** 381 passed, 12 deselected (2026-12-13)
**Model-of-record:** local ollama `qwen3.5:4b` (user-approved 2026-12-13)

## Wave 1 (parallel)

- [ ] Task 8.1a: `app/evaluation/answer_metrics.py` + tests — spec §5.1
      (`MetricResult`, `is_refusal`, `citation_correctness`,
      `claim_support_rate`, `refusal_correctness`, `recall_at_10`).
- [ ] Task 8.1b: `app/api/` (schemas, convert, app factory) +
      `ConversationPipeline.ask(sources=...)` + tests — spec §5.2–§5.3.

## Wave 2 (parallel)

- [ ] Task 8.3a: `scripts/evaluate_answers.py` + tests — spec §5.4
      (subset flags, error resilience, `--resume`, CSVs, PROPOSED gates).
- [ ] Task 8.5a: `scripts/run_api.py` + `Dockerfile` + `docker-compose.yml` +
      tests — spec §5.5–§5.6.

## Wave 3 (orchestrator — live, no children)

- [ ] Task 8.1c: live API smoke — `docker start qdrant-islamic-rag
      ollama-islamic-rag`, `uv run python scripts/run_api.py`, curl
      `/health` + `POST /api/v1/ask` (normal, refusal Q27, `options.sources`
      unknown id → 422).
- [ ] Task 8.2: multi-turn through the API — two POSTs, same
      `conversation_id`; second turn resolves as follow-up; retrieval
      re-runs (§24). Offline test already covers it; verify live once.
- [ ] Task 8.3b: subset eval run (`--ids Q01,Q03,Q26,Q27,Q29,Q30`) against
      ollama; fix what breaks; then full 41-row run in the background
      (hours — patience); commit CSVs.
- [ ] Task 8.3c: commit final gate thresholds from the baseline with
      rationale (spec D6).
- [ ] Task 8.4: regression suite — fast suite green offline; run
      `RUN_SLOW=1` suite once against live Qdrant; record counts in report.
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
