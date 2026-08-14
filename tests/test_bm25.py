import numpy as np
import pytest
from qdrant_client.models import SparseVector

from app.retrieval.bm25 import BM25Tokenizer


class _FakeSparseEmbedding:
    indices = np.array([0, 2, 7])
    values = np.array([0.5, 0.25, 0.125])


class _FakeSparseModel:
    def __init__(self):
        self.doc_texts = []
        self.query_texts = []

    def embed(self, texts, batch_size=64):
        self.doc_texts.extend(texts)
        return [_FakeSparseEmbedding() for _ in texts]

    def query_embed(self, texts):
        self.query_texts.extend(texts)
        return [_FakeSparseEmbedding() for _ in texts]


def test_encode_documents_delegates_and_converts():
    tokenizer = BM25Tokenizer()
    tokenizer._model = _FakeSparseModel()
    out = tokenizer.encode_documents(["cara wudhu", "tata shalat"], batch_size=8)
    assert tokenizer._model.doc_texts == ["cara wudhu", "tata shalat"]
    assert out == [SparseVector(indices=[0, 2, 7], values=[0.5, 0.25, 0.125])] * 2


def test_encode_queries_delegates_and_converts():
    tokenizer = BM25Tokenizer()
    tokenizer._model = _FakeSparseModel()
    out = tokenizer.encode_queries(["cara wudhu"])
    assert tokenizer._model.query_texts == ["cara wudhu"]
    assert out == [SparseVector(indices=[0, 2, 7], values=[0.5, 0.25, 0.125])]


def test_is_ready_false_until_loaded():
    assert BM25Tokenizer().is_ready() is False


def test_real_model_smoke():
    try:
        tokenizer = BM25Tokenizer()
        vecs = tokenizer.encode_queries(["cara wudhu"])
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"fastembed BM25 unavailable: {exc}")
    assert len(vecs) == 1
    assert isinstance(vecs[0], SparseVector)
    assert len(vecs[0].indices) == len(vecs[0].values) > 0
