from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

from app.models.document import NormalizedDocument


class SourceAdapter(Protocol):
    source_name: str

    def validate_raw(self, path: Path) -> list[str]: ...

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]: ...
