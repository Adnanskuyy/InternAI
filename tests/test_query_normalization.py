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
    # ar + light: normalized (diacritics stripped, hamza forms unified); id: untouched
    assert spy.queries[0][0] == "ما هي فرايض الوضوء؟"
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
