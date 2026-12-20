"""SQL-backed scholarship recommendations, student actions, and resource/support retrieval.

Rules:
- Eligibility, deadlines, and match reasons are decided strictly in Python/SQL —
  never by LLM judgment.
- Only active scholarships with ``verified_by`` set and non-expired deadlines are
  eligible for student recommendations.
- Empty JSON array ``"[]"`` in ``degree_levels``, ``categories``, or ``states``
  means "any".
- Student Save / Applied / Dismiss statuses are strictly scoped to ``student_id``.

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.embeddings import Embedder
from app.core.safety import InputValidationError, sanitize_text
from app.core.vectorstore import VectorStore
from app.db.models import (
    VALID_SAVED_REC_STATUSES,
    Chunk,
    Document,
    SavedRecommendation,
    Scholarship,
    StudentProfile,
    utc_now_iso,
)

CLOSES_SOON_DAYS = 30


@dataclass(frozen=True)
class ScholarshipMatch:
    """Verified scholarship match with deterministic code-computed reasons."""

    scholarship_id: str
    name: str
    provider: str
    description: str
    deadline: str | None
    closes_soon: bool
    apply_url: str
    source_doc_id: str | None
    source_filename: str | None
    source_page: int | None
    source_snippet: str | None
    match_reasons: tuple[str, ...]
    saved_status: str | None


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except json.JSONDecodeError:
        pass
    return []


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    text = raw.strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _fetch_source_citation(
    session: Session,
    source_doc_id: str | None,
    source_page: int | None,
) -> tuple[str | None, str | None]:
    """Fetch source filename and first matching chunk snippet from SQL."""
    if not source_doc_id:
        return None, None
    doc = session.get(Document, source_doc_id)
    filename = doc.filename if doc is not None else None
    snippet = None
    if source_page is not None:
        chunk = session.execute(
            select(Chunk)
            .where(Chunk.doc_id == source_doc_id, Chunk.page == source_page)
            .order_by(Chunk.chunk_index.asc())
        ).scalars().first()
        if chunk is not None:
            snippet = chunk.text[:280]
    return filename, snippet


def create_scholarship(
    *,
    name: str,
    provider: str = "",
    description: str = "",
    degree_levels: list[str] | None = None,
    categories: list[str] | None = None,
    states: list[str] | None = None,
    max_family_income: float | None = None,
    min_marks_pct: float | None = None,
    deadline: str | None = None,
    apply_url: str = "",
    source_doc_id: str | None = None,
    source_page: int | None = None,
    verified_by: str | None = None,
    is_active: bool = True,
    session: Session,
) -> Scholarship:
    """Insert a scholarship record. It remains hidden from students until verified."""
    clean_name = sanitize_text(name)
    if not clean_name:
        raise InputValidationError("Scholarship name cannot be empty.")

    now = utc_now_iso()
    row = Scholarship(
        scholarship_id=uuid.uuid4().hex[:16],
        name=clean_name,
        provider=sanitize_text(provider),
        description=sanitize_text(description),
        degree_levels=json.dumps([sanitize_text(x) for x in (degree_levels or []) if sanitize_text(x)]),
        categories=json.dumps([sanitize_text(x) for x in (categories or []) if sanitize_text(x)]),
        states=json.dumps([sanitize_text(x) for x in (states or []) if sanitize_text(x)]),
        max_family_income=max_family_income,
        min_marks_pct=min_marks_pct,
        deadline=deadline.strip()[:10] if deadline and deadline.strip() else None,
        apply_url=apply_url.strip(),
        source_doc_id=source_doc_id or None,
        source_page=source_page,
        verified_by=sanitize_text(verified_by) if verified_by else None,
        verified_at=now if verified_by else None,
        is_active=is_active,
    )
    session.add(row)
    session.commit()
    return row


def verify_scholarship(scholarship_id: str, verified_by: str, *, session: Session) -> Scholarship | None:
    """Mark a scholarship verified by staff so it becomes eligible for recommendations."""
    row = session.get(Scholarship, scholarship_id)
    if row is None:
        return None
    verifier = sanitize_text(verified_by)
    if not verifier:
        raise InputValidationError("verified_by cannot be empty.")
    row.verified_by = verifier
    row.verified_at = utc_now_iso()
    session.commit()
    return row


def list_all_scholarships(*, session: Session) -> list[Scholarship]:
    """List all scholarships for admin management (including unverified)."""
    return list(session.execute(select(Scholarship).order_by(Scholarship.name.asc())).scalars().all())


def set_recommendation_status(
    student_id: str,
    scholarship_id: str,
    status: str,
    *,
    session: Session,
) -> SavedRecommendation:
    """Save, mark Applied, or Dismiss a scholarship for ``student_id``."""
    if status not in VALID_SAVED_REC_STATUSES:
        raise InputValidationError(
            f"Invalid status {status!r}. Allowed: {VALID_SAVED_REC_STATUSES}."
        )
    if session.get(StudentProfile, student_id) is None:
        raise InputValidationError("Student profile not found.")
    if session.get(Scholarship, scholarship_id) is None:
        raise InputValidationError("Scholarship not found.")

    existing = session.get(SavedRecommendation, (student_id, scholarship_id))
    now = utc_now_iso()
    if existing is None:
        existing = SavedRecommendation(
            student_id=student_id,
            scholarship_id=scholarship_id,
            status=status,
            saved_at=now,
        )
        session.add(existing)
    else:
        existing.status = status
        existing.saved_at = now
    session.commit()
    return existing


def get_scholarship_recommendations(
    student_id: str | None = None,
    *,
    degree_level: str = "",
    category: str = "",
    state: str = "",
    income_bracket: float | None = None,
    marks_pct: float | None = None,
    include_dismissed: bool = False,
    today: date | None = None,
    session: Session,
) -> list[ScholarshipMatch]:
    """Filter active, verified, non-expired scholarships using deterministic SQL/code rules."""
    ref_today = today or datetime.now(timezone.utc).date()

    saved_map: dict[str, str] = {}
    if student_id:
        profile = session.get(StudentProfile, student_id)
        if profile is not None:
            degree_level = degree_level or profile.degree_level
            category = category or profile.category
            state = state or profile.state
            if income_bracket is None:
                income_bracket = profile.income_bracket
        saved_rows = session.execute(
            select(SavedRecommendation).where(SavedRecommendation.student_id == student_id)
        ).scalars().all()
        saved_map = {r.scholarship_id: r.status for r in saved_rows}

    deg_l = degree_level.strip().lower()
    cat_l = category.strip().lower()
    state_l = state.strip().lower()

    # SQL strictly restricts to active AND verified rows.
    rows = session.execute(
        select(Scholarship).where(
            Scholarship.is_active.is_(True),
            Scholarship.verified_by.is_not(None),
            Scholarship.verified_by != "",
        )
    ).scalars().all()

    matches: list[tuple[tuple[int, str], ScholarshipMatch]] = []
    for sch in rows:
        saved_status = saved_map.get(sch.scholarship_id)
        if saved_status == "dismissed" and not include_dismissed:
            continue

        dl_date = _parse_date(sch.deadline)
        if dl_date is not None and dl_date < ref_today:
            continue
        closes_soon = dl_date is not None and (dl_date - ref_today).days <= CLOSES_SOON_DAYS

        reasons: list[str] = []

        deg_list = [x.lower() for x in _parse_json_list(sch.degree_levels)]
        if deg_list:
            if not deg_l or deg_l not in deg_list:
                continue
            reasons.append(f"Degree matches ({degree_level})")
        else:
            reasons.append("Open to any degree level")

        cat_list = [x.lower() for x in _parse_json_list(sch.categories)]
        if cat_list:
            if not cat_l or cat_l not in cat_list:
                continue
            reasons.append(f"Category matches ({category})")
        else:
            reasons.append("Open to any category")

        state_list = [x.lower() for x in _parse_json_list(sch.states)]
        if state_list:
            if not state_l or state_l not in state_list:
                continue
            reasons.append(f"State matches ({state})")
        else:
            reasons.append("Open to any state")

        if sch.max_family_income is not None and income_bracket is not None:
            if income_bracket > sch.max_family_income:
                continue
            reasons.append(f"Family income within cap ({sch.max_family_income:,.0f})")

        if sch.min_marks_pct is not None and marks_pct is not None:
            if marks_pct < sch.min_marks_pct:
                continue
            reasons.append(f"Meets minimum marks ({sch.min_marks_pct}%)")

        filename, snippet = _fetch_source_citation(session, sch.source_doc_id, sch.source_page)
        sort_key = (0, dl_date.isoformat()) if dl_date is not None else (1, "9999-12-31")
        matches.append(
            (
                sort_key,
                ScholarshipMatch(
                    scholarship_id=sch.scholarship_id,
                    name=sch.name,
                    provider=sch.provider,
                    description=sch.description,
                    deadline=sch.deadline,
                    closes_soon=closes_soon,
                    apply_url=sch.apply_url,
                    source_doc_id=sch.source_doc_id,
                    source_filename=filename,
                    source_page=sch.source_page,
                    source_snippet=snippet,
                    match_reasons=tuple(reasons),
                    saved_status=saved_status,
                ),
            )
        )

    matches.sort(key=lambda pair: (pair[0], pair[1].name.lower()))
    return [m for _, m in matches]


def retrieve_resources_or_support(
    category: str,
    *,
    interests: list[str] | None = None,
    embedder: Embedder,
    vectorstore: VectorStore,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve learning resources or support services filtered by category and interests."""
    if category not in ("resource", "support"):
        raise InputValidationError("Category must be 'resource' or 'support'.")
    query_text = (
        " ".join(x.strip() for x in (interests or []) if x.strip())
        or ("student learning resources study guide" if category == "resource" else "student support services counseling help")
    )
    vec = embedder.embed_query(query_text)
    hits = vectorstore.query(
        query_embedding=vec,
        n_results=top_k,
        where={"$and": [{"state": "active"}, {"category": category}]},
    )
    return [
        {
            "chunk_id": h["chunk_id"],
            "filename": h["metadata"].get("filename"),
            "page": h["metadata"].get("page"),
            "snippet": str(h["document"])[:300],
            "distance": h["distance"],
        }
        for h in hits
    ]
