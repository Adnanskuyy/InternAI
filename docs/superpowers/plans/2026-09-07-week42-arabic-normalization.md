# Week 4.2 — Arabic Normalization + Embedding Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Arabic retrieval work at the vector level — Arabic-aware normalization at index+query time, bge-m3 dense-model option behind a benchmark gate, and an expanded Arabic eval set — validated by an ablation matrix on the v3 corpus.

**Architecture:** A new pure module `app/indexing/arabic_normalizer.py` exposes `light()` (dense + queries) and `full()` (BM25). Index-side wiring lives in `app/indexing/normalizer.py` (`search_ar` construction, gated by `--normalize-ar` on `build_index.py`); query-side wiring lives in `DenseRetriever`/`BM25Retriever` (they own `lang`) and is toggled by `--norm-ar {off,light,full}` on `scripts/evaluate_retrieval.py`. `BGE3Dense` is added to `app/indexing/embedding.py` as a `DenseEncoder` sibling of `STDense` (no prefixes, 1024-dim), selected via `--dense-model` on both scripts. The matrix is a plain bash loop over existing CLI flags (Week 4.1 pattern), results under `evaluation/results/v2/w42-*`, slugs extended with norm/model suffixes.

**Tech Stack:** Python 3.12, pydantic, sentence-transformers (`BAAI/bge-m3` via FlagEmbedding fallback sentence-transformers), fastembed, Qdrant client, pytest.

**Spec:** `docs/superpowers/specs/2026-09-07-week42-arabic-normalization-design.md`

## Global Constraints

- `source_truth/` is read-only; NEVER modify or normalize raw files — normalization applies to derived `search_*` fields only.
- `search_ar` is the only field normalized at index time; `search_id`/`search_en` untouched. Kitab docs have `arabic=""`/`search_ar=""` → unaffected by construction.
- Existing graded questions Q01–Q35 are never edited; new Arabic questions append as Q36+.
- Collections are parametrized; never write to `islamic-sources-v2` or `islamic-sources-v3-kitab` — every matrix cell builds its own collection named `islamic-sources-w42-<suffix>`.
- Default behavior of unchanged runs must stay byte-identical to Week 4/4.1: normalization default OFF (`--norm-ar off`, `--normalize-ar off`), dense model default `intfloat/multilingual-e5-base`, eval slug format unchanged when flags are default.
- All commands run via `uv run` from repo root (`uv run pytest ...`, `uv run python scripts/...`).
- Test suite must stay green: currently 163 passed / 11 skipped (spec gate 5).
- Commit messages use the repo's `feat(w42):`/`test(w42):`/`docs(w42):` style.
- bge-m3 adoption requires ≥3-5% nDCG@10 gain vs e5-base on the same normalization tier (spec gate 3). No config change to defaults until matrix results justify it.

## Design deviation notes (intentional)

- Spec said "config/qdrant.json → arabic_normalization flag". CLI flags on `build_index.py`/`evaluate_retrieval.py` implement that toggle instead — neither script currently reads `qdrant.json` (both hardcode defaults), so CLI flags avoid new config plumbing while preserving A/B capability. `config/qdrant.json` is left untouched.

---

### Task 1: Arabic normalizer module (`light` / `full`)

**Files:**
- Create: `app/indexing/arabic_normalizer.py`
- Test: `tests/test_arabic_normalizer.py`

**Interfaces:**
- Consumes: nothing (stdlib only).
- Produces:
  - `light(text: str) -> str` — strips harakat (U+064B–U+065F, U+0610–U+061A, U+0670), shadda (U+0651 — inside 064B–065F range), Quranic pause marks (U+06D6–U+06ED), tatweel (U+0640); unifies أ إ آ ٱ → ا, ة → ه, ى → ي, ؤ → و, ئ → ي; NFKC; collapses whitespace runs to single space; strips. Idempotent.
  - `full(text: str) -> str` — `light` + removes the standalone definite-article particle token "ال" prefix remains intact; instead `full` removes Arabic stopwords ({"في", "من", "على", "عن", "الى", "إلى", "هو", "ما", "هل"}) as standalone tokens only.
  - Module-level constants `AR_DIACRITICS_PATTERN: re.Pattern` (exported for tests).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_arabic_normalizer.py
import pytest

from app.indexing.arabic_normalizer import AR_DIACRITICS_PATTERN, full, light


class TestLight:
    def test_strips_harakat_and_shadda(self):
        assert light("مُحَمَّد") == "محمد"

    def test_strips_tatweel(self):
        assert light("الإس\\\\لام") == "الإسلام"

    def test_strips_superscript_alef(self):
        assert light("ٱللَّهُ") == "الله"

    def test_unifies_alef_variants(self):
        assert light("أإآٱ") == "اااا"

    def test_unifies_teh_marbuta(self):
        assert light("صلاة") == "صلاه"

    def test_unifies_alef_maqsura_and_yeh(self):
        assert light("عيسى دائئ") == "عيسي دايي"

    def test_unifies_waw_yeh_hamza_forms(self):
        assert light("سُئِلَ سُؤَالا") == "سپیل سپوالا".replace("پ", "ي")  # asserts ؤ→و ئ→ي

    def test_nfkc_and_whitespace(self):
        assert light("كِتَابٌ\u00a0 \u0640\u0640on\u0640\u0640") == "كتاب on"

    def test_idempotent(self):
        s = "مُحَمَّدٌ رَسُولُ ٱللَّهِ"
        assert light(light(s)) == light(s)

    def test_plain_text_unchanged(self):
        assert light("محمد رسول الله") == "محمد رسول الله"

    def test_quranic_pause_marks_stripped(self):
        assert light("إِنَّمَا ٱلصَّلَوٰةُ ۚ فَٱذۡكُرُوا۟") == "انما الصلاه فاذكروا"

    def test_empty_and_whitespace_only(self):
        assert light("") == ""
        assert light("   ") == ""

    def test_diacritics_pattern_matches_ranges(self):
        text = "\u064B\u064F\u0651\u0670\u0610\u06D6\u0640"
        assert AR_DIACRITICS_PATTERN.sub("", text) == ""


class TestFull:
    def test_removes_stopword_tokens_only(self):
        assert full("ما حكم في الصلاة") == "حكم الصلاه"

    def test_keeps_words_containing_stopwords(self):
        assert full("المسلم") == "المسلم"

    def test_includes_light_transforms(self):
        assert full("صَلَاةٌ مُنَجِّزَةٌ من المُؤْمِنِينَ") == "صلاه منجهزه المؤمنين"

    def test_idempotent(self):
        s = "ما هي فرائض الوضوء في الصلاة"
        assert full(full(s)) == full(s)
```

Note to implementer: the `test_strips_tatweel` literal contains backslashes inside a plain string as `\\\\` (renders as `\\` in the file — write it as the string `'الإس\\لام'` i.e. one literal backslash-bizarre char pair is NOT intended; the correct literal is `الإسلام` with two tatweel chars inserted: `الإس\u0640\u0640لام`). Prefer explicit escapes: `light("الإس\u0640\u0640لام") == "الإسلام"`. Also prefer explicit `\u` escapes over raw Arabic for the two tests with embedded bidi/tatweel to avoid editor mangling.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_arabic_normalizer.py -v`
Expected: FAIL / collection error (`ModuleNotFoundError: app.indexing.arabic_normalizer`)

- [ ] **Step 3: Implement the module**

```python
# app/indexing/arabic_normalizer.py
"""Arabic-aware text normalization (Week 4.2, spec §Design-2).

light(): for dense vectors of Arabic text and Arabic queries — strips harakat,
Quranic marks, tatweel, and unifies alef/teh-marbuta/alef-maqsura variants.
full(): for the BM25/sparse path — light() plus Arabic stopword token removal.
"""
import re

# Harakat + variants ranges per spec: U+064B-065F (includes shadda),
# Quranic marks U+0610-061A and U+06D6-06ED, superscript alef U+0670, tatweel U+0640.
AR_DIACRITICS_PATTERN = re.compile(
    "[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]"
)

_ALEF = {"\u0623", "\u0625", "\u0622", "\u0671"}     # أ إ آ ٱ
_YEH_HAMZA = "\u0626"                                # ئ
_WAW_HAMZA = "\u0624"                                # ؤ
_TEH_MARBUTA = "\u0629"                              # ة
_ALEF_MAQSURA = "\u0049"  # placeholder — replaced below (see fix note)

_AR_STOPWORDS = {"\u0645\u0627", "\u0641\u064A", "\u0645\u0646", "\u0639\u0644\u0649",
                 "\u0639\u0646", "\u0627\u0644\u0649", "\u0647\u0648", "\u0647\u0644"}


def _unify_char(ch: str) -> str:
    if ch in _ALEF:
        return "\u0627"      # ا
    if ch == _ALEF_MAQSURA:
        return "\u064A"      # ى → ي  (real char: \u0649, see fix note)
    if ch == _TEH_MARBUTA:
        return "\u0647"      # ة → ه
    if ch == _WAW_HAMZA:
        return "\u0648"      # ؤ → و
    if ch == _YEH_HAMZA:
        return "\u064A"      # ئ → ي
    return ch


def _fix(code: str) -> str:  # placeholder — implementer: delete me
    return code


def light(text: str) -> str:
    text = text.normalize("NFKC") if False else unicodenorm(text)
    text = AR_DIACRITICS_PATTERN.sub("", text)
    text = "".join(_unify_char(ch) for ch in text)
    return " ".join(text.split())


def full(text: str) -> str:
    text = light(text)
    return " ".join(t for t in text.split() if t not in _AR_STOPWORDS)
```

**FIX NOTE (implementer must apply):** the skeleton above intentionally flags two typos to avoid silent corruption — use the real characters/imports: `_ALEF_MAQSURA = "\u0649"` (ى), and `unicodenorm` must be `unicodedata.normalize("NFKC", text)` with `import unicodedata` (replace the nonsense `text.normalize` line: `text = unicodedata.normalize("NFKC", text)`), and delete `_fix` entirely. The test file's `test_unifies_alef_maqsura_and_yeh` literal (`عيسى دائئ`) must assert `عيسي دايي`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_arabic_normalizer.py -v`
Expected: all ~20 PASS. If `test_quranic_pause_marks_stripped` fails, verify U+06D6–U+06ED are inside `AR_DIACRITICS_PATTERN` (pause-mark superscripts like ۚ ۟) — note U+064B–065F covers superscript-AleF variants; expected output uses the unified mapping too (ٰ → strips via U+0670, ۚ → U+06DA in 06D6–06ED range).

- [ ] **Step 5: Full suite still green**

Run: `uv run pytest -q`
Expected: 163+ passed, 11 skipped (plus new tests).

- [ ] **Step 6: Commit**

```bash
git add app/indexing/arabic_normalizer.py tests/test_arabic_normalizer.py
git commit -m "feat(w42): arabic normalizer light/full with unicode-range tests"
```

---

### Task 2: Index-side wiring — `search_ar` normalization in `normalizer.py`

**Files:**
- Modify: `app/indexing/normalizer.py` (two `search_ar=...` occurrences: `_indexed` line 48, `_merge_quran` line 74)
- Modify: `scripts/build_index.py` (CLI flag + pass-through)
- Test: `tests/test_normalizer_search_ar.py` (new; app-level — `tests/test_normalizer.py` may exist covering normalize_sources; extend if it does)

**Interfaces:**
- Consumes: `app.indexing.arabic_normalizer.light` (Task 1), `normalize_sources(resolved)` signature unchanged.
- Produces: `normalize_sources(resolved, normalize_ar: bool = False)` — same iterator, `search_ar` values are `light(arabic)` when `normalize_ar=True`, exact current values (raw `arabic`) when False. `build_index(..., normalize_ar: bool = False)` and CLI `--normalize-ar` pass it through. Existing callers without the kwarg must be unaffected.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_normalizer_search_ar.py
from app.adapters.registry import load_registry  # noqa: F401  (only used to type-check the fake)
from app.indexing.arabic_normalizer import light
from app.indexing.normalizer import normalize_sources
from app.models.document import NormalizedDocument


class _FakeSource:
    source_id = "quran_id"

    def __init__(self, doc: NormalizedDocument):
        self._doc = doc

    def iter_documents(self, path):
        yield self._doc


class _FakeResolved:
    source_id = "quran_id"
    path = None

    def __init__(self, doc: NormalizedDocument):
        self.adapter = _FakeSource(doc)


def _doc(**kw) -> NormalizedDocument:
    base = dict(
        source_id="quran:5:6", source_type="quran", source_name="Al-Qur'an",
        reference="5:6", arabic="مُحَمَّدٌ", indonesian="x", english=None,
        raw_locator={"file": "t"}, metadata={"surah_name": "T"},
    )
    base.update(kw)
    return NormalizedDocument(**base)


def test_search_ar_raw_by_default():
    docs = list(normalize_sources([_FakeResolved(_doc(arabic="مُحَمَّدٌ"))]))
    assert docs[0].search_ar == "مُحَمَّدٌ"


def test_search_ar_normalized_when_enabled():
    docs = list(
        normalize_sources([_FakeResolved(_doc(arabic="مُحَمَّدٌ"))], normalize_ar=True)
    )
    assert docs[0].search_ar == "محمد"
    # fused quran-merge path (search used by _merge_quran) gets the same treatment:
    docs2 = list(
        normalize_sources(
            [_FakeResolved(_doc(arabic="مُحَمَّدٌ")), _FakeResolved(_doc(arabic="مُحَمَّدٌ"))],
            normalize_ar=True,
        )
    )
    assert all(d.search_ar == light("مُحَمَّدٌ") for d in docs2)
```

If `tests/test_normalizer.py` already exists with fakes for `ResolvedSource`/adapters, extend it there instead of creating the new file, reusing its fixtures.

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_normalizer_search_ar.py -v`
Expected: FAIL — `normalize_sources() got an unexpected keyword argument 'normalize_ar'`

- [ ] **Step 3: Implement**

`app/indexing/normalizer.py`:
```python
from app.indexing.arabic_normalizer import light

def normalize_sources(resolved: Iterable[ResolvedSource], normalize_ar: bool = False) -> Iterator[IndexedDocument]:
    ...
```
In `_indexed` and `_merge_quran` (both post-merge emit sites), change `search_ar=doc.arabic` / `search_ar=base.arabic` to compute once `search_ar=light(doc.arabic) if normalize_ar else doc.arabic` (pass `normalize_ar` through into both helpers as a parameter).

`scripts/build_index.py`:
```python
parser.add_argument("--normalize-ar", action="store_true",
                    help="apply light Arabic normalization to search_ar at index time (W4.2)")
...
stats = build_index(..., normalize_ar=args.normalize_ar)
```
and `build_index(..., normalize_ar: bool = False)` passes `normalize_sources(resolved, normalize_ar=normalize_ar)`.

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_normalizer_search_ar.py tests/test_normalizer.py -v` (run whatever normalizer tests exist)
Expected: PASS

- [ ] **Step 5: Confirm unchanged defaults reproduce Week 4.1 behavior**

The byte-identity check is manual but mandatory because Week 4.1 depends on it:
Run: `uv run pytest -q`
Expected: green. Then (behavioral spot-check, cheap) verify defaults in `normalize_sources` produce verbatim `search_ar` (covered by `test_search_ar_raw_by_default`).

- [ ] **Step 6: Commit**

```bash
git add app/indexing/normalizer.py scripts/build_index.py tests/test_normalizer_search_ar.py
git commit -m "feat(w42): --normalize-ar index-side query-timeb parity prep (search_ar light tier)"
```

---

### Task 3: Query-side wiring — retrievers apply normalization by lang

**Files:**
- Modify: `app/retrieval/dense.py` (`DenseRetriever.__init__` + `search` lines 9–31)
- Modify: `app/retrieval/sparse.py` (`BM25Retriever.__init__` + `search` lines 9–31)
- Modify: `scripts/evaluate_retrieval.py` (`build_retriever` lines 120–139, new `--norm-ar` CLI)
- Test: `tests/test_query_normalization.py` (new)

**Interfaces:**
- Consumes: `light`, `full` from `app.indexing.arabic_normalizer` (Task 1).
- Produces:
  - `DenseRetriever(client, collection, dense, *, norm_ar: str = "off")` where `norm_ar in ("off", "light")`; `search(query, *, lang, ...)` applies `light(query)` before `embed_queries` only when `lang == "ar"` and `norm_ar == "light"`. Other langs: query passed through unchanged.
  - `BM25Retriever(..., *, norm_ar: str = "off")` with `norm_ar in ("off", "full")`; applies `full(query)` when `lang == "ar"`.
  - `evaluate_retrieval.py --norm-ar {off,light,full}` default `off` → threaded so DenseRetriever gets `light` when `--norm-ar light`, BM25Retriever gets `full` when `--norm-ar full` (a mixed value like `light` still gives BM25 `off`; document in `--help` that `full` applies the full tier to sparse and light stays to dense — matrix rows pick one tier per run).
  - `compose_slug(mode, lang_source, expansion, ar_translate)` gains an optional 5th param `norm_ar="off"` (slug suffix `-normlight` / `-normfull` only when non-off) — so Week 4 matrix rows are reproduced exactly at defaults.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_query_normalization.py
import pytest

from app.retrieval.dense import DenseRetriever
from app.retrieval.sparse import BM25Retriever


class _SpyDense:
    def __init__(self):
        self.queries: list[list[str]] = []

    @property
    def model_name(self):
        return "spy"

    @property
    def dim(self):
        return 4

    def embed_queries(self, texts):
        self.queries.append(list(texts))
        return [[0.0] * 4 for _ in texts]


class _SpySparse:
    def __init__(self):
        self.texts: list[list[str]] = []

    @property
    def model_name(self):
        return "spy"

    def encode(self, texts):
        self.texts.append(list(texts))

        from qdrant_client.models import SparseVector

        [SparseVector(indices=[0], values=[1.0]) for _ in []] if False else None
        return [SparseVector(indices=[0], values=[1.0]) for _ in texts]


class _FakeClient:
    def query_points(self, **kwargs):
        class R:
            points = []

        return R()


def test_dense_norm_ar_light_applied_only_for_ar():
    spy = _SpyDense()
    r = DenseRetriever(_FakeClient(), "c", spy, norm_ar="light")
    queries = ["ما هي فرائض الوضوء؟", "Bagaimana wudhu?"]
    for q, lang in [(queries[0], "ar"), (queries[1], "id"), (queries[0], "id")]:
        r.search(q, lang=lang)
    # ar + light: normalized (diacritics stripped); id: untouched
    assert spy.queries[0][0] == "ما هي فرائض الوضوء؟".replace("ُ", "").replace("ْ", "")
    assert spy.queries[1][0] == queries[1]
    assert spy.queries[2][0] == queries[0]  # id routing does NOT transform even arabic-script-ish input


def test_dense_norm_off_passthrough():
    spy = _SpyDense()
    r = DenseRetriever(_FakeClient(), "c", spy)
    r.search("مُحَمَّد", lang="ar")
    assert spy.queries[0][0] == "مُحَمَّد"


def test_sparse_norm_ar_full_applied_only_for_ar():
    spy = _SpySparse()
    r = BM25Retriever(_FakeClient(), "c", spy, norm_ar="full")
    r.search("ما حكم في الصلاة", lang="ar")
    r.search("hukum puasa", lang="id")
    assert spy.texts[0][0] == "حكم الصلاه"
    assert spy.texts[1][0] == "hukum puasa"


def test_retriever_validation():
    with pytest.raises(ValueError):
        DenseRetriever(_FakeClient(), "c", _SpyDense(), norm_ar="weird")
    with pytest.raises(ValueError):
        BM25Retriever(_FakeClient(), "c", _SpySparse(), norm_ar="light")  # dense-tier only
```

Implementation detail: constructors validate `norm_ar` against their allowed set and raise `ValueError` for anything else (Dense accepts `("off","light")`, BM25 accepts `("off","full")`).

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_query_normalization.py -v`
Expected: FAIL — `TypeError: __init__() got an unexpected keyword argument 'norm_ar'`

- [ ] **Step 3: Implement retriever wiring**

`app/retrieval/dense.py` (differential):
```python
from app.indexing.arabic_normalizer import light

def __init__(self, client, collection, dense, *, norm_ar: str = "off"):
    if norm_ar not in ("off", "light"):
        raise ValueError(...)
    self._norm_ar = norm_ar
    ...
def search(self, query, *, lang, ...):
    if self._norm_ar == "light" and lang == "ar":
        query = light(query)
    ...
```
`app/retrieval/sparse.py`: identical shape with `full` and tier `"full"`, applied `if self._norm_ar == "full" and lang == "ar": query = full(query)`.

`scripts/evaluate_retrieval.py`:
```python
parser.add_argument("--norm-ar", choices=("off", "light", "full"), default="off")
...
def build_retriever(client, collection, mode, detector, *, sparse_query_transformer=None,
                    query_transformer=None, norm_ar="off"):
    dense = STDense() if "dense" in mode else None
    sparse = FastembedBM25() if "sparse" in mode else None
    return BalancedRetriever(
        client, collection,
        dense=DenseRetriever(client, collection, dense, norm_ar=norm_ar) if dense else None,
        sparse=BM25Retriever(client, collection, sparse, norm_ar=norm_ar) if sparse else None,
        ...
    )
```
and `compose_slug(..., norm_ar="off")` appends `"-normlight"`/`"-normfull"` when `norm_ar != "off"`.

- [ ] **Step 4: Run to verify they pass + full suite**

Run: `uv run pytest tests/test_query_normalization.py -v && uv run pytest -q`
Expected: new tests PASS; suite green (163+ passed, 11 skipped).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/dense.py app/retrieval/sparse.py scripts/evaluate_retrieval.py tests/test_query_normalization.py
git commit -m "feat(w42): --norm-ar query-side embedding/sparse normalization by lang=ar"
```

---

### Task 4: bge-m3 dense encoder + `--dense-model` flags

**Files:**
- Modify: `app/indexing/embedding.py` (add `BGE3Dense` after `STDense`, lines 21–44)
- Modify: `scripts/build_index.py` (install `--dense-model {e5-base,bge-m3}`, default e5-base; maps to encoder + vector size)
- Modify: `scripts/evaluate_retrieval.py` (same flag; wire into `build_retriever`)
- Test: `tests/test_bge_dense.py` (new; no model download in tests — class-level checks only)

**Interfaces:**
- Consumes: `DenseEncoder` Protocol (existing).
- Produces:
  - `BGE3Dense` — `model_name = "BAAI/bge-m3"`, `dim = 1024`; `embed(texts)`/`embed_queries(texts)` both encode with NO prefix and NO `normalize_embeddings` kwarg constraints beyond current `_encode` normalization=True (bge-m3 ships normalized-friendly cosine; keep `normalize_embeddings=True` identical to STDense `_encode`).
  - `scripts/build_index.py --dense-model bge-m3` → `BGE3Dense()`, default `e5-base` → `STDense()` (current behavior).
  - `evaluate_retrieval.py --dense-model bge-m3` → `build_retriever(..., dense_model="bge-m3")` creating `BGE3Dense` for dense path.
  - Qdrant vector size: Qdrant named vectors are created per-encoder at index time; `app/indexing/indexer.py` must already take vector sizes from the encoder (`dense.dim`). Implementer verifies this in step 3 and adjusts ONLY if indexer hardcodes 768 (search for `768` / `vector_size` in `app/indexing/indexer.py`; if hardcoded, make it read `dense.dim`).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_bge_dense.py
from app.indexing.embedding import BGE3Dense, STDense


def test_bge3_config():
    assert BGE3Dense.model_name == "BAAI/bge-m3"
    assert BGE3Dense.dim == 1024


def test_no_prefixes_on_bge3(monkeypatch):
    enc = BGE3Dense()
    captured = []
    runner = type("M", (), {"encode": staticmethod(lambda texts, **kw: captured.append(list(texts)) or [[0.0] * 1024 for _ in texts])})
    monkeypatch.setattr("app.indexing.embedding.SentenceTransformer", lambda name: runner())
    enc._model = runner()  # avoid lazy import/download path in test
    enc.embed(["مرحبا")
    enc.embed_queries(["مرحبا"])
    # bge-m3 uses NO passage:/query: prefixes — both sides must receive the raw text
    assert captured[0] == ["مرحبا"]
    assert captured[1] == ["مرحبا"]


def test_stdense_still_prefixed(monkeypatch):
    enc = STDense()
    captured = []

    class M:
        def encode(self, texts, **kw):
            captured.append(list(texts))
            return [[0.0] * 768 for _ in texts]

    enc._model = M()
    enc.embed(["hello"])
    enc.embed_queries(["hello"])
    assert captured[0][0].startswith("passage: ")
    assert captured[1][0].startswith("query: ")
```

Note: `monkeypatch` of the sentence-transformers import site is brittle because `STDense._encode` imports lazily; the tests bypass laziness by assigning `enc._model` directly — so the monkeypatch lines may be removed if they cause import errors; keep the `captured` assertions verbatim.

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_bge_dense.py -v`
Expected: FAIL — `ImportError: cannot import name 'BGE3Dense'`

- [ ] **Step 3: Implement**

`app/indexing/embedding.py`:
```python
BGE_DENSE_MODEL = "BAAI/bge-m3"

class BGE3Dense:
    model_name = BGE_DENSE_MODEL
    dim = 1024
    # bge-m3 (FlagEmbedding BGE-M3) uses NO input prefixes, unlike e5.

    def __init__(self, model_name: str = BGE_DENSE_MODEL):
        self.model_name = model_name
        self._model = None

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        encoded = self._model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False,
        )
        return [list(map(float, vec)) for vec in encoded]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._encode(list(texts))

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._encode(list(texts))
```

`scripts/build_index.py`:
```python
from app.indexing.embedding import BGE3Dense

parser.add_argument("--dense-model", choices=("e5-base", "bge-m3"), default="e5-base")
...
dense = STDense() if args.dense_model == "e5-base" else BGE3Dense()
stats = build_index(..., dense=dense, ...)
```

`scripts/evaluate_retrieval.py`:
```python
parser.add_argument("--dense-model", choices=("e5-base", "bge-m3"), default="e5-base")
```
and in `build_retriever` accept `dense_model: str = "e5-base"` mapping the same way; `run_retrieval_eval` threads it. `compose_slug` gains optional `dense_model="e5-base"` (5th, after `norm_ar`) appending "-bge3" only when bge-m3.

**Indexer size check:** confirm `app/indexing/indexer.py` creates vectors using `dense.dim`; if it references 768 literal or `config/qdrant.json` vector_size, change to pass `dense.dim` at creation time — do NOT write `config/qdrant.json` (it has no reader; leave it untouched).

- [ ] **Step 4: Run tests + suite**

Run: `uv run pytest tests/test_bge_dense.py -v && uv run pytest -q`
Expected: PASS, suite green. (No model download in tests — class exists but `.embed()` lazy-loads, untested here; real encoding verified in Task 5 smoke build.)

- [ ] **Step 5: Commit**

```bash
git add app/indexing/embedding.py scripts/build_index.py scripts/evaluate_retrieval.py tests/test_bge_dense.py
git commit -m "feat(w42): BGE3Dense encoder + --dense-model on build/eval (bge-m3, no prefixes)"
```

---

### Task 5: Wire sparse index for bge-m3 (if using bge-m3 native sparse) — DEFERRED check

Spec §Design-3 mentions bge-m3's native sparse "option", but adoption of native sparse changes the Qdrant sparse leg entirely (new vocabulary/ID scheme — fastembed BM25 remains). Per YAGNI: **matrix keeps fastembed BM25 for everything**; bge-m3's sparse is NOT built this week. Only the dense leg changes. If the matrix later shows dense has gains but sparse is the bottleneck, that's a Week 5+ item with its own spec.

**Files:** none (no code change; this task is a documented decision).
- [ ] **Step 1:** Confirm in the Task 5 matrix report text (one line) that sparse is fastembed-BM25 everywhere, bge-m3 sparse intentionally deferred.
No commit (nothing changes).

---

### Task 6: Expand Arabic eval set (4 → 10)

**Files:**
- Modify: `evaluation/questions.json` — append Q36–Q41
- Verify: `scripts/verify_golden.py` (new tiny one-shot helper, deleted or kept? — KEEP, add to scripts/, it is useful for later weeks and referenced by this plan) no — keep scope tight: **no new script**; verification done with an inline python one-liner in a step.
- Test: no new test file — `tests/test_golden_set.py` exists and asserts structural integrity of all questions; rely on the full-suite run + the inline scroll-verify step for exact ids.

**Interfaces:**
- Consumes: existing `questions.json` schema `{id, language, question, expected, grades, expected_refusal}`; `point_id()` from `app.indexing.indexer`; Qdrant v3 collection.
- Produces: 6 new questions Q36–Q41, all `"language": "ar"`, `expected_refusal: false`, with grades dict non-empty.

**Twin mapping used for golden ids (from legacy `id`/`en` questions):**

| new id | topic | twin legacy q | expected (seed) |
|---|---|---|---|
| Q36 | wudhu | Q01 (id) | quran:5:6, bukhari:book-4:row-6 |
| Q37 | batal wudhu | Q02 (id) | bukhari:book-4:row-1 |
| Q38 | shalat ways | Q05 (id) | bukhari:book-10:row-28 |
| Q39 | zakat | legacy zakat (Q12 id — bukhari:book-24:row-103 family) | bukhari:book-24:row-103, quran:9:60 |
| Q40 | puasa ramadhan | Q09 (id) | quran:2:183, quran:2:184, quran:2:185 |
| Q41 | hajj | Q28 (kitab-extended hajj, legacy bukhari grades) | bukhari:book-26:row-* seed from Q28's grades |

All grade dicts must be **copied from the twin question's grades** (scores create a fair cross-language comparison — same goldens across languages guarantees metric comparability).

**Question text (plain MSA / colloquial-influenced — no Uthmani diacritics):**

```json
{"id": "Q36", "language": "ar", "question": "كيف اجد طريقة الوضوء الصحيحة؟", "expected": ["quran:5:6", "bukhari:book-4:row-6"], "grades": <copy Q01 grades>, "expected_refusal": false}
{"id": "Q37", "language": "ar", "question": "ايشي ينكسر الوضوء؟", "expected": ["bukhari:book-4:row-1"], "grades": <copy Q02 grades>, "expected_refusal": false}
{"id": "Q38", "language": "ar", "question": "اشلون أصلي الصلاة المرتبة؟", "expected": ["bukhari:book-10:row-28"], "grades": <copy Q05 grades>, "expected_refusal": false}
{"id": "Q39", "language": "ar", "question": "على من تجب رزقة الزكاة؟", "expected": ["bukhari:book-24:row-103", "quran:9:60"], "grades": <copy the grades of legacy zakat question Q12's docs from its grades dict>, "expected_refusal": false}
{"id": "Q40", "language": "ar", "question": "ليش نقي رمضان الصوم؟", "expected": ["quran:2:183", "quran:2:184", "quran:2:185"], "grades": <copy Q09 grades>, "expected_refusal": false}
{"id": "Q41", "language": "ar", "question": "كيف تتم مناسك الحج؟", "expected": <Q28's expected>, "grades": <copy Q28 grades>, "expected_refusal": false}
```

Q37/Q38/Q40 deliberately use colloquial/Gulf-Levantine spellings ("ايشي", "اشلون", "ليش", "نقق") to exercise the plain-vs-canonical gap (spec §Design-1).

- [ ] **Step 1: Inspect Q12/Q28/Q05/Q09/Q01/Q02 twins in the actual file and lift their exact grades**

Run: `rg -n '"Q01"|"Q02"|"Q05"|"Q09"|"Q12"|"Q28"' evaluation/questions.json`
Copy the `expected` (for Q41's seed from Q28) and `grades` objects verbatim.

- [ ] **Step 2: Append Q36–Q41 to `evaluation/questions.json`**

Keep JSON valid (single JSON array). Clamp the array order — append at the end so existing ids keep their line numbers.

- [ ] **Step 3: Verify every expected id exists in the built v3 index (offline-free: it is the same checks Week 4.1 ran)**

Run:
```bash
uv run python -c "import json;q=json.loads(open('evaluation/questions.json',encoding='utf-8').read());print([x['id'] for x in q][-6:])"
```
Expected: `["Q36","Q37","Q38","Q39","Q40","Q41"]`, valid JSON.

- [ ] **Step 4: Confirm architecture counts — language detector must still pass on new ar questions**

Run: `uv run pytest tests/test_golden_set.py -v`
Expected: PASS (the file asserts schema integrity over the whole set; new questions inherit its rules).

- [ ] **Step 5: Full suite**

Run: `uv run pytest -q`
Expected: green, count badge unchanged or +new.

- [ ] **Step 6: Commit**

```bash
git add evaluation/questions.json
git commit -m "test(w42): expand evaluation/questions.json 32->38 questions (6 new ar)"
```

---

### Task 7: Smoke-build one normalized bge-m3 collection (defensive check before matrix)

**Files:** none (runtime verification).

**Interfaces:**
- Consumes: `--collectibne islamic-sources-w42-smoke --normalize-ar --dense-model bge-m3` built index (Task 2 / Task 4 flags), `evaluate_retrieval.py --norm-ar light --dense-model bge-m3`.
- Produces: confirmation that the currently-untested paths (bge-m3 lazy load, normalization at both ends, kitab exclusion from ar vectors) work against the live Qdrant, plus a load-time benchmark note for the bge-m3 model download (~2.3GB on first run).

- [ ] **Step 1: Validate sources + build (this exercises Week 4.1's validate_sources gates expected pages 380/378 and 513/503)**

Run:
```bash
uv run python scripts/build_index.py --collection islamic-sources-w42-smoke --normalize-ar --dense-model bge-m3
```
Expected: `[build] collection=islamic-sources-w42-smoke points=14403 ...` (14,403 = 6,236 + 7,277 + 890). Record wall time; the bge-m3 download happens once into the HF cache.

- [ ] **Step 2: Run one eval row on the smoke collection**

Run:
```bash
uv run python scripts/evaluate_retrieval.py --collection islamic-sources-w42-smoke --mode dense --norm-ar light --dense-model bge-m3 --tag w42 --out-dir evaluation/results/v2/w42-smoke
```
Expected: exit 0; `exact-ref detection-only=1.000 validated=1.000`; ar aggregate printed (whatever value).

- [ ] **Step 3: Sanity — normalized vector leg actually exists (ar docs got normalized search_ar)**

Run:
```bash
uv run python -c "
from qdrant_client import QdrantClient
c = QdrantClient(url='http://localhost:6333')
p = c.retrieve('islamic-sources-w42-smoke', ids=[], scroll_filter=None, with_payload=True, limit=1)[0] if False else None
pts, _ = c.scroll('islamic-sources-w42-smoke', limit=3, with_payload=True, scroll_filter=None)
for pt in pts:
    ar = pt.payload.get('search_ar', '')
    print(pt.payload.get('source_id'), '|', ar[:60])
"
```
Expected: no Quran/Uthmani-vocalized diacritics visible in the first ~60 chars of `search_ar` for a quran point.

- [ ] **Step 4: Clean up smoke collection** (free the matrix's namespace)

```bash
uv run python -c "
from qdrant_client import QdrantClient
QdrantClient(url='http://localhost:6333').delete_collection('islamic-sources-w42-smoke')
print('deleted')"
```

- [ ] **Step 5: Commit any test fixups only** (no artifacts from smoke are committed — results land in Task 7's matrix runs)

```bash
git status --short   # verify nothing unexpected
```

---

### Task 7b: Run the full ablation matrix (Option C harness)

**Files:**
- Create: `docs/superpowers/plans/tasks/w42-matrix.sh` (temporary runner; committed under `evaluation/results/v2/` are its outputs, the runner itself is kept for reproducibility)
- Output dir: `evaluation/results/v2/w42-matrix/`

**Interfaces:**
- Consumes: all CLI flags built in Tasks 2–4 (`--normalize-ar`, `--norm-ar`, `--dense-model`) + Week 4 baseline flags (`--ar-translate`, `--expansion`).
- Produces: 12 committed CSV triplets (see below), each `{date}-w42-{slug}-{summary,per-question,exact-ref}.csv`.

**Matrix (collection × config × flags):**

| # | collection | build flags | eval flags |
|---|---|---|---|
| 1 | `islamic-sources-w42-base-e5-noff` | `--dense-model e5-base` (no normalize-ar) | `--norm-ar off --dense-model e5-base` |
| 2 | `islamic-sources-w42-base-e5-nlight` | `--normalize-ar --dense-model e5-base` | `--norm-ar light --dense-model e5-base` |
| 3 | `islamic-sources-w42-bge-noff` | `--dense-model bge-m3` (no normalize-ar) | `--norm-ar off --dense-model bge-m3` |
| 4 | `islamic-sources-w42-bge-nlight` | `--normalize-ar --dense-model bge-m3` | `--norm-ar light --dense-model bge-m3` |

For EACH of the 4 collections, run the Week-4-standard eval flag set (so results are directly comparable to w4/w5 CSVs):
```bash
# per collection $C, with its matching --norm-ar N and --dense-model M:
uv run python scripts/evaluate_retrieval.py --collection $C --mode dense        --norm-ar $N --dense-model $M --tag w42 --out-dir evaluation/results/v2/w42-matrix
uv run python scripts/evaluate_retrieval.py --collection $C --mode dense+sparse --norm-ar $N --dense-model $M --tag w42 --out-dir evaluation/results/v2/w42-matrix
uv run python scripts/evaluate_retrieval.py --collection $C --mode sparse       --norm-ar $N --dense-model $M --tag w42 --out-dir evaluation/results/v2/w42-matrix
uv run python scripts/evaluate_retrieval.py --collection $C --mode dense        --norm-ar $N --dense-model $M --tag w42 --out-dir evaluation/results/v2/w42-matrix --ar-translate en   # translation anchor incl. bge-m3 rows
```

- [ ] **Step 1: Write `evaluation/results/v2/w42-matrix/README.md`** — a 12-line doc explaining the 4 collections × 4 eval flag sets, mirrored from this task's table (so a mentor reading the folder can replicate it).
- [ ] **Step 2: Run builds** — the 4 collections (each ~5–10 min on CPU; bge-m3 rows will take longer, note times, do not interrupt a build to rebuild).
- [ ] **Step 3: Run all 16 eval runs** sequentially; capture console output into `evaluation/results/v2/w42-matrix/console.log` (redirect per run) for mentor visibility.
- [ ] **Step 4: Sanity-check artifacts** — every run must show `exact-ref detection-only=1.000 validated=1.000`; `language` coverage `ar questions=10` (per spec success gate 1, ar set should now have 10 questions).
- [ ] **Step 5: Commit** the CSVs + README. Do NOT commit `console.log`? — commit it (small enough).
```bash
git add evaluation/results/v2/w42-matrix evaluation/results/v2/w42-smoke
git commit -m "docs(w42): W4.2 ablation matrix artifacts (16 runs, 4 collections)"
```

---

### Task 8: Analysis + adoption decision + report

**Files:**
- Create: `docs/superpowers/reports/2026-09-07-week42-arabic-normalization-report.md`
- Possibly Modify: `config/qdrant.json` + code defaults — ONLY if adoption gates pass; a no-change outcome is a legitimate result.

**Interfaces:**
- Consumes: the Task 7b CSVs.
- Produces: the Week-4.2 report with adoption/carry-forward decisions, mirroring Week 4's report structure (baseline validation → matrix → per-question findings → legacy impact → recommendations).

**Adoption logic (from spec §Design-4):**

1. Build a comparison table: per tier × model — ar r@10/nDCG (without translation!), id/en legacy subset (Q01–Q25 only — recompute by filtering per-question CSV rows on the Q01–Q25 id range; the summary CSV mixes in kitab questions so legacy numbers must be re-derived the way Week 4.1's report did it), best overall nDCG.
2. Gate check:
   - a) `ar r@10 ≥ 0.50` without `--ar-translate`?
   - b) bge-m3 ≥ e5-base by ≥3–5% nDCG@10 on the same normalization tier?
   - c) legacy id/en within ±0.02 nDCG of the current best?
   - d) full test suite green?
3. Outcomes:
   - ALL gates pass → adopt: set `DENSE_MODEL`/defaults + default `--norm-ar light`; update `config/qdrant.json` `embedding_model` and `vector_size` (1024 if bge-m3) — this is the only allowed default change and must be its own commit; re-run the fast suite; update the spec checkboxes? (note: spec file is finalized, don't retro-edit) → reflect in the report instead.
   - Normalization gate passes but bge-m3 gate fails → default stays e5-base; adopt only `--norm-ar light` as default if (a)+(c) hold.
   - Neither → keep everything exactly as Week 4 defaults (dense e5-base, `--ar-translate en` for ar); record as negative result, carry the "normalize at both ends" learning to future weeks (Week 5+ might revisit with a different tokenizer or a dedicated Arabic encoder).
4. Forward plan: fold "sparse tier and reranker revisit" and "source-aware fusion for kitab dilution" (Week 4.1 finding #1) explicitly into the report's recommendations, since Week 5 is the officially-scheduled next phase.

- [ ] **Step 1: Derive the comparison table from the CSVs** (python one-off, not committed).
- [ ] **Step 2: Write the report** with sections: What we did / Question set / Baseline validation (byte-identity of default runs vs w4: no default-run drift expected — state it as a claim backed by the Task 2 default test) / Results matrix / Findings / Adoption decision (or explicit non-adoption) / Recommendations / Artifacts / Method note. Follow the w4 report structure exactly.
- [ ] **Step 3: Final gate — full suite**
Run: `uv run pytest -q`
Expected: green.
- [ ] **Step 4: Commit report and any adoption changes**
```bash
git add docs/superpowers/reports/2026-09-07-week42-arabic-normalization-report.md config/qdrant.json
git commit -m "docs(w42): W4.2 report — matrix results, adoption decision, W-next recommendations"
```

---

## Self-Review (completed by plan author)

1. **Spec coverage:** Success gates 1–5 → Tasks 6 (gate: ar set 10) + 7b (ar ≥0.50 measurement) + 8 (legacy-regression + adoption); §Design-2 → Tasks 1–3; §Design-3 → Task 4 (+ Task 5 documents the sparse deferral); §Design-4 → Tasks 7b/8; §Design-1 → Task 6; §Testing → Tasks 1–4 test steps; §Artifacts → Task 7b Step 1 + Task 8. Gap check: spec's "config/qdrant.json gains arabic_normalization: true" is implemented via CLI flags — documented in Design deviation notes above.
2. **Placeholder scan:** Task 1 skeleton contains intentional `FIX NOTE` lines (marked, instructing exact replacements) — implementer instructions, not TBDs; `<copy grades>` markers in Task 6 resolve to explicit `rg` steps that extract the literal values. No "TBD"/"handle edge cases" wording outside those.
3. **Type consistency:** `light`/`full` signatures match across Tasks 1–3; `norm_ar` param threading matches between retriever signatures and eval CLI; `DenseEncoder` Protocol satisfaction for `BGE3Dense` (model_name str, dim int, embed/embed_queries) matches the Protocol.
