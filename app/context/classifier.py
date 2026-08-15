import re

from pydantic import BaseModel

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

_ID_STOPWORDS = (
    "apa", "apakah", "bagaimana", "hukum", "kalau", "tidak", "yang",
    "berapa", "siapa", "kapan", "mengapa", "dengan", "tata", "cara",
    "dan", "atau", "itu", "dari",
)
_EN_STOPWORDS = (
    "what", "how", "why", "when", "who", "if", "the", "about", "is",
    "does", "ruling", "please", "and", "or", "mean", "that", "of",
)

TOPICS: dict[str, dict[str, str]] = {
    "thaharah": {
        "id": "terkena najis|air kena najis|air sedikit|berwudhu|wudhu|tayamum|najis|hadas|bersuci|air",
        "en": "purification|purity|ablution|impurity|wudu",
        "ar": "طهارة|وضوء|نجس|نجاسة|تيمم",
    },
    "shalat": {
        "id": "tata cara shalat|meninggalkan shalat|rakaat|shalat|sholat|salat|sujud",
        "en": "prayer|salat|salah|praying|prayers",
        "ar": "صلاة|ركعة|سجود",
    },
    "puasa": {
        "id": "membatalkan puasa|berbuka|sahur|ramadhan|puasa",
        "en": "fasting|fast|ramadan",
        "ar": "صيام|صوم|رمضان",
    },
    "zakat": {
        "id": "zakat fitrah|menerima zakat|berhak menerima|menerimanya|nisab|zakat",
        "en": "zakat|almsgiving|charity",
        "ar": "زكاة",
    },
    "haji": {
        "id": "rukun-rukun haji|ibadah haji|umrah|ihram|haji",
        "en": "hajj|pilgrimage|umrah",
        "ar": "حج|عمرة",
    },
    "tauhid": {
        "id": "berbuat syirik|bertaubat|taubat|syirik|tauhid|iman|akidah",
        "en": "tawhid|monotheism|shirk|faith|repent",
        "ar": "توحيد|شرك|إيمان|توبة",
    },
    "muamalah": {
        "id": "jual beli|perdagangan|hutang|riba|muamalah",
        "en": "riba|usury|trade|transaction",
        "ar": "ربا|بيع",
    },
    "adab": {
        "id": "berbakti kepada|kedua orang tua|orang tua|akhlak|adab|doa",
        "en": "manners|parents|ethics|supplication|dua",
        "ar": "أدب|دعاء|والدين",
    },
}

SUBTOPICS: dict[str, dict[str, str]] = {
    "thaharah": {
        "water_impurity": "terkena najis|air kena najis|air sedikit|najis",
        "wudhu": "berwudhu|wudhu",
        "tayamum": "tayamum",
    },
    "shalat": {
        "tata_cara_shalat": "tata cara shalat",
        "meninggalkan_shalat": "meninggalkan shalat",
    },
    "puasa": {"pembatal_puasa": "membatalkan puasa"},
    "zakat": {
        "mustahik_zakat": "menerima zakat|berhak menerima|menerimanya",
        "zakat_fitrah": "fitrah",
    },
    "haji": {
        "rukun_haji": "rukun",
        "wajib_haji": "wajib",
    },
    "tauhid": {
        "syirik": "syirik",
        "taubat": "bertaubat|taubat",
    },
    "muamalah": {"riba": "riba"},
    "adab": {"birrul_walidain": "berbakti kepada|kedua orang tua|orang tua"},
}

TOPIC_EN_LABELS = {
    "thaharah": "purification",
    "shalat": "prayer",
    "puasa": "fasting",
    "zakat": "zakat",
    "haji": "hajj",
    "tauhid": "tawhid",
    "muamalah": "riba and trade",
    "adab": "manners",
}

_QURAN_CUES = "ayat|al-qur'an|alquran|quran|q.s|surat|surah|verse|آية|قرآن"
_HADITH_CUES = "hadis|hadits|hadith|h.r|bukhari|muslim|حديث|سنة"
_EVIDENCE_LOOKUP_CUES = (
    "hadis yang tadi|hadits yang tadi|ayat yang tadi|hadis tadi|ayat tadi|"
    "the hadith you mentioned|الحديث السابق|الآية السابقة"
)


def _contains(question: str, alternatives: str) -> bool:
    for alt in alternatives.split("|"):
        if _ARABIC_RE.search(alt):
            if alt in question:
                return True
        elif re.search(rf"(?:^|\W){re.escape(alt)}(?:$|\W)", question, re.IGNORECASE):
            return True
    return False


class Classification(BaseModel):
    intent: str
    topic: str | None
    subtopic: str | None
    issue: str | None
    source_preference: str


class LexiconClassifier:
    def detect_language(self, question: str) -> str:
        if _ARABIC_RE.search(question):
            return "ar"
        tokens = [t for t in re.split(r"\W+", question.lower()) if t]
        id_hits = sum(1 for t in tokens if t in _ID_STOPWORDS)
        en_hits = sum(1 for t in tokens if t in _EN_STOPWORDS)
        return "en" if en_hits > id_hits else "id"

    def _match_topic(self, question: str) -> tuple[str | None, str | None]:
        for topic, keywords in TOPICS.items():
            if (
                _contains(question, keywords["id"])
                or _contains(question, keywords["en"])
                or _contains(question, keywords["ar"])
            ):
                subtopic = None
                for name, sub_keywords in SUBTOPICS.get(topic, {}).items():
                    if _contains(question, sub_keywords):
                        subtopic = name
                        break
                return topic, subtopic
        return None, None

    def _source_preference(self, question: str) -> str:
        if _contains(question, _QURAN_CUES):
            return "quran"
        if _contains(question, _HADITH_CUES):
            return "hadith"
        return "any"

    def _intent(self, question: str, topic: str | None, previous_topic: str | None) -> str:
        if _contains(question, _EVIDENCE_LOOKUP_CUES):
            return "evidence_lookup"
        if previous_topic is not None and topic is not None and topic != previous_topic:
            return "context_switch"
        if topic is not None:
            return "fiqh_question"
        return "general_question"

    def classify(
        self,
        question: str,
        *,
        language: str | None = None,
        previous_topic: str | None = None,
    ) -> Classification:
        topic, subtopic = self._match_topic(question)
        return Classification(
            intent=self._intent(question, topic, previous_topic),
            topic=topic,
            subtopic=subtopic,
            issue=subtopic or topic,
            source_preference=self._source_preference(question),
        )
