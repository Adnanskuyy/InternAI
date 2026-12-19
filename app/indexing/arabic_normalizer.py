"""Arabic-aware text normalization (Week 4.2, spec §Design-2).

light(): for dense vectors of Arabic text and Arabic queries — strips harakat,
Quranic marks, tatweel, and unifies alef/teh-marbuta/alef-maqsura variants.
full(): for the BM25/sparse path — light() plus Arabic stopword token removal.
"""
import re
import unicodedata

# Harakat + variants ranges per spec: U+064B-065F (includes shadda),
# Quranic marks U+0610-061A and U+06D6-06ED, superscript alef U+0670, tatweel U+0640.
AR_DIACRITICS_PATTERN = re.compile(
    "[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]"
)

_ALEF = {"\u0623", "\u0625", "\u0622", "\u0671"}     # أ إ آ ٱ
_YEH_HAMZA = "\u0626"                                # ئ
_WAW_HAMZA = "\u0624"                                # ؤ
_TEH_MARBUTA = "\u0629"                              # ة
_ALEF_MAQSURA = "\u0649"                             # ى

_AR_STOPWORDS = {
    "\u0645\u0627",                                  # ما
    "\u0641\u064A",                                  # في
    "\u0645\u0646",                                  # من
    "\u0639\u0644\u0649",                            # على
    "\u0639\u0646",                                  # عن
    "\u0627\u0644\u0649",                            # الى (also matches إلى post-light)
    "\u0625\u0644\u0649",                            # إلى (pre-light form; kept per spec list)
    "\u0647\u0648",                                  # هو
    "\u0647\u0644",                                  # هل
}


def _unify_char(ch: str) -> str:
    if ch in _ALEF:
        return "\u0627"      # ا
    if ch == _ALEF_MAQSURA:
        return "\u064A"      # ى → ي
    if ch == _TEH_MARBUTA:
        return "\u0647"      # ة → ه
    if ch == _WAW_HAMZA:
        return "\u0648"      # ؤ → و
    if ch == _YEH_HAMZA:
        return "\u064A"      # ئ → ي
    return ch


def light(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = AR_DIACRITICS_PATTERN.sub("", text)
    text = "".join(_unify_char(ch) for ch in text)
    return " ".join(text.split())


def full(text: str) -> str:
    text = light(text)
    return " ".join(t for t in text.split() if t not in _AR_STOPWORDS)
