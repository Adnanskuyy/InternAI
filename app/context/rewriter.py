from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from app.context.resolver import KIND_ANAPHORIC, ResolutionOutcome
from app.context.state import ConversationState

_CONDITIONAL_MARKERS = ("kalau", "jika", "apabila", "if")
_TRAILING = "؟?!.,:; \t"


@dataclass(frozen=True)
class RewriteResult:
    standalone_question: str | None
    used_rule: str | None
    confidence: float


class Rewriter(Protocol):
    def rewrite(
        self,
        question: str,
        resolution: ResolutionOutcome,
        state: ConversationState | None,
        language: str,
    ) -> RewriteResult: ...


def _strip_trailing(text: str) -> str:
    return text.strip().rstrip(_TRAILING).strip()


def _prev_stem(previous: str) -> str:
    stem = _strip_trailing(previous)
    lowered = stem.lower()
    cut = len(stem)
    for marker in _CONDITIONAL_MARKERS:
        match = re.search(rf"\b{re.escape(marker)}\b", lowered)
        if match is not None:
            cut = min(cut, match.start())
    return _strip_trailing(stem[:cut])


def _strip_opener(question: str, cue: str | None) -> str:
    text = question.strip()
    if cue and text.lower().startswith(cue):
        text = text[len(cue) :]
    return _strip_trailing(text)


def normalize_standalone(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower()).rstrip("؟?!.").strip()


class RuleBasedRewriter:
    def rewrite(
        self,
        question: str,
        resolution: ResolutionOutcome,
        state: ConversationState | None,
        language: str,
    ) -> RewriteResult:
        if resolution.resolution_kind != KIND_ANAPHORIC:
            return RewriteResult(None, None, 1.0)
        if state is None or not state.turns:
            return RewriteResult(None, None, 0.0)
        condition = _strip_opener(question, resolution.matched_cue)
        stem = _prev_stem(state.turns[-1].question)
        if not condition or not stem:
            return RewriteResult(None, None, 0.0)
        if language == "en":
            template, rule = "{stem} if {condition}?", "en_if_condition"
        elif language == "ar":
            template, rule = "{stem} إذا {condition}؟", "ar_iza_condition"
        elif language == "id":
            template, rule = "{stem} apabila {condition}?", "id_apabila_condition"
        else:
            return RewriteResult(None, None, 0.0)
        return RewriteResult(template.format(stem=stem, condition=condition), rule, 1.0)
