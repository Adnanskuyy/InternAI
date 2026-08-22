# Recruiter Portfolio Pack Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce the shareable recruiter pack (`docs/portfolio/`) — Markdown portfolio doc, TikZ architecture diagram (SVG+PNG), recorded CLI demo GIF, and interview talking points.

**Architecture:** Content/artifact production. The only "live" piece is the demo GIF, captured from the real pipeline (Qdrant + Ollama `qwen3.5:4b` via docker compose). Diagram renders through MiKTeX (`latex` → `dvisvgm` → SVG → Edge headless PNG). All metrics trace to committed CSVs.

**Tech Stack:** LaTeX/TikZ (MiKTeX), dvisvgm, Edge headless, vhs (terminal recorder), Docker compose (qdrant + ollama), uv.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-08-22-recruiter-portfolio-pack-design.md`
- All artifact copy in **English** (demo content itself is Indonesian — that's fine).
- **No secrets or LLM endpoints committed**; the GIF may show `localhost` in typed commands (allowed by spec).
- Metrics must trace to `evaluation/results/2026-08-22-answer-eval-summary.csv` (citation 1.000 62/62, refusal 1.000 65/65, claim support 0.581 36/62, recall@10 0.278 15/54) or the week-8 report (228 tests).
- LLM runtime = local Ollama `qwen3.5:4b` only. **No OpenAI API key exists.** If the ollama path fails at capture time, stop and ask the user.
- Windows, PowerShell 7. Commands below assume repo root `C:\Dev\03_Projects\InternAI`.
- Python runs via `uv run python` (Python is not on PATH).
- Commit each task's files when it completes, per task instructions.

---

### Task 1: Bring up demo runtime and smoke-test the CLI

**Files:**
- Create: none
- Modify: none (docker-compose.yml is NOT edited; GPU override is a temporary one-off file)

**Interfaces:**
- Consumes: existing `docker-compose.yml` (`qdrant`, `ollama` services), `scripts/ask_cli.py`, `config/qdrant.json`
- Produces: a verified working runtime (Qdrant populated + ollama answering) that Tasks 2 and 5 depend on

- [ ] **Step 1: Start Docker Desktop and wait for the engine**

```powershell
Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
$deadline = (Get-Date).AddMinutes(180)
while ((Get-Date) -lt $deadline) {
    docker info *> $null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 10
}
docker info --format '{{.ServerVersion}}'
```

Expected: a version string (engine up). If the deadline passes without success, stop and ask the user to start Docker Desktop.

- [ ] **Step 2: Start qdrant + ollama**

```powershell
docker compose up -d qdrant ollama
Start-Sleep -Seconds 15
docker ps --format '{{.Names}} {{.Status}}'
```

Expected: `qdrant-islamic-rag` and `ollama-islamic-rag` both Up.

If `ollama-islamic-rag` fails with a GPU/device error (compose reserves `nvidia`), run the one-off override — do NOT edit docker-compose.yml:

```powershell
@"
services:
  ollama:
    image: ollama/ollama:latest
    container_name: ollama-islamic-rag
    ports: ["11434:11434"]
    environment: { OLLAMA_CONTEXT_LENGTH: "16384" }
    volumes: ["ollama_data:/root/.ollama"]
volumes: { ollama_data: {} }
"@ | Set-Content -Encoding UTF8 "$env:TEMP\ollama-no-gpu.yml"
docker compose -f docker-compose.yml -f "$env:TEMP\ollama-no-gpu.yml" up -d ollama
```

Expected: ollama container Up (CPU mode — slower answers, so increase tape sleeps in Task 2 if this happened).

- [ ] **Step 3: Verify the Qdrant index exists**

```powershell
uv run python -X utf8 -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333', timeout=30); cols=[x.name for x in c.get_collections().collections]; print(cols); print('count:', c.count('islamic-sources').count if 'islamic-sources' in cols else 'MISSING')"
```

Expected: `islamic-sources` present with count > 0.

If missing/empty, rebuild:

```powershell
uv run python -X utf8 scripts/build_index.py
```

Expected: script completes without error and re-run of the count shows documents.

- [ ] **Step 4: Verify the ollama model**

```powershell
docker compose exec ollama ollama list
```

Expected: `qwen3.5:4b` in the list. If absent:

```powershell
docker compose exec ollama ollama pull qwen3.5:4b
```

If the tag `qwen3.5:4b` cannot be pulled, stop and ask the user which tag to use (do not guess).

- [ ] **Step 5: Smoke-test the CLI end-to-end**

```powershell
$env:OPENAI_BASE_URL="http://localhost:11434/v1"
$env:OPENAI_API_KEY="ollama"
$env:RAG_MODEL="qwen3.5:4b"
uv run python -X utf8 scripts/ask_cli.py --question "Bagaimana tata cara berwudhu yang benar?" --conversation-id portfolio-demo --verbose
```

Expected: prints `Q:`, `Ringkasan:`, numbered sections with `Evidence:` lines, `Confidence:`, `Verification:`. Note the wall-clock time for the answer (used to size the vhs sleeps in Task 2).

If it errors (LLM timeout, refusal, JSON failure), fix the cause or stop and ask the user — do not proceed to Task 2.

- [ ] **Step 6: Commit**

Nothing to commit in this task (no repo files changed). Run `git status` to confirm the repo is clean apart from pre-existing state.

---

### Task 2: Install vhs, write the tape, record demo.gif

**Files:**
- Create: `docs/portfolio/demo.tape`
- Create: `docs/portfolio/assets/demo.gif`

**Interfaces:**
- Consumes: working runtime from Task 1 (Qdrant + ollama), `scripts/ask_cli.py`
- Produces: `docs/portfolio/assets/demo.gif` — embedded by Task 4's `portfolio.md`; `demo.tape` committed for reproducibility

- [ ] **Step 1: Install vhs to a temp dir (no admin needed)**

```powershell
$dest = "C:\Users\User\AppData\Local\Temp\opencode\vhs"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Invoke-WebRequest -Uri "https://github.com/charmbracelet/vhs/releases/latest/download/vhs_Windows_x86_64.zip" -OutFile "$env:TEMP\vhs.zip"
Expand-Archive -Force "$env:TEMP\vhs.zip" $dest
& "$dest\vhs.exe" --version
```

Expected: prints a version (e.g. `vhs 0.9.x`). If the download 404s, query the asset name and re-download:

```powershell
$asset = (Invoke-RestMethod "https://api.github.com/repos/charmbracelet/vhs/releases/latest").assets | Where-Object { $_.name -match 'Windows_x86_64\.zip$' } | Select-Object -First 1
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile "$env:TEMP\vhs.zip"
Expand-Archive -Force "$env:TEMP\vhs.zip" $dest
```

- [ ] **Step 2: Create the tape**

Write `docs/portfolio/demo.tape` with exactly this content (sleeps are sized from live timing on 2026-08-22: turn 1 ≈ 125s, turn 2 ≈ 123s, turn 3 ≈ 24s, plus embedder-load overhead and safety margin):

```
Output docs/portfolio/assets/demo.gif
Set Shell "pwsh"
Set Width 135
Set Height 42
Set FontSize 15
Set Padding 2
Set Framerate 16

Type "$env:OPENAI_BASE_URL = \"http://localhost:11434/v1\"; $env:OPENAI_API_KEY = \"ollama\"; $env:RAG_MODEL = \"qwen3.5:4b\""
Enter
Sleep 2s

Type "uv run python -X utf8 scripts/ask_cli.py --question \"Berapa ukuran zakat fitrah yang harus dikeluarkan?\" --conversation-id portfolio-demo --verbose"
Enter
Sleep 165s

Type "uv run python -X utf8 scripts/ask_cli.py --question \"Kalau dibayar dengan uang?\" --conversation-id portfolio-demo"
Enter
Sleep 165s

Type "uv run python -X utf8 scripts/ask_cli.py --question \"Bagaimana pendapat kitab Fathul Qarib tentang najis?\" --conversation-id portfolio-demo"
Enter
Sleep 60s

Type "exit"
Enter
```

- [ ] **Step 3: Record the GIF**

Run from the repo root:

```powershell
& "C:\Users\User\AppData\Local\Temp\opencode\vhs\vhs.exe" docs/portfolio/demo.tape
```

Expected: exits 0, `docs/portfolio/assets/demo.gif` created, size > 100KB.

- [ ] **Step 4: Verify the GIF content**

Use the Read tool to open `docs/portfolio/assets/demo.gif` as an image. Verify: all three questions typed, first answer shows `Evidence:` lines and `Verification: passed`, second answer completes (does not end mid-generation), third shows the Fathul Qarib refusal. If a turn is cut off, increase the matching `Sleep` and re-record (Step 3).

- [ ] **Step 5: Commit**

```powershell
git add docs/portfolio/demo.tape docs/portfolio/assets/demo.gif
git commit -m "feat: recruiter demo GIF with reproducible vhs tape"
```

---

### Task 3: TikZ architecture diagram → SVG → PNG

**Files:**
- Create: `docs/portfolio/architecture.tex`
- Create: `docs/portfolio/assets/architecture.svg`
- Create: `docs/portfolio/assets/architecture.png`

**Interfaces:**
- Consumes: MiKTeX binaries `latex`, `dvisvgm` (verified present at `C:\Users\User\AppData\Local\Programs\MiKTeX\miktex\bin\x64`), Edge at `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`
- Produces: `architecture.png` embedded by Task 4's `portfolio.md` (SVG kept for GitHub/vector use)

- [ ] **Step 1: Write the TikZ source**

Write `docs/portfolio/architecture.tex` with exactly this content:

```latex
\documentclass[border=6pt]{standalone}
\usepackage{tikz}
\usetikzlibrary{arrows.meta, positioning}
\begin{document}
\begin{tikzpicture}[
  font=\sffamily\footnotesize,
  box/.style={draw=black!70, rounded corners=2pt, align=center, inner sep=5pt, minimum height=10mm},
  arr/.style={-{Stealth[length=2.2mm]}, thick, black!70},
]
\node[box, fill=blue!12] (query) {User query\\(Indonesian / English / Arabic)};
\node[box, fill=blue!12, right=8mm of query] (ctx) {Context pipeline\\classifier $\cdot$ rewriter $\cdot$ resolver\\persisted JSON state};
\node[box, fill=green!12, right=8mm of ctx] (hybrid) {Hybrid retrieval\\dense (multilingual-e5-base) + BM25\\exact match + synonym expansion\\$\rightarrow$ RRF fusion};
\node[box, fill=orange!12, right=8mm of hybrid] (qdrant) {Qdrant\\\textit{islamic-sources}\\Quran \& Sahih Bukhari};
\node[box, fill=purple!12, right=8mm of qdrant] (gen) {Answer generation\\LLM (qwen3.5:4b, JSON mode)};
\node[box, fill=red!12, below=8mm of gen] (verify) {Verification\\claim support + citation check\\refusal gate};
\node[box, fill=gray!12, right=8mm of gen] (out) {Structured answer\\summary $\cdot$ sections $\cdot$ evidence IDs\\conclusion $\cdot$ confidence\\or refusal};
\draw[arr] (query) -- (ctx);
\draw[arr] (ctx) -- (hybrid);
\draw[arr] (hybrid) -- (qdrant);
\draw[arr] (qdrant) -- (gen);
\draw[arr] (gen) -- (verify);
\draw[arr] (verify) -- node[right, font=\sffamily\tiny]{on pass} (out);
\draw[arr] (verify.east) -- ++(0.6,0) |- node[pos=0.2, right, font=\sffamily\tiny]{on fail} (gen.east);
\end{tikzpicture}
\end{document}
```

- [ ] **Step 2: Render LaTeX → DVI → SVG**

Run in `docs/portfolio/` (use the `workdir` parameter):

```powershell
latex -interaction=nonstopmode architecture.tex
dvisvgm --no-fonts --output=assets\architecture.svg architecture.dvi
```

Expected: both exit 0 and `assets\architecture.svg` exists. If `latex` errors, read `architecture.log` for the failing line.

Fallback if `dvisvgm` rejects the DVI:

```powershell
pdflatex -interaction=nonstopmode architecture.tex
dvisvgm --output=assets\architecture.svg architecture.pdf
```

- [ ] **Step 3: Rasterize SVG → PNG via Edge headless**

```powershell
$svg = Get-Content -Raw "assets\architecture.svg"
$html = "<!doctype html><html><body style='margin:0;background:white'>$svg</body></html>"
$tmp = Join-Path $env:TEMP "arch_preview.html"
Set-Content -Path $tmp -Value $html -Encoding UTF8
$uri = [System.Uri]::new($tmp).AbsoluteUri
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new --disable-gpu --hide-scrollbars --window-size=1700,760 --screenshot="$(Get-Location)\assets\architecture.png" $uri
```

Expected: `assets\architecture.png` created. (If the window-size crops the figure, re-run with adjusted width.)

- [ ] **Step 4: Verify the render**

Use the Read tool to open `assets/architecture.png`. Verify all six boxes + verification box are visible, arrows connect in order (query → context → hybrid → Qdrant → generation → verification → answer, with the fail loop back to generation), and no LaTeX glyphs are missing.

- [ ] **Step 5: Commit**

```powershell
git add docs/portfolio/architecture.tex docs/portfolio/assets/architecture.svg docs/portfolio/assets/architecture.png
git commit -m "feat: TikZ architecture diagram rendered to SVG and PNG"
```

Also add `architecture.log` / `architecture.aux` / `architecture.dvi` to `.gitignore` if untracked noise appears in `git status` — but do NOT commit them.

---

### Task 4: portfolio.md

**Files:**
- Create: `docs/portfolio/portfolio.md`

**Interfaces:**
- Consumes: `assets/architecture.png` (Task 3), `assets/demo.gif` (Task 2), metrics from `evaluation/results/2026-08-22-answer-eval-summary.csv` and the week-8 report
- Produces: the recruiter-facing document; no later task reads it

- [ ] **Step 1: Write the document**

Write `docs/portfolio/portfolio.md` with exactly this content:

````markdown
# InternAI — Islamic RAG Q&A System

**8-week solo engineering project · Python 3.13 · FastAPI · Qdrant · Ollama**

## What it does

- Answers Islamic jurisprudence questions (Indonesian, English, Arabic) with **cited evidence** from Quran and Sahih Bukhari — every answer section carries its evidence IDs.
- Retrieves with **hybrid search** (dense multilingual embeddings + BM25 + exact verse/hadith matching + synonym expansion, fused with Reciprocal Rank Fusion), understands **follow-up questions** through a conversation context layer, and generates a **structured, verified answer**: summary, sections, conclusion, confidence, limitations.
- **Verifies before answering**: a deterministic citation validator checks every evidence ID, an LLM judge checks that each claim is supported, and a refusal gate declines questions on intentionally disabled sources instead of hallucinating.

## Architecture

![Pipeline architecture](assets/architecture.png)

## Live demo

![CLI demo — two questions, one conversation](assets/demo.gif)

Three consecutive questions in one conversation (`portfolio-demo`): a zakat fitrah question (note the per-section evidence IDs, e.g. `bukhari:book-24:row-103`, and the verification status line), a follow-up that resolves against the same context, and a question about a disabled source — answered with an instant refusal instead of a hallucination.

## Engineering highlights

- **Hybrid retrieval**: `multilingual-e5-base` dense + BM25 sparse, fused with RRF; exact-match detector for verse/hadith IDs; Indonesian synonym expansion.
- **Conversation context**: lexicon classifier + rule-based rewriter + resolver over persisted JSON state, so follow-ups like "what about doing it alone?" resolve correctly.
- **Answer-quality pipeline**: structured JSON generation with retry, deterministic citation validation, LLM claim verification with per-claim verdicts.
- **Refusal gates**: disabled-source detection (e.g. Fathul Qarib / Fathul Mu'in) returns a refusal with explanation instead of an answer.
- **API + packaging**: FastAPI service (`POST /api/v1/ask`, `GET /health`), Docker + docker-compose (Qdrant, Ollama, API).
- **Evaluation discipline**: 30-question golden set in 3 languages + conversation goldens; every metric enforced by gates in the eval CLI and traced to committed result CSVs.

## Evaluation (measured, not estimated)

| metric | value | note |
|---|---|---|
| citation correctness | **1.000** (62/62) | deterministic validator |
| refusal correctness | **1.000** (65/65) | deterministic comparator |
| claim support rate | **0.581** (36/62) | LLM-judged |
| recall@10 | **0.278** (15/54) | dense baseline floor |
| test suite | **228 passing** | fully offline fast suite |

Caveats, stated honestly: judged with a local 4B model (qwen3.5:4b via Ollama) — a small-model judge ceilings claim-support scores; retrieval recall is the real bottleneck and the top V2 priority.

## Key decisions

- Evaluated an out-of-the-box cross-encoder reranker: **measured net-negative**, rejected — kept dense retrieval as default until something beats it on graded nDCG@10.
- No fabricated numbers: every metric traces to committed golden sets and result CSVs.

## Stack

Python 3.13 · FastAPI · Qdrant · sentence-transformers (multilingual-e5-base) · BM25 · Ollama / OpenAI-compatible LLM · Docker · pytest

## Repo

Private — full source available on request. (Asset files referenced above live next to this document; upload them together when pasting into Notion.)
````

- [ ] **Step 2: Verify assets resolve**

```powershell
Get-Item docs\portfolio\assets\architecture.png, docs\portfolio\assets\demo.gif | Select-Object Name, Length
```

Expected: both exist with non-trivial sizes.

- [ ] **Step 3: Verify metrics trace**

Cross-check every number in the table against the CSV:

```powershell
Get-Content evaluation\results\2026-08-22-answer-eval-summary.csv
```

Expected output matches the table: `1.000`, `62/62`, `1.000`, `65/65`, `0.581`, `36/62`, `0.278`, `15/54`. The `228 passing` figure traces to `docs/superpowers/reports/2026-08-20-week8-final-report.md` line 19.

- [ ] **Step 4: Commit**

```powershell
git add docs/portfolio/portfolio.md
git commit -m "docs: recruiter-facing portfolio document"
```

---

### Task 5: talking-points.md

**Files:**
- Create: `docs/portfolio/talking-points.md`

**Interfaces:**
- Consumes: none from earlier tasks (references Task 1's runtime commands for the live-demo fallback)
- Produces: interview script; no later task reads it

- [ ] **Step 1: Write the document**

Write `docs/portfolio/talking-points.md` with exactly this content:

````markdown
# Talking points — InternAI

## 60–90 second pitch

"I spent eight weeks building a retrieval-augmented QA system for Islamic jurisprudence. The goal: answer questions in Indonesian, English, or Arabic with citations to Quran and hadith — and never answer from thin air. The pipeline: hybrid retrieval — dense multilingual embeddings plus BM25 plus exact verse matching, fused with RRF — then a context layer that resolves follow-up questions, then a generation step that returns a structured answer where every section carries its evidence IDs. A deterministic validator checks every citation, an LLM judge checks that each claim is supported, and questions on disabled sources get a refusal instead of an answer. It ships as a FastAPI service in Docker. I evaluated it the honest way: a 30-question golden set in three languages, four measured metrics with gates, all traced to committed result files. Citation correctness is 100% over 62 checks; retrieval recall is the honest bottleneck, and I have a prioritized V2 roadmap starting with a fine-tuned reranker."

## Anticipated questions

**Why RAG instead of fine-tuning?** Sources must stay traceable and updatable, and citations are the product requirement. RAG also lets me verify each answer against its evidence — a fine-tune cannot be audited claim-by-claim this way.

**How do you know the answers are correct?** A golden set with graded relevance judgments; deterministic metrics (citation correctness, refusal correctness) are near-perfect, and LLM-judged metrics (claim support) are gated with conservative thresholds. Every number in the repo traces to a committed CSV.

**What was the hardest problem?** Cross-language retrieval — Arabic queries against Indonesian translations — and evidence quality. I ran a controlled experiment: an out-of-the-box cross-encoder reranker made graded nDCG *worse*, so I rejected it and kept the measured-best configuration. That discipline — evaluate every change, keep only what wins — is what I'm most proud of.

**What would you do differently?** Add evaluation CI on day one so every change is measured automatically; experiment with per-language search fields and a fine-tuned cross-encoder on the graded set.

**How would this scale to production?** Async embedding pipelines, per-language indices, streaming answers, and tracing per-turn — the FastAPI boundary already isolates the pipeline for that.

## Live demo fallback (if asked on a call)

```powershell
docker compose up -d qdrant ollama
$env:OPENAI_BASE_URL="http://localhost:11434/v1"; $env:OPENAI_API_KEY="ollama"; $env:RAG_MODEL="qwen3.5:4b"
uv run python scripts/ask_cli.py --question "Berapa ukuran zakat fitrah yang harus dikeluarkan?" --verbose
```

Then show a follow-up in the same conversation ("Kalau dibayar dengan uang?") and the refusal gate (ask about "Fathul Qarib").
````

- [ ] **Step 2: Time the pitch**

Read the pitch aloud (or count words: it must be ≤ 180 words). It is intentionally ~170 words ≈ 75–85 seconds at a measured pace.

- [ ] **Step 3: Commit**

```powershell
git add docs/portfolio/talking-points.md
git commit -m "docs: interview talking points and live-demo checklist"
```

---

### Task 6: Final verification of the whole pack

**Files:**
- Modify: none (only verification; `.gitignore` only if Task 3 left noise)

**Interfaces:**
- Consumes: all prior tasks' outputs
- Produces: a verified, committed, recruiter-ready pack

- [ ] **Step 1: Secret scan**

```powershell
rg -i -n "api[_-]?key\s*=|sk-[a-zA-Z0-9]{10,}|Bearer\s+[a-zA-Z0-9]" docs/portfolio
```

Expected: **zero matches**. (The words `OPENAI_API_KEY` and `OPENAI_BASE_URL` as env-var *names* in `talking-points.md`/`demo.tape` are fine; values are `ollama` and `localhost` only.)

- [ ] **Step 2: Render check**

Use the Read tool to open `docs/portfolio/portfolio.md` and confirm both image embeds reference files that exist, and the metrics table matches the CSV values from Task 4 Step 3.

- [ ] **Step 3: Asset completeness**

```powershell
Get-ChildItem -Recurse docs\portfolio | Select-Object FullName, Length
```

Expected listing: `portfolio.md`, `talking-points.md`, `architecture.tex`, `demo.tape`, `assets/architecture.svg`, `assets/architecture.png`, `assets/demo.gif` — and no `.aux`/`.log`/`.dvi` files.

- [ ] **Step 4: Confirm repo cleanliness**

```powershell
git status
```

Expected: only the committed pack files; nothing untracked left behind. If Task 3 left `architecture.log/.aux/.dvi` untracked, add them to `.gitignore` and commit that one-line change separately:

```powershell
git add .gitignore
git commit -m "chore: ignore LaTeX build artifacts"
```

- [ ] **Step 5: Final commit (if anything remains)**

```powershell
git add docs/portfolio
git commit -m "docs: recruiter portfolio pack complete"
```

Expected: either "nothing to commit" (everything already committed per task) or the final pack commit lands.
