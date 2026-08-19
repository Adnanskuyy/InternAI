from app.rag.answer import StructuredAnswer
from app.rag.citation import CitationValidator
from app.rag.evidence import EvidenceBuilder
from app.retrieval.retriever import RetrievalHit


def _evidence(*source_ids):
    hits = [
        RetrievalHit(
            rank=i, score=1.0, source_key="quran_id", source_id=sid,
            source_type="quran", source_name="Al-Quran", reference="r",
            arabic="a", indonesian="i", english=None, metadata={}, raw_locator={},
        )
        for i, sid in enumerate(source_ids, start=1)
    ]
    return EvidenceBuilder().build(hits)


def _answer(sections):
    return StructuredAnswer(summary="s", sections=sections, conclusion="c")


def test_all_cited_ids_exist_passes():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(_answer([{"text": "x", "evidence_ids": ["EV-001"]}]), evs)
    assert report.violations == []


def test_unknown_evidence_id_reported():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(_answer([{"text": "x", "evidence_ids": ["EV-999"]}]), evs)
    assert any("EV-999" in m for m in report.violations)


def test_source_id_instead_of_evidence_id_reported():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(_answer([{"text": "x", "evidence_ids": ["quran:2:183"]}]), evs)
    assert any("quran:2:183" in m for m in report.violations)


def test_multi_section_partial_violations():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(
        _answer(
            [
                {"text": "a", "evidence_ids": ["EV-001"]},
                {"text": "b", "evidence_ids": ["EV-002"]},
            ]
        ),
        evs,
    )
    assert len(report.violations) == 1
