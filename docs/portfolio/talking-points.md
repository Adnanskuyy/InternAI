# Talking points — InternAI (v2)

## 60–90 second pitch (~180–220 words)

Most religious-source questions need an answer you can trace, not a confident paraphrase. InternAI is a retrieval system over Quran, Hadith, and classical-kitab sources in Indonesian, English, and Arabic, built as an eight-week solo rebuild. The corpus indexes source rows side by side in all three languages, so the same question can be graded in the language it was asked. A question goes through a conversation pipeline that classifies intent, rewrites follow-ups with context, and resolves references, then dense and sparse retrieval search a Qdrant index. Hits become evidence objects, each carrying an identifier like EV-001 and a raw locator back to the exact source file. In week six I ran a four-way measured comparison — dense, sparse, reciprocal-rank fusion, and fusion plus a cross-encoder reranker — on thirty-eight graded questions. Fusion never beat dense alone, and reranking helped English but hurt Indonesian recall, so I rejected it as the global default and kept dense. That measured-default discipline is the point: every evidence item is traceable, and every default is earned by evaluation, not assumed. Next is week seven: structured answers built only from evidence, with claim verification and citation validation before anything reaches the user.

## Anticipated Q&A

**1. Why RAG for religious texts?**
Because the answer must be traceable to a specific verse, hadith, or kitab page — not a plausible-sounding paraphrase. Retrieval grounds every claim in a source row, and the Evidence Object (`EV-001`…, `raw_locator` back to the raw file) makes that trace auditable. Week 7 adds claim verification against evidence and citation validation, so unsupported claims fail closed rather than ship.

**2. How did you evaluate it?**
Week 6 ran a four-way matrix — dense, sparse, RRF fusion, RRF + cross-encoder rerank — on 38 graded questions (3 refusal/out-of-scope skipped to W7) over `islamic-sources-v3-kitab`, scored per language with nDCG@10, Recall@10, and MRR@10. Headline: en nDCG@10 0.382 with rerank vs 0.263 dense, but Indonesian recall fell (0.303 vs 0.371), and guardrail exact-ref detection stayed at 1.000 on all four runs. Results are committed CSVs, reproducible via the eval CLI.

**3. What was the hardest problem?**
A data-shape crash found by spot-checking the Evidence Object against the live index: merged Quran payloads store `raw_locator` as a list (Indonesian + English locators), and the code assumed a dict — it crashed outright. Fixing it meant normalizing both shapes so every evidence still carries a non-empty raw file, verified 3/3 against the live collection. (Honest related caveat: Arabic recall is still 0.000 in all modes — that needs query-side Arabic handling, next.)

**4. What would you do differently?**
Measure before tuning. I skipped fusion tuning because its precondition — beat dense/RRF — was never met, which saved a week of tuning a blend that loses. Earlier, I'd also normalize Arabic queries (diacritic-insensitive matching) before building the index, since Arabic currently returns near-zero signal. And I'd route per language only with approval: en → rerank is a candidate, not a default.

**5. How does it scale?**
The corpus is indexed in Qdrant with dense E5 and sparse BM25 over source-balanced pools, built by `build_index.py`; retrieval, fusion, and the opt-in reranker are separate, swappable stages behind one retriever interface, so each scales independently. Conversation state is per-session. The current limit is corpus quality (kitab dilution in dense top-10), not infrastructure.

## Live-demo fallback checklist

No recorded demo exists for this branch, so walk the real tooling instead:

1. Point at the W6 report and the `evaluation/results/v2/week6/*-summary.csv` tables — walk the A/B/C/D nDCG@10 verdict live.
2. Run `scripts/validate_sources.py` to show source validation against the raw files.
3. Run `scripts/build_index.py` (or show its config) to show how the Qdrant collection is built.
4. Run `scripts/evaluate_retrieval.py --fusion/--rerank` variants to reproduce a row of the matrix.
5. Run `scripts/evaluate_conversations.py` to show conversation-pipeline handling of follow-ups.
6. Close on the next step: W7 answer & verification (evidence-only answers, claim verifier, citation validator).
