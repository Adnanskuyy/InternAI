from evaluation.context_metrics import (
    RETRIEVAL_KINDS,
    evidence_reference_matches,
    expected_reference_ids,
    standalone_matches,
)

LAST = ["quran:5:6", "bukhari:book-4:row-6", "quran:2:275"]


def test_retrieval_kinds_constant():
    assert RETRIEVAL_KINDS == {"first_turn", "anaphoric", "context_switch", "standalone"}


def test_expected_reference_ids_prefix_filter_preserves_order():
    assert expected_reference_ids(LAST, "hadis") == ["bukhari:book-4:row-6"]
    assert expected_reference_ids(LAST, "ayat") == ["quran:5:6", "quran:2:275"]
    assert expected_reference_ids(LAST, "generic") == LAST
    assert expected_reference_ids([], "hadis") == []


def test_evidence_reference_matches_is_order_insensitive_set_equality():
    assert evidence_reference_matches(["quran:2:275", "quran:5:6"], "ayat", LAST)
    assert not evidence_reference_matches(["quran:5:6"], "ayat", LAST)
    assert not evidence_reference_matches(["quran:5:6"], "hadis", LAST)
    assert evidence_reference_matches([], "hadis", [])
    assert not evidence_reference_matches([], "hadis", LAST)


def test_standalone_matches_normalizes_both_sides():
    assert standalone_matches("Apa ITU  najis?!", "apa itu najis")
    assert not standalone_matches(None, "apa itu najis")
    assert not standalone_matches("apa itu najis", None)
    assert not standalone_matches("apa itu air", "apa itu najis")
