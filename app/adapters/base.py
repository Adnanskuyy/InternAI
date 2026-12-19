import json
import re
from pathlib import Path
from typing import Iterator, Protocol, Union, runtime_checkable

from app.models.document import NormalizedDocument


class RawSourceError(Exception):
    pass


def load_json(path: Path) -> list:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RawSourceError(f"cannot load {path}: {exc}") from exc
    if not isinstance(data, list):
        raise RawSourceError(f"{path}: root must be a list, got {type(data).__name__}")
    return data


def parse_optional(
    pattern: re.Pattern,
    text: str,
    group: Union[int, tuple[int, ...]] = 1,
) -> str | tuple | None:
    match = pattern.search(text)
    if match is None:
        return None
    if isinstance(group, tuple):
        return tuple(match.group(g) for g in group)
    return match.group(group)


@runtime_checkable
class SourceAdapter(Protocol):
    source_name: str

    def validate_raw(self, path: Path, **expected) -> list[str]: ...

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]: ...
