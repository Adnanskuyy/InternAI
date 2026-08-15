from app.context.classifier import LexiconClassifier
from app.context.resolver import ResolutionOutcome
from app.context.rewriter import RuleBasedRewriter, normalize_standalone
from app.context.state import ConversationState, TurnRecord

_CLASSIFIER = LexiconClassifier()


def _anaphoric_state(prev_question: str, prev_language: str = "id") -> ConversationState:
    state = ConversationState(conversation_id="c", active_topic="thaharah")
    state.turns.append(
        TurnRecord(
            turn_index=0,
            raw_question=prev_question,
            language=prev_language,
            detected_follow_up=False,
        )
    )
    return state


def _outcome(kind: str, condition: str | None = None) -> ResolutionOutcome:
    return ResolutionOutcome(
        is_follow_up=kind == "anaphoric", resolution_kind=kind, condition=condition
    )


def test_pedoman_worked_example_id():
    state = _anaphoric_state("Bagaimana hukum air sedikit terkena najis?")
    classification = _CLASSIFIER.classify("Bagaimana hukum air sedikit terkena najis?")
    outcome = _outcome("anaphoric", condition="tidak berubah warna dan baunya")
    result = RuleBasedRewriter().rewrite(
        "Kalau tidak berubah warna dan baunya?", outcome, classification, state
    )
    assert result.standalone_question == (
        "Bagaimana hukum air sedikit terkena najis apabila tidak berubah warna dan baunya?"
    )
    assert result.used_rule == "anaphora:id"


def test_prev_stem_cuts_at_conditional_marker():
    state = _anaphoric_state("Bagaimana hukum puasa kalau sakit?")
    classification = _CLASSIFIER.classify("Bagaimana hukum puasa kalau sakit?")
    outcome = _outcome("anaphoric", condition="perjalanan jauh")
    result = RuleBasedRewriter().rewrite("Kalau perjalanan jauh?", outcome, classification, state)
    assert result.standalone_question == "Bagaimana hukum puasa apabila perjalanan jauh?"


def test_english_template():
    state = _anaphoric_state("How should one perform wudu before prayer?", prev_language="en")
    classification = _CLASSIFIER.classify("What if the water is not available?", language="en")
    outcome = _outcome("anaphoric", condition="the water is not available")
    result = RuleBasedRewriter().rewrite(
        "What if the water is not available?", outcome, classification, state
    )
    assert result.standalone_question == (
        "What is the ruling on purification if the water is not available?"
    )
    assert result.used_rule == "anaphora:en"


def test_arabic_conservative_fallback():
    state = _anaphoric_state("ما هي صفة الوضوء الصحيح؟", prev_language="ar")
    classification = _CLASSIFIER.classify("ما هي صفة الوضوء الصحيح؟")
    outcome = _outcome("anaphoric", condition="انقطع الماء")
    result = RuleBasedRewriter().rewrite("ماذا لو انقطع الماء؟", outcome, classification, state)
    assert result.standalone_question == "ما هي صفة الوضوء الصحيح إذا انقطع الماء؟"
    assert result.used_rule == "anaphora:ar_fallback"


def test_ellipsis_anaphoric_prev_stem_pass_through():
    state = _anaphoric_state("Bagaimana tata cara wudhu?")
    classification = _CLASSIFIER.classify("Bagaimana tata cara wudhu?")
    outcome = _outcome("anaphoric", condition=None)
    result = RuleBasedRewriter().rewrite("Artinya?", outcome, classification, state)
    assert result.standalone_question == "Bagaimana tata cara wudhu"
    assert result.used_rule == "anaphora:ellipsis"


def test_pass_through_kinds():
    cl = _CLASSIFIER
    for kind in ("first_turn", "standalone", "context_switch"):
        state = _anaphoric_state("Bagaimana tata cara wudhu?")
        result = RuleBasedRewriter().rewrite(
            "Bagaimana tata cara wudhu?",
            _outcome(kind),
            cl.classify("Bagaimana tata cara wudhu?"),
            state,
        )
        assert result.standalone_question is None
        assert result.used_rule == "pass_through"


def test_evidence_reference_has_no_standalone():
    state = _anaphoric_state("x")
    result = RuleBasedRewriter().rewrite(
        "Hadis yang tadi maksudnya apa?",
        _outcome("evidence_reference"),
        _CLASSIFIER.classify("Hadis yang tadi maksudnya apa?"),
        state,
    )
    assert result.standalone_question is None
    assert result.used_rule == "evidence_reference"


def test_normalize_standalone():
    assert normalize_standalone("Bagaimana hukum air apabila tidak berubah?") == (
        "bagaimana hukum air apabila tidak berubah"
    )
    assert normalize_standalone("What is the ruling on purification if X?") == (
        "what is the ruling on purification if x"
    )
