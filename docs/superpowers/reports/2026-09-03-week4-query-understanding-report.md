# Week 4 Report - Query Understanding

- **Date:** 2026-09-03
- **Branch:** `v2-rebuild`
- **Spec:** [docs/superpowers/specs/2026-09-03-week4-query-understanding-design.md](../specs/2026-09-03-week4-query-understanding-design.md)
- **Plan:** [docs/superpowers/plans/2026-09-03-week4-query-understanding.md](../plans/2026-09-03-week4-query-understanding.md)

Pedoman §29 Week 4 (§16 Query Understanding) is complete. All 10 tasks were executed subagent-driven with per-task code review, and closed with a real-index smoke suite (3 tests), the 7-run A/B matrix, and this report. Zero code fix rounds were needed this week; three plan-sync/deviation commits were made along the way (details in Findings). This report summarizes what was done, results, findings, decisions, and what comes next.

## What we did

Scope: the W3 carry-over wave (leading-zero reference canonicalization, ambiguous-alias `logging.warning` + `Bukit 15` probe, `RetrievalHit.origin` `Literal`, `ROUTABLE_LANGS` alias, full Arabic detection regex blocks, exact self-dedupe, detector built once in the eval CLI, pristine fast suite, ar/en smoke tests), the §16.1 rule-based intent & topic classifier (`config/topics.json`, 8 topics), the §16.2 corpus-verified synonym dictionary (`config/synonyms.json`, 20 groups, harakat-insensitive attestation) with the sparse-only expansion hook in `BalancedRetriever`, the eval CLI A/B flags (`--lang-source`, `--expansion`, classifier columns, w4 slug naming), the py-googletrans translation module (bulk `translate_batch` + cached sync transformer), and the `--ar-translate` wiring with committed MT cache artifacts. 14 commits on `v2-rebuild`:

```
86977f0 feat(w4): --ar-translate wiring with committed MT cache artifacts
13a8114 feat(w4): py-googletrans adapter — bulk translate_batch + cached sync transformer
fb339f5 feat(w4): eval CLI lang-source/expansion flags, classifier columns, w4 slug naming
bac87b9 docs(w4): sync task 6 decision note (harakat-insensitive attestation, dictionary fixes)
95f8d04 feat(w4): §16.2 terminology expander + corpus-verified synonym dictionary (20 groups)
3d523d6 docs(w4): sync classifier word-boundary test query in plan (task 5 deviation)
706e183 feat(w4): §16.1 rule-based intent & topic classifier with config/topics.json
d7a6688 docs(w4): sync plan to implemented load_registry arg order + qdrant_remote filter (task 4 deviations)
5868c0a chore(w4): detector built once in eval CLI, pristine fast suite, ar/en smoke
9c127ae feat(w4): sparse-only expansion hook + exact self-dedupe in BalancedRetriever
e8164c2 refactor(w4): origin Literal, ROUTABLE_LANGS aliases LANGS, full Arabic regex blocks
e783da5 feat(w4): leading-zero ref canonicalization + ambiguous-alias warning + Bukit 15 probe
fd3c0e7 docs(w4): week 4 query understanding implementation plan
68bf467 docs(w4): week 4 query understanding design spec
```

Components delivered:

- **`app/retrieval/exact.py`** (Task 1) - leading-zero references (`QS 02:183`) canonicalize to `quran:2:183` (W3 carry-over closed); `build_surah_aliases_from_pairs` emits one `logging.warning` listing dropped ambiguous keys (`bukit`, `hari-kiamat`, `terbelah`), and the probe set gained the `Bukit 15` fall-through probe.
- **`app/retrieval/base.py`, `language.py`** (Task 2) - `origin` is a `Literal`; `ROUTABLE_LANGS` aliases `LANGS`; Arabic detection covers the full Arabic Unicode blocks (W3 structural carry-overs closed).
- **`app/retrieval/balanced.py`** (Task 3) - exact hits deduped among themselves (self-dedupe, W3 carry-over closed) and the sparse-only expansion hook (`sparse_query_transformer`) - expansion never touches the dense path (v1 F4).
- **`scripts/evaluate_retrieval.py`** (Tasks 4, 7, 9) - detector built once and shared by retrieval + probes (W3 carry-over closed); `filterwarnings` pins `qdrant_client.qdrant_remote` so the fast suite is pristine; new CLI flags `--lang-source detected|golden`, `--expansion none|sparse`, `--ar-translate none|id|en`; classifier `intent`/`topic` columns recorded in every run's per-question CSV; w4 slug naming (`{date}-w4-{slug}-*.csv`); the two `--ar-translate` runs write a committed translation-cache JSON before retrieval.
- **`app/rag/query_analyzer.py`, `config/topics.json`** (Task 5) - §16.1 rule-based intent & topic classifier over 8 topics: a topic-lexicon hit → `intent="fiqh_question"` with the matched topic and its `source_preference` (from the topic's `sources`), no hit → `intent="other"` with topic `null`; Arabic substring / Latin word-boundary keyword matching, no LLM.
- **`app/rag/terminology.py`, `config/synonyms.json`** (Task 6) - §16.2 terminology expander + corpus-verified synonym dictionary (20 groups); attestation is harakat-insensitive (`_strip_harakat`, Unicode Mn) per the user-approved decision; unattested variants deleted, `judgement day` → `day of judgement`.
- **`app/rag/translation.py`** (Task 8) - py-googletrans 4.0.2 adapter: bulk `translate_batch` with `TranslationsError` aggregation + cached sync `GoogleTranslateTransformer` implementing the transformer protocol.
- **`tests/test_retrieval_real.py`** (Task 4, extended) - slow smoke now covers routed dense search over the `en` and `ar` paths (W3 carry-over closed), so "routing regressed" is separable from "model quality is poor".

## Results

- **Fast suite:** `uv run pytest -q` -> **152 passed, 11 skipped** (slow-gated), 6.33 s; no model downloads, no server needed; pristine (the pre-existing `qdrant_client` version-check warning is now filtered, W3 carry-over closed).
- **Slow smoke:** `$env:RUN_SLOW='1'; uv run pytest tests/test_retrieval_real.py -v` -> **3 passed** in 61.98 s (E5-base loaded from local cache; Qdrant at `http://localhost:6333`, collection `islamic-sources-v2`, 13,513 points): exact detection resolves and validates against the real index (`QS 2:183`, Arabic name `البقرة 183`, `HR Bukhari 5`, suffix `690b`), routed dense search returns hits with `reference` payloads over id, **en, and ar** paths.
- **7-run A/B matrix:** all 7 commands exited 0; each wrote 3 CSVs (summary / per-question / exact-ref), and the two `--ar-translate` runs additionally wrote their translation-cache JSONs - 21 CSVs + 2 JSONs committed under `evaluation/results/`. Every run prints the expected one-time warning `surah aliases dropped (ambiguous, never guessed): ['bukit', 'hari-kiamat', 'terbelah']` (Task 1's loudness, by design) and an HF Hub unauthenticated-request notice (network noise). Console summaries verbatim:

  **1. dense-detected** (`--lang-source detected`):

  ```
  [eval] mode=dense collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.000 ndcg@10=0.000 mrr@10=0.000 questions=4
  [eval] en: recall@10=0.333 ndcg@10=0.279 mrr@10=0.215 questions=6
  [eval] id: recall@10=0.389 ndcg@10=0.251 mrr@10=0.272 questions=15
  [eval] detection-accuracy ar: 1.000
  [eval] detection-accuracy en: 1.000
  [eval] detection-accuracy id: 1.000
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

  **2. sparse** (`--mode sparse`):

  ```
  [eval] mode=sparse collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.000 ndcg@10=0.000 mrr@10=0.000 questions=4
  [eval] en: recall@10=0.167 ndcg@10=0.044 mrr@10=0.024 questions=6
  [eval] id: recall@10=0.233 ndcg@10=0.134 mrr@10=0.040 questions=15
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

  **3. dense-sparse** (`--mode dense+sparse`):

  ```
  [eval] mode=dense+sparse collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.000 ndcg@10=0.000 mrr@10=0.000 questions=4
  [eval] en: recall@10=0.167 ndcg@10=0.217 mrr@10=0.167 questions=6
  [eval] id: recall@10=0.356 ndcg@10=0.251 mrr@10=0.243 questions=15
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

  **4. sparse-expanded** (`--mode sparse --expansion sparse`):

  ```
  [eval] mode=sparse collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.000 ndcg@10=0.000 mrr@10=0.000 questions=4
  [eval] en: recall@10=0.167 ndcg@10=0.044 mrr@10=0.024 questions=6
  [eval] id: recall@10=0.233 ndcg@10=0.136 mrr@10=0.038 questions=15
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

  **5. dense-sparse-expanded** (`--mode dense+sparse --expansion sparse`):

  ```
  [eval] mode=dense+sparse collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.000 ndcg@10=0.000 mrr@10=0.000 questions=4
  [eval] en: recall@10=0.167 ndcg@10=0.217 mrr@10=0.167 questions=6
  [eval] id: recall@10=0.356 ndcg@10=0.255 mrr@10=0.246 questions=15
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

  **6. dense-ar-id** (`--ar-translate id`):

  ```
  [eval] ar-translations: wrote 4 entries -> evaluation\results\2026-09-03-w4-ar-translations-id.json
  [eval] mode=dense collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.250 ndcg@10=0.208 mrr@10=0.250 questions=4
  [eval] en: recall@10=0.333 ndcg@10=0.279 mrr@10=0.215 questions=6
  [eval] id: recall@10=0.389 ndcg@10=0.251 mrr@10=0.272 questions=15
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

  **7. dense-ar-en** (`--ar-translate en`):

  ```
  [eval] ar-translations: wrote 4 entries -> evaluation\results\2026-09-03-w4-ar-translations-en.json
  [eval] mode=dense collection=islamic-sources-v2 questions=25 skipped_no_answer=5 (refusal/out-of-scope -> W7)
  [eval] ar: recall@10=0.250 ndcg@10=0.244 mrr@10=0.250 questions=4
  [eval] en: recall@10=0.333 ndcg@10=0.279 mrr@10=0.215 questions=6
  [eval] id: recall@10=0.389 ndcg@10=0.251 mrr@10=0.272 questions=15
  [eval] exact-ref detection-only (positive probes)=1.000 validated (all probes)=1.000
  ```

- **A/B comparison table** (recall@10 and graded nDCG@10 per language, 3 decimals; every cell from the committed summary CSVs - W3 baseline row from `2026-09-02-w3-baseline-summary.csv`, run rows from `2026-09-03-w4-*-summary.csv`):

  | run                | id r@10 | id nDCG@10 | en r@10 | en nDCG@10 | ar r@10 | ar nDCG@10 |
  |--------------------|---------|------------|---------|------------|---------|------------|
  | w3 baseline (dense)| 0.389   | 0.251      | 0.333   | 0.279      | 0.000   | 0.000      |
  | dense-detected     | 0.389   | 0.251      | 0.333   | 0.279      | 0.000   | 0.000      |
  | sparse             | 0.233   | 0.134      | 0.167   | 0.044      | 0.000   | 0.000      |
  | dense-sparse       | 0.356   | 0.251      | 0.167   | 0.217      | 0.000   | 0.000      |
  | sparse-expanded    | 0.233   | 0.136      | 0.167   | 0.044      | 0.000   | 0.000      |
  | dense-sparse-expanded | 0.356 | 0.255     | 0.167   | 0.217      | 0.000   | 0.000      |
  | dense-ar-id        | 0.389   | 0.251      | 0.333   | 0.279      | 0.250   | 0.208      |
  | dense-ar-en        | 0.389   | 0.251      | 0.333   | 0.279      | 0.250   | 0.244      |

- **Overall graded nDCG@10** (mean over all 25 scored questions, computed from each run's per-question CSV - the guardrail metric): w3 baseline 0.217; dense-detected 0.217; sparse 0.091; dense-sparse 0.203; sparse-expanded 0.092; dense-sparse-expanded 0.205; **dense-ar-id 0.251; dense-ar-en 0.256**.
- **Detection accuracy per language** (dense-detected run): ar 1.000 (4/4), en 1.000 (6/6), id 1.000 (15/15).
- **Arabic translation verdict vs the 0.000 baseline:** the mentor-directed experiment breaks the wall. Direct-ar went from 0.000 on every metric to r@10 0.250 / nDCG@10 0.244 / MRR 0.250 with English-destined translation (`dense-ar-en`) and 0.250 / 0.208 / 0.250 with Indonesian-destined translation (`dense-ar-id`). Per question (from the per-question CSVs): Q17 hits at rank 1 in both runs (MRR 1.000, nDCG 0.787); Q08 gains partial graded credit without a hit (nDCG 0.045 id-dest / 0.187 en-dest); Q04 and Q25 remain 0.000. en-dest is the better graded configuration on this set (0.244 vs 0.208). The translations themselves are committed (`2026-09-03-w4-ar-translations-{id,en}.json`, 4 entries each, `src=ar`); e.g. the ablution question renders as "Apa saja kewajiban wudhu?" (id) / "What are the obligations of ablution?" (en). Passthrough sanity check held: in both ar runs the id and en rows are byte-identical to the W3 baseline (0.389/0.251/0.272 and 0.333/0.279/0.215) - the transformer touches ar-routed queries only.
- **Exact-reference accuracy (§27):** unchanged across all 7 runs - detection-only (positive probes) 9/9 = 1.000; validated (all 12 probes) 12/12 = 1.000. The probe set now carries 9 positives and 3 negatives: out-of-range `QS 2:999` is string-detected but index-rejected, bare `Bukhari` produces no false match, and the new `Bukit 15` fall-through probe produces no false match (dropped ambiguous alias, per Task 1). The expansion and translation transformers do not touch the exact path.
- **Raw-source integrity:** `git status --short source_truth/` empty - corpus untouched; the read-only contract held through all 7 runs.

## Findings

1. **The Arabic translation experiment breaks the 0.000 wall, but only partially.** r@10 0.250 means 1 of 4 ar questions retrieves its expected source (Q17 at rank 1 in both destination languages); Q04/Q25 remain 0.000 even after translation, and Q08 gains only graded partial credit. Direct-ar (0.250 r@10) still sits below en (0.333) and id (0.389). This is the honest post-experiment baseline: translation fixes the *language-mismatch* part of v1 F3, not ranking quality. Against the W3 note that per-language vectors alone did not close the Arabic gap, the added lever is query-side translation via the transformer hook.
2. **The guardrail holds: no sparse/fusion/expansion config beats dense on graded nDCG@10 - dense stays default.** Overall graded nDCG@10: dense 0.217 vs best hybrid 0.205 (dense-sparse-expanded) vs 0.091-0.092 for sparse-only. The one per-language nominal beat - id nDCG@10 0.255 for dense-sparse-expanded vs 0.251 for dense - is +0.004 on 15 questions, and it comes with an en drop (0.217 vs 0.279) and a lower overall (0.205 vs 0.217). The only runs that beat the baseline overall (0.251/0.256) are the ar-translate runs, which are still dense mode plus ar-query preprocessing (id/en rows unchanged) - a preprocessing win, not a new default retriever.
3. **The Task 6 BM25-inertness finding is now measured: plain-Arabic synonym variants are inert against the diacritized index.** sparse → sparse-expanded moves id nDCG@10 0.134 → 0.136 and MRR 0.040 → 0.038 (recall unchanged); dense-sparse → dense-sparse-expanded moves id nDCG@10 0.251 → 0.255 and MRR 0.243 → 0.246; en and ar rows are byte-identical. Cause: fastembed BM25 tokenizes harakat, and the Uthmani corpus is fully diacritized, so plain (undiacritized) Arabic dictionary variants have zero token overlap with the `sparse_ar` index. The small id gains that do appear come from the dictionary's Indonesian/English variant groups. Consequence: for Arabic lexical matching, either the query or the index side must be harakat-normalized (or both) for synonym expansion to matter in the sparse path; the current +0.004 id nDCG does not justify a default change.
4. **dense-detected is byte-identical to the golden-language baseline, and detector accuracy is 1.000 on all three languages.** The routing A/B therefore shows the detector adds no noise on the golden set - every detected language matches the golden label, so routing is unchanged. What this A/B cannot show is detector value on noisy/mixed input (code-switching, Latin-script Arabic), which the golden set does not contain; that remains untested headroom, not a measured loss.
5. **Sparse-only retrieval is far below dense (overall nDCG@10 0.091 vs 0.217) and is not a standalone path.** BM25 over the per-language sparse vectors anchors lexical/reference-style matching but cannot carry multilingual topical queries. Its measured role is complementary signal for W6 fusion (Task 6.1) and a carrier for exact/lexical features like expansion.
6. **Exact-reference accuracy is invariant across all retrieval configs and transformers** - 1.000/1.000 in every run, including with expansion and translation active. Exact detection runs before retrieval paths and is untouched by query transformers; the `Bukit 15` probe confirms the new ambiguous-alias fall-through stays loud (dropped alias, no false match).
7. **Review loop: zero code fix rounds this week; three plan-sync/deviation commits.** d7a6688 synced the implemented `load_registry(config, root)` arg order and the actual `qdrant_client.qdrant_remote` filterwarnings origin (Task 4 deviations); 3d523d6 synced the classifier word-boundary test query (Task 5); bac87b9 recorded the Task 6 attestation decision in plan text. All 10 task reviews were clean.

## Decisions

- **Dense stays the default retriever (v1 guardrail).** Evaluated on overall graded nDCG@10 over all 25 scored questions: no sparse, fusion, or expansion config beats dense (0.205 best vs 0.217). The dense-sparse-expanded id gain (+0.004) is within noise and bought with an en loss.
- **The ar-translation transformer is validated but stays opt-in (`--ar-translate`), not default.** The experiment is a clear positive vs the 0.000 direct-ar baseline and costs id/en nothing, but it rests on 4 ar questions; en-dest (nDCG@10 0.244) is the preferred destination if/when it is promoted. Promotion to default ar preprocessing is deferred until the ar evaluation set grows (or W5 context work lands), so the decision is made on more than 4 questions.
- **Expansion stays sparse-only (v1 F4), now with measurement.** The dense path is untouched by the expander by design; the A/B confirms there is currently nothing to gain from feeding it dense too (dense-sparse-expanded ≈ dense-sparse, both below dense).
- **Harakat-insensitive dictionary attestation stands (user-approved, 2026-09-03; commit bac87b9):** attestation strips Unicode combining marks (Mn, `_strip_harakat`) so plain dictionary variants attest against the fully diacritized Uthmani corpus; unattested variants were deleted (`wudhlu`, `ablution`, `saum`, `sawm`, `shiyam`, `du'a`, `polytheism`) and `judgement day` replaced with `day of judgement`. The committed `config/synonyms.json` (20 groups, all attested) is the authoritative dictionary state. Known consequence measured in Finding 3.
- **Baseline and run artifacts are committed CSVs/JSONs** (`evaluation/results/2026-09-03-w4-*.csv`, `2026-09-03-w4-ar-translations-{id,en}.json`, UTF-8, date-prefixed); every number in this report traces to them. Overall nDCG@10 values are means over the committed per-question CSVs (reported to 3 decimals).
- **Exact-ref accuracy is reported two ways** per §27: detection-only over positive probes, and validated over all probes - unchanged from W3 and identical across all 7 runs.
- **W3 carry-overs are closed by W4 work:** leading-zero canonicalization + ambiguous-alias warning + `Bukit 15` probe (Task 1), `origin` Literal / `ROUTABLE_LANGS` / full Arabic regex (Task 2), exact self-dedupe (Task 3), detector built once + pristine suite + ar/en smoke (Task 4).

## Next: Week 5

- **Conversation state** (§16.3, Task 5.1): conversation_id, active topic/issue/sources, last_evidence_ids.
- **Context resolver** (§24, Task 5.2): resolve follow-ups ("hadis yang tadi") against `last_evidence_ids`.
- **Standalone question generator** (§16.4, Task 5.3): turn → standalone query, then re-retrieve.
- **Context + follow-up eval** (§28, Task 5.4): detection accuracy, standalone correctness, context-switch accuracy, resolution accuracy, recall@10 after resolution, citation correctness per turn.
- **Carry-in candidates from W4:** the ar-translate transformer is a natural input to the standalone-question pipeline (standalone queries in ar may also want translation); W5 adds stateful intent detection (follow-up / context-switch) on top of the stateless W4 classifier — the W4 classifier is the stateless topic layer only.

### Carry-overs (deferred minors from the review loops)

Tracked in the SDD ledger; all are small, none block W5:

- BOM (U+FEFF) sits inside the FE70–FEFF regex range, so a BOM-only string classifies as `ar` - pathological input only (Task 2 deferral).
- `expand_query` matches variants on substring, not word-boundary (Task 6 deferral; future hardening - would also slightly change A/B numbers, so it is deliberately not patched post-measurement).
- `detect_language` runs twice per question in `--lang-source detected` mode, `collect_ar_texts` re-detects, and `questions.json` is parsed twice in ar runs (Tasks 7/9 brief-verbatim minors).
- Unused `QueryAnalysis` import in `tests/test_query_analyzer.py`; unused monkeypatch fixture in a translation test; one E302 blank line in `evaluate_retrieval.py`; `test_first_topic_in_file_order_wins` does not exercise real keyword overlap; the expansion-flag guard test's RED phase was vacuous (argparse `choices` already rejected it) (Tasks 5/7/9 deferrals).
- Structural, project-wide (housekeeping pass, not W4-specific): CWD-relative data loads mirror the established test convention.
