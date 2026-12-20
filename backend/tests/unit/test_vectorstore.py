"""Unit tests for ChromaDB cosine configuration and startup mismatch guards."""

from __future__ import annotations

from pathlib import Path

import chromadb
import pytest

from app.config import COLLECTION_NAME, Settings
from app.core.vectorstore import (
    META_EMBED_BACKEND,
    META_EMBED_DIM,
    META_EMBED_MODEL,
    EmbeddingConfigMismatchError,
    init_vector_store,
)
from app.main import initialize_app


def _make_settings(tmp_path: Path, **overrides) -> Settings:
    defaults = {
        "_env_file": None,
        "database_url": f"sqlite:///{(tmp_path / 'app.db').as_posix()}",
        "chroma_path": str(tmp_path / "chroma"),
        "embed_backend": "sentence_transformers",
        "embed_model": "BAAI/bge-m3",
        "embed_dim": 1024,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_collection_uses_cosine_distance_and_stores_metadata(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path, embed_dim=3)
    store = init_vector_store(settings=cfg)
    try:
        assert store.collection_name == COLLECTION_NAME
        assert store.distance_space == "cosine"
        assert store.metadata[META_EMBED_MODEL] == "BAAI/bge-m3"
        assert store.metadata[META_EMBED_DIM] == 3
        assert store.metadata[META_EMBED_BACKEND] == "sentence_transformers"

        # Verify no Chroma default embedding function is configured.
        config_json = store.collection.configuration_json or {}
        ef_cfg = config_json.get("embedding_function") or {}
        assert ef_cfg.get("name") != "default"

        # Empirical cosine distance check:
        # same direction -> 0.0, orthogonal -> 1.0, opposite -> 2.0 (L2 would give 4.0)
        store.collection.add(
            ids=["same", "orth", "opp"],
            documents=["same", "orth", "opp"],
            embeddings=[
                [1.0, 0.0, 0.0],
                [0.0, 1.0, 0.0],
                [-1.0, 0.0, 0.0],
            ],
            metadatas=[{"k": 1}, {"k": 2}, {"k": 3}],
        )
        result = store.collection.query(query_embeddings=[[1.0, 0.0, 0.0]], n_results=3)
        distances = dict(zip(result["ids"][0], result["distances"][0]))
        assert distances["same"] == pytest.approx(0.0, abs=1e-5)
        assert distances["orth"] == pytest.approx(1.0, abs=1e-5)
        assert distances["opp"] == pytest.approx(2.0, abs=1e-5)
    finally:
        store.close()


def test_reopen_with_matching_config_succeeds(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    store1 = init_vector_store(settings=cfg)
    store1.close()

    store2 = init_vector_store(settings=cfg)
    try:
        assert store2.distance_space == "cosine"
        assert store2.count() == 0
    finally:
        store2.close()


@pytest.mark.parametrize(
    "override",
    [
        {"embed_model": "intfloat/multilingual-e5-small"},
        {"embed_dim": 384},
        {"embed_backend": "ollama"},
    ],
)
def test_startup_refuses_on_embedding_config_mismatch(tmp_path: Path, override: dict) -> None:
    base_cfg = _make_settings(tmp_path)
    store = init_vector_store(settings=base_cfg)
    store.close()

    bad_cfg = _make_settings(tmp_path, **override)
    with pytest.raises(EmbeddingConfigMismatchError):
        initialize_app(settings=bad_cfg)


def test_startup_refuses_on_legacy_l2_collection(tmp_path: Path) -> None:
    chroma_dir = tmp_path / "chroma_l2"
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    client.create_collection(
        name=COLLECTION_NAME,
        metadata={
            META_EMBED_MODEL: "BAAI/bge-m3",
            META_EMBED_DIM: 1024,
            META_EMBED_BACKEND: "sentence_transformers",
        },
        embedding_function=None,
    )
    if hasattr(client, "close"):
        client.close()

    cfg = _make_settings(tmp_path, chroma_path=str(chroma_dir))
    with pytest.raises(EmbeddingConfigMismatchError, match="l2"):
        initialize_app(settings=cfg)
