import math
import os

import pytest

from app.indexing.embedding import (
    FakeEmbedder,
    MultilingualE5Embedder,
    passage_prefix,
    query_prefix,
)


def test_passage_and_query_prefixes():
    assert passage_prefix("Arti ayat") == "passage: Arti ayat"
    assert query_prefix("arti ayat") == "query: arti ayat"


def test_fake_embedder_shapes_and_determinism():
    emb = FakeEmbedder(dim=768)
    texts = ["a", "bb", "ccc"]
    out = emb.encode(texts)
    assert len(out) == 3
    assert all(len(v) == 768 for v in out)
    assert emb.encode(["a"]) == emb.encode(["a"])
    assert emb.encode(["a"]) != emb.encode(["b"])


def test_fake_embedder_is_ready():
    assert FakeEmbedder().is_ready() is True


@pytest.mark.slow
@pytest.mark.skipif(
    os.environ.get("RUN_SLOW") != "1",
    reason="requires RUN_SLOW=1 to download the 1.1 GB model",
)
def test_real_model_encode_shape_and_unit_norm():
    emb = MultilingualE5Embedder()
    assert emb.is_ready() is False
    out = emb.encode([passage_prefix("Katakanlah: Dia-lah Allah, Yang Maha Esa")])
    assert len(out) == 1 and len(out[0]) == 768
    assert emb.is_ready() is True
    norm = math.sqrt(sum(x * x for x in out[0]))
    assert abs(norm - 1.0) < 1e-4
