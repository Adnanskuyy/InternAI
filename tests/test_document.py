import pytest
from pydantic import ValidationError

from app.models.document import NormalizedDocument


def _base(**overrides):
    fields = dict(
        source_id="quran:1:1",
        source_type="quran",
        source_name="Al-Quran",
        reference="QS. Al-Fatihah[1]:1",
        arabic="بِسْمِ اللَّهِ",
        raw_locator={"file": "quran-fixture-id.json", "surah_id": 1, "verse_id": 1},
        metadata={"language": "id"},
    )
    fields.update(overrides)
    return fields


def test_minimal_document():
    doc = NormalizedDocument(**_base())
    assert doc.source_id == "quran:1:1"
    assert doc.indonesian is None
    assert doc.english is None
    assert doc.search_text is None


def test_raw_locator_is_required():
    fields = _base()
    del fields["raw_locator"]
    with pytest.raises(ValidationError):
        NormalizedDocument(**fields)


def test_source_type_is_constrained():
    with pytest.raises(ValidationError):
        NormalizedDocument(**_base(source_type="news"))
