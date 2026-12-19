# V2 Rebuild — Design Spec: Restart + LaTeX Handbook

**Date:** 2026-08-27
**Status:** Approved (user reviewed 2026-08-27)
**Branch:** `v2-rebuild` (off `main`)

## Goal

Restart the Islamic RAG internship project from scratch on a new branch. Before Week 1,
produce a LaTeX handbook (Indonesian) with three chapters — Technology, Implementation,
Evaluation — plus an 8-week milestone plan following the Pedoman §29 exactly. Then
re-implement the system week by week on the new branch, informed by v1 findings.

## Decisions

- **Full rebuild.** `app/`, `scripts/`, `tests/`, `docs/portfolio/`, `Dockerfile`,
  `docker-compose.yml` are deleted on `v2-rebuild`. Old v1 work stays intact on `main`
  as reference.
- **Kept:** `source_truth/` (read-only, verbatim), `config/`, `evaluation/` goldens
  (`questions.json`, `conversations.json`), `data/conversations/`. `pyproject.toml` kept.
- **Pedoman source:** copied verbatim to `docs/pedoman.md` (canonical reference).
- **Handbook language:** Indonesian. Compiler: `latexmk -xelatex` (MiKTeX, Arabic-safe).
- **Week ordering:** follows Pedoman §29 strictly (v1 deviated — eval pulled into W3,
  hybrid into W4; v2 does not).
- **Reranker (Week 6):** keep v1 guardrail — dense is the default retriever until a
  rerank/fusion configuration beats it on graded nDCG@10. Out-of-the-box rerank is
  treated as optional / measured, not committed.
- **Graded golden set:** `evaluation/questions.json` upgraded to graded relevance tiers
  (exact ID / topical near-dup / wrong) in Week 1–2, before retrieval work begins.
  Report nDCG alongside recall@k / MRR.

## Deliverables (this iteration)

1. Branch `v2-rebuild` created; v1 implementation removed; `docs/pedoman.md` added.
2. `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` — 8-week milestone plan.
3. `docs/handbook/` LaTeX project:
   - `main.tex` — preamble, title, TOC, `\input` of three chapters.
   - `bab-teknologi.tex` — technologies list + explanation of each, role, rationale,
     alternatives.
   - `bab-implementasi.tex` — what to prepare / initial steps before implementation
     (source-truth audit, adapter contract, NormalizedDocument, safe source_ids,
     search_text, index build, golden set authoring, eval harness, API scaffolding).
   - `bab-evaluasi.tex` — aspects to evaluate per stage (§27, §28, answer quality) +
     evaluation of v1 (F1–F7, reranker net-negative, Arabic 0/4, hybrid underperformance)
     + improvements in this iteration.
4. Handbook compiles to a PDF via `latexmk -xelatex`.

## Out of scope (this iteration)

Actual Week 1–8 implementation. That begins after the handbook and milestone plan are
approved, one spec → plan → TDD build → report cycle per week.

## Sources

- Pedoman: `docs/pedoman.md`
- v1 findings: `docs/superpowers/reports/2026-08-15-week1-4-findings-and-v2-roadmap.md`,
  `docs/superpowers/reports/2026-08-19-week6-findings-and-next-iteration.md`,
  `docs/superpowers/reports/2026-08-20-week8-final-report.md`