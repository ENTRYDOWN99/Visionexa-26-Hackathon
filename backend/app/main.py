"""Application startup entry point and Milestone 1 readiness checks.

Running this module verifies configuration, initializes SQLite (WAL mode + foreign
keys + all ORM tables), and opens the ChromaDB ``institutional_docs`` collection
with strict cosine-space and embedding-metadata mismatch guards.

NOTE: Always run with a single process/worker because Chroma's PersistentClient
is not safe across multiple processes.
"""

from __future__ import annotations

import sys
from pathlib import Path

from app.config import Settings, get_settings
from app.core.doc_workflow import recover_stale_jobs
from app.core.vectorstore import VectorStore, init_vector_store
from app.db.session import create_db_engine, init_db
from sqlalchemy.orm import Session


def initialize_app(
    settings: Settings | None = None,
    chroma_path: Path | None = None,
) -> tuple[Settings, VectorStore]:
    """Bootstrap SQLite (migrating older schemas), recover stale jobs, and validate ChromaDB."""
    cfg = settings or get_settings()
    cfg.uploads_dir.mkdir(parents=True, exist_ok=True)

    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    with Session(engine) as session:
        recovered = recover_stale_jobs(session)
    if recovered:
        print(f"STARTUP NOTICE: Marked {recovered} stale queued/processing ingest job(s) as failed.")

    store = init_vector_store(settings=cfg, path=chroma_path)
    ok_state, missing_state = store.check_state_field_coverage()
    if not ok_state:
        print(
            f"STARTUP WARNING: {missing_state} Chroma vector(s) are missing the 'state' metadata field. "
            "Student queries require state='active' and will skip them until you run: "
            "python -m scripts.rebuild_index",
            file=sys.stderr,
        )
    return cfg, store


def main() -> int:
    """CLI entry point to validate startup guards and print runtime summary."""
    try:
        cfg, store = initialize_app()
    except Exception as exc:
        print(f"STARTUP FAILED: {exc}", file=sys.stderr)
        return 1

    try:
        print("AI Student Assistance Platform — startup check passed")
        print(f"  PROFILE        : {cfg.profile}")
        print(f"  EMBED_BACKEND  : {cfg.embed_backend}")
        print(f"  EMBED_MODEL    : {cfg.embed_model}")
        print(f"  EMBED_DIM      : {cfg.embed_dim}")
        print(f"  LLM_BACKEND    : {cfg.llm_backend}")
        print(f"  DATABASE_URL   : {cfg.database_url}")
        print(f"  CHROMA_PATH    : {store.path}")
        print(f"  COLLECTION     : {store.collection_name}")
        print(f"  DISTANCE_SPACE : {store.distance_space}")
        print(f"  VECTOR_COUNT   : {store.count()}")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
