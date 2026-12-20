"""Rebuild the ChromaDB ``institutional_docs`` collection from SQLite chunks and verified FAQs.

Use this whenever you switch ``EMBED_MODEL``, ``EMBED_DIM``, or ``EMBED_BACKEND``
in ``.env``. Because Milestone 1 enforces a strict startup mismatch guard,
rebuilding creates a clean cosine collection matching the current settings and
re-embeds all active document chunks plus active, verified FAQ entries.

Usage (from ``backend/`` with venv activated):
    $env:HF_HUB_OFFLINE = "1"
    python -m scripts.rebuild_index
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import chromadb
from sqlalchemy import select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import COLLECTION_NAME, Settings, get_settings
from app.core.dashboard import faq_vector_id
from app.core.embeddings import Embedder, create_embedder
from app.core.vectorstore import init_vector_store
from app.db.models import Chunk, Document, FaqEntry
from app.db.session import create_db_engine, init_db


def rebuild_index(
    *,
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    chroma_path: Path | None = None,
) -> dict[str, int]:
    """Drop and recreate ``institutional_docs`` from SQLite ``chunks`` and verified ``faq_entries``."""
    cfg = settings or get_settings()
    emb = embedder or create_embedder(cfg)
    target_chroma = Path(chroma_path) if chroma_path is not None else cfg.resolved_chroma_path
    target_chroma.mkdir(parents=True, exist_ok=True)

    engine = create_db_engine(cfg.database_url)
    init_db(engine)

    # Drop existing collection (if present) so new model/dim/cosine metadata apply cleanly.
    raw_client = chromadb.PersistentClient(path=str(target_chroma))
    try:
        existing = {c.name if hasattr(c, "name") else str(c) for c in raw_client.list_collections()}
        if COLLECTION_NAME in existing:
            raw_client.delete_collection(COLLECTION_NAME)
    finally:
        if hasattr(raw_client, "close"):
            raw_client.close()

    store = init_vector_store(settings=cfg, path=target_chroma)
    doc_chunks_indexed = 0
    faqs_indexed = 0
    batch_size = max(1, cfg.embed_batch_size)

    try:
        with Session(engine) as session:
            # 1) Active document chunks (current version only per doc_id).
            active_docs = {
                d.doc_id: d
                for d in session.execute(select(Document).where(Document.status == "active")).scalars().all()
            }
            chunks = session.execute(select(Chunk).order_by(Chunk.doc_id, Chunk.chunk_index)).scalars().all()
            eligible_chunks = [
                c for c in chunks
                if c.doc_id in active_docs and c.version == active_docs[c.doc_id].version
            ]

            for start in range(0, len(eligible_chunks), batch_size):
                batch = eligible_chunks[start : start + batch_size]
                texts = [c.text for c in batch]
                vecs = emb.embed_texts(texts)
                ids = [c.chunk_id for c in batch]
                metas: list[dict[str, Any]] = []
                for c in batch:
                    doc = active_docs[c.doc_id]
                    metas.append(
                        {
                            "doc_id": c.doc_id,
                            "version": c.version,
                            "filename": doc.filename,
                            "page": c.page,
                            "chunk_index": c.chunk_index,
                            "category": doc.category,
                            "language": "en",
                            "content_hash": doc.content_hash,
                            "chunk_hash": c.content_hash,
                            "embed_model": emb.model_name,
                            "state": "active",
                            "published_at": doc.published_at or doc.uploaded_at,
                            "uploaded_at": doc.uploaded_at,
                            "flagged": bool(c.flagged),
                        }
                    )
                store.upsert_records(ids, texts, vecs, metas)
                doc_chunks_indexed += len(batch)

            # 2) Active, verified FAQ entries.
            faqs = session.execute(
                select(FaqEntry).where(
                    FaqEntry.is_active.is_(True),
                    FaqEntry.verified_by.is_not(None),
                    FaqEntry.verified_by != "",
                )
            ).scalars().all()
            for start in range(0, len(faqs), batch_size):
                batch_f = faqs[start : start + batch_size]
                texts = [f"Q: {f.question}\nA: {f.answer_simple}" for f in batch_f]
                vecs = emb.embed_texts(texts)
                ids = [faq_vector_id(f.faq_id) for f in batch_f]
                metas = []
                for f in batch_f:
                    doc = session.get(Document, f.source_doc_id) if f.source_doc_id else None
                    metas.append(
                        {
                            "doc_id": f"faq:{f.faq_id}",
                            "version": 1,
                            "filename": doc.filename if doc is not None else "staff_verified_faq",
                            "page": int(f.source_page or 1),
                            "chunk_index": 0,
                            "category": "faq",
                            "language": f.language,
                            "content_hash": f.faq_id,
                            "state": "active",
                            "published_at": f.verified_at or "",
                            "uploaded_at": f.verified_at or "",
                            "flagged": False,
                        }
                    )
                store.upsert_records(ids, texts, vecs, metas)
                faqs_indexed += len(batch_f)

        return {
            "doc_chunks_indexed": doc_chunks_indexed,
            "faqs_indexed": faqs_indexed,
            "total_vectors": store.count(),
        }
    finally:
        store.close()
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebuild ChromaDB index from SQLite.")
    parser.parse_args()
    summary = rebuild_index()
    print(f"Rebuild complete: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
