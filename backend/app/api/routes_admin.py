"""Staff and admin API routes (EVERY route protected by default-deny RBAC)."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import AuthPrincipal, require_roles
from app.core.checklist import create_checklist_template, list_checklist_templates
from app.core.dashboard import (
    create_faq_entry,
    delete_faq_entry,
    get_staff_dashboard_stats,
    list_faq_entries,
    verify_faq_entry,
)
from app.core.doc_workflow import (
    delete_version,
    get_job,
    list_versions,
    preview_draft,
    publish_draft,
    restore_version,
    submit_draft_upload,
)
from app.core.ingest import delete_document, ingest_pdf
from app.core.recommend import create_scholarship, list_all_scholarships, verify_scholarship
from app.core.tickets import list_staff_tickets, staff_update_ticket
from app.db.models import Document
from app.schemas.api import (
    ChecklistTemplateCreateRequest,
    FaqCreateRequest,
    ScholarshipCreateRequest,
    StaffTicketUpdateRequest,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
_staff_or_admin = require_roles("staff", "admin")
_admin_only = require_roles("admin")


def _get_session(request: Request):
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


@router.get("/dashboard")
def staff_dashboard(
    request: Request,
    _principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> dict:
    return get_staff_dashboard_stats(session=session, settings=request.app.state.settings)


@router.get("/tickets")
def staff_tickets(
    request: Request,
    status_filter: str | None = None,
    _principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> list[dict]:
    views = list_staff_tickets(
        session=session,
        status=status_filter,
        settings=request.app.state.settings,
    )
    return [asdict(v) for v in views]


@router.patch("/tickets/{ticket_id}")
def update_ticket(
    ticket_id: str,
    payload: StaffTicketUpdateRequest,
    request: Request,
    principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> dict:
    view = staff_update_ticket(
        ticket_id,
        actor_role=principal.role,
        reply_body=payload.reply_body,
        new_status=payload.new_status,
        assignee=payload.assignee,
        session=session,
        settings=request.app.state.settings,
    )
    return asdict(view)


@router.get("/documents")
def list_documents(
    _principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> list[dict]:
    rows = session.execute(select(Document).order_by(Document.updated_at.desc())).scalars().all()
    return [
        {
            "doc_id": d.doc_id,
            "filename": d.filename,
            "category": d.category,
            "version": d.version,
            "status": d.status,
            "chunk_count": d.chunk_count,
            "updated_at": d.updated_at,
        }
        for d in rows
    ]


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    category: str = Form("general"),
    language: str = Form("en"),
    principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    raw = await file.read()
    res = ingest_pdf(
        pdf_bytes=raw,
        filename=file.filename or "upload.pdf",
        category=category,
        language=language,
        uploaded_by=principal.email or principal.sub,
        session=session,
        vectorstore=request.app.state.vectorstore,
        embedder=request.app.state.embedder,
        settings=request.app.state.settings,
    )
    return asdict(res)


@router.delete("/documents/{doc_id}")
def remove_document(
    doc_id: str,
    request: Request,
    _principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    return delete_document(
        doc_id,
        session=session,
        vectorstore=request.app.state.vectorstore,
        settings=request.app.state.settings,
    )


@router.post("/documents/draft", status_code=status.HTTP_202_ACCEPTED)
async def upload_draft_document(
    request: Request,
    file: UploadFile = File(...),
    category: str = Form("general"),
    language: str = Form("en"),
    doc_id: str | None = Form(None),
    principal: AuthPrincipal = Depends(_admin_only),
) -> dict:
    raw = await file.read()
    sub = submit_draft_upload(
        pdf_bytes=raw,
        filename=file.filename or "upload.pdf",
        category=category,
        language=language,
        doc_id=doc_id or None,
        uploaded_by=principal.email or principal.sub,
        session_factory=request.app.state.session_factory,
        vectorstore=request.app.state.vectorstore,
        embedder=request.app.state.embedder,
        settings=request.app.state.settings,
        run_async=True,
        wait_for_lock=False,
    )
    return asdict(sub)


@router.get("/documents/jobs/{job_id}")
def get_draft_job(
    job_id: str,
    _principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    job = get_job(job_id, session=session)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingest job not found.")
    return job


@router.get("/documents/{doc_id}/versions")
def get_document_versions(
    doc_id: str,
    _principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> list[dict]:
    return list_versions(doc_id, session=session)


@router.post("/documents/{doc_id}/versions/{version}/preview")
def preview_document_draft(
    doc_id: str,
    version: int,
    payload: dict,
    request: Request,
    _principal: AuthPrincipal = Depends(_admin_only),
) -> list[dict]:
    question = str(payload.get("question", "")).strip()
    if not question:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="question is required.")
    return preview_draft(
        doc_id,
        version,
        question,
        vectorstore=request.app.state.vectorstore,
        embedder=request.app.state.embedder,
    )


@router.post("/documents/{doc_id}/versions/{version}/publish")
def publish_document_draft(
    doc_id: str,
    version: int,
    payload: dict,
    request: Request,
    principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    return publish_draft(
        doc_id,
        version,
        actor=principal.email or principal.sub,
        override_canary=bool(payload.get("override_canary", False)),
        override_reason=str(payload.get("override_reason", "")),
        session=session,
        vectorstore=request.app.state.vectorstore,
        settings=request.app.state.settings,
    )


@router.post("/documents/{doc_id}/versions/{version}/restore")
def restore_document_version(
    doc_id: str,
    version: int,
    request: Request,
    principal: AuthPrincipal = Depends(_admin_only),
) -> dict:
    return restore_version(
        doc_id,
        version,
        actor=principal.email or principal.sub,
        session_factory=request.app.state.session_factory,
        vectorstore=request.app.state.vectorstore,
        embedder=request.app.state.embedder,
        settings=request.app.state.settings,
    )


@router.delete("/documents/{doc_id}/versions/{version}")
def delete_document_version(
    doc_id: str,
    version: int,
    request: Request,
    principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    ok = delete_version(
        doc_id,
        version,
        actor=principal.email or principal.sub,
        session=session,
        vectorstore=request.app.state.vectorstore,
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found.")
    return {"deleted": True}


@router.get("/scholarships")
def admin_scholarships(
    _principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> list[dict]:
    rows = list_all_scholarships(session=session)
    return [
        {
            "scholarship_id": s.scholarship_id,
            "name": s.name,
            "provider": s.provider,
            "deadline": s.deadline,
            "verified_by": s.verified_by,
            "is_active": s.is_active,
        }
        for s in rows
    ]


@router.post("/scholarships", status_code=status.HTTP_201_CREATED)
def admin_create_scholarship(
    payload: ScholarshipCreateRequest,
    _principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    row = create_scholarship(session=session, **payload.model_dump())
    return {"scholarship_id": row.scholarship_id, "name": row.name, "verified_by": row.verified_by}


@router.post("/scholarships/{scholarship_id}/verify")
def admin_verify_scholarship(
    scholarship_id: str,
    principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> dict:
    row = verify_scholarship(scholarship_id, principal.email or principal.sub, session=session)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scholarship not found.")
    return {"scholarship_id": row.scholarship_id, "verified_by": row.verified_by}


@router.get("/faqs")
def admin_list_faqs(
    _principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> list[dict]:
    rows = list_faq_entries(session=session)
    return [
        {
            "faq_id": f.faq_id,
            "language": f.language,
            "question": f.question,
            "answer_simple": f.answer_simple,
            "verified_by": f.verified_by,
            "is_active": f.is_active,
        }
        for f in rows
    ]


@router.post("/faqs", status_code=status.HTTP_201_CREATED)
def admin_create_faq(
    payload: FaqCreateRequest,
    request: Request,
    _principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> dict:
    row = create_faq_entry(
        language=payload.language,
        question=payload.question,
        answer_simple=payload.answer_simple,
        source_doc_id=payload.source_doc_id,
        source_page=payload.source_page,
        verified_by=payload.verified_by,
        session=session,
        vectorstore=request.app.state.vectorstore,
        embedder=request.app.state.embedder,
    )
    return {"faq_id": row.faq_id, "verified_by": row.verified_by}


@router.post("/faqs/{faq_id}/verify")
def admin_verify_faq(
    faq_id: str,
    request: Request,
    principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> dict:
    row = verify_faq_entry(
        faq_id,
        principal.email or principal.sub,
        session=session,
        vectorstore=request.app.state.vectorstore,
        embedder=request.app.state.embedder,
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FAQ not found.")
    return {"faq_id": row.faq_id, "verified_by": row.verified_by}


@router.delete("/faqs/{faq_id}")
def admin_delete_faq(
    faq_id: str,
    request: Request,
    _principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    deleted = delete_faq_entry(
        faq_id,
        session=session,
        vectorstore=request.app.state.vectorstore,
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FAQ not found.")
    return {"deleted": True}


@router.get("/checklist-templates")
def admin_list_templates(
    _principal: AuthPrincipal = Depends(_staff_or_admin),
    session: Session = Depends(_get_session),
) -> list[dict]:
    rows = list_checklist_templates(session=session)
    return [
        {"template_id": t.template_id, "topic": t.topic, "title": t.title}
        for t in rows
    ]


@router.post("/checklist-templates", status_code=status.HTTP_201_CREATED)
def admin_create_template(
    payload: ChecklistTemplateCreateRequest,
    principal: AuthPrincipal = Depends(_admin_only),
    session: Session = Depends(_get_session),
) -> dict:
    tpl = create_checklist_template(
        topic=payload.topic,
        title=payload.title,
        items=payload.items,
        deadline_note=payload.deadline_note,
        updated_by=principal.email or principal.sub,
        session=session,
    )
    return {"template_id": tpl.template_id, "title": tpl.title}
