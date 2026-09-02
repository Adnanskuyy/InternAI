from dataclasses import dataclass, field

QURAN_POOL = 15
HADITH_POOL = 20
ROUTABLE_LANGS = ("ar", "id", "en")


@dataclass
class RetrievalHit:
    source_id: str
    score: float
    rank: int
    origin: str  # "exact" | "dense" | "sparse"
    payload: dict = field(default_factory=dict)
