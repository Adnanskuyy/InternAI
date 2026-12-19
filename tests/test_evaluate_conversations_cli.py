from scripts.evaluate_conversations import (
    _collect_ar_texts,
    _collect_expected_ids,
    _slug,
    _validate,
)


def _turn(**overrides):
    turn = {
        "question": "Q?",
        "expected_kind": "first_turn",
        "expected_follow_up": False,
        "expected_standalone": None,
        "expected_reference_type": None,
        "expected_evidence_ids": ["quran:1:1"],
        "expected_topic": "thaharah",
    }
    turn.update(overrides)
    return turn


def _conversation(**overrides):
    conv = {"id": "conv-x", "language": "id", "turns": [_turn()]}
    conv.update(overrides)
    return conv


def test_validate_accepts_good_conversation():
    assert _validate([_conversation()]) == []


def test_validate_rejects_missing_turn_key():
    conv = _conversation()
    del conv["turns"][0]["expected_reference_type"]
    assert any("missing" in error for error in _validate([conv]))


def test_validate_rejects_bad_kind():
    assert _validate([_conversation(turns=[_turn(expected_kind="banana")])])


def test_validate_rejects_anaphoric_without_standalone():
    assert _validate([_conversation(turns=[_turn(expected_kind="anaphoric")])])


def test_validate_rejects_reference_type_on_non_reference():
    assert _validate([_conversation(turns=[_turn(expected_reference_type="hadis")])])


def test_validate_rejects_reference_with_standalone():
    conv = _conversation(
        turns=[
            _turn(
                expected_kind="evidence_reference",
                expected_reference_type="hadis",
                expected_standalone="x",
            )
        ]
    )
    assert _validate([conv])


def test_slug_default():
    assert _slug("dense", "none", "off", "e5-base") == "dense"


def test_slug_anchor():
    assert _slug("dense", "en", "light", "bge-m3") == "dense-ar-en-normlight-bge3"


def test_collect_expected_ids_and_ar_texts():
    conv = _conversation(
        language="ar",
        turns=[
            _turn(question="س؟", expected_evidence_ids=["quran:1:1", "bukhari:1:1"]),
            _turn(
                question="س؟",
                expected_kind="anaphoric",
                expected_standalone="س؟ إذا",
            ),
        ],
    )
    assert _collect_expected_ids([conv]) == {"quran:1:1", "bukhari:1:1"}
    assert _collect_ar_texts([conv]) == ["س؟", "س؟ إذا"]
