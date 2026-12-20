"""Unit tests for ticket state machine, student isolation, rate limits, and staff board."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.tickets import (
    AccessCodeRateLimiter,
    InvalidTransitionError,
    RateLimitError,
    TicketAccessError,
    authenticate_student,
    create_student_profile,
    create_ticket,
    get_student_ticket,
    get_ticket_by_code,
    get_ticket_counts,
    list_staff_tickets,
    list_student_tickets,
    staff_update_ticket,
    student_reply_ticket,
    verify_admin_password,
)
from app.db.models import Ticket
from app.db.session import create_db_engine, init_db


def _setup_db(tmp_path: Path, **cfg_overrides):
    defaults = {
        "_env_file": None,
        "database_url": f"sqlite:///{(tmp_path / 'tickets.db').as_posix()}",
        "admin_password": "secret-admin-pass",
        "ticket_age_warn_days": 3,
        "access_code_max_attempts": 3,
    }
    defaults.update(cfg_overrides)
    cfg = Settings(**defaults)
    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    return cfg, engine


def test_ticket_lifecycle_and_public_code_tracking(tmp_path: Path) -> None:
    cfg, engine = _setup_db(tmp_path)
    try:
        with Session(engine) as session:
            student, _ = create_student_profile(session=session, language="en")
            t = create_ticket(
                question="When is the Semester III exam form deadline?",
                reason="low_confidence",
                student_id=student.student_id,
                contact="stu@example.edu",
                ai_answer=None,
                sources=[],
                session=session,
                settings=cfg,
            )
            assert t.public_code.startswith("TKT-")
            assert t.status == "open"
            assert len(t.events) == 1
            assert t.events[0]["event_type"] == "created"

            # Track by public_code (case-insensitive)
            tracked = get_ticket_by_code(t.public_code.lower(), session=session, settings=cfg)
            assert tracked is not None
            assert tracked.ticket_id == t.ticket_id

            # Staff moves open -> in_review
            t = staff_update_ticket(
                t.ticket_id,
                assignee="exam-cell",
                new_status="in_review",
                session=session,
                settings=cfg,
            )
            assert t.status == "in_review"
            assert t.assignee == "exam-cell"

            # Resolving without reply must fail
            with pytest.raises(InvalidTransitionError, match="reply is required"):
                staff_update_ticket(
                    t.ticket_id,
                    new_status="resolved",
                    reply_body="   ",
                    session=session,
                    settings=cfg,
                )

            # Staff resolves with reply
            t = staff_update_ticket(
                t.ticket_id,
                new_status="resolved",
                reply_body="Exam forms close on 15 October per the Exam Cell notice.",
                session=session,
                settings=cfg,
            )
            assert t.status == "resolved"
            assert t.resolved_at is not None

            # Student follow-up reply reopens resolved -> open
            t = student_reply_ticket(
                t.ticket_id,
                student.student_id,
                "Thank you — is there a late fee window?",
                session=session,
                settings=cfg,
            )
            assert t.status == "open"
            assert t.resolved_at is None
            assert len(t.events) >= 5
    finally:
        engine.dispose()


def test_illegal_transitions_raise(tmp_path: Path) -> None:
    cfg, engine = _setup_db(tmp_path)
    try:
        with Session(engine) as session:
            t = create_ticket(
                question="Library hours on Saturday?",
                reason="user_request",
                session=session,
                settings=cfg,
            )
            # Same-state transition with no reply
            with pytest.raises(InvalidTransitionError):
                staff_update_ticket(t.ticket_id, new_status="open", session=session, settings=cfg)

            t = staff_update_ticket(t.ticket_id, new_status="in_review", session=session, settings=cfg)
            # in_review -> open is illegal
            with pytest.raises(InvalidTransitionError):
                staff_update_ticket(t.ticket_id, new_status="open", session=session, settings=cfg)

            t = staff_update_ticket(
                t.ticket_id,
                new_status="resolved",
                reply_body="Open 9am to 4pm.",
                session=session,
                settings=cfg,
            )
            # resolved -> in_review is illegal
            with pytest.raises(InvalidTransitionError):
                staff_update_ticket(t.ticket_id, new_status="in_review", session=session, settings=cfg)
            # student role cannot resolve tickets
            with pytest.raises(InvalidTransitionError):
                staff_update_ticket(
                    t.ticket_id,
                    actor_role="student",
                    new_status="resolved",
                    reply_body="Done",
                    session=session,
                    settings=cfg,
                )
    finally:
        engine.dispose()


def test_student_cannot_read_or_reply_to_another_students_ticket(tmp_path: Path) -> None:
    cfg, engine = _setup_db(tmp_path)
    try:
        with Session(engine) as session:
            stu_a, code_a = create_student_profile(session=session, language="en")
            stu_b, code_b = create_student_profile(session=session, language="hi")
            assert code_a != code_b
            # Raw access code must never be stored in the DB hash column.
            assert stu_a.access_code_hash != code_a

            t_a = create_ticket(
                question="Student A private question",
                reason="sensitive",
                student_id=stu_a.student_id,
                session=session,
                settings=cfg,
            )
            t_b = create_ticket(
                question="Student B private question",
                reason="user_request",
                student_id=stu_b.student_id,
                session=session,
                settings=cfg,
            )

            assert [t.ticket_id for t in list_student_tickets(stu_a.student_id, session=session, settings=cfg)] == [t_a.ticket_id]
            assert [t.ticket_id for t in list_student_tickets(stu_b.student_id, session=session, settings=cfg)] == [t_b.ticket_id]
            assert get_student_ticket(t_b.ticket_id, stu_a.student_id, session=session, settings=cfg) is None

            with pytest.raises(TicketAccessError):
                student_reply_ticket(
                    t_b.ticket_id,
                    stu_a.student_id,
                    "Trying to hijack B's ticket",
                    session=session,
                    settings=cfg,
                )
    finally:
        engine.dispose()


def test_access_code_auth_is_rate_limited(tmp_path: Path) -> None:
    cfg, engine = _setup_db(tmp_path, access_code_max_attempts=3)
    limiter = AccessCodeRateLimiter()
    try:
        with Session(engine) as session:
            stu, raw_code = create_student_profile(session=session)
            assert authenticate_student("wrong-1", session=session, client_ip="10.0.0.5", settings=cfg, rate_limiter=limiter) is None
            assert authenticate_student("wrong-2", session=session, client_ip="10.0.0.5", settings=cfg, rate_limiter=limiter) is None
            found = authenticate_student(raw_code, session=session, client_ip="10.0.0.5", settings=cfg, rate_limiter=limiter)
            assert found is not None and found.student_id == stu.student_id

            # 4th attempt within the same hour is locked out
            with pytest.raises(RateLimitError):
                authenticate_student(raw_code, session=session, client_ip="10.0.0.5", settings=cfg, rate_limiter=limiter)

            # Different IP is unaffected
            other = authenticate_student(raw_code, session=session, client_ip="10.0.0.6", settings=cfg, rate_limiter=limiter)
            assert other is not None
    finally:
        engine.dispose()


def test_staff_board_orders_sensitive_first_and_flags_aged_tickets(tmp_path: Path) -> None:
    cfg, engine = _setup_db(tmp_path, ticket_age_warn_days=3)
    try:
        with Session(engine) as session:
            t_old = create_ticket(
                question="Old general ticket",
                reason="low_confidence",
                session=session,
                settings=cfg,
            )
            row_old = session.get(Ticket, t_old.ticket_id)
            row_old.created_at = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
            session.commit()

            t_sens = create_ticket(
                question="Urgent ragging issue",
                reason="sensitive",
                session=session,
                settings=cfg,
            )

            board = list_staff_tickets(session=session, settings=cfg)
            assert board[0].ticket_id == t_sens.ticket_id
            assert board[0].is_sensitive is True
            assert board[1].ticket_id == t_old.ticket_id
            assert board[1].is_aged is True

            counts = get_ticket_counts(session=session, settings=cfg)
            assert counts["total"] == 2
            assert counts["open"] == 2
            assert counts["sensitive_open"] == 1
            assert counts["aged_open"] == 1

            assert verify_admin_password("secret-admin-pass", settings=cfg) is True
            assert verify_admin_password("wrong", settings=cfg) is False
    finally:
        engine.dispose()
