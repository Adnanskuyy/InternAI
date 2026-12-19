import os

import pytest
from qdrant_client.local.local_collection import LocalCollection
from qdrant_client.local.qdrant_local import QdrantLocal
from qdrant_client.models import PayloadIndexInfo, PayloadSchemaType


# Test-only shim: qdrant-client local mode no-ops create_payload_index and hardcodes
# payload_schema={}, so this shim tracks requested payload indexes so the indexer's schema
# assertion runs serverless. Production/remote clients are unaffected; this depends on
# qdrant-client internals — revisit on version bumps.


def _track_payload_index(self, collection_name, field_name, field_schema=None, field_type=None, **kwargs):
    schema = field_schema if field_schema is not None else field_type
    if isinstance(schema, dict):
        schema = schema.get("type", PayloadSchemaType.KEYWORD)
    collection = self._get_collection(collection_name)
    if not hasattr(collection, "_payload_indexes"):
        collection._payload_indexes = {}
    collection._payload_indexes[field_name] = PayloadIndexInfo(data_type=schema, points=0)
    return self._default_update_result()


_original_info = LocalCollection.info


def _info_with_payload_schema(self):
    info = _original_info(self)
    indexes = getattr(self, "_payload_indexes", None)
    if indexes:
        info.payload_schema = dict(indexes)
    return info


QdrantLocal.create_payload_index = _track_payload_index
LocalCollection.info = _info_with_payload_schema


def pytest_collection_modifyitems(config, items):
    if os.getenv("RUN_SLOW") == "1":
        return
    skip_slow = pytest.mark.skip(reason="slow test: set RUN_SLOW=1 to run")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)
