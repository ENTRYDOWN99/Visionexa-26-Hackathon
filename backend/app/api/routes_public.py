"""Public, auth, chat, and ticket-tracking API routes (thin wrappers over core/)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.auth import (
    AuthPrincipal,
    authenticate_user,
    create_token,
    decode_token,
    get_optional_principal,
)
from app.core.rag import answer, record_feedback
from app.core.tickets import (
    authenticate_student,
    create_student_profile,
    create_ticket,
    get_ticket_by_code,
)
from app.schemas.api import (
    AccessCodeLoginRequest,
    ChatRequest,
    FeedbackRequest,
    LoginRequest,
    RefreshRequest,
    StudentProfileCreateRequest,
    TicketCreateRequest,
)

router = APIRouter(prefix="/api", tags=["public"])


def _get_session(request: Request):
    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
    finally:
        session.close()


@router.get("/health")
def health(request: Request) -> dict:
    cfg = request.app.state.settings
    store = request.app.state.vectorstore
    return {
        "status": "ok",
        "profile": cfg.profile,
        "embed_model": cfg.embed_model,
        "distance_space": store.distance_space,
        "vector_count": store.count(),
    }


def _public_doc_title(filename: str, category: str) -> str:
    lower = (filename or "").lower()
    if "information-technology" in lower or "information technology" in lower or "bsc-it" in lower or "b.sc.-it" in lower:
        return "IT Syllabi"
    if "syllab" in lower:
        return "Course Syllabi"
    labels = {
        "scholarship": "Scholarship Guidelines",
        "procedure": "Procedure Guide",
        "support": "Student Support Guide",
        "resource": "Learning Resource",
        "faq": "Verified FAQ",
    }
    return labels.get(category, "Official College Document")


@router.get("/documents")
def public_documents(session: Session = Depends(_get_session)) -> list[dict]:
    """Return ONLY active published documents with safe friendly titles (no raw filenames or drafts)."""
    from sqlalchemy import select
    from app.db.models import Document

    rows = (
        session.execute(
            select(Document)
            .where(Document.status == "active")
            .order_by(Document.updated_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "title": _public_doc_title(d.filename, d.category),
            "category": d.category,
            "sections": d.chunk_count,
            "updated_at": d.published_at or d.updated_at,
        }
        for d in rows
    ]


@router.post("/auth/login")
def login(
    payload: LoginRequest,
    request: Request,
    session: Session = Depends(_get_session),
) -> dict:
    user = authenticate_user(payload.email, payload.password, session=session)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    cfg = request.app.state.settings
    secret = request.app.state.jwt_secret
    access = create_token(
        subject=user.user_id,
        role=user.role,
        email=user.email,
        token_type="access",
        secret=secret,
        expires_delta=timedelta(minutes=cfg.jwt_access_minutes),
    )
    refresh = create_token(
        subject=user.user_id,
        role=user.role,
        email=user.email,
        token_type="refresh",
        secret=secret,
        expires_delta=timedelta(days=cfg.jwt_refresh_days),
    )
    return {
        "token_type": "bearer",
        "access_token": access,
        "refresh_token": refresh,
        "user": {"user_id": user.user_id, "email": user.email, "role": user.role},
    }


@router.post("/auth/refresh")
def refresh_token(payload: RefreshRequest, request: Request) -> dict:
    cfg = request.app.state.settings
    secret = request.app.state.jwt_secret
    principal = decode_token(payload.refresh_token, secret=secret, expected_type="refresh")
    new_access = create_token(
        subject=principal.sub,
        role=principal.role,
        email=principal.email,
        token_type="access",
        secret=secret,
        expires_delta=timedelta(minutes=cfg.jwt_access_minutes),
    )
    return {"token_type": "bearer", "access_token": new_access}


@router.post("/student/profile", status_code=status.HTTP_201_CREATED)
def create_opt_in_student_profile(
    payload: StudentProfileCreateRequest,
    request: Request,
    session: Session = Depends(_get_session),
) -> dict:
    profile, raw_code = create_student_profile(
        session=session,
        language=payload.language,
        degree_level=payload.degree_level,
        category=payload.category,
        state=payload.state,
        income_bracket=payload.income_bracket,
        interests=payload.interests,
    )
    cfg = request.app.state.settings
    access = create_token(
        subject=profile.student_id,
        role="student",
        token_type="access",
        secret=request.app.state.jwt_secret,
        expires_delta=timedelta(minutes=cfg.jwt_access_minutes),
    )
    return {
        "student_id": profile.student_id,
        "access_code": raw_code,  # shown ONCE; only SHA-256 hash stored
        "token_type": "bearer",
        "access_token": access,
    }


@router.post("/student/access-login")
def student_access_login(
    payload: AccessCodeLoginRequest,
    request: Request,
    session: Session = Depends(_get_session),
) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    cfg = request.app.state.settings
    profile = authenticate_student(
        payload.access_code,
        session=session,
        client_ip=client_ip,
        settings=cfg,
        rate_limiter=request.app.state.access_code_limiter,
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access code.",
        )
    access = create_token(
        subject=profile.student_id,
        role="student",
        token_type="access",
        secret=request.app.state.jwt_secret,
        expires_delta=timedelta(minutes=cfg.jwt_access_minutes),
    )
    return {
        "student_id": profile.student_id,
        "token_type": "bearer",
        "access_token": access,
    }


@router.post("/chat")
def chat(
    payload: ChatRequest,
    request: Request,
    session: Session = Depends(_get_session),
) -> dict:
    resp = answer(
        payload.question,
        ui_language=payload.ui_language,
        category=payload.category,
        session=session,
        vectorstore=request.app.state.vectorstore,
        embedder=request.app.state.embedder,
        settings=request.app.state.settings,
        session_id=payload.session_id,
        explain_simpler=payload.explain_simpler,
    )
    return asdict(resp)


@router.post("/feedback")
def feedback(
    payload: FeedbackRequest,
    session: Session = Depends(_get_session),
) -> dict:
    ok = record_feedback(payload.log_id, payload.feedback, session=session)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log entry not found.")
    return {"ok": True}


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
def submit_ticket(
    payload: TicketCreateRequest,
    request: Request,
    principal: AuthPrincipal | None = Depends(get_optional_principal),
    session: Session = Depends(_get_session),
) -> dict:
    student_id = principal.sub if (principal and principal.role == "student") else None
    view = create_ticket(
        question=payload.question,
        reason=payload.reason,
        language=payload.language,
        contact=payload.contact,
        student_id=student_id,
        ai_answer=payload.ai_answer,
        sources=payload.sources,
        session=session,
        settings=request.app.state.settings,
    )
    return asdict(view)


@router.get("/tickets/track/{public_code}")
def track_ticket(
    public_code: str,
    request: Request,
    session: Session = Depends(_get_session),
) -> dict:
    view = get_ticket_by_code(
        public_code,
        session=session,
        settings=request.app.state.settings,
    )
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    return asdict(view)
