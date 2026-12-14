from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path


def main() -> None:
    root = Path("eval/phase-master-2026-12-08/qdrant-runtime-store").resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["QDRANT_ENABLED"] = "true"
    os.environ["QDRANT_MODE"] = "local"
    os.environ["QDRANT_PATH"] = str(root)
    run_id = uuid.uuid4().hex[:10]
    os.environ["QDRANT_COLLECTION"] = f"synthetic_validation_{run_id}"
    from app.config import get_settings
    from app.knowledge.qdrant_index import QdrantVectorIndex

    get_settings.cache_clear()

    idx = QdrantVectorIndex()
    p1, p2 = uuid.uuid4(), uuid.uuid4()
    idx.upsert(
        [
            (
                p1,
                [1.0, 0.0, 0.0],
                {"collection_id": "synthetic-a", "document_id": "synthetic-doc", "label": "original"},
            ),
            (p2, [0.0, 1.0, 0.0], {"collection_id": "synthetic-b", "document_id": "other-doc", "label": "other"}),
        ]
    )
    hits = idx.search([1.0, 0.0, 0.0], limit=5, collection_id="synthetic-a")
    assert hits and hits[0][0] == p1, hits
    assert all(pid != p2 for pid, _ in hits), hits
    idx.upsert(
        [(p1, [0.0, 0.0, 1.0], {"collection_id": "synthetic-a", "document_id": "synthetic-doc", "label": "updated"})]
    )
    updated = idx.search([0.0, 0.0, 1.0], limit=5, collection_id="synthetic-a")
    assert updated and updated[0][0] == p1, updated
    idx._client.close()
    reopened = QdrantVectorIndex()
    persisted = reopened.search([0.0, 0.0, 1.0], limit=5, collection_id="synthetic-a")
    assert persisted and persisted[0][0] == p1, persisted
    reopened.delete([p1, p2])
    after_delete = reopened.search([0.0, 0.0, 1.0], limit=5, collection_id="synthetic-a")
    assert not after_delete, after_delete
    record = {
        "path": str(root),
        "collection": os.environ["QDRANT_COLLECTION"],
        "insert_and_search": True,
        "metadata_filter": True,
        "upsert_update": True,
        "persist_after_reopen": True,
        "delete": True,
        "synthetic_point_ids": [str(p1), str(p2)],
    }
    (Path("eval/phase-master-2026-12-08") / "qdrant-runtime-result.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8"
    )
    sys.stdout.write(json.dumps(record, indent=2) + "\n")
    reopened._client.close()


if __name__ == "__main__":
    main()
