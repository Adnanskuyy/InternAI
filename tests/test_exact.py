from app.retrieval.exact import ExactDetector, ExactMatch, build_surah_alias_map, normalize_alias

ALIAS_METADATA = [
    {"surah_id": 2, "surah_name": "Al-Baqarah", "surah_name_ar": "الْبَقَرَةِ", "surah_translation": "Sapi Betina"},
    {"surah_id": 5, "surah_name": "Al-Ma'idah", "surah_name_ar": "الْمَائِدَةِ", "surah_translation": "Hidangan"},
]


def _detector() -> ExactDetector:
    return ExactDetector(build_surah_alias_map(ALIAS_METADATA))


def test_normalize_alias():
    assert normalize_alias("Al-Baqarah") == "al baqarah"
    assert normalize_alias("الْبَقَرَةِ") == "البقرة"
    assert normalize_alias("  Sapi   Betina ") == "sapi betina"


def test_alias_map_keys():
    alias_map = build_surah_alias_map(ALIAS_METADATA)
    assert alias_map["al baqarah"] == (2, False)
    assert alias_map["البقرة"] == (2, False)
    assert alias_map["sapi betina"] == (2, True)
    assert alias_map["al maidah"] == (5, False)


def test_qs_numeric_patterns():
    detector = _detector()
    for query in ("QS 2:183", "Q.S. 2:183", "qs. 2.183"):
        matches = detector.detect(f"Apa isi {query}?")
        assert any(m.kind == "quran" and m.source_id == "quran:2:183" for m in matches), query


def test_surah_number_ayat_pattern():
    for query in ("Surah 5 ayat 6", "Surat 5 ayat 6"):
        matches = _detector().detect(f"Baca {query}")
        assert any(m.kind == "quran" and m.source_id == "quran:5:6" for m in matches), query


def test_surah_name_patterns():
    detector = _detector()
    assert any(m.source_id == "quran:2:183" and m.matched_text == "al baqarah 183"
               for m in detector.detect("Lihat Al-Baqarah 183"))
    assert any(m.source_id == "quran:2:183" and m.matched_text == "al baqarah 183"
               for m in detector.detect("Surah Al-Baqarah 183"))
    assert any(m.source_id == "quran:2:183" and m.matched_text == "al baqarah ayat 183"
               for m in detector.detect("al baqarah ayat 183"))
    assert any(m.source_id == "quran:2:183" and m.matched_text == "البقرة 183"
               for m in detector.detect("ما معنى البقرة 183؟"))


def test_translation_alias_requires_surah_or_ayat():
    detector = _detector()
    assert any(m.source_id == "quran:2:183" for m in detector.detect("Surah Sapi Betina 183"))
    assert any(m.source_id == "quran:2:183" for m in detector.detect("sapi betina ayat 183"))
    assert detector.detect("hidangan 3 menu") == []


def test_bukhari_patterns():
    for query in ("HR Bukhari 5", "Hadis Bukhari 5", "Hadits Bukhari 5", "Shahih Bukhari 5", "Bukhari 5"):
        matches = _detector().detect(f"Apa isi {query}?")
        assert any(m.kind == "bukhari" and m.reference_number == "5" for m in matches), query


def test_suffix_safe_bukhari():
    assert _detector().detect("Bukhari 690b") == []


def test_suffix_safe_quran_verse():
    detector = _detector()
    assert detector.detect("Al-Baqarah 1834") == []
    assert detector.detect("Al-Baqarah ayat 1834") == []
    assert any(m.source_id == "quran:2:183" for m in detector.detect("Al-Baqarah 183"))


def test_qs_ayat_pattern():
    matches = _detector().detect("QS 2 ayat 183")
    assert any(m.kind == "quran" and m.source_id == "quran:2:183" for m in matches)


def test_no_number_no_match():
    assert _detector().detect("apa hukum Bukhari") == []
    assert _detector().detect("") == []
    assert _detector().detect("QS 2") == []


def test_out_of_range_quran_still_detected():
    matches = _detector().detect("QS 999:1")
    assert any(m.kind == "quran" and m.source_id == "quran:999:1" for m in matches)
