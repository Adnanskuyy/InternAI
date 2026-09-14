from app.rag.evidence import Evidence, build_evidences
from app.retrieval.base import RetrievalHit


def _hit(source_id, score=0.9, payload=None):
    return RetrievalHit(source_id=source_id, score=score, rank=0, origin="dense",
                        payload=payload if payload is not None else {})


def test_build_evidences_maps_full_payload():
    hits = [_hit("quran:2:183", 0.94, {
        "source_id": "quran:2:183", "source_type": "quran",
        "source_name": "Al-Quran", "reference": "QS. Al-Baqarah[2]:183",
        "arabic": "يَا أَيُّهَا", "indonesian": "Wahai orang beriman",
        "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183},
    })]
    ev = build_evidences(hits)
    assert len(ev) == 1
    e = ev[0]
    assert isinstance(e, Evidence)
    assert e.evidence_id == "EV-001"
    assert e.source_id == "quran:2:183" and e.source_type == "quran"
    assert e.source_name == "Al-Quran" and e.reference == "QS. Al-Baqarah[2]:183"
    assert e.arabic == "يَا أَيُّهَا" and e.indonesian == "Wahai orang beriman"
    assert e.score == 0.94
    assert e.raw_locator == {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183}


def test_build_evidences_indonesian_falls_back_english():
    hits = [_hit("quran:1:1", payload={"indonesian": "", "english": "In the name of Allah"})]
    assert build_evidences(hits)[0].indonesian == "In the name of Allah"


def test_build_evidences_missing_fields_default_empty():
    ev = build_evidences([_hit("x:1")])
    e = ev[0]
    assert e.source_id == "x:1" and e.source_type == "" and e.source_name == ""
    assert e.reference == "" and e.arabic == "" and e.indonesian == ""
    assert e.raw_locator == {}


def test_build_evidences_assigns_ids_after_truncation():
    hits = [_hit(f"s:{i}", payload={"source_id": f"s:{i}"}) for i in range(12)]
    ev = build_evidences(hits, limit=10)
    assert len(ev) == 10
    assert [e.evidence_id for e in ev] == [f"EV-{i:03d}" for i in range(1, 11)]
    assert ev[-1].source_id == "s:9"


def test_build_evidences_accepts_list_raw_locator():
    hits = [_hit("quran:2:183", payload={
        "source_id": "quran:2:183",
        "raw_locator": [
            {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183},
            {"file": "quran-uthmani-en.json", "surah_id": 2, "verse_id": 183},
        ],
    })]
    ev = build_evidences(hits)[0]
    assert ev.raw_locator == {
        "items": [
            {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183},
            {"file": "quran-uthmani-en.json", "surah_id": 2, "verse_id": 183},
        ]
    }
    assert ev.has_raw_file()


def test_has_raw_file():
    assert Evidence("EV-001", "s:1", "", "", "", "", "", 0.0,
                    {"file": "b.json"}).has_raw_file()
    assert not Evidence("EV-001", "s:1", "", "", "", "", "", 0.0, {}).has_raw_file()
    assert not Evidence("EV-001", "s:1", "", "", "", "", "", 0.0,
                        {"items": [{"row_no": 1}]}).has_raw_file()


def test_bukhari_payload_keeps_row_no_locator():
    hits = [_hit("bukhari:book-1:row-1", payload={
        "source_id": "bukhari:book-1:row-1", "source_type": "hadith",
        "raw_locator": {"file": "bukhari_001.json", "row_no": 7},
    })]
    assert build_evidences(hits)[0].raw_locator["row_no"] == 7
