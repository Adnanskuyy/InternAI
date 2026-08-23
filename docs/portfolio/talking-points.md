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
