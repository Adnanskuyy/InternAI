from pathlib import Path

from qdrant_client import QdrantClient, models

from scripts.migrate_collection import migrate_collection

ROOT = Path(__file__).resolve().parents[1]


class _FakeSparseEncoder:
    def encode_documents(self, texts, *, batch_size=64):
        return [models.SparseVector(indices=[1, 2], values=[1.0, 0.5]) for _ in texts]


def _qdrant_or_skip():
    import pytest

    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_migrate_old_collection_to_named_vectors():
    client = _qdrant_or_skip()
    collection = "test-migration"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config=models.VectorParams(size=8, distance=models.Distance.COSINE),
    )
    try:
        payloads = [
            {"source_id": "quran:1:1", "search_text": "text one"},
            {"source_id": "quran:1:2", "search_text": "text two"},
        ]
        client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(id=i, vector=[float(i)] * 8, payload=p)
                for i, p in enumerate(payloads)
            ],
        )
        result = migrate_collection(client, collection=collection, sparse_encoder=_FakeSparseEncoder(), vector_size=8)
        assert result == {"total": 2, "dense": True, "sparse": True}
        params = client.get_collection(collection).config.params
        assert isinstance(params.vectors, dict) and "dense" in params.vectors
        assert params.sparse_vectors is not None and "sparse" in params.sparse_vectors
        fetched = client.retrieve(collection, ids=[0], with_vectors=True, with_payload=True)[0]
        assert fetched.vector["dense"] == [0.0] * 8
        assert fetched.vector["sparse"].indices == [1, 2]
        assert fetched.payload["search_text"] == "text one"
    finally:
        client.delete_collection(collection)


def test_migrate_refuses_named_vector_collection_without_force():
    client = _qdrant_or_skip()
    collection = "test-migration-named"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config={"dense": models.VectorParams(size=8, distance=models.Distance.COSINE)},
        sparse_vectors_config={"sparse": models.SparseVectorParams()},
    )
    try:
        import pytest

        with pytest.raises(RuntimeError, match="already has named vectors"):
            migrate_collection(client, collection=collection, sparse_encoder=_FakeSparseEncoder(), vector_size=8)
    finally:
        client.delete_collection(collection)
