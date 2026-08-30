# Week 1 Report — Audit & Adapter

- **Date:** 2026-08-30
- **Branch:** `v2-rebuild`
- **Spec:** [docs/superpowers/specs/2026-08-30-week1-audit-adapter-design.md](../specs/2026-08-30-week1-audit-adapter-design.md)
- **Plan:** [docs/superpowers/plans/2026-08-30-week1-audit-adapter.md](../plans/2026-08-30-week1-audit-adapter.md)

Pedoman §29 Week 1 (Audit & Adapter) is complete. All 10 plan tasks were executed subagent-driven with per-task code review, fix loops where the review caught defects, and a final full verification pass (Task 9). This report summarizes what was done, results, findings, decisions, and what comes next.

## What we did

Scope: raw-source validators, the document model, the Quran and Bukhari adapters, the source registry, corpus audit CLI, graded-metric functions, golden-set audit, and full verification against the real corpus. 14 commits on `v2-rebuild`:

```
b67b37d feat(w1): NormalizedDocument model + test fixtures
94d24c0 feat(w1): SourceAdapter protocol + load_json/parse_optional
3d1e3de fix(w1): wrap UnicodeDecodeError in RawSourceError + parse_optional annotation
6c0d5ef feat(w1): QuranAdapter with raw validator
da929f0 feat(w1): suffix-safe BukhariAdapter with raw validator
3f5384f fix(w1): BukhariAdapter skips non-numeric book files with report
d78cd7b feat(w1): source registry loader
4cf8bce feat(w1): validate_sources CLI with corpus count gates
5e45b13 test(w1): RUN_SLOW gate via conftest for slow-marked tests
418005a feat(w1): nDCG and recall metric functions
a3b9f31 test(w1): golden-set audit + real-corpus slow validation
22755b6 test(w1): enforce fathul-reference check on refusal questions
4695c2a fix(w1): validate_sources CLI runs standalone via sys.path bootstrap
a12f5c9 chore(w1): tick week 1 tasks in 8-week plan
```

Components delivered:

- **`app/models/document.py`** — pydantic `NormalizedDocument` with a required first-class `raw_locator`; `search_text` is deferred to Week 2 (None for now).
- **`app/adapters/base.py`** — `SourceAdapter` Protocol; `load_json` wraps `OSError`/`UnicodeDecodeError`/`JSONDecodeError` into `RawSourceError`; `parse_optional` helper.
- **`app/adapters/quran.py`** — `QuranAdapter.validate_raw` (114-surah / 6,236-ayat gates as optional kwargs, field checks, `len(verses)==total_verses`, unique `(surah_id, verse_id)`, never raises) and `iter_documents` (`quran:{s}:{v}` ids, `QS. Name[s]:v` references, language-routed translations, metadata per §8).
- **`app/adapters/bukhari.py`** — `BukhariAdapter` with a suffix-safe `REFERENCE_RE` (lowercase-only suffix group, no `re.I`), `source_id = bukhari:book-{n}:row-{n}` derived from file+row (never from parsed ints), raw reference preserved verbatim, parsed refs metadata-only, and skip-and-report for non-numeric book files.
- **`app/adapters/registry.py`** — loads `config/sources.json`, resolves enabled sources, skips disabled stubs without requiring their adapter classes (expandable-adapter contract, §13).
- **`scripts/validate_sources.py`** — CLI audit with corpus count gates (defaults 114/6236, 97/7277; overridable via config `expected`), standalone-runnable (sys.path bootstrap), exits 0/1, ASCII-only output.
- **`evaluation/metrics.py`** — pure `ndcg_at_k` (graded, gain 2^rel−1) and `recall_at_k` (binary top-k) for the Week 3 harness.
- **Tests** — 43 collected total: 38 fast + 5 slow gated behind `RUN_SLOW` in `tests/conftest.py`; mini-corpus fixtures under `tests/fixtures/source_truth/`.

## Results

All verification steps pass (Task 9, run twice end-to-end after a fix to the CLI):

- **Fast suite:** `uv run pytest -v` → 38 passed, 5 skipped, in ~0.45s.
- **Slow suite (`RUN_SLOW=1`):** 5 passed against the real corpus — both Quran files show 114 surahs / 6,236 ayat each with per-file unique ids; Bukhari shows 97 files / 7,277 records with globally unique ids; suffix references such as `690b` are present and preserved.
- **CLI audit:** `uv run python scripts/validate_sources.py` →

  ```
  [quran_id] OK docs=6236 errors=0
  [quran_en] OK docs=6236 errors=0
  [bukhari] OK docs=7277 files=97 errors=0
  ```

  exit code 0.
- **Raw-source integrity:** `git status source_truth/` empty — raw sources untouched; the read-only contract held.

**Golden-set audit (Task 1.6):** all 30 questions in `evaluation/questions.json` audited. Every `expected`/`grades` source_id exists in the real corpus; Arabic questions contain genuine Arabic (earlier mojibake was console cp1252 rendering only); refusal questions (Q26–Q28) have empty `expected` and reference Fathul Qarib/Mu'in (enforced by a live assertion added after review); all grades are in tiers {1, 2, 3}. No corrections to the golden set were needed.

## Findings

1. **Pedoman regex bug on real data.** Bukhari `reference` fields concatenate sections without a space (`Sahih al-Bukhari 1In-book reference`), so the pedoman's case-insensitive `(\d+[a-z]?)` with `re.I` would capture `1I` as the hadith number. Fixed with a lowercase-only suffix group: `(?i:...)` scoped to the book name only, suffix `[a-z]?` case-sensitive.
2. **Private-use Unicode in raw references.** Raw `reference` values contain `\uf0b3` separators (scrape artifact). They are preserved verbatim per §9 (the raw reference is the audit trail); parsers are robust to them.
3. **Corpus verified clean.** 97 files, 7,277 records, 0 empty required fields; suffix letters `b` and `c` present (e.g. `690b`); all records have parseable primary references.
4. **Quran `source_id` is language-independent by design.** The same ayat in the id/en files shares `quran:{s}:{v}` — uniqueness holds per file; the language namespace lives at the registry source level (`quran_id`/`quran_en`). Week 2 must account for this when indexing (composite ids or per-source collections/named payloads).
5. **Plan defects caught by the review loop (all fixed):** `UnicodeDecodeError` not wrapped in `RawSourceError`; `BukhariAdapter._book_files` could raise on non-numeric filenames (violating "never raises"); missing RUN_SLOW skip mechanism (conftest gate added); a recall@k test contradicting standard semantics; a vacuous fathul-refusal assertion; the CLI not standalone-runnable (sys.path bootstrap added).

## Decisions

- `raw_locator` is a first-class required field on `NormalizedDocument` (per §30 DoD).
- `search_text` is deferred to the Week 2 normalizer (per the v1 F3 per-language finding).
- Corpus count gates live in the CLI/tests as overridable `expected` kwargs rather than hard-coded in adapters; the registry carries `expected` config for the gates.

## Next: Week 2

- Normalizer composes `search_text` per §11 (per-language fields per v1 F3).
- Embedding client; Qdrant indexing (dense + sparse, 1 ayat / 1 hadith = 1 doc, §12).
- `build_index.py` CLI.
- **Carry-over decision needed:** the quran id/en id collision requires an index-side namespace decision (composite ids or per-source collections/named payloads).

### Final review notes (carry-overs for later weeks)

The final whole-branch review verified Week 1 DoD complete and triaged all deferred minors as acceptable; the items below must land before their consuming week:

- **Week 2:** make `QuranAdapter` fail loudly on unknown language values (a config typo like `"EN"` currently yields documents with neither translation, silently) — required before `search_text` composition/indexing. Add the two untested `app/adapters/base.py` branches (OSError wrap path, `parse_optional` int-group success) when the file is next touched. Add `len(files) != expected_files` check for extra Bukhari files.
- **Week 3:** add a `k <= 0` guard to `recall_at_k` (negative k slices from the tail) before the eval harness consumes it.
- **When the third adapter (kitab) arrives:** replace class-name string dispatch in the CLI with a gate mapping on `ResolvedSource` (or `type(adapter)` dispatch), and annotate `ResolvedSource.adapter` with the `SourceAdapter` Protocol.
