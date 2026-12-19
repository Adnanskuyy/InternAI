from typing import Literal, Optional

from pydantic import BaseModel


class NormalizedDocument(BaseModel):
    source_id: str
    source_type: Literal["quran", "hadith", "kitab"]
    source_name: str
    reference: str
    arabic: str
    indonesian: Optional[str] = None
    english: Optional[str] = None
    search_text: Optional[str] = None
    raw_locator: dict
    metadata: dict
