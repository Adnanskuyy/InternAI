import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from qdrant_client import QdrantClient, models

from app.adapters.factory import get_adapter
from app.indexing.embedding import passage_prefix
from app.indexing.normalizer import build_payload
from app.models.document import NormalizedDocument

_QURAN_ID_RE = re.compile(r"^quran:(\d+):(\d+)$")
_BUKHARI_ID_RE = re.compile(r"^bukhari:book-(\d+):row-(\d+)$")


def make_point_id(source_key: str, source_id: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"{source_key}:{source_id}")


def make_raw_locator(doc: NormalizedDocument, *, file: str) -> dict:
    m = _QURAN_ID_RE.match(doc.source_id)
    if m:
        return {"file": file, "surah_id": int(m.group(1)), "verse_id": int(m.group(2))}
    m = _BUKHARI_ID_RE.match(doc.source_id)
    if m:
        return {"file": file, "row_no": int(m.group(2))}
    raise ValueError(f"cannot build raw_locator for {doc.source_id!r}")


@dataclass
class IndexStats:
    counts: dict[str, int] = field(default_factory=dict)
    total: int = 0


class Indexer:
    def __init__(self, client, *, collection: str, vector_size: int, distance: str = "Cosine"):
        self.client = client
        self.collection = collection
        self.vector_size = vector_size
        self.distance = distance

    def ensure_collection(self, *, rebuild: bool = False) -> None:
        exists = self.client.collection_exists(self.collection)
        if exists and not rebuild:
            return
        if exists:
            self.client.delete_collection(self.collection)
        distance = getattr(models.Distance, self.distance.upper(), models.Distance.COSINE)
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config={
                "dense": models.VectorParams(size=self.vector_size, distance=distance),
            },
            sparse_vectors_config={"sparse": models.SparseVectorParams()},
        )
        for fname in ("source_type", "source_key", "source_id", "reference", "metadata.primary_reference"):
            try:
                self.client.create_payload_index(
                    collection_name=self.collection,
                    field_name=fname,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            except ValueError:
                pass

    def count(self) -> int:
        return self.client.count(self.collection, exact=True).count

    def build(self, sources, embedder, *, sparse_encoder=None, rebuild=False, batch_size=32, progress=None) -> IndexStats:
        self.ensure_collection(rebuild=rebuild)
        stats = IndexStats()
        for entry in sources:
            source_key = entry["id"]
            paths = self._resolve_paths(Path(entry.get("path", "")), entry.get("path_glob"))
            errors = self._validate(paths, entry)
            if errors:
                raise RuntimeError(f"{source_key}: validation failed:\n" + "\n".join(errors))
            chunk: list[tuple] = []
            done = 0
            for doc in self._iter_all(paths, entry):
                chunk.append((doc, self._file_for(doc, entry, paths)))
                if len(chunk) >= batch_size:
                    self._upsert_chunk(chunk, source_key, embedder, sparse_encoder, batch_size)
                    done += len(chunk)
                    chunk = []
                    if progress:
                        progress(source_key, done, done)
            if chunk:
                self._upsert_chunk(chunk, source_key, embedder, sparse_encoder, batch_size)
                done += len(chunk)
                if progress:
                    progress(source_key, done, done)
            stats.counts[source_key] = done
        stats.total = self.count()
        return stats

    def _upsert_chunk(self, chunk, source_key, embedder, sparse_encoder, batch_size) -> None:
        docs = [doc for doc, _ in chunk]
        dense = embedder.encode([passage_prefix(d.search_text) for d in docs], batch_size=batch_size)
        sparse = sparse_encoder.encode_documents([d.search_text for d in docs], batch_size=batch_size) if sparse_encoder else None
        points = []
        for i, (doc, file) in enumerate(chunk):
            vector = {"dense": dense[i]}
            if sparse is not None:
                vector["sparse"] = sparse[i]
            payload = build_payload(doc, source_key, make_raw_locator(doc, file=file))
            points.append(models.PointStruct(id=make_point_id(source_key, doc.source_id), vector=vector, payload=payload))
        self.client.upsert(collection_name=self.collection, points=points)

    def _resolve_paths(self, path: Path, path_glob: str | None) -> list[Path]:
        if path_glob:
            return sorted(Path("source_truth").glob(path_glob))
        return [Path("source_truth") / path]

    def _validate(self, paths, entry) -> list[str]:
        adapter = get_adapter(entry, book_file_no=0)
        errors = []
        for p in paths:
            errors.extend(adapter.validate_raw(p))
        return errors

    def _iter_all(self, paths, entry) -> Iterator[NormalizedDocument]:
        for p in paths:
            m = re.search(r"bukhari_(\d+)\.json$", p.name)
            book_file_no = int(m.group(1)) if m else 0
            adapter = get_adapter(entry, book_file_no=book_file_no)
            yield from adapter.iter_documents(p)

    def _file_for(self, doc, entry, paths) -> str:
        if doc.source_type == "hadith":
            return f"bukhari_{doc.metadata['book_file_no']}.json"
        return paths[0].name
