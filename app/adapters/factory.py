from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

_ADAPTERS = {"QuranAdapter": QuranAdapter, "BukhariAdapter": BukhariAdapter}


def get_adapter(entry: dict, book_file_no: int = 0):
    name = entry["adapter"]
    if name not in _ADAPTERS:
        raise ValueError(f"unknown adapter: {name}")
    if name == "QuranAdapter":
        return QuranAdapter(language=entry.get("language", "id"))
    if name == "BukhariAdapter":
        return BukhariAdapter(book_file_no=book_file_no)
    raise ValueError(f"unsupported adapter: {name}")
