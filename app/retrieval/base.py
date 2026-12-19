from dataclasses import dataclass, field
from typing import Literal

from app.indexing.indexer import LANGS

QURAN_POOL = 15
HADITH_POOL = 20
KITAB_POOL = 15
ROUTABLE_LANGS = LANGS

HitOrigin = Literal["exact", "dense", "sparse", "fetch"]


@dataclass
class RetrievalHit:
    source_id: str
    score: float
    rank: int
    origin: HitOrigin
    payload: dict = field(default_factory=dict)
