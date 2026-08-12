import json
from pathlib import Path


def _load(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["sources"]


def load_sources(path: Path) -> list[dict]:
    return _load(path)


def enabled_sources(path: Path) -> list[dict]:
    return [s for s in _load(path) if s.get("enabled")]
