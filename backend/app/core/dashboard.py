"""FAQ indexing and Student / Staff dashboard query layer (reused by Streamlit & FastAPI).

Design rules:
- FAQ entries are embedded in Chroma with deterministic ID ``faq:{faq_id}:v1:0`` and
  ``category="faq"`` ONLY when ``verified_by`` is set and ``is_active=True``.
  Deactivating or deleting a row immediately removes its vector.
- Staff aggregate dashboard queries contain NO personal names, contacts, or raw
  question text (staff open an individual ticket when they need question details).

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import json
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.checklist import list_student_checklists
from app.core.embeddings import Embedder
from app.core.recommend import CLOSES_SOON_DAYS, get_scholarship_recommendations
from app.core.safety import InputValidationError, sanitize_text
from app.core.tickets import get_ticket_counts, list_student_tickets
from app.core.vectorstore import VectorStore
from app.db.models import (
    ChatLog,
    Checklist,
    ChecklistItem,
    Chunk,
    Document,
    FaqEntry,
    SavedRecommendation,
    Scholarship,
    Ticket,
    utc_now_iso,
)


def faq_vector_id(faq_id: str) -> str:
    """Return the deterministic Chroma ID for an FAQ entry."""
    return f"faq:{faq_id}:v1:0"


def _sync_faq_vector(
    faq: FaqEntry,
    *,
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
) -> None:
    vec_id = faq_vector_id(faq.faq_id)
    if faq.is_active and faq.verified_by:
        doc_row = session.get(Document, faq.source_doc_id) if faq.source_doc_id else None
        filename = doc_row.filename if doc_row is not None else "staff_verified_faq"
        text = f"Q: {faq.question}\nA: {faq.answer_simple}"
        emb = embedder.embed_texts([text])[0]
        meta = {
            "doc_id": f"faq:{faq.faq_id}",
            "version": 1,
            "filename": filename,
            "page": int(faq.source_page or 1),
            "chunk_index": 0,
            "category": "faq",
            "language": faq.language,
            "content_hash": faq.faq_id,
            "state": "active",
            "published_at": faq.verified_at or utc_now_iso(),
            "uploaded_at": faq.verified_at or utc_now_iso(),
            "flagged": False,
        }
        vectorstore.upsert_records([vec_id], [text], [emb], [meta])
    else:
        vectorstore.delete_by_ids([vec_id])


def create_faq_entry(
    *,
    language: str,
    question: str,
    answer_simple: str,
    source_doc_id: str | None = None,
    source_page: int | None = None,
    verified_by: str | None = None,
    is_active: bool = True,
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
) -> FaqEntry:
    """Create a staff-written simple-language FAQ entry; index only when verified & active."""
    clean_q = sanitize_text(question)
    clean_a = sanitize_text(answer_simple)
    if not clean_q or not clean_a:
        raise InputValidationError("FAQ question and simple answer are required.")

    now = utc_now_iso()
    faq = FaqEntry(
        faq_id=uuid.uuid4().hex[:16],
        language=sanitize_text(language) or "en",
        question=clean_q,
        answer_simple=clean_a,
        source_doc_id=source_doc_id or None,
        source_page=source_page,
        verified_by=sanitize_text(verified_by) if verified_by else None,
        verified_at=now if verified_by else None,
        is_active=is_active,
    )
    session.add(faq)
    session.commit()
    _sync_faq_vector(faq, session=session, vectorstore=vectorstore, embedder=embedder)
    return faq


def verify_faq_entry(
    faq_id: str,
    verified_by: str,
    *,
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
) -> FaqEntry | None:
    """Verify an FAQ entry and index it in Chroma."""
    faq = session.get(FaqEntry, faq_id)
    if faq is None:
        return None
    verifier = sanitize_text(verified_by)
    if not verifier:
        raise InputValidationError("verified_by cannot be empty.")
    faq.verified_by = verifier
    faq.verified_at = utc_now_iso()
    session.commit()
    _sync_faq_vector(faq, session=session, vectorstore=vectorstore, embedder=embedder)
    return faq


def set_faq_active(
    faq_id: str,
    is_active: bool,
    *,
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
) -> FaqEntry | None:
    """Activate or deactivate an FAQ entry (deactivating removes its Chroma vector)."""
    faq = session.get(FaqEntry, faq_id)
    if faq is None:
        return None
    faq.is_active = bool(is_active)
    session.commit()
    _sync_faq_vector(faq, session=session, vectorstore=vectorstore, embedder=embedder)
    return faq


def delete_faq_entry(
    faq_id: str,
    *,
    session: Session,
    vectorstore: VectorStore,
) -> bool:
    """Delete an FAQ entry from both Chroma and SQLite."""
    vectorstore.delete_by_ids([faq_vector_id(faq_id)])
    faq = session.get(FaqEntry, faq_id)
    if faq is None:
        return False
    session.delete(faq)
    session.commit()
    return True


def list_faq_entries(*, session: Session, verified_only: bool = False) -> list[FaqEntry]:
    """List FAQ entries."""
    stmt = select(FaqEntry)
    if verified_only:
        stmt = stmt.where(
            FaqEntry.is_active.is_(True),
            FaqEntry.verified_by.is_not(None),
            FaqEntry.verified_by != "",
        )
    return list(session.execute(stmt.order_by(FaqEntry.language.asc())).scalars().all())


def ticket_to_verified_faq(
    ticket_id: str,
    *,
    language: str,
    answer_simple: str,
    verified_by: str,
    source_doc_id: str | None = None,
    source_page: int | None = None,
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
) -> FaqEntry:
    """Convert a resolved ticket into a verified simple-language FAQ entry."""
    ticket = session.get(Ticket, ticket_id)
    if ticket is None or ticket.status != "resolved":
        raise InputValidationError("Only resolved tickets can be converted into verified FAQs.")
    return create_faq_entry(
        language=language or ticket.language,
        question=ticket.question,
        answer_simple=answer_simple,
        source_doc_id=source_doc_id,
        source_page=source_page,
        verified_by=verified_by,
        is_active=True,
        session=session,
        vectorstore=vectorstore,
        embedder=embedder,
    )


def get_student_overview(
    student_id: str,
    *,
    session: Session,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Build the My Space Overview payload scoped strictly to ``student_id``."""
    cfg = settings or get_settings()
    tickets = list_student_tickets(student_id, session=session, settings=cfg)
    open_tickets = [t for t in tickets if t.status != "resolved"]
    checklists = list_student_checklists(student_id, session=session)
    recs = get_scholarship_recommendations(student_id=student_id, session=session)
    saved_recs = [r for r in recs if r.saved_status in ("saved", "applied")]

    return {
        "open_tickets": open_tickets,
        "ticket_counts": {
            "total": len(tickets),
            "open": len(open_tickets),
            "resolved": len(tickets) - len(open_tickets),
        },
        "checklists": checklists,
        "saved_scholarships": saved_recs,
    }


def get_staff_dashboard_stats(
    *,
    session: Session,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Aggregate staff analytics with ZERO personal names, contacts, or raw question text."""
    cfg = settings or get_settings()
    ticket_counts = get_ticket_counts(session=session, settings=cfg)

    logs = session.execute(select(ChatLog)).scalars().all()
    total_logs = len(logs)
    unanswered_logs = [lg for lg in logs if not lg.answerable]
    thumbs_up = sum(1 for lg in logs if lg.feedback == "up")
    thumbs_down = sum(1 for lg in logs if lg.feedback == "down")
    distances = [lg.top_distance for lg in logs if lg.top_distance is not None]
    latencies = [lg.latency_ms for lg in logs if lg.latency_ms is not None]

    # Knowledge gaps: group unanswered queries by top retrieved document or "no_match" (no LLM).
    gap_buckets: Counter[str] = Counter()
    for lg in unanswered_logs:
        try:
            cids = json.loads(lg.chunk_ids_json or "[]")
        except json.JSONDecodeError:
            cids = []
        if cids:
            doc_prefix = str(cids[0]).split(":v")[0]
            gap_buckets[doc_prefix] += 1
        else:
            gap_buckets["no_matching_document"] += 1

    # Content upkeep.
    all_sch = session.execute(select(Scholarship)).scalars().all()
    today = datetime.now(timezone.utc).date()
    soon_cutoff = today + timedelta(days=CLOSES_SOON_DAYS)
    unverified_sch = [s for s in all_sch if not s.verified_by]
    upcoming_deadlines = []
    for s in all_sch:
        if s.is_active and s.deadline:
            try:
                d = datetime.fromisoformat(s.deadline[:10]).date()
                if today <= d <= soon_cutoff:
                    upcoming_deadlines.append({"scholarship_id": s.scholarship_id, "name": s.name, "deadline": s.deadline})
            except ValueError:
                pass

    flagged_chunks_count = len(
        session.execute(select(Chunk.chunk_id).where(Chunk.flagged.is_(True))).all()
    )
    doc_count = len(session.execute(select(Document.doc_id)).all())

    # Aggregate usage (no PII).
    lang_counts = dict(Counter(lg.detected_language for lg in logs))
    profile_counts = dict(Counter(lg.profile for lg in logs))
    rec_status_counts = dict(
        Counter(r.status for r in session.execute(select(SavedRecommendation)).scalars().all())
    )
    all_cl_items = session.execute(select(ChecklistItem)).scalars().all()
    cl_total = len(all_cl_items)
    cl_done = sum(1 for i in all_cl_items if i.done)
    cl_count = len(session.execute(select(Checklist.checklist_id)).all())

    return {
        "ticket_counts": ticket_counts,
        "knowledge_gaps": dict(gap_buckets.most_common(10)),
        "answer_quality": {
            "total_queries": total_logs,
            "unanswered_count": len(unanswered_logs),
            "refusal_rate": round(len(unanswered_logs) / total_logs, 4) if total_logs else 0.0,
            "thumbs_up": thumbs_up,
            "thumbs_down": thumbs_down,
            "avg_top_distance": round(float(np.mean(distances)), 4) if distances else None,
            "p50_latency_ms": round(float(np.percentile(latencies, 50)), 2) if latencies else None,
            "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2) if latencies else None,
        },
        "content_upkeep": {
            "documents_total": doc_count,
            "unverified_scholarships": len(unverified_sch),
            "deadlines_next_30_days": upcoming_deadlines,
            "flagged_chunks_count": flagged_chunks_count,
        },
        "aggregate_usage": {
            "queries_by_language": lang_counts,
            "queries_by_profile": profile_counts,
            "recommendation_actions": rec_status_counts,
            "checklists_created": cl_count,
            "checklist_completion_rate": round(cl_done / cl_total, 4) if cl_total else 0.0,
        },
    }
