"""Template-based and source-grounded checklist service.

Rules:
- In ``PROFILE=lite``, checklists are copied from staff-authored templates per
  student with tick/untick progress (``done``, ``done_at``).
- Every student-scoped read/write strictly enforces ``checklist.student_id == student_id``.
- For ``lite_plus+`` generated checklists, ``filter_grounded_checklist_steps``
  DROPS any step lacking a valid retrieved ``source_chunk_id``.

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.safety import InputValidationError, sanitize_text
from app.db.models import (
    Checklist,
    ChecklistItem,
    ChecklistTemplate,
    ChecklistTemplateItem,
    utc_now_iso,
)


@dataclass(frozen=True)
class ChecklistView:
    """Student checklist enriched with completion counters."""

    checklist_id: str
    student_id: str | None
    topic: str
    title: str
    sources: list[dict[str, Any]]
    created_at: str
    completed: int
    total: int
    progress_pct: float
    items: list[dict[str, Any]]


def create_checklist_template(
    *,
    topic: str,
    title: str,
    items: list[dict[str, Any]],
    deadline_note: str = "",
    updated_by: str = "admin",
    session: Session,
) -> ChecklistTemplate:
    """Create a staff-authored reusable checklist template."""
    clean_topic = sanitize_text(topic)
    clean_title = sanitize_text(title)
    if not clean_topic or not clean_title:
        raise InputValidationError("Template topic and title are required.")
    if not items:
        raise InputValidationError("Checklist template must contain at least one item.")

    tpl_id = uuid.uuid4().hex[:16]
    tpl = ChecklistTemplate(
        template_id=tpl_id,
        topic=clean_topic,
        title=clean_title,
        deadline_note=sanitize_text(deadline_note),
        updated_by=sanitize_text(updated_by) or "admin",
        updated_at=utc_now_iso(),
    )
    session.add(tpl)
    session.flush()

    for idx, item in enumerate(items, start=1):
        task = sanitize_text(str(item.get("task", "")))
        if not task:
            continue
        session.add(
            ChecklistTemplateItem(
                item_id=uuid.uuid4().hex[:16],
                template_id=tpl_id,
                position=idx,
                task=task,
                required_doc=sanitize_text(str(item.get("required_doc", ""))),
                source_doc_id=item.get("source_doc_id"),
                source_page=item.get("source_page"),
            )
        )
    session.commit()
    session.refresh(tpl)
    return tpl


def list_checklist_templates(*, session: Session) -> list[ChecklistTemplate]:
    """Return all staff-authored checklist templates ordered by title."""
    return list(
        session.execute(select(ChecklistTemplate).order_by(ChecklistTemplate.title.asc()))
        .scalars()
        .all()
    )


def _to_checklist_view(checklist: Checklist) -> ChecklistView:
    items_sorted = sorted(checklist.items, key=lambda i: i.position)
    total = len(items_sorted)
    completed = sum(1 for i in items_sorted if i.done)
    pct = round((completed / total) * 100.0, 1) if total else 0.0
    try:
        sources = json.loads(checklist.sources_json or "[]")
        if not isinstance(sources, list):
            sources = []
    except json.JSONDecodeError:
        sources = []

    return ChecklistView(
        checklist_id=checklist.checklist_id,
        student_id=checklist.student_id,
        topic=checklist.topic,
        title=checklist.title,
        sources=sources,
        created_at=checklist.created_at,
        completed=completed,
        total=total,
        progress_pct=pct,
        items=[
            {
                "item_id": i.item_id,
                "position": i.position,
                "task": i.task,
                "required_doc": i.required_doc,
                "done": bool(i.done),
                "done_at": i.done_at,
            }
            for i in items_sorted
        ],
    )


def create_checklist_from_template(
    student_id: str,
    template_id: str,
    *,
    session: Session,
) -> ChecklistView:
    """Copy a staff-defined checklist template into a student-owned checklist."""
    tpl = session.get(ChecklistTemplate, template_id)
    if tpl is None:
        raise InputValidationError(f"Checklist template '{template_id}' not found.")

    cl_id = uuid.uuid4().hex[:16]
    sources = [
        {"source_doc_id": i.source_doc_id, "source_page": i.source_page}
        for i in tpl.items
        if i.source_doc_id
    ]
    cl = Checklist(
        checklist_id=cl_id,
        student_id=student_id,
        topic=tpl.topic,
        title=tpl.title,
        sources_json=json.dumps(sources),
        created_at=utc_now_iso(),
    )
    session.add(cl)
    session.flush()

    for i in sorted(tpl.items, key=lambda item: item.position):
        session.add(
            ChecklistItem(
                item_id=uuid.uuid4().hex[:16],
                checklist_id=cl_id,
                position=i.position,
                task=i.task,
                required_doc=i.required_doc,
                done=False,
                done_at=None,
            )
        )
    session.commit()
    session.refresh(cl)
    return _to_checklist_view(cl)


def list_student_checklists(student_id: str, *, session: Session) -> list[ChecklistView]:
    """Return ONLY checklists owned by ``student_id``."""
    rows = session.execute(
        select(Checklist)
        .where(Checklist.student_id == student_id)
        .order_by(Checklist.created_at.desc())
    ).scalars().all()
    return [_to_checklist_view(c) for c in rows]


def toggle_checklist_item(
    checklist_id: str,
    item_id: str,
    student_id: str,
    done: bool,
    *,
    session: Session,
) -> ChecklistView:
    """Tick or untick a student checklist item, enforcing strict ownership."""
    cl = session.get(Checklist, checklist_id)
    if cl is None or cl.student_id != student_id:
        raise InputValidationError("Checklist not found or does not belong to this student.")

    item = session.get(ChecklistItem, item_id)
    if item is None or item.checklist_id != checklist_id:
        raise InputValidationError("Checklist item not found.")

    item.done = bool(done)
    item.done_at = utc_now_iso() if done else None
    session.commit()
    session.refresh(cl)
    return _to_checklist_view(cl)


def filter_grounded_checklist_steps(
    steps: list[dict[str, Any]],
    retrieved_chunk_ids: set[str],
) -> list[dict[str, Any]]:
    """Drop any LLM-generated checklist step lacking a valid retrieved ``source_chunk_id``."""
    kept: list[dict[str, Any]] = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        cid = step.get("source_chunk_id")
        task = str(step.get("task", "")).strip()
        if isinstance(cid, str) and cid in retrieved_chunk_ids and task:
            kept.append(
                {
                    "task": task,
                    "required_doc": str(step.get("required_doc", "")).strip(),
                    "source_chunk_id": cid,
                }
            )
    return kept
