from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
