import re

ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

ID_STOPWORDS = {
    "yang", "apa", "apakah", "bagaimana", "siapa", "berapa", "adalah", "itu",
    "dan", "dengan", "dalam", "untuk", "tidak", "saja", "cara", "hukum",
}
EN_STOPWORDS = {
    "what", "how", "who", "when", "why", "which", "is", "are", "the", "of",
    "to", "in", "on", "for", "and", "does", "do", "a", "an", "should",
}

DEFAULT_LANG = "id"


def detect_language(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError(f"query must be a string, got {type(text).__name__}")
    if ARABIC_RE.search(text):
        return "ar"
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    id_score = sum(1 for t in tokens if t in ID_STOPWORDS)
    en_score = sum(1 for t in tokens if t in EN_STOPWORDS)
    if id_score > en_score:
        return "id"
    if en_score > id_score:
        return "en"
    return DEFAULT_LANG
