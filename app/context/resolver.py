from __future__ import annotations

import re
from dataclasses import dataclass

from app.context.state import ConversationState
from app.rag.query_analyzer import QueryAnalysis

KIND_FIRST_TURN = "first_turn"
KIND_ANAPHORIC = "anaphoric"
KIND_EVIDENCE_REFERENCE = "evidence_reference"
KIND_CONTEXT_SWITCH = "context_switch"
KIND_STANDALONE = "standalone"

REFERENCE_HADIS = "hadis"
REFERENCE_AYAT = "ayat"
REFERENCE_GENERIC = "generic"

_HADIS_CUES = ("hadis", "hadits", "hadith", "sunnah")
_AYAT_CUES = ("ayat", "ayah", "verse", "quran", "qur'an", "al-qur'an", "surat", "surah")
_DEICTIC = ("tadi", "tersebut", "itu", "barusan", "sebelumnya", "mentioned")
_GENERIC_CUES = ("yang tadi", "yg tadi", "tersebut tadi", "tadi itu")
_ANAPHORIC_ID = (
    "bagaimana kalau",
    "bagaimana jika",
    "kalau begitu",
    "bagaimana dengan",
    "dan jika",
    "kalau",
    "jika",
    "apabila",
    "lalu",
    "kemudian",
)
_ANAPHORIC_EN = ("what if", "and if", "how about", "what about", "if ", "then ")
_ANAPHORIC_AR = ("ماذا لو", "وإذا", "إذا", "ثم", "طيب")
_QUESTION_WORDS = (
    "apa", "bagaimana", "berapa", "siapa", "mengapa", "kenapa",
    "what", "how", "why", "which",
    "ما", "ماذا", "كيف", "لماذا",
)
_DEICTIC_WINDOW = 60
_BOUNDARY_RE = re.compile(r"[?!.,\n]")
_LEADING_STRIP = "\"'«»… \t"


@dataclass(frozen=True)
class ResolutionOutcome:
    is_follow_up: bool
    resolution_kind: str
    reference_type: str | None = None
    resolved_evidence_ids: tuple[str, ...] = ()
    matched_cue: str | None = None


def _has_latin_word(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def _deictic_after(question: str, position: int) -> str | None:
    window = question[position : position + _DEICTIC_WINDOW]
    boundary = _BOUNDARY_RE.search(window)
    if boundary is not None:
        window = window[: boundary.start()]
    for cue in _DEICTIC:
        if _has_latin_word(window, cue):
            return cue
    return None


def _match_evidence_reference(question: str) -> tuple[str | None, str | None]:
    lowered = question.lower()
    for reference_type, cues in (
        (REFERENCE_HADIS, _HADIS_CUES),
        (REFERENCE_AYAT, _AYAT_CUES),
    ):
        for cue in cues:
            match = re.search(rf"\b{re.escape(cue)}\b", lowered)
            if match is None:
                continue
            if _deictic_after(lowered, match.end()) is not None:
                return reference_type, cue
    for cue in _GENERIC_CUES:
        if cue in lowered:
            return REFERENCE_GENERIC, cue
    return None, None


def _match_anaphoric_opener(question: str) -> str | None:
    lowered = question.strip().lower().lstrip(_LEADING_STRIP)
    for cue in _ANAPHORIC_ID + _ANAPHORIC_EN + _ANAPHORIC_AR:
        if lowered.startswith(cue):
            return cue
    return None


def _has_question_word(question: str) -> bool:
    lowered = question.lower()
    return any(
        word in lowered if re.search(r"[\u0600-\u06FF]", word) else _has_latin_word(lowered, word)
        for word in _QUESTION_WORDS
    )


def _is_ellipsis(question: str, classification: QueryAnalysis) -> bool:
    if classification.topic is not None:
        return False
    if len(question.split()) > 4:
        return False
    return _has_question_word(question)


def _filter_ids(evidence_ids: list[str], reference_type: str | None) -> tuple[str, ...]:
    if reference_type == REFERENCE_HADIS:
        prefix = "bukhari:"
    elif reference_type == REFERENCE_AYAT:
        prefix = "quran:"
    else:
        prefix = ""
    return tuple(source_id for source_id in evidence_ids if source_id.startswith(prefix))


class ContextResolver:
    def resolve(
        self,
        question: str,
        state: ConversationState | None,
        classification: QueryAnalysis,
    ) -> ResolutionOutcome:
        if state is None or not state.turns:
            return ResolutionOutcome(False, KIND_FIRST_TURN)

        reference_type, cue = _match_evidence_reference(question)
        if reference_type is not None:
            return ResolutionOutcome(
                is_follow_up=True,
                resolution_kind=KIND_EVIDENCE_REFERENCE,
                reference_type=reference_type,
                resolved_evidence_ids=_filter_ids(state.last_evidence_ids, reference_type),
                matched_cue=cue,
            )

        cue = _match_anaphoric_opener(question)
        if cue is not None:
            return ResolutionOutcome(True, KIND_ANAPHORIC, matched_cue=cue)

        if _is_ellipsis(question, classification):
            return ResolutionOutcome(True, KIND_ANAPHORIC)

        if classification.topic is not None and classification.topic != state.active_topic:
            return ResolutionOutcome(False, KIND_CONTEXT_SWITCH)

        return ResolutionOutcome(False, KIND_STANDALONE)
