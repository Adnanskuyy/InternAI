# Recruiter Portfolio Pack — Design

**Date:** 2026-08-22
**Status:** approved by user

## Goal

Produce shareable, recruiter-facing artifacts for the InternAI Islamic RAG project. The repo is private, so artifacts are shared as documents (pasted into Notion / exported to PDF), not via GitHub.

Language: English. Format: Markdown.

## Constraints

- Repo stays private — no secrets, no LLM endpoints committed anywhere in the pack.
- No OpenAI API key available. LLM runtime for the demo is the local Ollama path only (`docker compose` ollama service, model `qwen3.5:4b`, documented in `.opencode/plans/2026-08-20-ollama-baseline.md`). If that path fails at capture time, stop and ask the user.
- Diagram tooling: LaTeX (MiKTeX: `pdflatex`, `dvisvgm`) — user has no mermaid. PNG rasterization via Edge headless (installed at the standard Windows path) since Notion does not render SVG.
- Terminal GIF tooling: `vhs` single binary downloaded from the official GitHub releases (no admin rights needed). Node exists but is not used.
- Every number in the pack must trace to committed CSVs under `evaluation/results/` or the committed week-8 report (228 tests).

## Deliverables

All under `docs/portfolio/`:

```
docs/portfolio/
  portfolio.md              recruiter-facing document
  architecture.tex          TikZ pipeline diagram source
  assets/architecture.svg   vector render (pdflatex -> dvisvgm)
  assets/architecture.png   raster render (Edge headless screenshot of the SVG)
  assets/demo.gif           recorded CLI session
  demo.tape                 vhs tape script (reproducible recording)
  talking-points.md         interview pitch + Q&A + live-demo fallback
```

## Demo GIF capture

1. **Runtime verify:** start Docker Desktop; `docker compose up -d qdrant ollama`.
   - Check Qdrant has the `islamic-sources` collection populated; if empty, rebuild via `scripts/build_index.py` (offline corpus, no LLM needed).
   - Check `qwen3.5:4b` exists in the ollama container (`docker compose exec ollama ollama list`); pull if missing.
   - If the compose GPU reservation (`nvidia`) blocks ollama on this machine, run a temporary override without the device reservation rather than editing the committed compose file.
2. **Smoke test** one question through `scripts/ask_cli.py` with `OPENAI_BASE_URL=http://localhost:11434/v1`, `OPENAI_API_KEY=ollama`, `RAG_MODEL=qwen3.5:4b`.
3. **Scripted session** (three turns, one `conversation_id` — `portfolio-demo` — to show state persistence; all three turns score passed/high in the committed 2026-08-22 answer eval):
   - Turn 1: Q12 *"Berapa ukuran zakat fitrah yang harus dikeluarkan?"* with `--verbose` (shows evidence lines: `evidence_id`, `source_id`, `reference`).
   - Turn 2: follow-up *"Kalau dibayar dengan uang?"* same conversation id (shows context resolution).
   - Turn 3: Q26 *"Bagaimana pendapat kitab Fathul Qarib tentang najis?"* (instant refusal — shows the refusal gate).
4. **Record** via `vhs` tape with generous sleeps (LLM latency can be tens of seconds on a 4B model). Output `assets/demo.gif`.
5. `demo.tape` is committed so the GIF is reproducible.

## Architecture diagram

Single TikZ figure (standalone class), left-to-right pipeline:

query → context (classifier / rewriter / resolver / state) → hybrid retrieval (dense E5 + BM25 + exact + synonym expansion → RRF) → Qdrant → LLM generation + claim verification + citation validation → structured Indonesian answer with evidence ids.

Clean box-and-arrow style, minimal labels, colors safe on light backgrounds. Render chain: `pdflatex` → `dvisvgm` (SVG) → Edge headless screenshot (PNG).

## portfolio.md outline

1. Snapshot — name, 8-week scope, solo, stack one-liner
2. What it does — 3 bullets
3. Architecture — PNG embed
4. Live demo — GIF embed + how to run
5. Engineering highlights — hybrid retrieval, exact detection + synonym expansion, conversation context pipeline, structured answer with claim verification + citation validation, refusal gates
6. Evaluation — metrics table from committed CSVs (citation correctness 1.000 62/62, refusal correctness 1.000 65/65, claim support 0.581 36/62, recall@10 0.278 15/54; 228 tests) with honest caveats (small-model LLM judge, retrieval floor)
7. Tech stack
8. Key decisions — out-of-the-box reranker measured net-negative and rejected; V2 roadmap (P0 fine-tuned cross-encoder, language-aware scoring)
9. Repo note — private; code available on request

## talking-points.md outline

- 60–90 second pitch arc: problem → pipeline → proof (one metric)
- 5 anticipated recruiter questions with short answers (why RAG, how evaluated, hardest problem, what you'd do differently, how it scales)
- Live-demo fallback checklist (same steps as GIF capture, condensed)

## Verification

- `portfolio.md` renders in a Markdown viewer with all three assets embedding (GIF, PNG).
- `demo.gif` plays a complete three-turn session (zakat answer with evidence, follow-up, refusal); answers contain evidence ids and verification status.
- Every metric in the doc matches a committed CSV or the committed week-8 report.
- `talking-points.md` pitch read aloud is ≤ 90 seconds.
- No secrets, local URLs, or internal paths in the pack (the GIF may show `localhost` only in run commands, which is fine).
