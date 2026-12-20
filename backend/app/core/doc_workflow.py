"""Daily-update document lifecycle workflow: draft, incremental embed, canary, publish, rollback.

Design rules:
- Uploaded PDFs become ``draft`` versions indexed in the background under a single
  process-wide lock (``_INGEST_LOCK``). A second concurrent upload is either
  rejected with ``IngestBusyError`` (default) or serialized when ``wait=True``.
- Draft vectors live in the same Chroma collection with metadata ``state="draft"``
  and are NEVER returned to students (``core/rag.py`` always requires ``state="active"``).
- Per-chunk ``content_hash = sha256(embed_model + '\\x00' + text)``. Identical chunks
  for the same ``doc_id`` reuse the existing vector instead of re-embedding.
- Publishing is atomic with rollback: if ANY step fails, the previous active version
  remains live and fully searchable.
- Rollback verifies the stored PDF SHA-256 hash before restoring, reuses matching
  vectors, and publishes through the same atomic step.
- After publish or rollback, dependent ``Scholarship``, ``FaqEntry``, and
  ``ChecklistTemplate`` rows referencing ``source_doc_id`` are marked
  ``needs_reverification=True`` (never deleted).

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import BACKEND_DIR, Settings, get_settings
from app.core.embeddings import Embedder
from app.core.ingest import (
    IngestError,
    _embed_in_batches,
    _safe_filename,
    _split_pages_into_chunks,
    compute_chunk_hash,
    compute_sha256,
    extract_page_hashes,
    validate_pdf_bytes,
)
from app.core.vectorstore import VectorStore
from app.db.models import (
    VALID_CATEGORIES,
    AuditLog,
    ChecklistTemplate,
    Chunk,
    Document,
    DocumentVersion,
    FaqEntry,
    IngestJob,
    Scholarship,
    utc_now_iso,
)

DEFAULT_CANARY_PATH = BACKEND_DIR / "tests" / "eval" / "canary.jsonl"
MAX_CANARY_QUESTIONS = 15

# Single process-wide lock guaranteeing at most one ingest job executes at a time.
_INGEST_LOCK = threading.Lock()


class WorkflowError(RuntimeError):
    """Base error for document draft/publish/rollback workflow failures."""


class IngestBusyError(WorkflowError):
    """Raised when an ingest job is already running and ``wait=False``."""


class CanaryBlockedError(WorkflowError):
    """Raised when publishing a draft is blocked by zero chunks, encryption, or canary failures."""


class IntegrityMismatchError(WorkflowError):
    """Raised when a stored archived PDF fails SHA-256 verification before rollback."""


@dataclass(frozen=True)
class DraftSubmission:
    """Result returned immediately when a PDF is submitted to the daily-update workflow."""

    status: str  # "queued" | "unchanged" | "matches_archived" | "ready"
    doc_id: str
    version: int | None
    job_id: str | None
    message: str
    archived_version: int | None = None


def _write_audit(
    session: Session,
    *,
    actor: str,
    action: str,
    doc_id: str | None = None,
    version: int | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    row = AuditLog(
        audit_id=uuid.uuid4().hex[:16],
        actor=actor or "admin",
        action=action,
        doc_id=doc_id,
        version=version,
        details_json=json.dumps(details or {}),
        created_at=utc_now_iso(),
    )
    session.add(row)
    return row


def _version_id(doc_id: str, version: int) -> str:
    return f"{doc_id}:v{version}"


def _build_change_summary(
    *,
    prev_page_hashes: dict[str, str],
    new_page_hashes: dict[str, str],
    chunks_before: int,
    chunks_after: int,
    scanned_pages: list[int],
    flagged_chunk_ids: list[str],
    change_warn_percent: float,
) -> dict[str, Any]:
    prev_keys = set(prev_page_hashes.keys())
    new_keys = set(new_page_hashes.keys())

    pages_added = sorted((int(k) for k in new_keys - prev_keys))
    pages_removed = sorted((int(k) for k in prev_keys - new_keys))
    pages_changed = sorted(
        int(k)
        for k in (prev_keys & new_keys)
        if prev_page_hashes[k] != new_page_hashes[k]
    )

    if chunks_before > 0:
        delta_pct = round(((chunks_after - chunks_before) / chunks_before) * 100.0, 2)
    else:
        delta_pct = 0.0 if chunks_after == 0 else 100.0

    missing_text_layer = chunks_after == 0
    warnings: list[str] = []
    if missing_text_layer:
        warnings.append("Missing text layer: draft produced 0 chunks (possible scanned PDF).")
    if chunks_before > 0 and abs(delta_pct) > change_warn_percent:
        warnings.append(
            f"Chunk count changed by {delta_pct:+.1f}% (exceeds CHANGE_WARN_PERCENT={change_warn_percent}%)."
        )
    if flagged_chunk_ids:
        warnings.append(f"{len(flagged_chunk_ids)} chunk(s) flagged for instruction-like phrases.")

    return {
        "pages_added": pages_added,
        "pages_changed": pages_changed,
        "pages_removed": pages_removed,
        "chunks_before": chunks_before,
        "chunks_after": chunks_after,
        "chunk_delta_pct": delta_pct,
        "scanned_pages": scanned_pages,
        "flagged_chunks": flagged_chunk_ids,
        "missing_text_layer": missing_text_layer,
        "warnings": warnings,
    }


def load_canary_questions(canary_path: Path | None = None) -> list[dict[str, Any]]:
    """Load at most ``MAX_CANARY_QUESTIONS`` (15) items from ``tests/eval/canary.jsonl``."""
    path = canary_path or DEFAULT_CANARY_PATH
    if not path.is_file():
        return []
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return rows[:MAX_CANARY_QUESTIONS]


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def _hit_text(hit: dict[str, Any]) -> str:
    return str(hit.get("document") or "")


def run_canary_against_draft(
    *,
    doc_id: str,
    version: int,
    chunk_count: int,
    vectorstore: VectorStore,
    embedder: Embedder,
    settings: Settings,
    canary_path: Path | None = None,
    prev_avg_distance: float | None = None,
) -> dict[str, Any]:
    """Run canary questions against ONLY the draft version's vectors."""
    if chunk_count == 0:
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "blocked": True,
            "block_reason": "Draft has zero chunks (missing text layer or empty PDF).",
            "items": [],
            "avg_distance": None,
            "drift_warning": None,
        }

    questions = load_canary_questions(canary_path)
    if not questions:
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "blocked": False,
            "block_reason": None,
            "items": [],
            "avg_distance": None,
            "drift_warning": "No canary questions found in tests/eval/canary.jsonl.",
        }

    where = {"$and": [{"doc_id": doc_id}, {"version": version}, {"state": "draft"}]}
    results: list[dict[str, Any]] = []
    passed = 0
    failed = 0
    dists: list[float] = []

    for q in questions:
        q_vec = embedder.embed_query(str(q["query"]))
        hits = vectorstore.query(query_embedding=q_vec, n_results=5, where=where)
        top_dist = hits[0]["distance"] if hits else None
        if top_dist is not None:
            dists.append(top_dist)

        exp_page = q.get("expected_page")
        pages = [int(h["metadata"].get("page") or 0) for h in hits]
        page_ok = (exp_page in pages) if exp_page is not None else bool(hits)
        key_facts = [_norm(str(f)) for f in (q.get("expected_key_facts") or [])]
        facts_ok = bool(key_facts) and any(
            all(f in _norm(_hit_text(h)) for f in key_facts) for h in hits
        )
        ok = page_ok or facts_ok
        matched_by = "page" if page_ok else ("facts" if facts_ok else None)
        if ok:
            passed += 1
        else:
            failed += 1
        results.append(
            {
                "id": q.get("id"),
                "language": q.get("language"),
                "query": q.get("query"),
                "expected_page": exp_page,
                "retrieved_pages": pages,
                "top_distance": round(top_dist, 4) if top_dist is not None else None,
                "passed": ok,
                "matched_by": matched_by,
            }
        )

    avg_dist = round(sum(dists) / len(dists), 4) if dists else None
    drift_warning = None
    if prev_avg_distance is not None and avg_dist is not None:
        drift = avg_dist - prev_avg_distance
        if abs(drift) >= 0.05:
            drift_warning = (
                f"Distance distribution drifted by {drift:+.4f} "
                f"(prev avg={prev_avg_distance:.4f}, draft avg={avg_dist:.4f}). "
                "MAX_DISTANCE was NOT changed automatically - review manually."
            )

    blocked = failed > settings.canary_max_fail
    block_reason = (
        f"Canary gate failed {failed}/{len(questions)} questions (limit CANARY_MAX_FAIL={settings.canary_max_fail})."
        if blocked
        else None
    )
    return {
        "total": len(questions),
        "passed": passed,
        "failed": failed,
        "blocked": blocked,
        "block_reason": block_reason,
        "items": results,
        "avg_distance": avg_dist,
        "drift_warning": drift_warning,
    }


def _mark_dependents_for_reverification(session: Session, doc_id: str) -> dict[str, list[str]]:
    """Flag scholarships, FAQs, and checklist templates citing ``doc_id`` (never delete)."""
    sch_rows = session.execute(
        select(Scholarship).where(Scholarship.source_doc_id == doc_id)
    ).scalars().all()
    for s in sch_rows:
        s.needs_reverification = True

    faq_rows = session.execute(
        select(FaqEntry).where(FaqEntry.source_doc_id == doc_id)
    ).scalars().all()
    for f in faq_rows:
        f.needs_reverification = True

    tpl_ids = {
        row.template_id
        for row in session.query(ChecklistTemplate).all()
        if any(item.source_doc_id == doc_id for item in row.items)
    }
    tpl_names: list[str] = []
    for tid in sorted(tpl_ids):
        tpl = session.get(ChecklistTemplate, tid)
        if tpl is not None:
            tpl.needs_reverification = True
            tpl_names.append(tpl.title)

    return {
        "scholarships": [s.name for s in sch_rows],
        "faqs": [f.question for f in faq_rows],
        "checklist_templates": tpl_names,
    }


def _get_reusable_vectors(
    doc_id: str,
    embed_model: str,
    vectorstore: VectorStore,
) -> dict[str, list[float]]:
    """Map ``chunk_hash -> embedding`` for existing vectors of the same ``doc_id`` & model."""
    reusable: dict[str, list[float]] = {}
    records = vectorstore.get_by_doc_id(doc_id, include_embeddings=True)
    for rec in records:
        meta = rec.get("metadata") or {}
        if meta.get("embed_model") == embed_model and meta.get("chunk_hash") and "embedding" in rec:
            reusable[str(meta["chunk_hash"])] = rec["embedding"]
    return reusable


def _execute_draft_job(
    *,
    job_id: str,
    doc_id: str,
    version: int,
    raw_bytes: bytes,
    filename: str,
    category: str,
    language: str,
    content_hash: str,
    uploaded_by: str,
    session_factory: sessionmaker[Session],
    vectorstore: VectorStore,
    embedder: Embedder,
    settings: Settings,
    uploads_dir: Path,
    canary_path: Path | None,
    lock_already_held: bool = False,
) -> None:
    """Run draft extraction, incremental embedding, change summary, and canary gate."""
    acquired = lock_already_held or _INGEST_LOCK.acquire(blocking=True)
    try:
        with session_factory() as session:
            job = session.get(IngestJob, job_id)
            ver = session.get(DocumentVersion, _version_id(doc_id, version))
            if job is None or ver is None:
                return
            job.status = "processing"
            job.progress_pct = 10.0
            job.started_at = utc_now_iso()
            job.message = "Extracting pages and tables..."
            session.commit()

        try:
            page_hashes = extract_page_hashes(raw_bytes)
            prepared, scanned_pages = _split_pages_into_chunks(
                raw_bytes,
                doc_id=doc_id,
                version=version,
                filename=filename,
            )

            # Save PDF under random versioned filename on disk.
            uploads_dir.mkdir(parents=True, exist_ok=True)
            stored_file = uploads_dir / f"{doc_id}_v{version}_{uuid.uuid4().hex[:8]}.pdf"
            stored_file.write_bytes(raw_bytes)

            with session_factory() as session:
                job = session.get(IngestJob, job_id)
                if job:
                    job.progress_pct = 35.0
                    job.message = f"Checking chunk hashes for vector reuse ({len(prepared)} chunks)..."
                    session.commit()

                # Lookup previous active version for change summary.
                prev_active = session.execute(
                    select(DocumentVersion).where(
                        DocumentVersion.doc_id == doc_id,
                        DocumentVersion.status == "active",
                    )
                ).scalars().first()
                prev_page_hashes = json.loads(prev_active.page_hashes_json) if prev_active else {}
                chunks_before = prev_active.chunk_count if prev_active else 0
                prev_canary = json.loads(prev_active.canary_results_json) if prev_active and prev_active.canary_results_json else {}
                prev_avg_dist = prev_canary.get("avg_distance")

            # Incremental embedding: reuse identical (embed_model, text) vectors for same doc_id.
            reusable_map = _get_reusable_vectors(doc_id, embedder.model_name, vectorstore)
            chunk_hashes = [compute_chunk_hash(c.text, embedder.model_name) for c in prepared]
            embeddings: list[list[float] | None] = [None] * len(prepared)
            to_embed_indices: list[int] = []
            to_embed_texts: list[str] = []
            reused_count = 0

            for idx, (chunk, chash) in enumerate(zip(prepared, chunk_hashes)):
                cached = reusable_map.get(chash)
                if cached is not None:
                    embeddings[idx] = cached
                    reused_count += 1
                else:
                    to_embed_indices.append(idx)
                    to_embed_texts.append(chunk.text)

            if to_embed_texts:
                new_vecs = _embed_in_batches(embedder, to_embed_texts, settings.embed_batch_size)
                for idx, vec in zip(to_embed_indices, new_vecs):
                    embeddings[idx] = vec

            final_embeddings: list[list[float]] = [
                v for v in embeddings if v is not None
            ]
            embedded_count = len(to_embed_texts)

            now = utc_now_iso()
            ids = [c.chunk_id for c in prepared]
            docs_text = [c.text for c in prepared]
            metadatas: list[dict[str, Any]] = [
                {
                    "doc_id": doc_id,
                    "version": version,
                    "filename": filename,
                    "page": c.page,
                    "chunk_index": c.chunk_index,
                    "category": category,
                    "language": language,
                    "content_hash": content_hash,
                    "chunk_hash": chash,
                    "embed_model": embedder.model_name,
                    "state": "draft",
                    "published_at": "",
                    "uploaded_at": now,
                    "flagged": c.flagged,
                }
                for c, chash in zip(prepared, chunk_hashes)
            ]

            vectorstore.upsert_records(
                ids=ids,
                documents=docs_text,
                embeddings=final_embeddings,
                metadatas=metadatas,
            )

            with session_factory() as session:
                job = session.get(IngestJob, job_id)
                if job:
                    job.progress_pct = 75.0
                    job.reused_chunks = reused_count
                    job.embedded_chunks = embedded_count
                    job.message = "Running canary gate against draft..."
                    session.commit()

            flagged_ids = [c.chunk_id for c in prepared if c.flagged]
            change_summary = _build_change_summary(
                prev_page_hashes=prev_page_hashes,
                new_page_hashes=page_hashes,
                chunks_before=chunks_before,
                chunks_after=len(prepared),
                scanned_pages=scanned_pages,
                flagged_chunk_ids=flagged_ids,
                change_warn_percent=settings.change_warn_percent,
            )
            canary_results = run_canary_against_draft(
                doc_id=doc_id,
                version=version,
                chunk_count=len(prepared),
                vectorstore=vectorstore,
                embedder=embedder,
                settings=settings,
                canary_path=canary_path,
                prev_avg_distance=prev_avg_dist,
            )

            with session_factory() as session:
                ver = session.get(DocumentVersion, _version_id(doc_id, version))
                job = session.get(IngestJob, job_id)
                if ver is not None:
                    ver.stored_path = str(stored_file)
                    ver.page_hashes_json = json.dumps(page_hashes)
                    ver.chunk_count = len(prepared)
                    ver.reused_chunks = reused_count
                    ver.embedded_chunks = embedded_count
                    ver.scanned_pages_json = json.dumps(scanned_pages)
                    ver.flagged_chunks_json = json.dumps(flagged_ids)
                    ver.change_summary_json = json.dumps(change_summary)
                    ver.canary_results_json = json.dumps(canary_results)
                    ver.status = "draft"

                # Remove any prior chunk rows for this exact draft version before inserting.
                session.execute(
                    delete(Chunk).where(Chunk.doc_id == doc_id, Chunk.version == version)
                )
                for c, chash in zip(prepared, chunk_hashes):
                    session.add(
                        Chunk(
                            chunk_id=c.chunk_id,
                            doc_id=doc_id,
                            version=version,
                            page=c.page,
                            chunk_index=c.chunk_index,
                            text=c.text,
                            flagged=c.flagged,
                            content_hash=chash,
                            embed_model=embedder.model_name,
                        )
                    )
                if job is not None:
                    job.status = "ready"
                    job.progress_pct = 100.0
                    job.reused_chunks = reused_count
                    job.embedded_chunks = embedded_count
                    job.message = (
                        f"Draft ready (reused={reused_count}, embedded={embedded_count}, "
                        f"canary_failed={canary_results['failed']})."
                    )
                    job.finished_at = utc_now_iso()
                _write_audit(
                    session,
                    actor=uploaded_by,
                    action="draft_ready",
                    doc_id=doc_id,
                    version=version,
                    details={
                        "reused_chunks": reused_count,
                        "embedded_chunks": embedded_count,
                        "canary_blocked": canary_results["blocked"],
                    },
                )
                session.commit()
        except Exception as exc:
            # Ensure failed draft never leaves stray draft vectors behind.
            vectorstore.delete_by_doc_version(doc_id, version)
            with session_factory() as session:
                ver = session.get(DocumentVersion, _version_id(doc_id, version))
                if ver is not None:
                    ver.status = "failed"
                job = session.get(IngestJob, job_id)
                if job is not None:
                    job.status = "failed"
                    job.progress_pct = 100.0
                    job.error = str(exc)
                    job.message = f"Draft failed: {exc}"
                    job.finished_at = utc_now_iso()
                session.commit()
            raise
    finally:
        if acquired and not lock_already_held:
            _INGEST_LOCK.release()


def submit_draft_upload(
    *,
    pdf_bytes: bytes,
    filename: str,
    category: str = "general",
    language: str = "en",
    uploaded_by: str = "admin",
    doc_id: str | None = None,
    session_factory: sessionmaker[Session],
    vectorstore: VectorStore,
    embedder: Embedder,
    settings: Settings | None = None,
    uploads_dir: Path | None = None,
    canary_path: Path | None = None,
    run_async: bool = True,
    wait_for_lock: bool = False,
) -> DraftSubmission:
    """Validate PDF, handle identical hashes, create draft + job, and run ingest."""
    cfg = settings or get_settings()
    if category not in VALID_CATEGORIES:
        raise IngestError(f"Invalid category '{category}'. Allowed: {VALID_CATEGORIES}.")
    validate_pdf_bytes(pdf_bytes, max_upload_mb=cfg.max_upload_mb)
    # Fail fast on encrypted PDFs before queuing a background job.
    extract_page_hashes(pdf_bytes)
    content_hash = compute_sha256(pdf_bytes)
    display_name = _safe_filename(filename)

    target_uploads = Path(uploads_dir) if uploads_dir is not None else cfg.uploads_dir

    with session_factory() as session:
        existing_doc: Document | None = session.get(Document, doc_id) if doc_id else None
        if existing_doc is None and doc_id is None:
            # Check active/archived by PDF hash across documents.
            match_active = session.execute(
                select(Document).where(
                    Document.status == "active",
                    Document.content_hash == content_hash,
                )
            ).scalars().first()
            if match_active is not None:
                return DraftSubmission(
                    status="unchanged",
                    doc_id=match_active.doc_id,
                    version=match_active.version,
                    job_id=None,
                    message="Uploaded PDF is identical to the active version (no-op).",
                )
            match_arch = session.execute(
                select(DocumentVersion).where(
                    DocumentVersion.status == "archived",
                    DocumentVersion.content_hash == content_hash,
                )
            ).scalars().first()
            if match_arch is not None:
                return DraftSubmission(
                    status="matches_archived",
                    doc_id=match_arch.doc_id,
                    version=None,
                    job_id=None,
                    archived_version=match_arch.version,
                    message=(
                        f"Uploaded PDF matches archived version v{match_arch.version}. "
                        "Use Restore instead of creating a new version."
                    ),
                )
        elif existing_doc is not None:
            if existing_doc.status == "active" and existing_doc.content_hash == content_hash:
                return DraftSubmission(
                    status="unchanged",
                    doc_id=existing_doc.doc_id,
                    version=existing_doc.version,
                    job_id=None,
                    message="Uploaded PDF is identical to the active version (no-op).",
                )
            match_arch = session.execute(
                select(DocumentVersion).where(
                    DocumentVersion.doc_id == existing_doc.doc_id,
                    DocumentVersion.status == "archived",
                    DocumentVersion.content_hash == content_hash,
                )
            ).scalars().first()
            if match_arch is not None:
                return DraftSubmission(
                    status="matches_archived",
                    doc_id=existing_doc.doc_id,
                    version=None,
                    job_id=None,
                    archived_version=match_arch.version,
                    message=(
                        f"Uploaded PDF matches archived version v{match_arch.version}. "
                        "Use Restore instead of creating a new version."
                    ),
                )

    # Lock check (single ingest job at a time).
    if not _INGEST_LOCK.acquire(blocking=wait_for_lock):
        raise IngestBusyError(
            "Another document ingest job is currently running. Please wait until it finishes and retry."
        )

    lock_handed_off = False
    try:
        with session_factory() as session:
            now = utc_now_iso()
            target_doc_id = doc_id or uuid.uuid4().hex[:16]
            doc_row = session.get(Document, target_doc_id)
            if doc_row is None:
                doc_row = Document(
                    doc_id=target_doc_id,
                    filename=display_name,
                    category=category,
                    version=0,
                    status="draft",
                    chunk_count=0,
                    content_hash=content_hash,
                    uploaded_by=uploaded_by,
                    uploaded_at=now,
                    updated_at=now,
                    published_at=None,
                )
                session.add(doc_row)
                session.flush()

            existing_versions = session.execute(
                select(DocumentVersion.version).where(DocumentVersion.doc_id == target_doc_id)
            ).scalars().all()
            max_ver = max([doc_row.version, *existing_versions, 0])
            new_version = max_ver + 1

            ver = DocumentVersion(
                version_id=_version_id(target_doc_id, new_version),
                doc_id=target_doc_id,
                version=new_version,
                filename=display_name,
                category=category,
                language=language,
                status="draft",
                content_hash=content_hash,
                uploaded_by=uploaded_by,
                created_at=now,
            )
            job_id = uuid.uuid4().hex[:16]
            job = IngestJob(
                job_id=job_id,
                doc_id=target_doc_id,
                version=new_version,
                status="queued",
                progress_pct=0.0,
                message="Queued for background indexing",
                created_by=uploaded_by,
                created_at=now,
            )
            session.add_all([ver, job])
            session.commit()

        def _async_runner() -> None:
            try:
                _execute_draft_job(
                    job_id=job_id,
                    doc_id=target_doc_id,
                    version=new_version,
                    raw_bytes=pdf_bytes,
                    filename=display_name,
                    category=category,
                    language=language,
                    content_hash=content_hash,
                    uploaded_by=uploaded_by,
                    session_factory=session_factory,
                    vectorstore=vectorstore,
                    embedder=embedder,
                    settings=cfg,
                    uploads_dir=target_uploads,
                    canary_path=canary_path,
                    lock_already_held=True,
                )
            finally:
                _INGEST_LOCK.release()

        if run_async:
            thread = threading.Thread(target=_async_runner, daemon=True, name=f"ingest-{job_id}")
            thread.start()
            lock_handed_off = True
            return DraftSubmission(
                status="queued",
                doc_id=target_doc_id,
                version=new_version,
                job_id=job_id,
                message="Draft queued for background indexing.",
            )

        _execute_draft_job(
            job_id=job_id,
            doc_id=target_doc_id,
            version=new_version,
            raw_bytes=pdf_bytes,
            filename=display_name,
            category=category,
            language=language,
            content_hash=content_hash,
            uploaded_by=uploaded_by,
            session_factory=session_factory,
            vectorstore=vectorstore,
            embedder=embedder,
            settings=cfg,
            uploads_dir=target_uploads,
            canary_path=canary_path,
            lock_already_held=True,
        )
        return DraftSubmission(
            status="ready",
            doc_id=target_doc_id,
            version=new_version,
            job_id=job_id,
            message="Draft indexed and ready for review.",
        )
    finally:
        if not lock_handed_off:
            _INGEST_LOCK.release()


def preview_draft(
    doc_id: str,
    version: int,
    question: str,
    *,
    vectorstore: VectorStore,
    embedder: Embedder,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Admin-only similarity search strictly scoped to one DRAFT version."""
    q_vec = embedder.embed_query(question)
    where = {"$and": [{"doc_id": doc_id}, {"version": version}, {"state": "draft"}]}
    hits = vectorstore.query(query_embedding=q_vec, n_results=top_k, where=where)
    return [
        {
            "chunk_id": h["chunk_id"],
            "filename": h["metadata"].get("filename"),
            "page": h["metadata"].get("page"),
            "version": h["metadata"].get("version"),
            "state": h["metadata"].get("state"),
            "distance": h["distance"],
            "snippet": str(h["document"])[:360],
        }
        for h in hits
    ]


def _apply_retention(session: Session, doc_id: str, retention: int) -> list[int]:
    """Keep the newest ``retention`` archived versions; delete oldest (0 deletes all archived)."""
    archived = session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.doc_id == doc_id, DocumentVersion.status == "archived")
        .order_by(DocumentVersion.version.desc())
    ).scalars().all()

    to_delete = archived if retention == 0 else archived[retention:]
    deleted_versions: list[int] = []
    for old in to_delete:
        if old.stored_path:
            Path(old.stored_path).unlink(missing_ok=True)
        session.execute(
            delete(Chunk).where(Chunk.doc_id == doc_id, Chunk.version == old.version)
        )
        deleted_versions.append(old.version)
        session.delete(old)
    if deleted_versions:
        session.commit()
    return deleted_versions


def publish_draft(
    doc_id: str,
    version: int,
    *,
    actor: str = "admin",
    override_canary: bool = False,
    override_reason: str = "",
    session: Session,
    vectorstore: VectorStore,
    settings: Settings | None = None,
    fail_injector: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Atomically promote a draft version to active, archiving the previous active version.

    If ANY step fails, draft vectors are reverted to ``state='draft'`` and the previous
    active version remains completely live and searchable.
    """
    cfg = settings or get_settings()
    draft = session.get(DocumentVersion, _version_id(doc_id, version))
    if draft is None or draft.status != "draft":
        raise WorkflowError(f"Draft version v{version} not found for document '{doc_id}'.")

    canary = json.loads(draft.canary_results_json or "{}")
    if draft.chunk_count == 0:
        raise CanaryBlockedError("Cannot publish a draft with zero chunks.")
    if canary.get("blocked"):
        if not override_canary or not override_reason.strip():
            raise CanaryBlockedError(
                canary.get("block_reason")
                or "Publishing blocked by canary gate. Explicit admin override with reason required."
            )

    prev_active = session.execute(
        select(DocumentVersion).where(
            DocumentVersion.doc_id == doc_id,
            DocumentVersion.status == "active",
        )
    ).scalars().first()

    draft_ids = [
        c.chunk_id
        for c in session.execute(
            select(Chunk).where(Chunk.doc_id == doc_id, Chunk.version == version)
        ).scalars().all()
    ]
    now = utc_now_iso()

    # Step 1: flip draft vectors to state="active", published_at=now.
    try:
        vectorstore.update_metadata_fields(draft_ids, {"state": "active", "published_at": now})
        if fail_injector is not None:
            fail_injector("after_draft_activate")

        # Step 2: SQL atomic state transition + audit + dependency re-verification flags.
        if prev_active is not None:
            prev_active.status = "archived"
            prev_active.archived_at = now
        draft.status = "active"
        draft.published_by = actor
        draft.published_at = now

        doc_row = session.get(Document, doc_id)
        if doc_row is not None:
            doc_row.filename = draft.filename
            doc_row.category = draft.category
            doc_row.version = draft.version
            doc_row.status = "active"
            doc_row.chunk_count = draft.chunk_count
            doc_row.content_hash = draft.content_hash
            doc_row.updated_at = now
            doc_row.published_at = now

        affected = _mark_dependents_for_reverification(session, doc_id)
        if canary.get("blocked") and override_canary:
            _write_audit(
                session,
                actor=actor,
                action="canary_override",
                doc_id=doc_id,
                version=version,
                details={"reason": override_reason.strip(), "canary_failed": canary.get("failed")},
            )
        _write_audit(
            session,
            actor=actor,
            action="publish",
            doc_id=doc_id,
            version=version,
            details={
                "previous_version": prev_active.version if prev_active else None,
                "affected": affected,
            },
        )
        if fail_injector is not None:
            fail_injector("before_sql_commit")
        session.commit()
    except Exception:
        session.rollback()
        # Roll back draft vectors so previous active remains the ONLY searchable version.
        vectorstore.update_metadata_fields(draft_ids, {"state": "draft", "published_at": ""})
        raise

    # Step 3: remove previous active version's vectors from Chroma (SQL keeps archived chunks + PDF).
    if prev_active is not None:
        vectorstore.delete_by_doc_version(doc_id, prev_active.version)

    # Step 4: enforce VERSION_RETENTION.
    retention_deleted = _apply_retention(session, doc_id, cfg.version_retention)

    return {
        "status": "published",
        "doc_id": doc_id,
        "version": version,
        "published_at": now,
        "previous_version": prev_active.version if prev_active else None,
        "affected": affected,
        "retention_deleted_versions": retention_deleted,
    }


def restore_version(
    doc_id: str,
    target_version: int,
    *,
    actor: str = "admin",
    session_factory: sessionmaker[Session],
    vectorstore: VectorStore,
    embedder: Embedder,
    settings: Settings | None = None,
    uploads_dir: Path | None = None,
    canary_path: Path | None = None,
) -> dict[str, Any]:
    """Verify stored PDF SHA-256, re-index archived version with reuse, and publish atomically."""
    cfg = settings or get_settings()
    with session_factory() as session:
        archived = session.get(DocumentVersion, _version_id(doc_id, target_version))
        if archived is None or archived.status != "archived":
            raise WorkflowError(f"Archived version v{target_version} not found for '{doc_id}'.")
        stored_path = Path(archived.stored_path) if archived.stored_path else None
        if stored_path is None or not stored_path.is_file():
            raise IntegrityMismatchError(f"Stored PDF for v{target_version} is missing.")
        pdf_bytes = stored_path.read_bytes()
        actual_hash = compute_sha256(pdf_bytes)
        if actual_hash != archived.content_hash:
            raise IntegrityMismatchError(
                f"Stored PDF hash mismatch for v{target_version}: "
                f"expected {archived.content_hash}, got {actual_hash}."
            )
        filename = archived.filename
        category = archived.category
        language = archived.language

        # Create a new draft version carrying the restored PDF content (reusing hashes!).
        existing_versions = session.execute(
            select(DocumentVersion.version).where(DocumentVersion.doc_id == doc_id)
        ).scalars().all()
        doc_row = session.get(Document, doc_id)
        new_version = max([doc_row.version if doc_row else 0, *existing_versions, 0]) + 1
        now = utc_now_iso()
        job_id = uuid.uuid4().hex[:16]
        session.add(
            DocumentVersion(
                version_id=_version_id(doc_id, new_version),
                doc_id=doc_id,
                version=new_version,
                filename=filename,
                category=category,
                language=language,
                status="draft",
                content_hash=actual_hash,
                uploaded_by=actor,
                created_at=now,
            )
        )
        session.add(
            IngestJob(
                job_id=job_id,
                doc_id=doc_id,
                version=new_version,
                status="queued",
                progress_pct=0.0,
                message=f"Restoring archived v{target_version}",
                created_by=actor,
                created_at=now,
            )
        )
        session.commit()

    target_uploads = Path(uploads_dir) if uploads_dir is not None else cfg.uploads_dir
    _execute_draft_job(
        job_id=job_id,
        doc_id=doc_id,
        version=new_version,
        raw_bytes=pdf_bytes,
        filename=filename,
        category=category,
        language=language,
        content_hash=actual_hash,
        uploaded_by=actor,
        session_factory=session_factory,
        vectorstore=vectorstore,
        embedder=embedder,
        settings=cfg,
        uploads_dir=target_uploads,
        canary_path=canary_path,
        lock_already_held=False,
    )

    with session_factory() as session:
        pub = publish_draft(
            doc_id,
            new_version,
            actor=actor,
            override_canary=True,
            override_reason=f"Rollback restore from verified archived v{target_version}",
            session=session,
            vectorstore=vectorstore,
            settings=cfg,
        )
        _write_audit(
            session,
            actor=actor,
            action="rollback",
            doc_id=doc_id,
            version=new_version,
            details={"restored_from_version": target_version},
        )
        session.commit()
    pub["restored_from_version"] = target_version
    return pub


def delete_version(
    doc_id: str,
    version: int,
    *,
    actor: str = "admin",
    session: Session,
    vectorstore: VectorStore,
) -> bool:
    """Delete a non-active (draft, archived, or failed) document version."""
    ver = session.get(DocumentVersion, _version_id(doc_id, version))
    if ver is None:
        return False
    if ver.status == "active":
        raise WorkflowError("Cannot delete the active version; publish another version or delete the whole document.")

    vectorstore.delete_by_doc_version(doc_id, version)
    if ver.stored_path:
        Path(ver.stored_path).unlink(missing_ok=True)
    session.execute(delete(Chunk).where(Chunk.doc_id == doc_id, Chunk.version == version))
    session.delete(ver)
    _write_audit(session, actor=actor, action="delete_version", doc_id=doc_id, version=version)
    session.commit()
    return True


def list_versions(doc_id: str, *, session: Session) -> list[dict[str, Any]]:
    """Return full version history for ``doc_id`` newest first."""
    rows = session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.doc_id == doc_id)
        .order_by(DocumentVersion.version.desc())
    ).scalars().all()
    return [
        {
            "version_id": r.version_id,
            "doc_id": r.doc_id,
            "version": r.version,
            "filename": r.filename,
            "category": r.category,
            "status": r.status,
            "chunk_count": r.chunk_count,
            "reused_chunks": r.reused_chunks,
            "embedded_chunks": r.embedded_chunks,
            "scanned_pages": json.loads(r.scanned_pages_json or "[]"),
            "flagged_chunks": json.loads(r.flagged_chunks_json or "[]"),
            "change_summary": json.loads(r.change_summary_json or "{}"),
            "canary_results": json.loads(r.canary_results_json or "{}"),
            "created_at": r.created_at,
            "published_at": r.published_at,
            "archived_at": r.archived_at,
        }
        for r in rows
    ]


def recover_stale_jobs(session: Session) -> int:
    """Mark any ingest jobs left in ``queued`` or ``processing`` as ``failed`` on startup."""
    stale = session.execute(
        select(IngestJob).where(IngestJob.status.in_(("queued", "processing")))
    ).scalars().all()
    if not stale:
        return 0
    now = utc_now_iso()
    for job in stale:
        job.status = "failed"
        job.progress_pct = 100.0
        job.error = "Interrupted by server restart"
        job.message = "Job marked failed on startup: interrupted while queued or processing."
        job.finished_at = now
    session.commit()
    return len(stale)


def is_ingest_lock_held() -> bool:
    """Return True if the in-process ingest lock is currently held."""
    return _INGEST_LOCK.locked()


def list_recent_jobs(session: Session, *, limit: int = 10) -> list[dict[str, Any]]:
    """Return the most recent ingest jobs ordered newest first."""
    rows = session.execute(
        select(IngestJob).order_by(IngestJob.created_at.desc()).limit(limit)
    ).scalars().all()
    return [
        {
            "job_id": job.job_id,
            "doc_id": job.doc_id,
            "version": job.version,
            "status": job.status,
            "progress_pct": job.progress_pct,
            "message": job.message,
            "error": job.error,
            "reused_chunks": job.reused_chunks,
            "embedded_chunks": job.embedded_chunks,
            "created_at": job.created_at,
            "started_at": job.started_at,
            "finished_at": job.finished_at,
        }
        for job in rows
    ]


def get_job(job_id: str, *, session: Session) -> dict[str, Any] | None:
    """Return current status and progress for an ingest job."""
    job = session.get(IngestJob, job_id)
    if job is None:
        return None
    return {
        "job_id": job.job_id,
        "doc_id": job.doc_id,
        "version": job.version,
        "status": job.status,
        "progress_pct": job.progress_pct,
        "message": job.message,
        "error": job.error,
        "reused_chunks": job.reused_chunks,
        "embedded_chunks": job.embedded_chunks,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }
