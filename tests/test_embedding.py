from qdrant_client.models import SparseVector

from app.indexing.embedding import FastembedBM25, STDense
from tests.stubs import StubDense, StubSparse


def test_dense_defaults_and_dim_without_loading_models():
    dense = STDense()
    assert dense.model_name == "intfloat/multilingual-e5-base"
    assert dense.dim == 768
    assert FastembedBM25().model_name == "Qdrant/bm25"


def test_stub_dense_is_deterministic_and_normalized():
    a = StubDense().embed(["hello world", "hello world", "other"])
    assert a[0] == a[1] != a[2]
    assert len(a[0]) == StubDense().dim == 8
    assert abs(sum(v * v for v in a[0]) - 1.0) < 1e-6


def test_stub_sparse_is_deterministic():
    s = StubSparse()
    text = "bismillah two words"
    v1 = s.encode([text])
    v2 = s.encode([text])
    assert v1 == v2
    assert isinstance(v1[0], SparseVector)
    assert v1[0].indices and v1[0].values
    assert len(v1[0].indices) == len(v1[0].values)


def test_embed_queries_exists_on_protocol_implementations():
    # DenseEncoder is a non-runtime_checkable Protocol; assert structurally.
    assert hasattr(STDense, "embed_queries")
    assert hasattr(StubDense, "embed_queries")


def test_stdense_query_prefix_constant():
    assert STDense.QUERY_PREFIX == "query: "
    assert STDense.PASSAGE_PREFIX == "passage: "


def test_stub_dense_embed_queries_applies_prefix():
    stub = StubDense()
    plain = stub.embed(["hello"])
    queried = stub.embed_queries(["hello"])
    assert queried != plain  # "query: hello" hashes differently from "hello"
    assert queried == stub.embed(["query: hello"])
    assert stub.embed_queries(["a", "a"])[0] == stub.embed_queries(["a", "a"])[1]
