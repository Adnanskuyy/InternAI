# Week 8 Follow-up — Ollama (Docker) Baseline Eval + API Smoke Tests

**Goal:** Close the deferred Task 4 (live answer-quality baseline + committed gates) and the deferred API smoke tests using a local Ollama serving `qwen3.5:4b` in Docker — zero host install.

**Context:** Week 8 code is merged to `main` (caf2b33). `scripts/evaluate_answers.py` gates are proposed defaults (0.95/0.75/0.90/0.25), unmeasured. `OpenAICompatibleClient.from_env()` already supports any OpenAI-compatible base URL via `OPENAI_BASE_URL`/`RAG_MODEL`; `OPENAI_API_KEY` accepts any non-empty value (e.g. `ollama`). Qdrant is running with the indexed `islamic-sources` collection.

## Steps

### 1. Add `ollama` service to `docker-compose.yml`

```yaml
  ollama:
    image: ollama/ollama:latest
    container_name: ollama-islamic-rag
    ports:
      - "11434:11434"
    volumes:
      - ollama_data:/root/.ollama
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
```

Add `ollama_data:` to the top-level `volumes:`.

### 2. Start Ollama + verify GPU

- `docker compose up -d ollama`
- Verify: `docker compose logs ollama` (look for inference compute/GPU line). If no GPU detected → inform user (CPU fallback works but is slower); continue either way.

### 3. Pull model

- `docker compose exec ollama ollama pull qwen3.5:4b`
- If the exact tag doesn't resolve, list what's available / try `qwen3.5:4b-instruct` variants and confirm the tag with the user before continuing.

### 4. Sanity check (host → published port)

- One POST to `http://localhost:11434/v1/chat/completions` with `model=qwen3.5:4b`, an Indonesian question, `response_format={"type":"json_object"}`. Confirm valid JSON + Indonesian output.
- Check `docker compose exec ollama ollama ps` shows GPU usage after the call.

### 5. Baseline eval (~115 LLM calls)

```powershell
$env:OPENAI_API_KEY="ollama"
$env:OPENAI_BASE_URL="http://localhost:11434/v1"
$env:RAG_MODEL="qwen3.5:4b"
uv run python scripts/evaluate_answers.py --no-gate
```

- Produces `evaluation/results/<date>-answer-eval-answers.csv` + `-summary.csv` and prints the four metrics.
- Refusal entries Q26–Q28 short-circuit (no LLM calls).

### 6. Commit gates + artifacts

- Compare measured metrics to proposed gates (0.95/0.75/0.90/0.25).
- Per Task 4 rules: keep a gate if measured ≥ proposed; lower to baseline only with a one-line comment citing the reason (e.g. small-model ceiling). If a metric fails for a fixable bug, fix the bug instead of lowering.
- Commit `scripts/evaluate_answers.py` (if adjusted) + `evaluation/results/` CSVs.

### 7. Local API smoke test

- Run `uv run python scripts/run_api.py` in background with the same three env vars.
- `curl http://localhost:8000/health` → `{"status":"ok","qdrant":true,"collection":"islamic-sources"}`
- `POST /api/v1/ask` answerable question ("Bagaimana tata cara wudhu?") → 200, non-empty `answer.answer.summary`
- `POST /api/v1/ask` disabled-source question ("Bagaimana menurut Fathul Mu'in soal ini?") → 200, empty sections + limitation naming Fathul Mu'in
- Stop the server.

### 8. Docker compose smoke test

- `docker compose up -d --build`
- api env overrides for this run: `OPENAI_API_KEY=ollama`, `OPENAI_BASE_URL=http://ollama:11434/v1` (compose service name), `RAG_MODEL=qwen3.5:4b`
- Curl `http://localhost:8000/health` + one ask through the container.
- Note: `docker-compose.yml` passes `${OPENAI_BASE_URL:-https://api.openai.com/v1}`, so host env vars set in step 7 already flow through; verify before curling.

### 9. Update week-8 report + commit

- `docs/superpowers/reports/2026-08-20-week8-final-report.md`: replace the "Deferred baseline eval" section with measured numbers (four metrics + ok/total), committed gate values with rationale, model name (`qwen3.5:4b` via Ollama/Docker), and smoke-test results.
- Commit report + compose change (`feat: ollama service in docker-compose for local LLM baseline`).

## Risks

- **GPU passthrough on Docker Desktop (WSL2):** if not working, CPU inference on 4B is slow (~2-5×) but usable; detected in step 2.
- **Model tag:** `qwen3.5:4b` must exist in the Ollama registry; fallback is to confirm the exact tag with the user.
- **Indonesian quality at 4B:** scores may be modest; gates are set from what the run measures, with rationale. A later re-run with a bigger model needs no code changes.
- **JSON mode:** qwen3.5 supports `response_format` JSON mode in Ollama; the generator has one retry and the verifier degrades to `inconclusive` if parsing fails, so the run completes either way.
