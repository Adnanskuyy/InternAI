import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.indexing.indexer import index_documents
from app.indexing.normalizer import normalize_sources
from app.retrieval.base import HADITH_POOL, KITAB_POOL, QURAN_POOL, RetrievalHit
from app.retrieval.balanced import BalancedRetriever
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases
from tests.stubs import StubDense, StubSparse

ROOT = Path("tests/fixtures/source_truth")


def _resolved(tmp_path):
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-en.json", "language": "en", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return load_registry(p, ROOT)


def _docs(tmp_path):
    return list(normalize_sources(_resolved(tmp_path)))


@pytest.fixture()
def env(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "w3col", _docs(tmp_path), StubDense(), StubSparse())
    resolved = _resolved(tmp_path)
    exact = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    return client, exact


class FakePoolRetriever:
    """Duck-typed single-pool retriever recording calls and returning canned hits."""

    def __init__(self, hits_by_call):
        self.hits_by_call = hits_by_call
        self.calls = []

    def search(self, query, *, lang, source_filter=None, limit=10):
        stype = source_filter.must[0].match.value if source_filter else "any"
        self.calls.append({"query": query, "lang": lang, "stype": stype, "limit": limit})
        return list(self.hits_by_call.get((stype,), []))[:limit]


def _hit(sid, score, origin="dense"):
    return RetrievalHit(source_id=sid, score=score, rank=0, origin=origin, payload={})


def test_pools_use_section20_limits(env):
    client, exact = env
    fake = FakePoolRetriever({("quran",): [_hit("quran:2:183", 0.9)],
                              ("hadith",): [_hit("bukhari:book-1:row-1", 0.8)]})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    ret.search("niat", lang="id")
    limits = {c["stype"]: c["limit"] for c in fake.calls}
    assert limits == {"quran": QURAN_POOL, "hadith": HADITH_POOL, "kitab": KITAB_POOL}
    assert all(c["lang"] == "id" for c in fake.calls)


def test_exact_hits_prepend_and_validate(env):
    client, exact = env
    fake = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9)],
                              ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=exact, paths=("dense",))
    hits = ret.search("QS 2:183", lang="id", top_k=10)
    assert hits[0].source_id == "quran:2:183" and hits[0].origin == "exact"
    assert hits[0].rank == 0
    assert hits[1].source_id == "quran:1:1"


def test_exact_candidates_missing_from_index_dropped(env):
    client, exact = env

    class FakeDetector:
        @staticmethod
        def detect(query):
            return [type("M", (), {"source_id": "quran:114:999", "kind": "x", "matched_text": "q"})()]

    # Detector proposes a point that does not exist in the fixture index -> dropped.
    fake = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=FakeDetector(), paths=("dense",))
    assert ret.search("Al-Baqarah 999", lang="id") == []


def test_dedupe_by_source_id_keeps_first(env):
    client, _ = env
    fake = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9), _hit("quran:1:1", 0.5)],
                              ("hadith",): [_hit("quran:1:1", 0.7), _hit("bukhari:book-1:row-1", 0.6)]})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    hits = ret.search("niat", lang="id", top_k=10)
    ids = [h.source_id for h in hits]
    assert len(ids) == len(set(ids)) == 2


def test_exact_overlap_with_pool_deduped(env):
    client, exact = env
    fake = FakePoolRetriever({("quran",): [_hit("quran:2:183", 0.9), _hit("quran:1:1", 0.8)],
                              ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=exact, paths=("dense",))
    hits = ret.search("QS 2:183", lang="id", top_k=10)
    ids = [h.source_id for h in hits]
    assert ids.count("quran:2:183") == 1
    assert hits[0].source_id == "quran:2:183" and hits[0].origin == "exact"
    assert "quran:1:1" in ids


def test_dense_sparse_alternating_merge(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [_hit("q:1", 0.9), _hit("q:2", 0.8)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [_hit("s:1", 12.0), _hit("s:2", 11.0)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse,
                            paths=("dense", "sparse"), fusion="interleave")
    hits = ret.search("niat", lang="id", top_k=10)
    assert [h.source_id for h in hits] == ["q:1", "s:1", "q:2", "s:2"]


def test_rrf_fuse_sums_reciprocal_ranks():
    from app.retrieval.balanced import _rrf_fuse

    fused = _rrf_fuse([[_hit("a", 0.9), _hit("b", 0.8)], [_hit("b", 12.0), _hit("c", 11.0)]], 60)
    # a: 1/(60+1); b: 1/(60+1) + 1/(60+2); c: 1/(60+2)
    by_id = {h.source_id: h.score for h in fused}
    assert by_id["b"] == pytest.approx(1 / 61 + 1 / 62)
    assert by_id["a"] == pytest.approx(1 / 61)
    assert by_id["c"] == pytest.approx(1 / 62)
    assert [h.source_id for h in fused] == ["b", "a", "c"]


def test_rrf_fuse_tie_breaks_stable_by_source_id():
    from app.retrieval.balanced import _rrf_fuse

    fused = _rrf_fuse([[_hit("z", 0.9)], [_hit("a", 12.0)]], 60)
    assert [h.source_id for h in fused] == ["a", "z"]  # same score -> source_id asc


def test_rrf_is_default_fusion_for_both_paths(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [_hit("q:1", 0.9), _hit("q:2", 0.8)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [_hit("q:2", 12.0)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse, paths=("dense", "sparse"))
    hits = ret.search("niat", lang="id", top_k=10)
    # q:2 seen by both paths: dense rank 2 (1/62) + sparse rank 1 (1/61) > q:1's 1/61 -> q:2 first
    assert [h.source_id for h in hits] == ["q:2", "q:1"]
    assert hits[0].score == pytest.approx(1 / 61 + 1 / 62)


def test_rrf_respects_rrf_k(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [_hit("q:1", 0.9)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse,
                            paths=("dense", "sparse"), rrf_k=5)
    hits = ret.search("niat", lang="id", top_k=10)
    assert hits[0].score == pytest.approx(1 / 6)


def test_rrf_exact_hits_pinned_and_excluded_from_fusion(env):
    client, exact = env
    dense = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse,
                            paths=("dense", "sparse"), exact=exact)
    hits = ret.search("QS 2:183", lang="id", top_k=10)
    assert hits[0].source_id == "quran:2:183" and hits[0].origin == "exact" and hits[0].rank == 0
    assert hits[1].source_id == "quran:1:1"
    assert hits[1].score == pytest.approx(1 / 61)  # dense rank 1 in its path list


def test_fusion_rrf_with_single_path_rejected(env):
    client, _ = env
    with pytest.raises(ValueError, match="fusion"):
        BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",),
                          fusion="rrf")


def test_fusion_invalid_value_rejected(env):
    client, _ = env
    with pytest.raises(ValueError, match="fusion"):
        BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",),
                          fusion="bogus")


def test_dense_only_default_behavior_unchanged(env):
    client, _ = env
    fake = FakePoolRetriever({("quran",): [_hit("q:1", 0.9)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    hits = ret.search("niat", lang="id", top_k=10)
    assert [h.source_id for h in hits] == ["q:1"]
    assert hits[0].score == 0.9  # raw scores, not fused


def test_transformer_applied_after_exact_detection(env):
    client, exact = env
    seen = {}

    def transformer(query, lang):
        seen["args"] = (query, lang)
        return query.replace("ما الوضوء", "wudhu"), "en"

    fake = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=exact,
                            paths=("dense",), query_transformer=transformer)
    hits = ret.search("QS 2:183 ما الوضوء", lang="ar")
    assert seen["args"] == ("QS 2:183 ما الوضوء", "ar")  # exact saw the original text
    assert fake.calls[0]["query"] == "QS 2:183 wudhu"    # pools saw the transformed text
    assert fake.calls[0]["lang"] == "en"
    assert hits[0].origin == "exact"


def test_transformer_returning_unroutable_lang_rejected(env):
    client, _ = env
    fake = FakePoolRetriever({("quran",): [], ("hadith",): []})

    def transformer(query, lang):
        return query, "fr"

    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",),
                            query_transformer=transformer)
    with pytest.raises(ValueError, match="lang must be one of"):
        ret.search("niat", lang="id")
    assert fake.calls == []  # bad lang never reached the pools


def test_lang_detection_fallback_and_default_paths(env):
    client, _ = env
    fake = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    assert ret.search("Bagaimana cara wudhu?") == []  # lang auto-detected (no detector arg)
    assert {c["lang"] for c in fake.calls} == {"id"}


def test_invalid_paths_rejected(env):
    client, _ = env
    with pytest.raises(ValueError, match="paths"):
        BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("bm25",))


def test_exact_hits_deduped_among_themselves(env):
    client, _ = env

    class DoubleDetector:
        @staticmethod
        def detect(query):
            return [
                type("M", (), {"source_id": "quran:2:183", "kind": "x", "matched_text": "q"})(),
                type("M", (), {"source_id": "quran:2:183", "kind": "x", "matched_text": "q"})(),
            ]

    fake = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=DoubleDetector(), paths=("dense",))
    hits = ret.search("QS 2:183", lang="id")
    assert [h.source_id for h in hits] == ["quran:2:183"]  # single rank-0 hit
    assert hits[0].rank == 0


def test_sparse_transformer_expands_sparse_only(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(
        client, "w3col", dense=dense, sparse=sparse, paths=("dense", "sparse"),
        sparse_query_transformer=lambda q: q + " variants",
    )
    ret.search("wudhu niat", lang="id")
    assert {c["query"] for c in dense.calls} == {"wudhu niat"}
    assert {c["query"] for c in sparse.calls} == {"wudhu niat variants"}


def test_sparse_transformer_default_identity(env):
    client, _ = env
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), sparse=sparse,
                            paths=("dense", "sparse"))
    ret.search("wudhu", lang="id")
    assert {c["query"] for c in sparse.calls} == {"wudhu"}


def test_sparse_transformer_receives_post_transformer_text(env):
    client, _ = env

    def all_paths_transformer(query, lang):
        return "translated text", "en"

    received = []
    ret = BalancedRetriever(
        client, "w3col", dense=FakePoolRetriever({}),
        sparse=FakePoolRetriever({}), paths=("dense", "sparse"),
        query_transformer=all_paths_transformer,
        sparse_query_transformer=lambda q: (received.append(q), q.upper())[1],
    )
    ret.search("wudhu", lang="ar")
    assert received == ["translated text"]  # expansion applies to post-translation text


def test_fetch_by_source_id_returns_fetch_origin_hit(env):
    client, _ = env
    ret = BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",))
    hit = ret.fetch_by_source_id("quran:2:183")
    assert hit is not None
    assert hit.source_id == "quran:2:183"
    assert hit.origin == "fetch"
    assert hit.score == 1.0 and hit.rank == 0
    assert hit.payload["source_id"] == "quran:2:183"


def test_fetch_by_source_id_missing_returns_none(env):
    client, _ = env
    ret = BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",))
    assert ret.fetch_by_source_id("quran:114:999") is None
