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
import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.embeddings import Embedder
from app.core.llm import LLMBackendError, LLMClient, create_llm_client
from app.core.prompts import SYSTEM_CHECKLIST_JSON, build_checklist_user_prompt
from app.core.safety import InputValidationError, sanitize_text
from app.core.vectorstore import VectorStore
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


def generate_checklist_from_docs(
    student_id: str,
    topic: str,
    *,
    language: str = "en",
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
    llm_client: LLMClient | None = None,
    settings: Settings | None = None,
) -> ChecklistView:
    """Generate a personalized, source-grounded checklist from active documents.

    Rules (fail closed):
    - Only queries ``state="active"`` chunks within ``MAX_DISTANCE``.
    - Requires an active LLM backend (``PROFILE != 'lite'`` and ``LLM_BACKEND != 'none'``).
    - Drops every step lacking a valid retrieved ``source_chunk_id`` via
      ``filter_grounded_checklist_steps``.
    """
    cfg = settings or get_settings()
    clean_topic = sanitize_text(topic)
    if not clean_topic or len(clean_topic) < 3:
        raise InputValidationError("Please enter a procedure or topic (at least 3 characters).")

    query_vec = embedder.embed_query(clean_topic)
    raw_hits = vectorstore.query(
        query_embedding=query_vec,
        n_results=cfg.top_k_retrieve,
        where={"state": "active"},
    )
    kept_hits = [h for h in raw_hits if h["distance"] <= cfg.max_distance][: cfg.top_k_use]
    if not kept_hits:
        raise InputValidationError(
            "No matching verified institutional documents were found for that topic."
        )

    client = llm_client
    if client is None:
        if cfg.profile == "lite" or cfg.llm_backend == "none":
            raise InputValidationError(
                "AI checklist generation requires PROFILE=lite_plus with an active LLM backend."
            )
        client = create_llm_client(cfg)

    user_prompt = build_checklist_user_prompt(
        clean_topic,
        kept_hits,
        target_language=language or "en",
    )
    try:
        resp = client.generate(
            SYSTEM_CHECKLIST_JSON,
            user_prompt,
            timeout_s=cfg.generation_timeout_s,
        )
    except LLMBackendError as exc:
        raise InputValidationError(f"Checklist generation failed: {exc}") from exc

    raw_text = resp.text.strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE).strip()
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise InputValidationError("Model returned invalid checklist JSON. Please try again.") from exc

    if not isinstance(parsed, dict) or not isinstance(parsed.get("steps"), list):
        raise InputValidationError("Model output missing checklist steps.")

    retrieved_ids = {str(h["chunk_id"]) for h in kept_hits}
    grounded_steps = filter_grounded_checklist_steps(parsed["steps"], retrieved_ids)
    if not grounded_steps:
        raise InputValidationError(
            "No source-grounded steps could be verified from the documents for this topic."
        )

    title = sanitize_text(str(parsed.get("title") or "")) or f"{clean_topic[:80]} Checklist"
    hits_by_id = {str(h["chunk_id"]): h for h in kept_hits}
    used_sources = [
        {
            "chunk_id": cid,
            "filename": (hits_by_id[cid].get("metadata") or {}).get("filename"),
            "page": (hits_by_id[cid].get("metadata") or {}).get("page"),
        }
        for cid in sorted({s["source_chunk_id"] for s in grounded_steps if s["source_chunk_id"] in hits_by_id})
    ]

    cl_id = uuid.uuid4().hex[:16]
    cl = Checklist(
        checklist_id=cl_id,
        student_id=student_id,
        topic=clean_topic[:120],
        title=title[:250],
        sources_json=json.dumps(used_sources),
        created_at=utc_now_iso(),
    )
    session.add(cl)
    session.flush()

    for idx, step in enumerate(grounded_steps, start=1):
        session.add(
            ChecklistItem(
                item_id=uuid.uuid4().hex[:16],
                checklist_id=cl_id,
                position=idx,
                task=step["task"][:500],
                required_doc=step["required_doc"][:250],
                done=False,
                done_at=None,
            )
        )
    session.commit()
    session.refresh(cl)
    return _to_checklist_view(cl)
