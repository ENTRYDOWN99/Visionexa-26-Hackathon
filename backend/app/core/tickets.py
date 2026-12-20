"""Ticket state machine, timeline events, My Space access-code auth, and staff board queries.

Design rules:
- State machine:
    * new -> open (student or system, on creation)
    * open -> in_review (staff or admin)
    * open | in_review -> resolved (staff or admin, reply REQUIRED)
    * resolved -> open (student follow-up reply)
  Illegal transitions raise ``InvalidTransitionError``.
- Every reply and status change writes an immutable ``ticket_events`` row.
- ``public_code`` is ``TKT-XXXX-YYYY`` generated from ``secrets.token_urlsafe``
  (never derived from a counter).
- Opt-in ``student_profiles`` store only the SHA-256 hash of a
  ``secrets.token_urlsafe`` access code; the raw code is returned ONCE on creation.
- Access-code authentication is rate-limited per IP per hour by
  ``ACCESS_CODE_MAX_ATTEMPTS``.
- Every student-scoped query strictly filters by authenticated ``student_id``.

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.safety import InputValidationError, sanitize_text
from app.db.models import (
    VALID_TICKET_REASONS,
    StudentProfile,
    Ticket,
    TicketEvent,
    utc_now_iso,
)

# Allowed transitions keyed by (current_status, next_status) -> permitted actor roles.
_ALLOWED_TRANSITIONS: dict[tuple[str, str], frozenset[str]] = {
    ("open", "in_review"): frozenset({"staff", "admin"}),
    ("open", "resolved"): frozenset({"staff", "admin"}),
    ("in_review", "resolved"): frozenset({"staff", "admin"}),
    ("resolved", "open"): frozenset({"student"}),
}

_SAFE_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_RATE_WINDOW_SECONDS = 3600.0


class TicketError(RuntimeError):
    """Base error for ticket operations."""


class InvalidTransitionError(TicketError):
    """Raised on illegal state-machine transitions or missing required replies."""


class TicketAccessError(TicketError):
    """Raised when a student tries to access or modify another student's ticket."""


class RateLimitError(TicketError):
    """Raised when an IP exceeds ACCESS_CODE_MAX_ATTEMPTS within 1 hour."""


@dataclass(frozen=True)
class TicketView:
    """Read-only view of a ticket enriched with age flags and timeline events."""

    ticket_id: str
    public_code: str
    student_id: str | None
    contact: str
    language: str
    question: str
    question_en: str | None
    ai_answer: str | None
    sources: list[dict[str, Any]]
    reason: str
    status: str
    assignee: str | None
    created_at: str
    updated_at: str
    resolved_at: str | None
    age_days: float
    is_aged: bool
    is_sensitive: bool
    events: list[dict[str, str]]


class AccessCodeRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client IP."""

    def __init__(self, window_seconds: float = _RATE_WINDOW_SECONDS) -> None:
        self._window = window_seconds
        self._lock = threading.Lock()
        self._attempts: dict[str, deque[float]] = {}

    def check_and_record(self, client_ip: str, max_attempts: int) -> None:
        now = time.monotonic()
        cutoff = now - self._window
        key = (client_ip or "local").strip() or "local"
        with self._lock:
            bucket = self._attempts.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_attempts:
                raise RateLimitError(
                    f"Too many access-code attempts from this IP ({max_attempts} per hour limit). "
                    "Please try again later."
                )
            bucket.append(now)

    def reset(self, client_ip: str | None = None) -> None:
        with self._lock:
            if client_ip is None:
                self._attempts.clear()
            else:
                self._attempts.pop(client_ip, None)


_default_rate_limiter = AccessCodeRateLimiter()


def hash_access_code(raw_code: str) -> str:
    """Return lowercase SHA-256 hex digest of an access code."""
    return hashlib.sha256(raw_code.strip().encode("utf-8")).hexdigest()


def generate_public_code() -> str:
    """Generate a non-sequential ticket tracking code from ``secrets.token_urlsafe``."""
    raw = ""
    while len(raw) < 8:
        chunk = secrets.token_urlsafe(9).upper()
        raw += "".join(ch for ch in chunk if ch in _SAFE_CODE_ALPHABET)
    return f"TKT-{raw[:4]}-{raw[4:8]}"


def _unique_public_code(session: Session) -> str:
    for _ in range(20):
        candidate = generate_public_code()
        exists = session.execute(
            select(Ticket.ticket_id).where(Ticket.public_code == candidate)
        ).first()
        if exists is None:
            return candidate
    raise TicketError("Could not generate a unique ticket public code.")


def verify_admin_password(password: str, settings: Settings | None = None) -> bool:
    """Constant-time check against ``ADMIN_PASSWORD`` from settings (sprint stage)."""
    cfg = settings or get_settings()
    if not password or not cfg.admin_password:
        return False
    return hmac.compare_digest(password.encode("utf-8"), cfg.admin_password.encode("utf-8"))


def _parse_iso(ts: str) -> datetime:
    try:
        dt = datetime.fromisoformat(ts)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def _to_ticket_view(ticket: Ticket, *, warn_days: int) -> TicketView:
    now = datetime.now(timezone.utc)
    created_dt = _parse_iso(ticket.created_at)
    age_days = max(0.0, (now - created_dt).total_seconds() / 86400.0)
    is_aged = ticket.status != "resolved" and age_days >= float(warn_days)
    try:
        sources = json.loads(ticket.sources_json or "[]")
        if not isinstance(sources, list):
            sources = []
    except json.JSONDecodeError:
        sources = []

    events = [
        {
            "event_id": ev.event_id,
            "actor_role": ev.actor_role,
            "event_type": ev.event_type,
            "body": ev.body,
            "created_at": ev.created_at,
        }
        for ev in sorted(ticket.events, key=lambda e: e.created_at)
    ]
    return TicketView(
        ticket_id=ticket.ticket_id,
        public_code=ticket.public_code,
        student_id=ticket.student_id,
        contact=ticket.contact,
        language=ticket.language,
        question=ticket.question,
        question_en=ticket.question_en,
        ai_answer=ticket.ai_answer,
        sources=sources,
        reason=ticket.reason,
        status=ticket.status,
        assignee=ticket.assignee,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        resolved_at=ticket.resolved_at,
        age_days=round(age_days, 2),
        is_aged=is_aged,
        is_sensitive=ticket.reason == "sensitive",
        events=events,
    )


def create_student_profile(
    *,
    session: Session,
    language: str = "en",
    degree_level: str = "",
    category: str = "",
    state: str = "",
    income_bracket: float | None = None,
    interests: list[str] | None = None,
) -> tuple[StudentProfile, str]:
    """Create an opt-in My Space profile and return ``(profile, raw_access_code)``.

    The raw access code is returned ONCE and only its SHA-256 hash is persisted.
    """
    raw_code = secrets.token_urlsafe(16)
    code_hash = hash_access_code(raw_code)
    profile = StudentProfile(
        student_id=uuid.uuid4().hex[:16],
        access_code_hash=code_hash,
        language=sanitize_text(language) or "en",
        degree_level=sanitize_text(degree_level),
        category=sanitize_text(category),
        state=sanitize_text(state),
        income_bracket=income_bracket,
        interests=json.dumps([sanitize_text(i) for i in (interests or []) if sanitize_text(i)]),
        created_at=utc_now_iso(),
    )
    session.add(profile)
    session.commit()
    return profile, raw_code


def authenticate_student(
    access_code: str,
    *,
    session: Session,
    client_ip: str = "local",
    settings: Settings | None = None,
    rate_limiter: AccessCodeRateLimiter | None = None,
) -> StudentProfile | None:
    """Authenticate a student profile by access code with per-IP hourly rate limiting."""
    cfg = settings or get_settings()
    limiter = rate_limiter or _default_rate_limiter
    limiter.check_and_record(client_ip, max_attempts=cfg.access_code_max_attempts)

    cleaned = (access_code or "").strip()
    if not cleaned:
        return None
    code_hash = hash_access_code(cleaned)
    return session.execute(
        select(StudentProfile).where(StudentProfile.access_code_hash == code_hash)
    ).scalars().first()


def create_ticket(
    *,
    question: str,
    reason: str,
    language: str = "en",
    contact: str = "",
    student_id: str | None = None,
    question_en: str | None = None,
    ai_answer: str | None = None,
    sources: list[dict[str, Any]] | None = None,
    actor_role: str = "student",
    session: Session,
    settings: Settings | None = None,
) -> TicketView:
    """Create a new ticket in status ``open`` and write the initial ``created`` event."""
    cfg = settings or get_settings()
    if reason not in VALID_TICKET_REASONS:
        raise InputValidationError(
            f"Invalid ticket reason {reason!r}. Allowed: {VALID_TICKET_REASONS}."
        )
    if actor_role not in ("student", "system", "staff", "admin"):
        raise InputValidationError(f"Invalid actor_role {actor_role!r}.")

    clean_q = sanitize_text(question)
    if not clean_q:
        raise InputValidationError("Ticket question cannot be empty.")
    clean_q_en = sanitize_text(question_en) if question_en else None
    clean_contact = sanitize_text(contact)[:256]

    now = utc_now_iso()
    ticket = Ticket(
        ticket_id=uuid.uuid4().hex[:16],
        public_code=_unique_public_code(session),
        student_id=student_id,
        contact=clean_contact,
        language=sanitize_text(language)[:16] or "en",
        question=clean_q,
        question_en=clean_q_en,
        ai_answer=ai_answer,
        sources_json=json.dumps(sources or []),
        reason=reason,
        status="open",
        assignee=None,
        created_at=now,
        updated_at=now,
        resolved_at=None,
    )
    event = TicketEvent(
        event_id=uuid.uuid4().hex[:16],
        ticket_id=ticket.ticket_id,
        actor_role=actor_role,
        event_type="created",
        body=f"Ticket created ({reason}).",
        created_at=now,
    )
    session.add(ticket)
    session.flush()
    session.add(event)
    session.commit()
    session.refresh(ticket)
    return _to_ticket_view(ticket, warn_days=cfg.ticket_age_warn_days)


def get_ticket_by_code(
    public_code: str,
    *,
    session: Session,
    settings: Settings | None = None,
) -> TicketView | None:
    """Look up a single ticket anonymously by its unguessable ``public_code``."""
    cfg = settings or get_settings()
    code = (public_code or "").strip().upper()
    if not code:
        return None
    ticket = session.execute(
        select(Ticket).where(Ticket.public_code == code)
    ).scalars().first()
    if ticket is None:
        return None
    return _to_ticket_view(ticket, warn_days=cfg.ticket_age_warn_days)


def list_student_tickets(
    student_id: str,
    *,
    session: Session,
    settings: Settings | None = None,
) -> list[TicketView]:
    """Return ONLY tickets owned by ``student_id``, ordered most recently updated first."""
    cfg = settings or get_settings()
    rows = session.execute(
        select(Ticket)
        .where(Ticket.student_id == student_id)
        .order_by(Ticket.updated_at.desc())
    ).scalars().all()
    return [_to_ticket_view(t, warn_days=cfg.ticket_age_warn_days) for t in rows]


def get_student_ticket(
    ticket_id: str,
    student_id: str,
    *,
    session: Session,
    settings: Settings | None = None,
) -> TicketView | None:
    """Fetch a single ticket ONLY if owned by ``student_id`` (returns None otherwise)."""
    cfg = settings or get_settings()
    ticket = session.execute(
        select(Ticket).where(Ticket.ticket_id == ticket_id, Ticket.student_id == student_id)
    ).scalars().first()
    if ticket is None:
        return None
    return _to_ticket_view(ticket, warn_days=cfg.ticket_age_warn_days)


def student_reply_ticket(
    ticket_id: str,
    student_id: str,
    body: str,
    *,
    session: Session,
    settings: Settings | None = None,
) -> TicketView:
    """Append a student follow-up reply. Reopens the ticket if it was ``resolved``."""
    cfg = settings or get_settings()
    ticket = session.get(Ticket, ticket_id)
    if ticket is None or ticket.student_id != student_id:
        raise TicketAccessError("Ticket not found or does not belong to this student.")

    clean_body = sanitize_text(body)
    if not clean_body:
        raise InputValidationError("Follow-up message cannot be empty.")

    now = utc_now_iso()
    session.add(
        TicketEvent(
            event_id=uuid.uuid4().hex[:16],
            ticket_id=ticket.ticket_id,
            actor_role="student",
            event_type="reply",
            body=clean_body,
            created_at=now,
        )
    )

    if ticket.status == "resolved":
        _validate_transition(ticket.status, "open", "student")
        ticket.status = "open"
        ticket.resolved_at = None
        session.add(
            TicketEvent(
                event_id=uuid.uuid4().hex[:16],
                ticket_id=ticket.ticket_id,
                actor_role="student",
                event_type="status_change",
                body="Reopened by student follow-up (resolved -> open).",
                created_at=now,
            )
        )

    ticket.updated_at = now
    session.commit()
    session.refresh(ticket)
    return _to_ticket_view(ticket, warn_days=cfg.ticket_age_warn_days)


def _validate_transition(current_status: str, next_status: str, actor_role: str) -> None:
    allowed_roles = _ALLOWED_TRANSITIONS.get((current_status, next_status))
    if allowed_roles is None:
        raise InvalidTransitionError(
            f"Illegal ticket transition: {current_status} -> {next_status}."
        )
    if actor_role not in allowed_roles:
        raise InvalidTransitionError(
            f"Role '{actor_role}' is not permitted to transition {current_status} -> {next_status}."
        )


def staff_update_ticket(
    ticket_id: str,
    *,
    actor_role: str = "staff",
    reply_body: str | None = None,
    new_status: str | None = None,
    assignee: str | None = None,
    session: Session,
    settings: Settings | None = None,
) -> TicketView:
    """Apply a staff/admin reply, assignee change, and/or validated status transition."""
    cfg = settings or get_settings()
    if actor_role not in ("staff", "admin"):
        raise InvalidTransitionError("Only staff or admin may perform staff ticket actions.")

    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise TicketError(f"Ticket '{ticket_id}' not found.")

    clean_reply = sanitize_text(reply_body) if reply_body else ""
    if new_status is not None and new_status != ticket.status:
        _validate_transition(ticket.status, new_status, actor_role)
        if new_status == "resolved" and not clean_reply:
            raise InvalidTransitionError("A staff reply is required before resolving a ticket.")

    if new_status == ticket.status and not clean_reply and assignee is None:
        raise InvalidTransitionError(
            f"Illegal ticket transition: {ticket.status} -> {new_status}."
        )

    now = utc_now_iso()
    changed = False

    if assignee is not None:
        clean_assignee = sanitize_text(assignee)[:128] or None
        if clean_assignee != ticket.assignee:
            ticket.assignee = clean_assignee
            changed = True

    if clean_reply:
        session.add(
            TicketEvent(
                event_id=uuid.uuid4().hex[:16],
                ticket_id=ticket.ticket_id,
                actor_role=actor_role,
                event_type="reply",
                body=clean_reply,
                created_at=now,
            )
        )
        changed = True

    if new_status is not None and new_status != ticket.status:
        old_status = ticket.status
        ticket.status = new_status
        if new_status == "resolved":
            ticket.resolved_at = now
        session.add(
            TicketEvent(
                event_id=uuid.uuid4().hex[:16],
                ticket_id=ticket.ticket_id,
                actor_role=actor_role,
                event_type="status_change",
                body=f"Status changed ({old_status} -> {new_status}).",
                created_at=now,
            )
        )
        changed = True

    if changed:
        ticket.updated_at = now
        session.commit()
        session.refresh(ticket)

    return _to_ticket_view(ticket, warn_days=cfg.ticket_age_warn_days)


def list_staff_tickets(
    *,
    session: Session,
    status: str | None = None,
    settings: Settings | None = None,
) -> list[TicketView]:
    """List tickets for the staff board: sensitive tickets FIRST, then oldest created."""
    cfg = settings or get_settings()
    stmt = select(Ticket)
    if status and status != "all":
        stmt = stmt.where(Ticket.status == status)
    rows = session.execute(stmt).scalars().all()
    views = [_to_ticket_view(t, warn_days=cfg.ticket_age_warn_days) for t in rows]
    # Sensitive first, then non-resolved before resolved, then oldest first.
    views.sort(
        key=lambda v: (
            0 if v.is_sensitive else 1,
            0 if v.status != "resolved" else 1,
            v.created_at,
        )
    )
    return views


def get_ticket_counts(*, session: Session, settings: Settings | None = None) -> dict[str, int]:
    """Return aggregate ticket counts for the staff ticket board."""
    cfg = settings or get_settings()
    views = list_staff_tickets(session=session, settings=cfg)
    return {
        "total": len(views),
        "open": sum(1 for v in views if v.status == "open"),
        "in_review": sum(1 for v in views if v.status == "in_review"),
        "resolved": sum(1 for v in views if v.status == "resolved"),
        "sensitive_open": sum(1 for v in views if v.is_sensitive and v.status != "resolved"),
        "aged_open": sum(1 for v in views if v.is_aged),
    }
