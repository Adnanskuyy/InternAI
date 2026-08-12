import pytest

from app.indexing.normalizer import build_payload
from app.models.document import NormalizedDocument


def _doc(**overrides):
    base = dict(
        source_id="quran:2:183",
        source_type="quran",
        source_name="Al-Quran",
        reference="QS. Al-Baqarah [2]:183",
        arabic="يَا أَيُّهَا الَّذِينَ آمَنُوا",
        indonesian="Wahai orang-orang yang beriman",
        english=None,
        search_text="Al-Quran\nQS. Al-Baqarah [2]:183\nArabic: ...\nIndonesian: ...",
        metadata={"surah_id": 2},
    )
    base.update(overrides)
    return NormalizedDocument(**base)


def test_build_payload_exact_keys():
    payload = build_payload(_doc(), source_key="quran_id", raw_locator={"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183})
    assert list(payload.keys()) == [
        "source_key", "source_id", "source_type", "source_name", "reference",
        "arabic", "indonesian", "english", "search_text", "metadata", "raw_locator",
    ]
    assert payload["source_key"] == "quran_id"
    assert payload["source_id"] == "quran:2:183"
    assert payload["raw_locator"] == {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183}
    assert payload["metadata"] == {"surah_id": 2}


def test_build_payload_does_not_mutate_input():
    doc = _doc()
    metadata = doc.metadata
    locator = {"file": "x"}
    payload = build_payload(doc, source_key="quran_id", raw_locator=locator)
    payload["metadata"]["extra"] = True
    payload["raw_locator"]["extra"] = True
    assert "extra" not in metadata and "extra" not in locator


def test_build_payload_rejects_empty_search_text():
    with pytest.raises(ValueError):
        build_payload(_doc(search_text="   "), source_key="quran_id", raw_locator={})
