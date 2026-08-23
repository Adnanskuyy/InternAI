# InternAI — Islamic RAG Q&A System

**8-week solo engineering project · Python 3.13 · FastAPI · Qdrant · Ollama**

## What it does

- Answers Islamic jurisprudence questions (Indonesian, English, Arabic) with **cited evidence** from Quran and Sahih Bukhari — every answer section carries its evidence IDs.
- Retrieves with **hybrid search** (dense multilingual embeddings + BM25 + exact verse/hadith matching + synonym expansion, fused with Reciprocal Rank Fusion), understands **follow-up questions** through a conversation context layer, and generates a **structured, verified answer**: summary, sections, conclusion, confidence, limitations.
- **Verifies before answering**: a deterministic citation validator checks every evidence ID, an LLM judge checks that each claim is supported, and a refusal gate declines questions on intentionally disabled sources instead of hallucinating.

## Architecture

![Pipeline architecture](assets/architecture.png)

## Live demo (session transcript)

Real CLI output from one conversation (`portfolio-demo`), recorded against the local stack (Qdrant + `qwen3.5:4b` via Ollama). Verbatim except where marked `[...]`.

**Turn 1 — a factual fiqh question, answered with citations and verified:**

```text
Q: Berapa ukuran zakat fitrah yang harus dikeluarkan?
Ringkasan: Ukuran zakat fitrah yang harus dikeluarkan adalah satu Sha' dari kurma
atau satu Sha' dari jelai/gandum, sebagaimana disebutkan dalam hadis Nabi Muhammad SAW.

[1] Berdasarkan dalil hadis yang sahih, Rasulullah ﷺ mewajibkan pembayaran satu Sha'
    dari kurma atau satu Sha' dari jelai sebagai Zakat Fitrah bagi setiap Muslim [...]
    Dalil ini juga menyebutkan bahwa pembayaran harus dilakukan sebelum orang-orang
    keluar untuk melaksanakan shalat Id.
    Evidence: EV-002, EV-007
[...]

Kesimpulan: Ukuran zakat fitrah adalah satu Sha' (sekitar 3 kilogram) dari kurma
atau jelai/gandum, berdasarkan hadis Nabi Muhammad SAW.

Confidence: high
Verification: passed

Evidence:
  EV-002 bukhari:book-24:row-103 Reference: Sahih al-Bukhari 1503 [...] -
      Dari Ibn Umar: Rasulullah ﷺ mewajibkan pembayaran satu Sha' dari kurma atau
      satu Sha' dari jelai sebagai Zakat Fitrah ba[...]
  EV-007 bukhari:book-24:row-104 Reference: Sahih al-Bukhari 1504 [...]
  [...]
```

**Turn 2 — a follow-up, resolved against the same conversation context:**

```text
Q: Kalau dibayar dengan uang?
Ringkasan: Berdasarkan dalil-dalil yang tersedia, pembayaran Zakat Fitrah dapat
dilakukan dengan uang jika telah dikonversi menjadi nilai setara dari komoditas
yang ditentukan (kurma atau jelai) sesuai ukuran dan berat yang diketahui. [...]

[1] Dalil menunjukkan kewajiban membayar Zakat Fitrah satu Sha' kurma atau jelai
    untuk setiap Muslim [...]
    Evidence: EV-001
[...]

Confidence: high
Verification: passed
```

**Turn 3 — a question about a disabled source gets an instant refusal, not a hallucination:**

```text
Q: Bagaimana pendapat kitab Fathul Qarib tentang najis?

Confidence: low
Limitations:
  - Source Fathul Qarib, Fathul Qarib/Fathul Mu'in belum tersedia pada basis data saat ini.
Verification: passed
```

Run it yourself:

```powershell
docker compose up -d qdrant ollama
$env:OPENAI_BASE_URL = "http://localhost:11434/v1"; $env:OPENAI_API_KEY = "ollama"; $env:RAG_MODEL = "qwen3.5:4b"
uv run python scripts/ask_cli.py --question "Berapa ukuran zakat fitrah yang harus dikeluarkan?" --verbose
```

## Engineering highlights

- **Hybrid retrieval**: `multilingual-e5-base` dense + BM25 sparse, fused with RRF; exact-match detector for verse/hadith IDs; Indonesian synonym expansion.
- **Conversation context**: lexicon classifier + rule-based rewriter + resolver over persisted JSON state, so follow-ups like *"Kalau dibayar dengan uang?"* resolve correctly.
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
