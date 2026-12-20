"""Authenticated student-scoped My Space API routes (default-deny role='student')."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.auth import AuthPrincipal, require_roles
from app.core.checklist import (
    create_checklist_from_template,
    list_student_checklists,
    toggle_checklist_item,
)
from app.core.dashboard import get_student_overview
from app.core.recommend import get_scholarship_recommendations, set_recommendation_status
from app.core.tickets import get_student_ticket, list_student_tickets, student_reply_ticket
from app.schemas.api import ChecklistToggleRequest, RecommendationStatusRequest, ReplyRequest

router = APIRouter(prefix="/api/student", tags=["student"])
_student_only = require_roles("student")


def _get_session(request: Request):
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


@router.get("/overview")
def student_overview(
    request: Request,
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> dict:
    ov = get_student_overview(principal.sub, session=session, settings=request.app.state.settings)
    return {
        "open_tickets": [asdict(t) for t in ov["open_tickets"]],
        "ticket_counts": ov["ticket_counts"],
        "checklists": [asdict(c) for c in ov["checklists"]],
        "saved_scholarships": [asdict(r) for r in ov["saved_scholarships"]],
    }


@router.get("/tickets")
def my_tickets(
    request: Request,
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> list[dict]:
    views = list_student_tickets(principal.sub, session=session, settings=request.app.state.settings)
    return [asdict(v) for v in views]


@router.get("/tickets/{ticket_id}")
def my_ticket_detail(
    ticket_id: str,
    request: Request,
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> dict:
    view = get_student_ticket(
        ticket_id,
        principal.sub,
        session=session,
        settings=request.app.state.settings,
    )
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    return asdict(view)


@router.post("/tickets/{ticket_id}/reply")
def reply_my_ticket(
    ticket_id: str,
    payload: ReplyRequest,
    request: Request,
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> dict:
    view = student_reply_ticket(
        ticket_id,
        principal.sub,
        payload.body,
        session=session,
        settings=request.app.state.settings,
    )
    return asdict(view)


@router.get("/recommendations")
def my_recommendations(
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> list[dict]:
    recs = get_scholarship_recommendations(student_id=principal.sub, session=session)
    return [asdict(r) for r in recs]


@router.post("/recommendations/{scholarship_id}/status")
def update_recommendation_status(
    scholarship_id: str,
    payload: RecommendationStatusRequest,
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> dict:
    row = set_recommendation_status(
        principal.sub,
        scholarship_id,
        payload.status,
        session=session,
    )
    return {"student_id": row.student_id, "scholarship_id": row.scholarship_id, "status": row.status}


@router.get("/checklists")
def my_checklists(
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> list[dict]:
    return [asdict(c) for c in list_student_checklists(principal.sub, session=session)]


@router.post("/checklists/from-template/{template_id}", status_code=status.HTTP_201_CREATED)
def start_checklist(
    template_id: str,
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> dict:
    return asdict(create_checklist_from_template(principal.sub, template_id, session=session))


@router.patch("/checklists/{checklist_id}/items/{item_id}")
def toggle_my_checklist_item(
    checklist_id: str,
    item_id: str,
    payload: ChecklistToggleRequest,
    principal: AuthPrincipal = Depends(_student_only),
    session: Session = Depends(_get_session),
) -> dict:
    return asdict(
        toggle_checklist_item(
            checklist_id,
            item_id,
            principal.sub,
            payload.done,
            session=session,
        )
    )
