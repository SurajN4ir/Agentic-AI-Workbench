"""Optional Qdrant mirror for dense retrieval; SQL remains authoritative."""

from __future__ import annotations

import uuid
from functools import lru_cache
from typing import Any

from app.config import get_settings


class QdrantVectorIndex:
    """Lazy Qdrant client with create-if-absent semantics and stable point IDs."""

    def __init__(self) -> None:
        self._client: Any | None = None
        self._dimension: int | None = None

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            from qdrant_client import QdrantClient
        except ImportError as exc:
            raise RuntimeError(
                "Qdrant is enabled but qdrant-client is missing; install the optional Qdrant integration requirements."
            ) from exc
        settings = get_settings()
        self._client = (
            QdrantClient(path=settings.qdrant_path)
            if settings.qdrant_mode == "local"
            else QdrantClient(url=settings.qdrant_url)
        )
        return self._client

    def ensure_collection(self, dimension: int) -> None:
        if dimension <= 0:
            raise ValueError("Qdrant vector dimension must be positive")
        client = self._get_client()
        from qdrant_client.http import models

        name = get_settings().qdrant_collection
        if client.collection_exists(name):
            info = client.get_collection(name)
            configured = info.config.params.vectors.size
            if configured != dimension:
                raise ValueError(
                    f"Qdrant collection '{name}' has vector size {configured}; embedding model requires {dimension}. "
                    "Choose a new collection name or migrate it explicitly."
                )
        else:
            client.create_collection(
                collection_name=name,
                vectors_config=models.VectorParams(size=dimension, distance=models.Distance.COSINE),
            )
        self._dimension = dimension

    def upsert(self, points: list[tuple[uuid.UUID, list[float], dict[str, Any]]]) -> None:
        if not points:
            return
        self.ensure_collection(len(points[0][1]))
        from qdrant_client.http import models

        client = self._get_client()
        client.upsert(
            collection_name=get_settings().qdrant_collection,
            points=[
                models.PointStruct(id=str(point_id), vector=vector, payload=payload)
                for point_id, vector, payload in points
            ],
            wait=True,
        )

    def search(
        self, vector: list[float], limit: int, collection_id: str | None = None
    ) -> list[tuple[uuid.UUID, float]]:
        self.ensure_collection(len(vector))
        client = self._get_client()
        query_filter = None
        if collection_id:
            from qdrant_client.http import models

            query_filter = models.Filter(
                must=[models.FieldCondition(key="collection_id", match=models.MatchValue(value=collection_id))]
            )
        hits = client.query_points(
            collection_name=get_settings().qdrant_collection,
            query=vector,
            limit=limit,
            with_payload=False,
            query_filter=query_filter,
        ).points
        return [(uuid.UUID(str(point.id)), float(point.score)) for point in hits]

    def delete(self, point_ids: list[uuid.UUID]) -> None:
        if not point_ids:
            return
        client = self._get_client()
        collection_name = get_settings().qdrant_collection
        if not client.collection_exists(collection_name):
            return
        from qdrant_client.http import models

        client.delete(
            collection_name=collection_name,
            points_selector=models.PointIdsList(points=[str(point_id) for point_id in point_ids]),
            wait=True,
        )

    def reassign_collection(self, old_collection_id: str, new_collection_id: str) -> None:
        client = self._get_client()
        collection_name = get_settings().qdrant_collection
        if not client.collection_exists(collection_name):
            return
        from qdrant_client.http import models

        client.set_payload(
            collection_name=collection_name,
            payload={"collection_id": new_collection_id},
            points=models.FilterSelector(
                filter=models.Filter(
                    must=[models.FieldCondition(key="collection_id", match=models.MatchValue(value=old_collection_id))]
                )
            ),
            wait=True,
        )

    def reassign_document(self, point_ids: list[uuid.UUID], collection_id: str) -> None:
        if not point_ids:
            return
        client = self._get_client()
        collection_name = get_settings().qdrant_collection
        if not client.collection_exists(collection_name):
            return
        from qdrant_client.http import models

        client.set_payload(
            collection_name=collection_name,
            payload={"collection_id": collection_id},
            points=models.PointIdsList(points=[str(point_id) for point_id in point_ids]),
            wait=True,
        )


@lru_cache(maxsize=1)
def get_qdrant_index() -> QdrantVectorIndex:
    return QdrantVectorIndex()
