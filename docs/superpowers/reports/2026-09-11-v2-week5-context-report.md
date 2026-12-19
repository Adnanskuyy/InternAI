# Week 5 Report — Conversation Context

**Dates:** 2026-09-11 · **Branch:** `v2-rebuild` · **Spec:** `docs/superpowers/specs/2026-09-11-v2-week5-context-design.md` · **Plan:** `docs/superpowers/plans/2026-09-11-v2-week5-context.md`

## 1. What we did

Pedoman §29 Week 5 (Context; §§16.3–16.4, 24) implemented end to end, 10 tasks, TDD, per-task review:

1. `HitOrigin` gained `"fetch"`; `BalancedRetriever.fetch_by_source_id()` re-fetches a stored point (exact-hit loop refactored onto it).
2. `config/topics.json` subtopic lexicons + W4 classifier now populates `subtopic`/`issue` (so `active_issue` is real).
3. `app/context/state.py`: `TurnRecord`/`ConversationState` (§16.3 schema, version 1) + `JsonConversationStore` (one pretty UTF-8 JSON per conversation, atomic tmp+`os.replace`, traversal-safe ids, IDs + user text only — never answer text).
4. `app/context/resolver.py`: deterministic ordered rules — first turn → typed/generic evidence reference (`hadis`→`bukhari:`, `ayat`→`quran:`, `generic`→all) → anaphoric opener → short topic-less question (ellipsis) → standalone vs context switch.
5. `app/context/rewriter.py`: `RuleBasedRewriter` templates (ID `{prev} apabila {cond}?`, EN `{prev} if {cond}?`, AR `{prev} إذا {cond}؟`), `Rewriter` protocol seam for a future LLM rewriter, `normalize_standalone`.
6. `app/context/pipeline.py`: `ConversationPipeline.ask()` — state load → classify → resolve → rewrite → retrieve (evidence-ref: fetch-only, no search) → state update → save; `TurnResult` audit record.
7. `evaluation/conversations.json` refreshed for v2: schema + `expected_reference_type`, v2 topic keys, v2 template standalone strings.
8. `evaluation/context_metrics.py`: pure helpers (`expected_reference_ids`, `evidence_reference_matches`, `standalone_matches`, `RETRIEVAL_KINDS`).
9. `scripts/evaluate_conversations.py`: conversation eval CLI (six §28 metrics, fresh state per conversation, collection preflight, CSVs, AR pre-translation for the anchor run).
10. Two live runs on `islamic-sources-v3-kitab` + this report.

Spec/plan were amended during execution where the plan text contradicted pinned tests: resolver ellipsis semantics (`bc722c7`) and one inverted set-equality test expectation (`d31ab57`).

## 2. Golden-set coverage

`evaluation/conversations.json` — 12 conversations / 35 turns (refreshed from v1, all expected IDs re-validated against the v3-kitab corpus both from source files and a `RUN_SLOW` live-collection test).

| Expected kind | Turns | Language split |
|---|---|---|
| `first_turn` | 12 | id 10 / en 1 / ar 1 (conversation language) |
| `anaphoric` | 11 | all with `expected_standalone` |
| `evidence_reference` | 6 | 5 `hadis` + 1 `ayat` (`conv-08` t4) |
| `context_switch` | 3 | — |
| `standalone` | 3 | — |

## 3. Baseline validation

- Fast suite: **246 passed, 12 skipped** at HEAD `790544a` (was 229 before this week).
- Golden IDs: fast adapter-based corpus validation (Quran id/en, Bukhari, both kitab files) + `@pytest.mark.slow` scroll test against the live collection.
- Live eval ran against `islamic-sources-v3-kitab` (14,403 points = 6,236 quran + 7,277 bukhari + 890 kitab), dense e5-base, `top_k=10`, Qdrant v1.19.0.

## 4. Results — All Six §28 Metrics

Runs (identical metric totals):

- default: `uv run python scripts/evaluate_conversations.py --mode dense --ar-translate none`
- anchor: `uv run python scripts/evaluate_conversations.py --mode dense --ar-translate en`

| Metric | Run 1 (default) | Run 2 (ar→en) | v1 W5 (13,513-pt corpus) |
|---|---|---|---|
| Follow-up detection accuracy | 35/35 = 1.000 | 35/35 = 1.000 | 35/35 = 1.000 |
| Standalone question correctness | 11/11 = 1.000 | 11/11 = 1.000 | 11/11 = 1.000 |
| Context switch accuracy | 6/6 = 1.000 | 6/6 = 1.000 | 6/6 = 1.000 |
| Evidence reference resolution accuracy | **6/6 = 1.000** | **6/6 = 1.000** | 0/6 = 0.000 (metric artifact) |
| Retrieval Recall@10 after resolution | 7/29 = 0.241 | 7/29 = 0.241 | 0.345 |
| Citation correctness per turn | 301/301 = 1.000 | 301/301 = 1.000 | 319/319 = 1.000 |

Measurement context: v1's recall 0.345 came from a hybrid BM25+RRF run on the 13,513-point corpus, while this week's default is dense e5-base on the 14,403-point `islamic-sources-v3-kitab` corpus — the two numbers are not directly comparable.

### 4.1 Per-language

| Language | follow-up | standalone | context switch | evidence ref | recall@10 |
|---|---|---|---|---|---|
| id | 30/30 | 9/9 | 6/6 | 5/5 | 7/25 |
| en | 3/3 | 1/1 | — | 1/1 | 0/2 |
| ar | 2/2 | 1/1 | — | — | 0/2 |

### 4.2 Per expected kind

| Kind | follow-up | standalone | context switch | evidence ref | recall@10 |
|---|---|---|---|---|---|
| `first_turn` | 12/12 | — | — | — | 2/12 |
| `anaphoric` | 11/11 | 11/11 | — | — | 3/11 |
| `evidence_reference` | 6/6 | — | — | 6/6 | n/a |
| `context_switch` | 3/3 | — | 3/3 | — | 2/3 |
| `standalone` | 3/3 | — | 3/3 | — | 0/3 |

## 5. Findings

**5.1 Deterministic context mechanics are at ceiling.** Follow-up detection, standalone correctness, and context-switch accuracy are 35/35, 11/11, 6/6 on all languages. The resolver rules and rewriter templates are language-aware and need no model.

**5.2 The evidence-reference metric is mechanically correct.** v1's 0/6 was a measurement flaw (golden ideal IDs vs the previous turn's actual `last_evidence_ids`). With the mechanical semantics, resolution scores 6/6: each reference turn re-fetched exactly the previous turn's actual ids filtered by type, with zero searches and `last_evidence_ids` unchanged. Citation correctness 301/301 confirms every emitted id re-fetches with a matching payload. This 1.0 does not imply all six turns carried evidence — see 5.7.

**5.3 Context resolution adds no retrieval regression.** On anaphoric turns the informational raw-question recall was 4/11 vs 3/11 after rewrite; rewriting changes the query but not the recall ceiling. The ceiling is the same one Week 4 measured: 22 of 29 retrieval turns miss at least one golden id.

**5.4 Kitab dilution dominates the remaining recall gap.** 22/29 retrieval turns fail recall@10 and kitab pages crowd the top-10 in most: `conv-02` (expected `bukhari:book-4:row-105`, retrieved kitab pages), `conv-04` (`kitab:fathul-qorib` pages), `conv-08` t3, `conv-10`, among others. This matches the W4.2 finding: a 14,403-point corpus with 890 kitab pages dilutes previously top-10 quran/bukhari evidence.

**5.5 The Arabic anchor changes retrieval, not resolution.** Across both runs only 2 of 35 turns differ (`conv-11-ar` t1/t2 `evidence_ids`): the anchor replaces near-random Arabic-query hits (`quran:80:39`, `quran:69:1`, …) with plausible bukhari book-4 rows; `quran:5:6` is still missed, so ar recall stays 0/2 (n=2 — directional only).

**5.6 Empty-metric and edge behavior is safe.** Turns with no expected standalone/context-switch/evidence-ref produce `(0, 0)` rates that render as empty cells / `n/a`, never crashes; the live evals completed cleanly with only standard W3/W4 warnings.

**5.7 Evidence-reference vacuity.** 3 of the 6 evidence-reference turns resolved to an EMPTY list — `conv-02` t3, `conv-07` t3, `conv-08` t4 — because the previous turn's actual top-10 contained only kitab pages (no `quran:`/`bukhari:` ids). They therefore pass their 1/1 check trivially, contribute 0 ids to the 301 citation denominator, and would leave a W7 answer layer with no evidence to synthesize from. The per-turn CSV records the empty `resolved_evidence_ids` for these turns.

## 6. Decisions

- **Evidence Reference Resolution Accuracy = mechanical semantics** against the previous turn's actual `last_evidence_ids` filtered by expected reference type (user-approved; golden encodes the type).
- **Keep tested ellipsis behavior** (short topic-less questions are follow-ups) and match spec cue `bagaimana dengan`; spec/plan amended (`bc722c7`).
- **No retriever default changes.** Dense e5-base remains the default; the `--ar-translate en` anchor stays opt-in (W4 guardrail).
- **Rewriter language fallback is conservative.** For languages outside id/en/ar, `RuleBasedRewriter` returns `standalone_question=None` rather than the plan's passthrough fallback — safer (no merged-language query) and test-covered (`test_unknown_language_has_no_rewrite`).
- **Source-aware kitab cap deferred to Week 6** (fusion/RRF), per the W4.2 recommendation.

## 7. Recommendations for Week 6

1. **Source-aware kitab cap in fusion** (cap kitab pages in fused top-10) — directly targets finding 5.4; evaluate with the W6 A/B guardrail.
2. **Reranker over the fused candidate pools** — lift the exact quran/bukhari rows that kitab pages currently push out.
3. **Evidence builder** that preserves exact `source_id`s through to the answer layer; the citation metric (301/301) is ready to score it.
4. **Reuse the golden conversation set as the context regression suite** for W6–W8; keep the six §28 metrics wired into the CLI.

## 8. Artifacts

- `evaluation/results/v2/week5-context/2026-09-11-w5-dense-summary.csv` / `-per-turn.csv` (default run)
- `evaluation/results/v2/week5-context/2026-09-11-w5-dense-ar-en-summary.csv` / `-per-turn.csv` (anchor run)
- Code: commits `d2f16e3` … `790544a` (Tasks 1–9), docs `bc722c7`, `d31ab57`; spec `ca8852d`; plan `b9b79bd`
- Golden set: `evaluation/conversations.json`; metrics: `evaluation/context_metrics.py`; CLI: `scripts/evaluate_conversations.py`
- Working breakdown (per-language/per-kind/failure detail): `.superpowers/sdd/2026-09-11-v2-week5-context/w5-breakdown.txt` (git-ignored scratch)

## 9. Method note

Both runs used the CLI defaults (`--collection islamic-sources-v3-kitab`, `--out-dir evaluation/results/v2/week5-context`, `--tag w5`, `--top-k 10`, `--mode dense`, `--norm-ar off`, `--dense-model e5-base`); each conversation is evaluated with fresh state (`store.delete` before replay); the anchor run pre-translated the two Arabic conversation texts (question + expected standalone) via googletrans before constructing the retriever. Errors in CI logs (surah alias drop notices, HF warnings) are benign and standard from W3/W4. Deviations carried from v1/v2 spec: **D1** — the ID template omits pedoman's optional "yang"; **D6** — conditions are not reordered. Both are documented in the spec; resolution metrics are unaffected.
