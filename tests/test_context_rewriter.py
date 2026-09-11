from app.context.resolver import (
    KIND_ANAPHORIC,
    KIND_CONTEXT_SWITCH,
    KIND_EVIDENCE_REFERENCE,
    KIND_FIRST_TURN,
    ResolutionOutcome,
)
from app.context.rewriter import RuleBasedRewriter, normalize_standalone
from app.context.state import ConversationState, TurnRecord


def _state(previous="Bagaimana hukum air sedikit terkena najis?"):
    return ConversationState(
        conversation_id="c",
        active_topic="thaharah",
        turns=[
            TurnRecord(
                turn_index=1,
                question=previous,
                standalone_question=None,
                resolution_kind="first_turn",
                reference_type=None,
            )
        ],
    )


def _anaphoric(cue=None):
    return ResolutionOutcome(True, KIND_ANAPHORIC, matched_cue=cue)


def test_id_template():
    result = RuleBasedRewriter().rewrite(
        "Kalau tidak berubah warna dan baunya?", _anaphoric("kalau"), _state(), "id"
    )
    assert result.standalone_question == (
        "Bagaimana hukum air sedikit terkena najis apabila tidak berubah warna dan baunya?"
    )
    assert result.used_rule == "id_apabila_condition"
    assert result.confidence == 1.0


def test_en_template():
    result = RuleBasedRewriter().rewrite(
        "What if the water is not available?",
        _anaphoric("what if"),
        _state("How should one perform wudu before prayer?"),
        "en",
    )
    assert result.standalone_question == (
        "How should one perform wudu before prayer if the water is not available?"
    )
    assert result.used_rule == "en_if_condition"


def test_ar_template():
    result = RuleBasedRewriter().rewrite(
        "ماذا لو انقطع الماء؟",
        _anaphoric("ماذا لو"),
        _state("ما هي صفة الوضوء الصحيح؟"),
        "ar",
    )
    assert result.standalone_question == "ما هي صفة الوضوء الصحيح إذا انقطع الماء؟"
    assert result.used_rule == "ar_iza_condition"


def test_previous_stem_cuts_at_conditional_marker():
    result = RuleBasedRewriter().rewrite(
        "Kalau tidak kuat?", _anaphoric("kalau"), _state("Bagaimana puasa jika sakit?"), "id"
    )
    assert result.standalone_question == "Bagaimana puasa apabila tidak kuat?"


def test_non_anaphoric_kinds_have_no_rewrite():
    rewriter = RuleBasedRewriter()
    for outcome in (
        ResolutionOutcome(False, KIND_FIRST_TURN),
        ResolutionOutcome(False, KIND_CONTEXT_SWITCH),
        ResolutionOutcome(True, KIND_EVIDENCE_REFERENCE, reference_type="hadis"),
    ):
        result = rewriter.rewrite("Hadis yang tadi maksudnya apa?", outcome, _state(), "id")
        assert result.standalone_question is None
        assert result.used_rule is None


def test_inapplicable_rewrites_have_no_question():
    rewriter = RuleBasedRewriter()
    empty_state = ConversationState(conversation_id="c")
    assert rewriter.rewrite("Kalau begini?", _anaphoric("kalau"), None, "id").standalone_question is None
    assert rewriter.rewrite("Kalau begini?", _anaphoric("kalau"), empty_state, "id").standalone_question is None
    assert rewriter.rewrite("Kalau?", _anaphoric("kalau"), _state(), "id").standalone_question is None
    assert rewriter.rewrite("Kalau begini?", _anaphoric("kalau"), _state("???"), "id").standalone_question is None


def test_unknown_language_has_no_rewrite():
    result = RuleBasedRewriter().rewrite("Kalau begini?", _anaphoric("kalau"), _state(), "fr")
    assert result.standalone_question is None
    assert result.used_rule is None


def test_normalize_standalone():
    assert normalize_standalone("  Apa   ITU Tauhid?! ") == "apa itu tauhid"
    assert normalize_standalone("ما هي صفة الوضوء الصحيح إذا انقطع الماء؟") == (
        "ما هي صفة الوضوء الصحيح إذا انقطع الماء"
    )
