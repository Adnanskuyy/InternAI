import re
from typing import Protocol

from pydantic import BaseModel

from app.context.classifier import TOPIC_EN_LABELS, Classification
from app.context.resolver import ResolutionOutcome
from app.context.state import ConversationState

_CONDITIONAL_MARKERS = re.compile(r"\b(kalau|jika|apabila|when|if)\b", re.IGNORECASE)


def normalize_standalone(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()


class RewriteResult(BaseModel):
    standalone_question: str | None = None
    used_rule: str | None = None
    confidence: float = 1.0


class Rewriter(Protocol):
    def rewrite(
        self,
        question: str,
        outcome: ResolutionOutcome,
        classification: Classification,
        state: ConversationState,
    ) -> RewriteResult: ...


class RuleBasedRewriter:
    def rewrite(
        self,
        question: str,
        outcome: ResolutionOutcome,
        classification: Classification,
        state: ConversationState,
    ) -> RewriteResult:
        if outcome.resolution_kind == "anaphoric":
            return self._rewrite_anaphoric(question, outcome, classification, state)
        if outcome.resolution_kind == "evidence_reference":
            return RewriteResult(standalone_question=None, used_rule="evidence_reference")
        return RewriteResult(standalone_question=None, used_rule="pass_through")

    def _prev_stem(self, prev_question: str) -> str:
        text = prev_question.strip().rstrip("? !.؟")
        m = _CONDITIONAL_MARKERS.search(text)
        if m:
            return text[: m.start()].strip()
        return text

    def _rewrite_anaphoric(
        self,
        question: str,
        outcome: ResolutionOutcome,
        classification: Classification,
        state: ConversationState,
    ) -> RewriteResult:
        prev = state.turns[-1]
        if outcome.condition is None:
            if prev.language == "id":
                base = self._prev_stem(prev.raw_question)
            else:
                base = prev.raw_question.strip().rstrip("؟?!. ")
            return RewriteResult(
                standalone_question=base,
                used_rule="anaphora:ellipsis",
            )
        condition = outcome.condition.strip().rstrip("? !.؟")
        if prev.language == "en":
            topic = classification.topic or state.active_topic
            topic_label = TOPIC_EN_LABELS.get(topic or "", "this matter")
            return RewriteResult(
                standalone_question=f"What is the ruling on {topic_label} if {condition}?",
                used_rule="anaphora:en",
            )
        if prev.language == "ar":
            base = prev.raw_question.strip().rstrip("؟?!. ")
            return RewriteResult(
                standalone_question=f"{base} إذا {condition}؟",
                used_rule="anaphora:ar_fallback",
            )
        stem = self._prev_stem(prev.raw_question)
        return RewriteResult(
            standalone_question=f"{stem} apabila {condition}?",
            used_rule="anaphora:id",
        )
