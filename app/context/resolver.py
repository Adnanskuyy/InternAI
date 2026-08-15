import re

from pydantic import BaseModel, Field

from app.context.classifier import Classification
from app.context.state import ConversationState

_HADITH_WORDS = ("hadis", "hadits", "hadith", "حديث", "سنة")
_AYAT_WORDS = ("ayat", "verse", "آية", "سورة", "surat", "surah", "quran", "q.s")
_BACK_WORDS = (
    "tadi", "tersebut", "itu", "sebelumnya", "barusan",
    "earlier", "before", "above", "previous", "mentioned", "quoted",
    "السابق", "السابقة", "المذكور",
)

_ANAPHORIC_CUES = (
    "bagaimana kalau", "kalau begitu", "bagaimana dengan",
    "what if", "what about", "how about",
    "dan jika", "kalau", "lalu", "kemudian", "jika", "apabila",
    "and if", "if", "then",
    "ماذا لو", "كيف لو", "فماذا", "ولو", "ثم",
)

_QUESTION_WORDS = {
    "apa", "apakah", "bagaimana", "mengapa", "kenapa", "siapa", "kapan",
    "berapa", "dimana", "mana",
    "what", "how", "why", "who", "when", "where", "which",
    "ما", "كيف", "لماذا", "من", "متى", "أين", "هل",
}

_PREFIX_BY_SOURCE_TYPE = {"hadis": "bukhari:", "ayat": "quran:", "generic": None}


def _contains(question: str, word: str) -> bool:
    if re.search(r"[\u0600-\u06FF]", word):
        return word in question
    return re.search(rf"(?:^|\W){re.escape(word)}(?:$|\W)", question, re.IGNORECASE) is not None


class EvidenceReference(BaseModel):
    source_type: str
    cue_text: str


class ResolutionOutcome(BaseModel):
    is_follow_up: bool
    evidence_reference: EvidenceReference | None = None
    resolution_kind: str
    resolved_evidence_ids: list[str] = Field(default_factory=list)
    condition: str | None = None


class ContextResolver:
    def resolve(
        self,
        question: str,
        state: ConversationState,
        *,
        classification: Classification | None = None,
    ) -> ResolutionOutcome:
        if not state.turns:
            return ResolutionOutcome(is_follow_up=False, resolution_kind="first_turn")
        ref = self._evidence_reference(question)
        if ref is not None and state.last_evidence_ids:
            prefix = _PREFIX_BY_SOURCE_TYPE[ref.source_type]
            ids = [i for i in state.last_evidence_ids if prefix is None or i.startswith(prefix)]
            return ResolutionOutcome(
                is_follow_up=True,
                evidence_reference=ref,
                resolution_kind="evidence_reference",
                resolved_evidence_ids=ids,
            )
        condition = self._anaphoric_condition(question)
        if condition is not None:
            return ResolutionOutcome(
                is_follow_up=True, resolution_kind="anaphoric", condition=condition
            )
        if self._is_ellipsis(question, classification):
            return ResolutionOutcome(is_follow_up=True, resolution_kind="anaphoric")
        if classification is not None and classification.intent == "context_switch":
            return ResolutionOutcome(is_follow_up=False, resolution_kind="context_switch")
        return ResolutionOutcome(is_follow_up=False, resolution_kind="standalone")

    def _evidence_reference(self, question: str) -> EvidenceReference | None:
        q = question.lower()
        source_type = None
        for word in _HADITH_WORDS:
            if _contains(q, word):
                source_type = "hadis"
                break
        if source_type is None:
            for word in _AYAT_WORDS:
                if _contains(q, word):
                    source_type = "ayat"
                    break
        if source_type is None:
            return None
        for word in _BACK_WORDS:
            if _contains(q, word):
                return EvidenceReference(source_type=source_type, cue_text=word)
        return None

    def _anaphoric_condition(self, question: str) -> str | None:
        q = question.strip()
        for cue in _ANAPHORIC_CUES:
            pattern = rf"^{re.escape(cue)}\b" if cue.isascii() else rf"^{re.escape(cue)}"
            m = re.match(pattern, q, re.IGNORECASE)
            if m:
                rest = q[m.end():].strip().rstrip("?!.؟ ")
                return rest or None
        return None

    def _is_ellipsis(self, question: str, classification: Classification | None) -> bool:
        tokens = [t for t in re.split(r"\W+", question.lower().strip("? !.؟")) if t]
        if len(tokens) > 4:
            return False
        if any(t in _QUESTION_WORDS for t in tokens):
            return False
        return classification is None or classification.topic is None
