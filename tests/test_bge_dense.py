# tests/test_bge_dense.py
from app.indexing.embedding import BGE3Dense, STDense


def test_bge3_config():
    assert BGE3Dense.model_name == "BAAI/bge-m3"
    assert BGE3Dense.dim == 1024


def test_no_prefixes_on_bge3():
    enc = BGE3Dense()
    captured = []
    runner = type("M", (), {"encode": staticmethod(lambda texts, **kw: captured.append(list(texts)) or [[0.0] * 1024 for _ in texts])})
    enc._model = runner()  # avoid lazy import/download path in test
    enc.embed(["مرحبا"])
    enc.embed_queries(["مرحبا"])
    # bge-m3 uses NO passage:/query: prefixes — both sides must receive the raw text
    assert captured[0] == ["مرحبا"]
    assert captured[1] == ["مرحبا"]


def test_stdense_still_prefixed():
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
