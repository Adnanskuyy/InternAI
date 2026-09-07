import json
from dataclasses import dataclass, field
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.indexed_book import IndexedBookAdapter
from app.adapters.quran import QuranAdapter

ADAPTER_CLASSES = {
    "QuranAdapter": QuranAdapter,
    "BukhariAdapter": BukhariAdapter,
    "IndexedBookAdapter": IndexedBookAdapter,
}


@dataclass
class ResolvedSource:
    source_id: str
    adapter: object
    path: Path
    expected: dict = field(default_factory=dict)


def load_registry(config_path: Path, root: Path) -> list[ResolvedSource]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    resolved: list[ResolvedSource] = []
    for source in config["sources"]:
        if not source.get("enabled", False):
            continue
        adapter_cls = ADAPTER_CLASSES[source["adapter"]]
        if "path" in source:
            path = root / source["path"]
            adapter = adapter_cls(language=source["language"])
        else:
            glob = source["path_glob"]
            path = (root / glob).parent
            adapter = adapter_cls()
        resolved.append(
            ResolvedSource(
                source_id=source["id"],
                adapter=adapter,
                path=path,
                expected=source.get("expected", {}),
            )
        )
    return resolved
