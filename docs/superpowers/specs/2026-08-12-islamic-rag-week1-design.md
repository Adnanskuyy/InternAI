# Islamic RAG — Week 1 Design: Audit & Adapter

Date: 2026-08-12
Status: Approved (user reviewed 2026-08-12)

## Scope

Week 1 deliverables from "Pedoman Pengembangan Sistem RAG Dalil Islam" (Source Truth Aktual):

- Raw source validators for Al-Qur'an (Uthmani ID/EN) and Sahih al-Bukhari
- Source adapters (QuranAdapter, BukhariAdapter) producing `NormalizedDocument`
- Source registry (`config/sources.json`) with expandable kitab stubs

Out of scope (Week 2+): search-text embedding, indexing (Qdrant), BM25/vector retrieval, context/answer pipeline, API.

## Decisions

- Workspace root: `C:\Dev\03_Projects\InternAI` is the project root (`islamic-rag`).
- Tooling: uv (Python 3.12), pydantic v2, pytest.
- Raw source truth copied verbatim into `source_truth/` (read-only by convention). `__MACOSX`, `.DS_Store`, `index.js` excluded.
- Repo is public on GitHub (user request). Git initialized; initial commit + push.

## Components

### app/models/document.py
`NormalizedDocument(BaseModel)` per pedoman section 7: `source_id`, `source_type`, `source_name`, `reference`, `arabic`, `indonesian?`, `english?`, `search_text`, `metadata`.

### app/adapters/base.py
`SourceAdapter` Protocol: `validate_raw(path) -> list[str]`, `iter_documents(path) -> Iterator[NormalizedDocument]`.

### app/adapters/quran.py
`QuranAdapter(language)`. source_id `quran:{surah}:{verse}`. Reference `QS. {transliteration} [{id}]:{verse}`. Metadata: surah_id, surah_name_ar, surah_name, surah_translation, revelation_type, total_verses, language. search_text per pedoman section 11.1.

### app/adapters/bukhari.py
`BukhariAdapter(book_file_no)`. source_id `bukhari:book-{n}:row-{n}` (suffix-safe). Raw reference preserved verbatim. `REFERENCE_RE` / `BOOK_HADITH_RE` parsing stored in metadata only (primary_reference, in_book_reference, clean_reference). search_text per section 11.2.

### config/sources.json
Registry per pedoman section 14: quran_id, quran_en, bukhari enabled; fathul_qarib/fathul_muin disabled stubs.

### scripts/validate_sources.py
CLI implementing section 10 rules:
- Quran: 114 surahs, required fields, verses count == total_verses, unique (surah_id, verse_id), 6.236 ayat per file.
- Bukhari: 97 files (glob), each record has 4 non-empty fields, 7.277 records, unique source_ids across all files.
- Exit code 0/1 with readable report.

## Tests

- Adapter unit tests (synthetic data in tmp_path): validation catches malformed raw; iter_documents yields correct structure.
- Real data: counts (114/6236/97/7277), source_id uniqueness and format, suffix references preserved as strings, raw reference round-trip.
- Registry loads and matches enabled sources.

## Verification

`uv run pytest` and `uv run python scripts/validate_sources.py` both pass on the copied source truth.

## Definition of Done (Week 1)

- [x] Raw source truth not modified (copied verbatim, hashes verifiable).
- [x] Validator recognizes 114 surahs / 6.236 ayat per Quran file; 97 Bukhari files / 7.277 records.
- [x] All normalized documents have unique source_id + full normalized fields.
- [x] Bukhari reference suffixes (e.g. 690b) never lost to integer parsing.
- [x] Adapter contract (Protocol) ready for Fathul Qarib / Fathul Mu'in later.
