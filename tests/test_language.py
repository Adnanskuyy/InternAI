import pytest

from app.retrieval.language import detect_language


def test_arabic_script_detected():
    assert detect_language("ما هي فرائض الوضوء؟") == "ar"


def test_indonesian_stopwords_win():
    assert detect_language("Bagaimana tata cara berwudhu yang benar?") == "id"


def test_english_stopwords_win():
    assert detect_language("What are the five pillars of Islam?") == "en"


def test_tie_defaults_to_indonesian():
    assert detect_language("wudhu requirements list") == "id"


def test_empty_defaults_to_indonesian():
    assert detect_language("") == "id"


def test_non_string_raises():
    with pytest.raises(ValueError):
        detect_language(None)  # type: ignore[arg-type]


def test_extended_arabic_blocks_detected():
    assert detect_language("\u08A0\u0640 test") == "ar"      # Arabic Extended-A
    assert detect_language("\uFDF2 test") == "ar"            # presentation forms (ligature)
    assert detect_language("\uFE8D\uFE8E test") == "ar"      # presentation forms (isolated forms)
