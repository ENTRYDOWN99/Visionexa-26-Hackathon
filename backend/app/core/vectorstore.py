"""ChromaDB persistent vector store wrapper with cosine distance and mismatch guards.

Design rules:
- ONE collection named ``institutional_docs``.
- Cosine distance configured explicitly at creation via
  ``configuration={"hnsw": {"space": "cosine"}}`` (ChromaDB 1.5.9 defaults to ``l2``).
- Embeddings are always computed externally by ``core/embeddings.py`` and passed
  explicitly; ``embedding_function=None`` is passed so Chroma never loads or
  downloads a built-in embedding model.
- Collection metadata records ``embed_model``, ``embed_dim``, and ``embed_backend``.
  Opening an existing collection whose metadata or distance metric does not match
  current settings raises ``EmbeddingConfigMismatchError`` so the app refuses to start.
- Run exactly ONE API/writer process: Chroma's PersistentClient is not safe across
  multiple processes.

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb
from chromadb.api.models.Collection import Collection

from app.config import COLLECTION_NAME, Settings, get_settings

META_EMBED_MODEL = "embed_model"
META_EMBED_DIM = "embed_dim"
META_EMBED_BACKEND = "embed_backend"
REQUIRED_SPACE = "cosine"


class VectorStoreError(RuntimeError):
    """Base error raised for vector store initialization or operation failures."""


class EmbeddingConfigMismatchError(VectorStoreError):
    """Raised when an existing Chroma collection does not match current settings."""


def _read_distance_space(collection: Collection) -> str | None:
    """Extract the configured HNSW distance space from a Chroma collection."""
    config = getattr(collection, "configuration_json", None) or {}
    hnsw = config.get("hnsw") if isinstance(config, dict) else None
    if isinstance(hnsw, dict):
        space = hnsw.get("space")
        if isinstance(space, str):
            return space.lower()
    # Fallback for collections created with legacy metadata key.
    meta = collection.metadata or {}
    legacy_space = meta.get("hnsw:space")
    if isinstance(legacy_space, str):
        return legacy_space.lower()
    return None


def _validate_collection(collection: Collection, settings: Settings) -> None:
    """Refuse to proceed if collection space or embedding metadata mismatches config."""
    space = _read_distance_space(collection)
    if space != REQUIRED_SPACE:
        raise EmbeddingConfigMismatchError(
            f"Chroma collection '{collection.name}' uses distance space '{space}', "
            f"expected '{REQUIRED_SPACE}'. Delete/rebuild the index to migrate."
        )

    meta: dict[str, Any] = collection.metadata or {}
    expected = {
        META_EMBED_MODEL: settings.embed_model,
        META_EMBED_DIM: settings.embed_dim,
        META_EMBED_BACKEND: settings.embed_backend,
    }
    mismatches: list[str] = []
    for key, exp_val in expected.items():
        actual_val = meta.get(key)
        if actual_val != exp_val:
            mismatches.append(f"{key}: collection={actual_val!r}, config={exp_val!r}")

    if mismatches:
        joined = "; ".join(mismatches)
        raise EmbeddingConfigMismatchError(
            f"Chroma collection '{collection.name}' embedding config mismatch ({joined}). "
            "Refusing to start. Revert .env or run scripts/rebuild_index.py with the new model."
        )


class VectorStore:
    """Thin wrapper around a single persistent cosine ChromaDB collection."""

    def __init__(self, settings: Settings | None = None, path: Path | None = None) -> None:
        self._settings = settings or get_settings()
        self._path = Path(path) if path is not None else self._settings.resolved_chroma_path
        self._path.mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(path=str(self._path))
        self._collection = self._open_or_create_collection()

    def _open_or_create_collection(self) -> Collection:
        existing_names = {
            c.name if hasattr(c, "name") else str(c) for c in self._client.list_collections()
        }
        if COLLECTION_NAME in existing_names:
            collection = self._client.get_collection(
                name=COLLECTION_NAME,
                embedding_function=None,
            )
            _validate_collection(collection, self._settings)
            return collection

        metadata = {
            META_EMBED_MODEL: self._settings.embed_model,
            META_EMBED_DIM: self._settings.embed_dim,
            META_EMBED_BACKEND: self._settings.embed_backend,
        }
        collection = self._client.create_collection(
            name=COLLECTION_NAME,
            configuration={"hnsw": {"space": REQUIRED_SPACE}},
            metadata=metadata,
            embedding_function=None,
        )
        _validate_collection(collection, self._settings)
        return collection

    @property
    def path(self) -> Path:
        """Filesystem path of the persistent Chroma directory."""
        return self._path

    @property
    def collection_name(self) -> str:
        """Name of the single institutional documents collection."""
        return self._collection.name

    @property
    def collection(self) -> Collection:
        """Underlying Chroma collection instance."""
        return self._collection

    @property
    def distance_space(self) -> str | None:
        """Configured HNSW distance space read back from Chroma."""
        return _read_distance_space(self._collection)

    @property
    def metadata(self) -> dict[str, Any]:
        """Collection metadata stored in Chroma."""
        return dict(self._collection.metadata or {})

    def count(self) -> int:
        """Return the number of vectors currently stored in the collection."""
        return int(self._collection.count())

    def check_state_field_coverage(self) -> tuple[bool, int]:
        """Check whether existing vectors include the ``state`` metadata field.

        Returns ``(all_have_state, missing_count)``.
        """
        total = self.count()
        if total == 0:
            return True, 0
        raw = self._collection.get(include=["metadatas"])
        metas = raw.get("metadatas") or []
        missing = sum(1 for m in metas if not (m or {}).get("state"))
        return missing == 0, missing

    def upsert_records(
        self,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        """Upsert precomputed chunk vectors into the collection."""
        if not ids:
            return
        if not (len(ids) == len(documents) == len(embeddings) == len(metadatas)):
            raise VectorStoreError("ids, documents, embeddings, and metadatas must have equal length.")
        for vec in embeddings:
            if len(vec) != self._settings.embed_dim:
                raise EmbeddingConfigMismatchError(
                    f"Embedding dimension mismatch on upsert: expected {self._settings.embed_dim}, "
                    f"got {len(vec)}."
                )
        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def delete_by_ids(self, ids: list[str]) -> None:
        """Delete specific chunk IDs from the collection."""
        if not ids:
            return
        self._collection.delete(ids=ids)

    def delete_by_doc_id(self, doc_id: str, exclude_version: int | None = None) -> int:
        """Delete vectors belonging to ``doc_id`` (optionally keeping ``exclude_version``).

        Returns the number of vectors deleted.
        """
        if exclude_version is None:
            where: dict[str, Any] = {"doc_id": doc_id}
        else:
            where = {"$and": [{"doc_id": doc_id}, {"version": {"$ne": exclude_version}}]}

        existing = self._collection.get(where=where, include=[])
        target_ids = list(existing.get("ids") or [])
        if target_ids:
            self._collection.delete(ids=target_ids)
        return len(target_ids)

    def get_by_doc_id(self, doc_id: str, *, include_embeddings: bool = False) -> list[dict[str, Any]]:
        """Fetch all stored records for a given ``doc_id``."""
        includes = ["documents", "metadatas"]
        if include_embeddings:
            includes.append("embeddings")
        raw = self._collection.get(where={"doc_id": doc_id}, include=includes)
        ids = raw.get("ids") or []
        docs = raw.get("documents") or []
        metas = raw.get("metadatas") or []
        embs = raw.get("embeddings")
        result: list[dict[str, Any]] = []
        for idx, (cid, doc, meta) in enumerate(zip(ids, docs, metas)):
            item: dict[str, Any] = {"chunk_id": cid, "document": doc, "metadata": meta or {}}
            if include_embeddings and embs is not None:
                vec = embs[idx]
                item["embedding"] = [float(x) for x in vec]
            result.append(item)
        return result

    def delete_by_doc_version(self, doc_id: str, version: int) -> int:
        """Delete vectors belonging to one exact ``(doc_id, version)``."""
        where: dict[str, Any] = {"$and": [{"doc_id": doc_id}, {"version": version}]}
        existing = self._collection.get(where=where, include=[])
        target_ids = list(existing.get("ids") or [])
        if target_ids:
            self._collection.delete(ids=target_ids)
        return len(target_ids)

    def update_metadata_fields(self, ids: list[str], updates: dict[str, Any]) -> None:
        """Update selected metadata keys on existing Chroma records while preserving others."""
        if not ids:
            return
        raw = self._collection.get(ids=ids, include=["metadatas"])
        found_ids = list(raw.get("ids") or [])
        found_metas = list(raw.get("metadatas") or [])
        new_metas = []
        for meta in found_metas:
            merged = dict(meta or {})
            merged.update(updates)
            new_metas.append(merged)
        if found_ids:
            self._collection.update(ids=found_ids, metadatas=new_metas)

    def query(
        self,
        query_embedding: list[float],
        n_results: int = 8,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Query the collection by cosine distance and return normalized hit dicts."""
        total = self.count()
        if total == 0 or n_results <= 0:
            return []
        if len(query_embedding) != self._settings.embed_dim:
            raise EmbeddingConfigMismatchError(
                f"Query embedding dimension mismatch: expected {self._settings.embed_dim}, "
                f"got {len(query_embedding)}."
            )

        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": min(n_results, total),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        raw = self._collection.query(**kwargs)
        ids = (raw.get("ids") or [[]])[0]
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        dists = (raw.get("distances") or [[]])[0]
        hits = [
            {
                "chunk_id": cid,
                "document": doc,
                "metadata": meta or {},
                "distance": float(dist),
            }
            for cid, doc, meta, dist in zip(ids, docs, metas, dists)
        ]
        hits.sort(key=lambda item: item["distance"])
        return hits

    def close(self) -> None:
        """Release the Chroma client refcount and stop its system when last user exits."""
        if hasattr(self._client, "close"):
            self._client.close()


def init_vector_store(settings: Settings | None = None, path: Path | None = None) -> VectorStore:
    """Open or create the persistent vector store and validate embedding config."""
    return VectorStore(settings=settings, path=path)
