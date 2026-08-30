# Week 1 — Audit & Adapter: Design

**Date:** 2026-08-30
**Status:** Approved (design reviewed in session)
**Pedoman refs:** §§2–10, 13–14 (§29 W1); DoD §30
**8-week plan refs:** Tasks 1.1–1.6

## Goal

Deliver Week 1 of the v2 rebuild: raw source validators, Quran/Bukhari adapters,
source registry, validation CLI, golden-set re-audit + nDCG metric functions —
all TDD, followed by a report (done / results / findings).

## Non-goals

- No `search_text` composition (Week 2 normalizer, §11; per-language fields per v1 F3).
- No Qdrant, embedding, retrieval, or API work (Weeks 2–8).
- No new raw schema; `source_truth/` stays read-only (§3).

## Key decisions

1. **`raw_locator` is a first-class required field** on `NormalizedDocument`
   (not buried in `metadata`). §30 DoD requires it on every normalized document;
   pydantic enforces presence. Quran: `{file, surah_id, verse_id}`;
   Bukhari: `{file, row_no}` (§21).
2. **`search_text: Optional[str] = None`** in Week 1. §7 shows it on the model,
   but composition is deliberately deferred to Week 2's normalizer (Task 2.1).
3. **nDCG as pure functions** in `evaluation/metrics.py` with unit tests — no
   retrieval dependency; the Week 3 eval harness plugs into it.
4. **Bukhari reference parsing is metadata-only.** `source_id` is always
   `bukhari:book-{n}:row-{n}`; `primary_reference` (e.g. `690b`) and
   `in_book_reference` are parsed with suffix-safe regexes and kept as metadata
   (§6.2, §9, §10.2).
5. **Registry loader resolves adapters by name** from `config/sources.json`
   (§14); disabled sources (`fathul_qarib`, `fathul_muin`) are skipped by the
   loader without requiring adapter classes to exist.
6. **Golden set re-audit (Task 1.6)** verifies every `expected`/`grades` key in
   `evaluation/questions.json` exists in the corpus, Arabic question text is
   real Arabic (valid UTF-8, Arabic range), and refusal questions target
   unavailable sources. Findings are fixed in the golden set.

## Modules

```text
app/
├── models/document.py        # NormalizedDocument (pydantic v2)
├── adapters/
│   ├── base.py               # SourceAdapter Protocol, load_json, parse_optional
│   ├── quran.py              # QuranAdapter: validate_raw + iter_documents
│   ├── bukhari.py            # BukhariAdapter: suffix-safe ref parsing
│   └── registry.py           # load sources.json -> [(source_id, adapter, path)]
scripts/
└── validate_sources.py       # CLI: per-source audit summary, exit 0/1
evaluation/
└── metrics.py                # ndcg, recall_at_k (pure functions)
tests/
├── fixtures/                 # synthetic mini-corpus (quran id/en, bukhari)
├── test_document.py
├── test_quran_adapter.py
├── test_bukhari_adapter.py
├── test_registry.py
├── test_validators.py        # unit tests against fixtures
├── test_metrics.py
├── test_golden_set.py        # Task 1.6 audit as regression test
└── test_real_corpus.py       # @pytest.mark.slow (RUN_SLOW=1) full-corpus validation
config/sources.json           # already present (§14) — consumed, not rewritten
```

## Data model

```python
class NormalizedDocument(BaseModel):
    source_id: str                 # quran:{s}:{v} | bukhari:book-{b}:row-{r}
    source_type: Literal["quran", "hadith", "kitab"]
    source_name: str
    reference: str
    arabic: str
    indonesian: Optional[str] = None
    english: Optional[str] = None
    search_text: Optional[str] = None   # filled by Week 2 normalizer
    raw_locator: dict                   # required; traces to raw file
    metadata: dict
```

## Adapter contract (§13)

```python
class SourceAdapter(Protocol):
    source_name: str
    def validate_raw(self, path: Path) -> list[str]: ...      # [] == valid
    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]: ...
```

- `QuranAdapter(source_name="Al-Quran")` — one document per ayat; `reference`
  `QS. {transliteration}[{surah_id}]:{verse_id}`; metadata per §8; `raw_locator`
  carries the file name passed in.
- `BukhariAdapter(source_name="Sahih al-Bukhari")` — one document per JSON
  record; `reference` = raw reference verbatim; parsed refs as metadata only
  (`primary_reference`, `in_book_reference`, plus `book_file_no`, `row_no`).

## Validator checks (§10)

**Quran (per file):** root is a list; 114 surahs; each surah has `id, name,
transliteration, translation, type, total_verses, verses`; `len(verses) ==
total_verses`; each verse has `id, text, translation`; unique
`(surah_id, verse_id)`; total 6,236 ayat.

**Bukhari:** `bukhari_1.json`..`bukhari_97.json` all found; each root is a
list; every record has non-empty `reference, arabic, english, indonesian`;
unique `source_id` across all 7,277 records; suffix references never coerced
to int.

CLI prints a per-source summary (counts + first N errors) and exits non-zero
on any error.

## Testing strategy (TDD)

Each task: failing test → minimal implementation → pass → commit.

- **Unit tests** run against a synthetic mini-corpus under `tests/fixtures/`
  (2 surahs, a couple of Bukhari files, including a `690b`-style suffix row and
  deliberate schema violations for validator tests).
- **`test_real_corpus.py`** is `@pytest.mark.slow` (gated by `RUN_SLOW=1`) and
  validates the real `source_truth/` end to end.
- **Golden-set test** loads `evaluation/questions.json` and asserts referential
  integrity against the real corpus (slow-marked; the audit run is part of
  verification).

## Verification

- `uv run pytest` green.
- `uv run python scripts/validate_sources.py` exits 0 with expected counts
  (114/6,236 ×2; 97 files/7,277 records).
- `RUN_SLOW=1 uv run pytest` green.
- Golden-set audit passes (or findings fixed).

## Close-out

- Report: `docs/superpowers/reports/2026-08-30-week1-audit-adapter.md`
  (what was done, results, findings).
- Tick W1 checkboxes in `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md`.
