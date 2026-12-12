import json
from dataclasses import dataclass
from pathlib import Path

KITAB_ALIASES: dict[str, list[str]] = {
    "fathul_qarib": ["fathul qarib", "fathul qorib", "qarib", "qorib"],
    "fathul_muin": ["fathul mu'in", "fathul muin", "mu'in", "muin"],
    "fiqih_empat_mazhab": ["fiqih empat mazhab"],
}

KITAB_DISPLAY_NAMES: dict[str, str] = {
    "fathul_qarib": "Fathul Qarib",
    "fathul_muin": "Fathul Mu'in",
    "fiqih_empat_mazhab": "Fiqih Empat Mazhab",
}

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "sources.json"

REFUSAL_TEMPLATE = (
    "Sumber yang dimaksud belum tersedia di basis data saat ini: {names}. "
    "Jawaban tidak dapat diberikan tanpa dalil dari sumber tersebut."
)


@dataclass
class CapabilityDecision:
    refusal: bool
    missing_sources: list[str]
    reason: str | None = None


def _normalize(text: str) -> str:
    return text.lower().replace("\u2019", "'")


class SourceCapabilities:
    def __init__(self, enabled_sources: set[str]) -> None:
        self._enabled = set(enabled_sources)

    @classmethod
    def from_config(cls, path=None) -> "SourceCapabilities":
        config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
        payload = json.loads(config_path.read_text(encoding="utf-8"))
        enabled = {
            source["id"]
            for source in payload.get("sources", [])
            if source.get("enabled") is True
        }
        return cls(enabled)

    def decide(self, question: str) -> CapabilityDecision:
        normalized = _normalize(question)
        mentioned = [
            source_id
            for source_id, aliases in KITAB_ALIASES.items()
            if any(_normalize(alias) in normalized for alias in aliases)
        ]
        available = [s for s in mentioned if s in self._enabled]
        missing = [s for s in mentioned if s not in self._enabled]
        missing_sources = [KITAB_DISPLAY_NAMES[s] for s in missing]
        refusal = bool(mentioned) and not available
        reason = REFUSAL_TEMPLATE.format(names=", ".join(missing_sources)) if refusal else None
        return CapabilityDecision(refusal=refusal, missing_sources=missing_sources, reason=reason)
