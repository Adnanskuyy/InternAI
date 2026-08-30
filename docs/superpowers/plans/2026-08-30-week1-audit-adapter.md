# Week 1 — Audit & Adapter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver Pedoman §29 Week 1: raw validators, Quran/Bukhari adapters, source registry, validation CLI, golden-set re-audit + nDCG metric functions — TDD, ending with a report.

**Architecture:** Read-only `source_truth/` → `SourceAdapter` implementations (`QuranAdapter`, `BukhariAdapter`) that `validate_raw()` and `iter_documents()` → pydantic `NormalizedDocument`. `config/sources.json` registry is resolved by `app/adapters/registry.py`; `scripts/validate_sources.py` runs the full audit with expected corpus counts and exits non-zero on failure.

**Tech Stack:** Python 3.13 + uv, pydantic v2, pytest. Windows shell — always run Python via `uv run python`; never print raw Arabic to the console (cp1252).

**Spec:** `docs/superpowers/specs/2026-08-30-week1-audit-adapter-design.md`

## Global Constraints

- `source_truth/` is **read-only** — never modified, converted, or rewritten (Pedoman §3).
- Quran `source_id` = `quran:{surah_id}:{verse_id}`; Bukhari `source_id` = `bukhari:book-{book_file_no}:row-{row_no}` — never derived from parsed integers of the reference text (§6).
- Bukhari suffix references (`690b`, `1390c`) are kept as strings; the primary-number regex must use a **lowercase-only** suffix group (`[a-z]?`, NOT `re.I`) because real data concatenates fields (`Sahih al-Bukhari 1In-book reference`) and a case-insensitive suffix would capture `1I`.
- Bukhari `reference` is preserved verbatim in `reference`; parsed refs are metadata only (§9).
- Expected corpus gates: 114 surahs / 6,236 ayat per Quran file; 97 Bukhari files / 7,277 records (§10). These live in the CLI and slow tests, NOT hard-coded in adapters (fixtures are small).
- `raw_locator` is a required first-class field: Quran `{file, surah_id, verse_id}`; Bukhari `{file, row_no}` (§21, §30).
- `search_text` is `Optional[str] = None` in Week 1 — composed by the Week 2 normalizer (§11).
- Every task ends with: failing test written → minimal impl → tests pass → commit.
- Run tests with `uv run pytest ...`; full-corpus/slow tests gated by `RUN_SLOW=1`.

---

### Task 1: Package scaffolding + `NormalizedDocument` + fixtures

**Files:**
- Create: `app/__init__.py`, `app/models/__init__.py`, `app/adapters/__init__.py`, `app/indexing/__init__.py`, `app/retrieval/__init__.py`, `app/context/__init__.py`, `app/rag/__init__.py`, `app/api/__init__.py` (empty; only `app/models/` gets code this week)
- Create: `app/models/document.py`
- Create: `tests/fixtures/source_truth/quran-fixture-id.json`
- Create: `tests/fixtures/source_truth/quran-fixture-en.json`
- Create: `tests/fixtures/source_truth/hadist/bukhari/bukhari_1.json`
- Create: `tests/fixtures/source_truth/hadist/bukhari/bukhari_2.json`
- Test: `tests/test_document.py`

**Interfaces:**
- Produces: `NormalizedDocument` (pydantic BaseModel) with fields `source_id: str`, `source_type: Literal["quran","hadith","kitab"]`, `source_name: str`, `reference: str`, `arabic: str`, `indonesian: Optional[str] = None`, `english: Optional[str] = None`, `search_text: Optional[str] = None`, `raw_locator: dict`, `metadata: dict`.

- [ ] **Step 1: Write the failing test** — `tests/test_document.py`

```python
import pytest
from pydantic import ValidationError

from app.models.document import NormalizedDocument


def _base(**overrides):
    fields = dict(
        source_id="quran:1:1",
        source_type="quran",
        source_name="Al-Quran",
        reference="QS. Al-Fatihah[1]:1",
        arabic="بِسْمِ اللَّهِ",
        raw_locator={"file": "quran-fixture-id.json", "surah_id": 1, "verse_id": 1},
        metadata={"language": "id"},
    )
    fields.update(overrides)
    return fields


def test_minimal_document():
    doc = NormalizedDocument(**_base())
    assert doc.source_id == "quran:1:1"
    assert doc.indonesian is None
    assert doc.english is None
    assert doc.search_text is None


def test_raw_locator_is_required():
    fields = _base()
    del fields["raw_locator"]
    with pytest.raises(ValidationError):
        NormalizedDocument(**fields)


def test_source_type_is_constrained():
    with pytest.raises(ValidationError):
        NormalizedDocument(**_base(source_type="news"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_document.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app'`

- [ ] **Step 3: Write minimal implementation** — `app/models/document.py` (plus empty `__init__.py` files for the packages listed above)

```python
from typing import Literal, Optional

from pydantic import BaseModel


class NormalizedDocument(BaseModel):
    source_id: str
    source_type: Literal["quran", "hadith", "kitab"]
    source_name: str
    reference: str
    arabic: str
    indonesian: Optional[str] = None
    english: Optional[str] = None
    search_text: Optional[str] = None
    raw_locator: dict
    metadata: dict
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_document.py -v`
Expected: 3 passed

- [ ] **Step 5: Create fixtures** — small synthetic mini-corpus mirroring the real raw structure.

`tests/fixtures/source_truth/quran-fixture-id.json`:

```json
[
  {
    "id": 1,
    "name": "ةحتافلا",
    "transliteration": "Al-Fatihah",
    "translation": "Pembukaan",
    "type": "meccan",
    "total_verses": 2,
    "verses": [
      {"id": 1, "text": "بِسْمِ اللَّهِ الرَّحْمَنِ الرَّحِيمِ", "translation": "Dengan nama Allah Yang Maha Pengasih, Maha Penyayang."},
      {"id": 2, "text": "الْحَمْدُ لِلَّهِ رَبِّ الْعَلَمِينَ", "translation": "Segala puji bagi Allah, Tuhan seluruh alam."}
    ]
  },
  {
    "id": 2,
    "name": "ةرقبلا",
    "transliteration": "Al-Baqarah",
    "translation": "Sapi",
    "type": "medinan",
    "total_verses": 1,
    "verses": [
      {"id": 183, "text": "يَا أَيُّهَا الَّذِينَ آمَنُوا", "translation": "Wahai orang-orang yang beriman."}
    ]
  }
]
```

`tests/fixtures/source_truth/quran-fixture-en.json`: same structure, `translation` values in English ("The Opener", "The Cow", "In the name of Allah...", "[All] praise is [due] to Allah...", "O you who have believed").

`tests/fixtures/source_truth/hadist/bukhari/bukhari_1.json`:

```json
[
  {
    "reference": "Reference\uf0b3:\uf0b3Sahih al-Bukhari 1In-book reference\uf0b3:\uf0b3Book 1, Hadith 1",
    "arabic": "إِنَّمَا الأَعْمَالُ بِالنِّيَّاتِ",
    "english": "Actions are but by intentions.",
    "indonesian": "Sesungguhnya setiap amal itu tergantung niatnya."
  },
  {
    "reference": "Reference\uf0b3:\uf0b3Sahih al-Bukhari 690bIn-book reference\uf0b3:\uf0b3Book 89, Hadith 16",
    "arabic": "حديث اختبار لاحقة",
    "english": "A test hadith with a letter suffix.",
    "indonesian": "Hadis uji dengan suffix huruf."
  }
]
```

`tests/fixtures/source_truth/hadist/bukhari/bukhari_2.json`:

```json
[
  {
    "reference": "Reference\uf0b3:\uf0b3Sahih al-Bukhari 2In-book reference\uf0b3:\uf0b3Book 2, Hadith 1",
    "arabic": "بُنِيَ الإِسْلَامُ عَلَى خَمْسٍ",
    "english": "Islam is built upon five.",
    "indonesian": "Islam dibangun di atas lima perkara."
  }
]
```

- [ ] **Step 6: Commit**

```bash
git add app tests/fixtures tests/test_document.py
git commit -m "feat(w1): NormalizedDocument model + test fixtures"
```

---

### Task 2: Adapter base — Protocol, `load_json`, `parse_optional`

**Files:**
- Create: `app/adapters/base.py`
- Test: `tests/test_adapter_base.py`

**Interfaces:**
- Produces:
  - `load_json(path: Path) -> list` (raises `RawSourceError` on JSON/structure problems)
  - `parse_optional(pattern: re.Pattern, text: str, group: int | tuple[int, ...] = 1) -> str | tuple | None`
  - `SourceAdapter` Protocol: `source_name: str`; `validate_raw(self, path: Path, **expected) -> list[str]`; `iter_documents(self, path: Path) -> Iterator[NormalizedDocument]` (adapters accept keyword-only expected-count gates: Quran `expected_surahs`, `expected_ayat`; Bukhari `expected_files`, `expected_records`; `None` skips the gate).

- [ ] **Step 1: Write the failing test** — `tests/test_adapter_base.py`

```python
import json
import re

import pytest

from app.adapters.base import RawSourceError, load_json, parse_optional


def test_load_json_returns_list(tmp_path):
    p = tmp_path / "ok.json"
    p.write_text(json.dumps([{"a": 1}]), encoding="utf-8")
    assert load_json(p) == [{"a": 1}]


def test_load_json_rejects_non_list_root(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"a": 1}), encoding="utf-8")
    with pytest.raises(RawSourceError):
        load_json(p)


def test_load_json_rejects_malformed_json(tmp_path):
    p = tmp_path / "broken.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(RawSourceError):
        load_json(p)


def test_parse_optional_match():
    m = re.compile(r"Sahih al-Bukhari\s+(\d+)([a-z]?)")
    assert parse_optional(m, "Sahih al-Bukhari 690b stuff", (1, 2)) == ("690", "b")


def test_parse_optional_no_match_returns_none():
    m = re.compile(r"zzz(\d+)")
    assert parse_optional(m, "nothing here") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_adapter_base.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.adapters.base'`

- [ ] **Step 3: Write minimal implementation** — `app/adapters/base.py`

```python
import json
import re
from pathlib import Path
from typing import Iterator, Protocol, Union, runtime_checkable

from app.models.document import NormalizedDocument


class RawSourceError(Exception):
    pass


def load_json(path: Path) -> list:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RawSourceError(f"cannot load {path}: {exc}") from exc
    if not isinstance(data, list):
        raise RawSourceError(f"{path}: root must be a list, got {type(data).__name__}")
    return data


def parse_optional(
    pattern: re.Pattern,
    text: str,
    group: Union[int, tuple[int, ...]] = 1,
):
    match = pattern.search(text)
    if match is None:
        return None
    if isinstance(group, tuple):
        return tuple(match.group(g) for g in group)
    return match.group(group)


@runtime_checkable
class SourceAdapter(Protocol):
    source_name: str

    def validate_raw(self, path: Path, **expected) -> list[str]: ...

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]: ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_adapter_base.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add app/adapters/base.py tests/test_adapter_base.py
git commit -m "feat(w1): SourceAdapter protocol + load_json/parse_optional"
```

---

### Task 3: `QuranAdapter`

**Files:**
- Create: `app/adapters/quran.py`
- Test: `tests/test_quran_adapter.py`

**Interfaces:**
- Consumes: `NormalizedDocument`, `load_json` from Tasks 1–2.
- Produces: `QuranAdapter(language: str)` with:
  - `validate_raw(path: Path, *, expected_surahs: int | None = None, expected_ayat: int | None = None) -> list[str]` — checks §10.1: root list, surah fields (`id, name, transliteration, translation, type, total_verses, verses`), `len(verses) == total_verses`, verse fields (`id, text, translation`), unique `(surah_id, verse_id)`, plus optional count gates. Returns error strings (`[]` = valid).
  - `iter_documents(path: Path) -> Iterator[NormalizedDocument]` — `source_id=f"quran:{surah_id}:{verse_id}"`, `reference=f"QS. {transliteration}[{surah_id}]:{verse_id}"`, `arabic=verse["text"]`, translation routed by language (`id` → `indonesian`, `en` → `english`), `raw_locator={"file": path.name, "surah_id": ..., "verse_id": ...}`, metadata per §8.

- [ ] **Step 1: Write the failing test** — `tests/test_quran_adapter.py`

```python
import json
from pathlib import Path

from app.adapters.quran import QuranAdapter

FIXTURE = Path("tests/fixtures/source_truth/quran-fixture-id.json")


def test_validate_raw_fixture_is_clean():
    errors = QuranAdapter(language="id").validate_raw(FIXTURE)
    assert errors == []


def test_validate_raw_reports_missing_surah_fields(tmp_path):
    data = [{"id": 1, "verses": [{"id": 1, "text": "x", "translation": "y"}]}]
    p = tmp_path / "q.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(p)
    assert any("transliteration" in e for e in errors)


def test_validate_raw_reports_verse_count_mismatch(tmp_path):
    data = [{
        "id": 1, "name": "n", "transliteration": "T", "translation": "t",
        "type": "meccan", "total_verses": 5,
        "verses": [{"id": 1, "text": "x", "translation": "y"}],
    }]
    p = tmp_path / "q.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(p)
    assert any("total_verses" in e for e in errors)


def test_validate_raw_reports_duplicate_verse(tmp_path):
    verse = {"id": 1, "text": "x", "translation": "y"}
    data = [{
        "id": 1, "name": "n", "transliteration": "T", "translation": "t",
        "type": "meccan", "total_verses": 2, "verses": [verse, dict(verse)],
    }]
    p = tmp_path / "q.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    errors = QuranAdapter(language="id").validate_raw(p)
    assert any("duplicate" in e for e in errors)


def test_validate_raw_count_gates():
    errors = QuranAdapter(language="id").validate_raw(
        FIXTURE, expected_surahs=114, expected_ayat=6236
    )
    assert any("expected 114 surahs" in e for e in errors)
    assert any("expected 6236 ayat" in e for e in errors)
    ok = QuranAdapter(language="id").validate_raw(
        FIXTURE, expected_surahs=2, expected_ayat=3
    )
    assert ok == []


def test_iter_documents_routes_translation_by_language():
    docs = list(QuranAdapter(language="id").iter_documents(FIXTURE))
    assert len(docs) == 3
    first = docs[0]
    assert first.source_id == "quran:1:1"
    assert first.reference == "QS. Al-Fatihah[1]:1"
    assert first.indonesian is not None and first.english is None
    assert first.raw_locator == {"file": "quran-fixture-id.json", "surah_id": 1, "verse_id": 1}
    assert first.metadata["surah_name"] == "Al-Fatihah"
    assert first.metadata["revelation_type"] == "meccan"
    assert first.search_text is None
    baqarah = [d for d in docs if d.source_id == "quran:2:183"][0]
    assert baqarah.reference == "QS. Al-Baqarah[2]:183"


def test_iter_documents_english_file():
    en = list(QuranAdapter(language="en").iter_documents(
        Path("tests/fixtures/source_truth/quran-fixture-en.json")))
    assert all(d.english is not None and d.indonesian is None for d in en)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_quran_adapter.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.adapters.quran'`

- [ ] **Step 3: Write minimal implementation** — `app/adapters/quran.py`

```python
from pathlib import Path
from typing import Iterator, Optional

from app.adapters.base import load_json
from app.models.document import NormalizedDocument

SURAH_FIELDS = ("id", "name", "transliteration", "translation", "type", "total_verses", "verses")
VERSE_FIELDS = ("id", "text", "translation")


class QuranAdapter:
    source_name = "Al-Quran"

    def __init__(self, language: str):
        self.language = language

    def validate_raw(
        self,
        path: Path,
        *,
        expected_surahs: Optional[int] = None,
        expected_ayat: Optional[int] = None,
    ) -> list[str]:
        errors: list[str] = []
        try:
            data = load_json(path)
        except Exception as exc:  # noqa: BLE001 - validator reports, never raises
            return [f"{path.name}: {exc}"]

        seen: set[tuple[int, int]] = set()
        total_ayat = 0
        for surah in data:
            sid = surah.get("id") if isinstance(surah, dict) else None
            if not isinstance(surah, dict):
                errors.append(f"{path.name}: surah entry is not an object")
                continue
            for field in SURAH_FIELDS:
                if field not in surah:
                    errors.append(f"{path.name}: surah {sid} missing field '{field}'")
            verses = surah.get("verses")
            total = surah.get("total_verses")
            if isinstance(verses, list) and isinstance(total, int) and len(verses) != total:
                errors.append(
                    f"{path.name}: surah {sid} has {len(verses)} verses but total_verses={total}"
                )
            if not isinstance(verses, list):
                continue
            for verse in verses:
                if not isinstance(verse, dict):
                    errors.append(f"{path.name}: surah {sid} verse entry is not an object")
                    continue
                vid = verse.get("id")
                for field in VERSE_FIELDS:
                    if field not in verse:
                        errors.append(f"{path.name}: surah {sid} verse {vid} missing field '{field}'")
                if isinstance(sid, int) and isinstance(vid, int):
                    if (sid, vid) in seen:
                        errors.append(f"{path.name}: duplicate surah_id+verse_id pair ({sid},{vid})")
                    seen.add((sid, vid))
                    total_ayat += 1
        if expected_surahs is not None and len(data) != expected_surahs:
            errors.append(f"{path.name}: expected {expected_surahs} surahs, found {len(data)}")
        if expected_ayat is not None and total_ayat != expected_ayat:
            errors.append(f"{path.name}: expected {expected_ayat} ayat, found {total_ayat}")
        return errors

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]:
        data = load_json(path)
        file_name = path.name
        for surah in data:
            for verse in surah["verses"]:
                translation = verse["translation"]
                indonesian = translation if self.language == "id" else None
                english = translation if self.language == "en" else None
                yield NormalizedDocument(
                    source_id=f"quran:{surah['id']}:{verse['id']}",
                    source_type="quran",
                    source_name=self.source_name,
                    reference=f"QS. {surah['transliteration']}[{surah['id']}]:{verse['id']}",
                    arabic=verse["text"],
                    indonesian=indonesian,
                    english=english,
                    raw_locator={"file": file_name, "surah_id": surah["id"], "verse_id": verse["id"]},
                    metadata={
                        "language": self.language,
                        "surah_id": surah["id"],
                        "surah_name_ar": surah["name"],
                        "surah_name": surah["transliteration"],
                        "surah_translation": surah["translation"],
                        "revelation_type": surah["type"],
                        "total_verses": surah["total_verses"],
                    },
                )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_quran_adapter.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add app/adapters/quran.py tests/test_quran_adapter.py
git commit -m "feat(w1): QuranAdapter with raw validator"
```

---

### Task 4: `BukhariAdapter` (suffix-safe)

**Files:**
- Create: `app/adapters/bukhari.py`
- Test: `tests/test_bukhari_adapter.py`

**Interfaces:**
- Consumes: `NormalizedDocument`, `load_json`, `parse_optional`.
- Produces: `BukhariAdapter()` with:
  - `validate_raw(path: Path, *, expected_files: int | None = None, expected_records: int | None = None) -> list[str]` — `path` is the **directory** containing `bukhari_N.json`; globs + numeric-sorts files; checks §10.2 (root list per file, non-empty `reference/arabic/english/indonesian`), contiguous file numbering when `expected_files` given, optional record-count gate.
  - `iter_documents(path: Path) -> Iterator[NormalizedDocument]` — `source_id=f"bukhari:book-{book_file_no}:row-{row_no}"` (1-based row), `reference` = raw verbatim, `raw_locator={"file": file.name, "row_no": row_no}`, metadata `book_file_no, row_no, primary_reference, in_book_reference`.
  - Module regexes: `REFERENCE_RE = re.compile(r"Sahih al-Bukhari\s+(\d+)([a-z]?)")` (lowercase-only suffix, **no `re.I`**), `BOOK_HADITH_RE = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)", re.I)`.

- [ ] **Step 1: Write the failing test** — `tests/test_bukhari_adapter.py`

```python
import json
from pathlib import Path

from app.adapters.bukhari import REFERENCE_RE, BukhariAdapter

FIXTURE_DIR = Path("tests/fixtures/source_truth/hadist/bukhari")


def test_reference_regex_is_suffix_safe_against_concatenated_text():
    # Real data: number is directly followed by "In-book"; a case-insensitive
    # suffix group would wrongly capture "1I".
    m = REFERENCE_RE.search("Sahih al-Bukhari 1In-book reference: Book 1, Hadith 1")
    assert m.group(1) == "1"
    assert m.group(2) == ""
    m2 = REFERENCE_RE.search("Sahih al-Bukhari 690b In-book reference: Book 89, Hadith 16")
    assert m2.group(1) == "690"
    assert m2.group(2) == "b"


def test_validate_raw_fixture_is_clean():
    errors = BukhariAdapter().validate_raw(FIXTURE_DIR)
    assert errors == []


def test_validate_raw_reports_missing_file():
    errors = BukhariAdapter().validate_raw(FIXTURE_DIR, expected_files=3)
    assert any("bukhari_3.json" in e for e in errors)


def test_validate_raw_reports_empty_field(tmp_path):
    book = tmp_path / "bukhari_1.json"
    book.write_text(json.dumps([{
        "reference": "Sahih al-Bukhari 1", "arabic": "x", "english": "y", "indonesian": "",
    }]), encoding="utf-8")
    errors = BukhariAdapter().validate_raw(tmp_path)
    assert any("indonesian" in e and "empty" in e for e in errors)


def test_validate_raw_count_gate():
    errors = BukhariAdapter().validate_raw(FIXTURE_DIR, expected_records=97)
    assert any("expected 97 records" in e for e in errors)


def test_iter_documents_suffix_safe_ids():
    docs = list(BukhariAdapter().iter_documents(FIXTURE_DIR))
    assert len(docs) == 3
    first = docs[0]
    assert first.source_id == "bukhari:book-1:row-1"
    assert first.reference.startswith("Reference")  # raw reference verbatim
    assert first.metadata["primary_reference"] == "1"
    assert first.metadata["in_book_reference"] == (1, 1)
    assert first.raw_locator == {"file": "bukhari_1.json", "row_no": 1}
    assert first.indonesian is not None and first.english is not None

    suffix_doc = [d for d in docs if d.source_id == "bukhari:book-1:row-2"][0]
    assert suffix_doc.metadata["primary_reference"] == "690b"

    book2 = [d for d in docs if d.source_id == "bukhari:book-2:row-1"][0]
    assert book2.raw_locator == {"file": "bukhari_2.json", "row_no": 1}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_bukhari_adapter.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.adapters.bukhari'`

- [ ] **Step 3: Write minimal implementation** — `app/adapters/bukhari.py`

```python
import re
from pathlib import Path
from typing import Iterator, Optional

from app.adapters.base import load_json, parse_optional
from app.models.document import NormalizedDocument

# Suffix group is lowercase-only on purpose: real references concatenate
# fields ("Sahih al-Bukhari 1In-book reference") and re.I would capture "1I".
REFERENCE_RE = re.compile(r"Sahih al-Bukhari\s+(\d+)([a-z]?)")
BOOK_HADITH_RE = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)", re.I)

REQUIRED_FIELDS = ("reference", "arabic", "english", "indonesian")


def _book_files(directory: Path) -> list[Path]:
    return sorted(
        directory.glob("bukhari_*.json"),
        key=lambda p: int(p.stem.split("_")[1]),
    )


class BukhariAdapter:
    source_name = "Sahih al-Bukhari"

    def validate_raw(
        self,
        path: Path,
        *,
        expected_files: Optional[int] = None,
        expected_records: Optional[int] = None,
    ) -> list[str]:
        errors: list[str] = []
        if not path.is_dir():
            return [f"{path}: not a directory"]
        files = _book_files(path)
        if expected_files is not None:
            for no in range(1, expected_files + 1):
                if not (path / f"bukhari_{no}.json").exists():
                    errors.append(f"missing file bukhari_{no}.json")
            if files and int(files[0].stem.split("_")[1]) != 1:
                errors.append(f"first file is {files[0].name}, expected bukhari_1.json")
        total_records = 0
        for file_path in files:
            try:
                rows = load_json(file_path)
            except Exception as exc:  # noqa: BLE001 - validator reports, never raises
                errors.append(str(exc))
                continue
            for row_no, item in enumerate(rows, start=1):
                total_records += 1
                if not isinstance(item, dict):
                    errors.append(f"{file_path.name}: row {row_no} is not an object")
                    continue
                for field in REQUIRED_FIELDS:
                    value = item.get(field)
                    if not isinstance(value, str) or not value.strip():
                        errors.append(f"{file_path.name}: row {row_no} field '{field}' is empty")
        if expected_records is not None and total_records != expected_records:
            errors.append(f"expected {expected_records} records, found {total_records}")
        return errors

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]:
        for file_path in _book_files(path):
            book_file_no = int(file_path.stem.split("_")[1])
            rows = load_json(file_path)
            for row_no, item in enumerate(rows, start=1):
                raw_ref = item["reference"]
                primary = parse_optional(REFERENCE_RE, raw_ref, (1, 2))
                primary_ref = "".join(primary) if primary else None
                in_book = parse_optional(BOOK_HADITH_RE, raw_ref, (1, 2))
                yield NormalizedDocument(
                    source_id=f"bukhari:book-{book_file_no}:row-{row_no}",
                    source_type="hadith",
                    source_name=self.source_name,
                    reference=raw_ref,
                    arabic=item["arabic"],
                    indonesian=item["indonesian"],
                    english=item["english"],
                    raw_locator={"file": file_path.name, "row_no": row_no},
                    metadata={
                        "book_file_no": book_file_no,
                        "row_no": row_no,
                        "primary_reference": primary_ref,
                        "in_book_reference": tuple(map(int, in_book)) if in_book else None,
                    },
                )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_bukhari_adapter.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add app/adapters/bukhari.py tests/test_bukhari_adapter.py
git commit -m "feat(w1): suffix-safe BukhariAdapter with raw validator"
```

---

### Task 5: Source registry loader

**Files:**
- Create: `app/adapters/registry.py`
- Test: `tests/test_registry.py`

**Interfaces:**
- Consumes: `QuranAdapter`, `BukhariAdapter`.
- Produces:
  - `ResolvedSource` dataclass: `source_id: str`, `adapter: object`, `path: Path`, `expected: dict = {}` (optional count gates read from the config entry's `"expected"` key).
  - `load_registry(config_path: Path, root: Path) -> list[ResolvedSource]` — reads `config/sources.json`; skips `enabled: false` entries (no adapter class needed); for `"path"` entries instantiates `QuranAdapter(language=cfg["language"])` at `root/path`; for `"path_glob"` entries passes the glob's parent directory to `BukhariAdapter()`.

- [ ] **Step 1: Write the failing test** — `tests/test_registry.py`

```python
import json
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter
from app.adapters.registry import load_registry

CONFIG = Path("config/sources.json")
ROOT = Path("tests/fixtures/source_truth")


def _fixture_config(tmp_path: Path) -> Path:
    cfg = {
        "sources": [
            {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
             "path": "quran-fixture-id.json", "language": "id", "enabled": True},
            {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
             "path": "quran-fixture-en.json", "language": "en", "enabled": True},
            {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
             "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
            {"id": "fathul_qarib", "type": "kitab", "adapter": "FathulQaribAdapter",
             "enabled": False},
            {"id": "fathul_muin", "type": "kitab", "enabled": False},
        ]
    }
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_load_registry_resolves_enabled_sources(tmp_path):
    resolved = load_registry(_fixture_config(tmp_path), ROOT)
    assert [r.source_id for r in resolved] == ["quran_id", "quran_en", "bukhari"]
    assert isinstance(resolved[0].adapter, QuranAdapter)
    assert resolved[0].adapter.language == "id"
    assert resolved[0].path == ROOT / "quran-fixture-id.json"
    assert isinstance(resolved[2].adapter, BukhariAdapter)
    assert resolved[2].path == ROOT / "hadist" / "bukhari"


def test_real_config_resolves_against_fixture_root():
    # Real config names the real corpus files, so only shape + adapter wiring
    # is asserted here; the real corpus is exercised in slow tests.
    resolved = load_registry(CONFIG, ROOT)
    assert resolved[0].source_id == "quran_id"
    assert isinstance(resolved[0].adapter, QuranAdapter)


def test_registry_documents_iterate(tmp_path):
    resolved = load_registry(_fixture_config(tmp_path), ROOT)
    counts = {r.source_id: sum(1 for _ in r.adapter.iter_documents(r.path)) for r in resolved}
    assert counts == {"quran_id": 3, "quran_en": 3, "bukhari": 3}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_registry.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.adapters.registry'`

- [ ] **Step 3: Write minimal implementation** — `app/adapters/registry.py`

```python
import json
from dataclasses import dataclass, field
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

ADAPTER_CLASSES = {
    "QuranAdapter": QuranAdapter,
    "BukhariAdapter": BukhariAdapter,
}


@dataclass
class ResolvedSource:
    source_id: str
    adapter: object
    path: Path
    expected: dict = field(default_factory=dict)


def load_registry(config_path: Path, root: Path) -> list[ResolvedSource]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    resolved: list[ResolvedSource] = []
    for source in config["sources"]:
        if not source.get("enabled", False):
            continue
        adapter_cls = ADAPTER_CLASSES[source["adapter"]]
        if "path" in source:
            path = root / source["path"]
            adapter = adapter_cls(language=source["language"])
        else:
            glob = source["path_glob"]
            path = (root / glob).parent
            adapter = adapter_cls()
        resolved.append(
            ResolvedSource(
                source_id=source["id"],
                adapter=adapter,
                path=path,
                expected=source.get("expected", {}),
            )
        )
    return resolved
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_registry.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add app/adapters/registry.py tests/test_registry.py
git commit -m "feat(w1): source registry loader"
```

---

### Task 6: Validation CLI (`scripts/validate_sources.py`)

**Files:**
- Create: `scripts/validate_sources.py`
- Test: `tests/test_validate_cli.py`

**Interfaces:**
- Consumes: `load_registry` / `ResolvedSource.expected`, adapters with expected-count gates.
- Produces: `run_audit(root: Path, config_path: Path) -> bool` in `scripts/validate_sources.py` (importable for tests); `__main__` prints a per-source summary (`[source_id] OK/FAIL docs=N ...` + first 10 error lines) and `sys.exit(0)` on success, `1` on failure. Gates come from each config entry's `expected` dict (`{"surahs": ..., "ayat": ...}` for Quran, `{"files": ..., "records": ...}` for Bukhari) with defaults 114/6,236 and 97/7,277. Never prints Arabic.

- [ ] **Step 1: Write the failing test** — `tests/test_validate_cli.py`

```python
import json
from pathlib import Path

import pytest

from scripts.validate_sources import run_audit

ROOT = Path("tests/fixtures/source_truth")


def _config(tmp_path: Path, gates: dict) -> Path:
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    cfg["sources"][0]["expected"] = gates["quran"]
    cfg["sources"][1]["expected"] = gates["bukhari"]
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_run_audit_passes_on_fixture(tmp_path):
    config = _config(tmp_path, {"quran": {"surahs": 2, "ayat": 3}, "bukhari": {"files": 2, "records": 3}})
    assert run_audit(ROOT, config) is True


def test_run_audit_fails_on_wrong_gate(tmp_path):
    config = _config(tmp_path, {"quran": {"surahs": 114, "ayat": 6236}, "bukhari": {"files": 2, "records": 3}})
    assert run_audit(ROOT, config) is False


@pytest.mark.slow
def test_run_audit_real_corpus():
    assert run_audit(Path("source_truth"), Path("config/sources.json")) is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_validate_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts'`

- [ ] **Step 3: Write minimal implementation** — `scripts/validate_sources.py` (plus empty `scripts/__init__.py` so the import in the test works)

```python
import sys
from pathlib import Path

from app.adapters.registry import load_registry

DEFAULT_QURAN_GATES = {"surahs": 114, "ayat": 6236}
DEFAULT_BUKHARI_GATES = {"files": 97, "records": 7277}
MAX_PRINTED_ERRORS = 10


def run_audit(root: Path, config_path: Path) -> bool:
    ok = True
    for resolved in load_registry(config_path, root):
        adapter = resolved.adapter
        name = adapter.__class__.__name__
        expected = resolved.expected
        if name == "QuranAdapter":
            gates = {**DEFAULT_QURAN_GATES, **expected}
            kwargs = {"expected_surahs": gates["surahs"], "expected_ayat": gates["ayat"]}
            extra = ""
        elif name == "BukhariAdapter":
            gates = {**DEFAULT_BUKHARI_GATES, **expected}
            kwargs = {"expected_files": gates["files"], "expected_records": gates["records"]}
            extra = f" files={len(list(resolved.path.glob('bukhari_*.json'))) if resolved.path.is_dir() else 0}"
        else:
            kwargs, extra = {}, ""

        errors = adapter.validate_raw(resolved.path, **kwargs)
        doc_count = sum(1 for _ in adapter.iter_documents(resolved.path))
        status = "OK" if not errors else "FAIL"
        print(f"[{resolved.source_id}] {status} docs={doc_count}{extra} errors={len(errors)}")
        for err in errors[:MAX_PRINTED_ERRORS]:
            print(f"  - {err}")
        if len(errors) > MAX_PRINTED_ERRORS:
            print(f"  ... and {len(errors) - MAX_PRINTED_ERRORS} more")
        if errors:
            ok = False
    return ok


if __name__ == "__main__":
    success = run_audit(Path("source_truth"), Path("config/sources.json"))
    sys.exit(0 if success else 1)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_validate_cli.py -v`
Expected: 2 passed, 1 slow skipped

- [ ] **Step 5: Commit**

```bash
git add scripts tests/test_validate_cli.py
git commit -m "feat(w1): validate_sources CLI with corpus count gates"
```

---

### Task 7: nDCG + Recall metric functions

**Files:**
- Create: `evaluation/__init__.py`, `evaluation/metrics.py`
- Test: `tests/test_metrics.py`

**Interfaces:**
- Produces (used by the Week 3 eval harness):
  - `ndcg_at_k(retrieved: list[str], grades: dict[str, int], k: int) -> float` — graded relevance, gain `2**rel - 1`, ideal ranking = grades sorted desc.
  - `recall_at_k(retrieved: list[str], expected: list[str], k: int) -> float` — binary.
  - Both return `0.0` for empty inputs; values in `[0.0, 1.0]`.

- [ ] **Step 1: Write the failing test** — `tests/test_metrics.py`

```python
import math

import pytest

from evaluation.metrics import ndcg_at_k, recall_at_k


def test_ndcg_perfect_ranking():
    grades = {"a": 3, "b": 2}
    assert ndcg_at_k(["a", "b"], grades, k=2) == 1.0


def test_ndcg_imperfect_ranking():
    grades = {"a": 3, "b": 1}
    # retrieved ["b","a"]: DCG  = (2^1-1)/log2(2) + (2^3-1)/log2(3) = 1 + 4.4170
    # ideal ["a","b"]:      IDCG = (2^3-1)/log2(2) + (2^1-1)/log2(3) = 7 + 0.6309
    expected = (1 + 7 / math.log2(3)) / (7 + 1 / math.log2(3))
    assert ndcg_at_k(["b", "a"], grades, k=2) == pytest.approx(expected)


def test_ndcg_k_truncates():
    grades = {"a": 3}
    assert ndcg_at_k(["x", "a"], grades, k=1) == 0.0


def test_ndcg_empty():
    assert ndcg_at_k([], {}, k=5) == 0.0


def test_recall_at_k():
    assert recall_at_k(["a", "b", "c"], ["a", "c"], k=2) == 1.0
    assert recall_at_k(["a", "b"], ["a", "c"], k=2) == 0.5
    assert recall_at_k([], ["a"], k=3) == 0.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_metrics.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'evaluation'`

- [ ] **Step 3: Write minimal implementation** — `evaluation/metrics.py`

```python
import math


def ndcg_at_k(retrieved: list[str], grades: dict[str, int], k: int) -> float:
    if not retrieved or not grades or k <= 0:
        return 0.0
    gains = [2 ** grades.get(doc_id, 0) - 1 for doc_id in retrieved[:k]]
    dcg = sum(gain / math.log2(rank + 2) for rank, gain in enumerate(gains))
    ideal_gains = sorted((2 ** rel - 1 for rel in grades.values()), reverse=True)[:k]
    idcg = sum(gain / math.log2(rank + 2) for rank, gain in enumerate(ideal_gains))
    return dcg / idcg if idcg > 0 else 0.0


def recall_at_k(retrieved: list[str], expected: list[str], k: int) -> float:
    if not expected:
        return 0.0
    top = set(retrieved[:k])
    return sum(1 for doc_id in expected if doc_id in top) / len(expected)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_metrics.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add evaluation/__init__.py evaluation/metrics.py tests/test_metrics.py
git commit -m "feat(w1): nDCG and recall metric functions"
```

---

### Task 8: Golden-set audit + real-corpus slow tests

**Files:**
- Create: `tests/test_golden_set.py`, `tests/test_real_corpus.py`

**Interfaces:**
- Consumes: adapters (corpus id sets), `evaluation/questions.json`, `evaluation/metrics.py`.

- [ ] **Step 1: Write the tests**

`tests/test_golden_set.py`:

```python
import json
import re
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

QUESTIONS = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")


def test_all_questions_have_required_fields():
    for q in QUESTIONS:
        assert q["id"] and q["language"] in ("id", "en", "ar")
        assert isinstance(q["expected"], list)
        assert isinstance(q["grades"], dict)
        assert isinstance(q["expected_refusal"], bool)


def test_arabic_questions_contain_arabic_text():
    for q in QUESTIONS:
        if q["language"] == "ar":
            assert ARABIC_RE.search(q["question"]), f"{q['id']}: no Arabic characters"


def test_refusal_questions_target_unavailable_sources_only():
    for q in QUESTIONS:
        if q["expected_refusal"]:
            assert q["expected"] == [], f"{q['id']}: refusal question has expected docs"
            assert all(
                src in ("fathul_qarib", "fathul_muin")
                for src in q.get("asked_sources", [])
            ) or "fathul" in q["question"].lower(), f"{q['id']}: refusal reason unclear"


def test_grades_use_known_tiers():
    for q in QUESTIONS:
        for value in q["grades"].values():
            assert value in (1, 2, 3), f"{q['id']}: grade {value} outside tiers 1-3"


def test_golden_set_ids_exist_in_corpus():
    corpus_ids: set[str] = set()
    for lang in ("id", "en"):
        path = Path(f"source_truth/quran-uthmani-{lang}.json")
        corpus_ids.update(d.source_id for d in QuranAdapter(language=lang).iter_documents(path))
    corpus_ids.update(
        d.source_id for d in BukhariAdapter().iter_documents(Path("source_truth/hadist/bukhari"))
    )
    for q in QUESTIONS:
        refs = set(q["expected"]) | set(q["grades"])
        missing = refs - corpus_ids
        assert not missing, f"{q['id']}: ids not in corpus: {sorted(missing)}"
```

`tests/test_real_corpus.py`:

```python
from pathlib import Path

import pytest

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

pytestmark = pytest.mark.slow

SOURCE_ROOT = Path("source_truth")


def test_quran_files_pass_full_gates():
    for lang in ("id", "en"):
        path = SOURCE_ROOT / f"quran-uthmani-{lang}.json"
        errors = QuranAdapter(language=lang).validate_raw(path, expected_surahs=114, expected_ayat=6236)
        assert errors == []
        assert sum(1 for _ in QuranAdapter(language=lang).iter_documents(path)) == 6236


def test_quran_source_ids_unique_per_file():
    # By design the same ayat in the id and en files shares the source_id
    # `quran:{surah}:{verse}` — the language namespace lives at the source
    # level (quran_id / quran_en). Uniqueness therefore holds per file.
    for lang in ("id", "en"):
        path = SOURCE_ROOT / f"quran-uthmani-{lang}.json"
        ids = [d.source_id for d in QuranAdapter(language=lang).iter_documents(path)]
        assert len(ids) == len(set(ids)) == 6236


def test_bukhari_passes_full_gates():
    errors = BukhariAdapter().validate_raw(
        SOURCE_ROOT / "hadist" / "bukhari", expected_files=97, expected_records=7277
    )
    assert errors == []


def test_bukhari_source_ids_unique_and_suffix_safe():
    docs = list(BukhariAdapter().iter_documents(SOURCE_ROOT / "hadist" / "bukhari"))
    ids = [d.source_id for d in docs]
    assert len(ids) == len(set(ids)) == 7277
    suffix_docs = [d for d in docs if (d.metadata["primary_reference"] or "").endswith(("b", "c"))]
    assert suffix_docs, "expected suffix references (690b-style) in corpus"
    for d in suffix_docs:
        assert any(c.isdigit() for c in d.metadata["primary_reference"])
```

- [ ] **Step 2: Run fast subset to verify collection works, then the slow tests**

Run: `uv run pytest tests/test_golden_set.py tests/test_real_corpus.py -v -m "not slow"`
Expected: golden-set fast tests pass; real-corpus tests skipped.

Run: `RUN_SLOW=1 uv run pytest tests/test_golden_set.py tests/test_real_corpus.py -v` (PowerShell: `$env:RUN_SLOW='1'; uv run pytest ...`)
Expected: all pass. If `test_refusal_questions_target_unavailable_sources_only` fails on `asked_sources`, relax that assertion to the `"fathul" in question` branch only — the golden set has no `asked_sources` field; do NOT edit questions.json unless the audit shows wrong ids (then fix `expected`/`grades` to real ids and note it in the report).

- [ ] **Step 3: Commit**

```bash
git add tests/test_golden_set.py tests/test_real_corpus.py
git commit -m "test(w1): golden-set audit + real-corpus slow validation"
```

---

### Task 9: Full verification + tick 8-week plan boxes

**Files:**
- Modify: `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (Week 1 checkboxes)

- [ ] **Step 1: Full test suite**

Run: `uv run pytest -v`
Expected: all fast tests pass, slow tests skipped.

- [ ] **Step 2: Slow suite**

Run (PowerShell): `$env:RUN_SLOW='1'; uv run pytest -v -m slow`
Expected: all slow tests pass (real corpus: 114/6,236 ×2, 97/7,277, unique ids, suffix refs).

- [ ] **Step 3: CLI exit code**

Run: `uv run python scripts/validate_sources.py; echo "exit=$LASTEXITCODE"`
Expected output lines: `[quran_id] OK docs=6236 ...`, `[quran_en] OK docs=6236 ...`, `[bukhari] OK docs=7277 files=97 errors=0`, `exit=0`.

- [ ] **Step 4: Raw source integrity check**

Run: `git status --short source_truth/`
Expected: empty (raw sources untouched).

- [ ] **Step 5: Tick Week 1 checkboxes** in `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (Tasks 1.1–1.6) and the W1–W2 pre-work line if the golden-set upgrade is now done.

- [ ] **Step 6: Commit**

```bash
git add docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md
git commit -m "chore(w1): tick week 1 tasks in 8-week plan"
```

---

### Task 10: Week 1 report

**Files:**
- Create: `docs/superpowers/reports/2026-08-30-week1-audit-adapter.md`

- [ ] **Step 1: Write the report** with sections: **What we did** (tasks + commits), **Results** (validator output, counts, test totals), **Findings** (e.g., the `1In-book` concatenation bug in the pedoman's regex — fixed with lowercase-only suffix group; private-use `\uf0b3` chars in raw references — preserved verbatim; golden-set referential integrity result), **Decisions** (raw_locator first-class, search_text deferred to W2, count gates in CLI not adapters), **Next** (Week 2 hooks: normalizer composes `search_text` per §11, Qdrant schema per v1 F3).

- [ ] **Step 2: Commit**

```bash
git add docs/superpowers/reports/2026-08-30-week1-audit-adapter.md
git commit -m "docs: week 1 audit & adapter report"
```
