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
