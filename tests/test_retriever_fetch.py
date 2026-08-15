from app.retrieval.retriever import RetrievalHit, fetch_by_source_id

QURAN_PAYLOAD = {
    "source_key": "quran_id",
    "source_id": "quran:5:6",
    "source_type": "quran",
    "source_name": "Al-Quran",
    "reference": "QS. Al-Ma'idah [5]:6",
    "arabic": "يَا أَيُّهَا",
    "indonesian": "Wahai orang-orang yang beriman",
    "english": None,
    "search_text": "x",
    "metadata": {"surah_id": 5},
    "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 5, "verse_id": 6},
}

BUKHARI_PAYLOAD = {
    "source_key": "bukhari",
    "source_id": "bukhari:book-4:row-6",
    "source_type": "hadith",
    "source_name": "Sahih al-Bukhari",
    "reference": "Sahih al-Bukhari 4",
    "arabic": "حَدَّثَنَا",
    "indonesian": "Telah menceritakan",
    "english": "Narrated",
    "search_text": "x",
    "metadata": {"primary_reference": ["4"]},
    "raw_locator": {"file": "bukhari_4.json", "row_no": 6},
}


class _Point:
    def __init__(self, payload):
        self.payload = payload


class _ScrollClient:
    def __init__(self, points):
        self._points = points

    def scroll(self, collection_name=None, limit=None, with_payload=None, scroll_filter=None):
        cond = scroll_filter.must[0]
        return [p for p in self._points if p.payload["source_id"] == cond.match.value], None


def test_fetch_returns_hit_for_existing_id():
    client = _ScrollClient([_Point(QURAN_PAYLOAD), _Point(BUKHARI_PAYLOAD)])
    hit = fetch_by_source_id(client, collection="c", source_id="quran:5:6")
    assert isinstance(hit, RetrievalHit)
    assert hit.source_id == "quran:5:6"
    assert hit.rank == 0
    assert hit.score == 1.0


def test_fetch_missing_id_returns_none():
    client = _ScrollClient([_Point(QURAN_PAYLOAD)])
    assert fetch_by_source_id(client, collection="c", source_id="quran:9:999") is None


def test_fetch_prefers_quran_id_over_quran_en():
    quran_en = {**QURAN_PAYLOAD, "source_key": "quran_en"}
    client = _ScrollClient([_Point(quran_en), _Point(QURAN_PAYLOAD)])
    hit = fetch_by_source_id(client, collection="c", source_id="quran:5:6")
    assert hit.source_key == "quran_id"
