from app.rag.evidence import Evidence, EvidenceBuilder
from app.retrieval.retriever import RetrievalHit


def _hit(source_id, *, rank=1, score=0.5):
    return RetrievalHit(
        rank=rank, score=score, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="QS. Al-Baqarah [2]:183",
        arabic="a", indonesian="i", english=None, metadata={},
        raw_locator={"surah_id": 2, "verse_id": 183},
    )


def test_assigns_sequential_evidence_ids():
    evs = EvidenceBuilder().build([_hit("quran:2:183"), _hit("quran:2:185")])
    assert [e.evidence_id for e in evs] == ["EV-001", "EV-002"]


def test_dedupes_by_source_id_keeping_first():
    hits = [
        _hit("quran:2:183", rank=1, score=0.9),
        _hit("quran:2:183", rank=2, score=0.7),
        _hit("quran:2:185"),
    ]
    evs = EvidenceBuilder().build(hits)
    assert [e.source_id for e in evs] == ["quran:2:183", "quran:2:185"]
    assert evs[0].score == 0.9


def test_caps_at_max_evidence():
    hits = [_hit(f"quran:2:{i}") for i in range(1, 12)]
    evs = EvidenceBuilder().build(hits, max_evidence=3)
    assert len(evs) == 3
    assert evs[-1].evidence_id == "EV-003"


def test_passthrough_raw_locator():
    evs = EvidenceBuilder().build([_hit("quran:2:183")])
    assert evs[0].raw_locator == {"surah_id": 2, "verse_id": 183}