"""Embedding backend interface and lazy-loaded implementations.

All embedding model calls live in this module behind the ``Embedder`` protocol so
backends can be swapped via configuration (``EMBED_BACKEND``, ``EMBED_MODEL``,
``EMBED_DIM``, ``EMBED_BATCH_SIZE``).

Models are NEVER loaded at import time.
Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from app.config import Settings, get_settings


class EmbeddingBackendError(RuntimeError):
    """Raised when an embedding backend cannot be loaded or invoked."""


@runtime_checkable
class Embedder(Protocol):
    """Protocol implemented by all embedding backends."""

    @property
    def backend_name(self) -> str:
        """Identifier stored in Chroma collection metadata."""
        ...

    @property
    def model_name(self) -> str:
        """Model name stored in Chroma collection metadata."""
        ...

    @property
    def dimension(self) -> int:
        """Expected embedding vector dimension."""
        ...

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of documents/passages into normalized float vectors."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Embed a single user query into a float vector (no query instruction)."""
        ...


class SentenceTransformersEmbedder:
    """CPU-only lazy-loading SentenceTransformers embedder (default: BAAI/bge-m3).

    Full model execution is wired and benchmarked in Milestone 2; the class never
    imports ``sentence_transformers`` until the first embedding call.
    """

    def __init__(
        self,
        model_name: str,
        dimension: int,
        batch_size: int = 8,
        query_prefix: str = "",
        passage_prefix: str = "",
    ) -> None:
        self._model_name = model_name
        self._dimension = dimension
        self._batch_size = max(1, batch_size)
        self._query_prefix = query_prefix
        self._passage_prefix = passage_prefix
        self._model = None

    @property
    def backend_name(self) -> str:
        return "sentence_transformers"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _load(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise EmbeddingBackendError(
                    "sentence-transformers is not installed. Install it in Milestone 2 "
                    "to compute embeddings offline with EMBED_BACKEND=sentence_transformers."
                ) from exc
            self._model = SentenceTransformer(self._model_name, device="cpu")
        return self._model

    def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(
            list(texts),
            batch_size=self._batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        result = [vec.tolist() for vec in vectors]
        for vec in result:
            if len(vec) != self._dimension:
                raise EmbeddingBackendError(
                    f"Embedding dimension mismatch from model '{self._model_name}': "
                    f"expected {self._dimension}, got {len(vec)}."
                )
        return result

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        prefixed = (
            [f"{self._passage_prefix}{t}" for t in texts]
            if self._passage_prefix
            else list(texts)
        )
        return self._encode(prefixed)

    def embed_query(self, query: str) -> list[float]:
        # No query instruction prefix for bge-m3 per architecture spec.
        text = f"{self._query_prefix}{query}" if self._query_prefix else query
        return self._encode([text])[0]


# Official model-card prefix rules (bge-m3 uses no prefix; E5 requires query:/passage:).
MODEL_PREFIXES: dict[str, tuple[str, str]] = {
    "BAAI/bge-m3": ("", ""),
    "intfloat/multilingual-e5-small": ("query: ", "passage: "),
}


def create_embedder(settings: Settings | None = None) -> Embedder:
    """Instantiate the configured embedding backend without loading model weights."""
    cfg = settings or get_settings()
    if cfg.embed_backend == "sentence_transformers":
        query_prefix, passage_prefix = MODEL_PREFIXES.get(cfg.embed_model, ("", ""))
        return SentenceTransformersEmbedder(
            model_name=cfg.embed_model,
            dimension=cfg.embed_dim,
            batch_size=cfg.embed_batch_size,
            query_prefix=query_prefix,
            passage_prefix=passage_prefix,
        )
    raise EmbeddingBackendError(
        f"Embedding backend '{cfg.embed_backend}' is not implemented in Milestone 1. "
        "Supported default: 'sentence_transformers'."
    )
