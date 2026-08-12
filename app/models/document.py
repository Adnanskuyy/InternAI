from pydantic import BaseModel, Field


class NormalizedDocument(BaseModel):
    source_id: str
    source_type: str  # quran | hadith | kitab
    source_name: str
    reference: str
    arabic: str
    indonesian: str | None = None
    english: str | None = None
    search_text: str
    metadata: dict = Field(default_factory=dict)
