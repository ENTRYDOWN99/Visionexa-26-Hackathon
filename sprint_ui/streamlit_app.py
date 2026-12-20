"""Streamlit Sprint UI for the AI Student Assistance Platform (Milestone 4).

Imports domain logic directly from ``backend/app/core``.
Run from ``student-assist/backend/`` with the virtual environment activated:

    streamlit run ../sprint_ui/streamlit_app.py

NOTE: Run exactly ONE process because ChromaDB's PersistentClient is not safe
across multiple concurrent writer processes.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session

# Ensure backend/ is importable so `app.core.*` resolves cleanly.
ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.core.checklist import (
    create_checklist_from_template,
    create_checklist_template,
    list_checklist_templates,
    list_student_checklists,
    toggle_checklist_item,
)
from app.core.dashboard import (
    create_faq_entry,
    delete_faq_entry,
    get_staff_dashboard_stats,
    get_student_overview,
    list_faq_entries,
    set_faq_active,
    ticket_to_verified_faq,
    verify_faq_entry,
)
from app.core.doc_workflow import (
    CanaryBlockedError,
    IngestBusyError,
    IntegrityMismatchError,
    WorkflowError,
    delete_version,
    get_job,
    list_recent_jobs,
    list_versions,
    preview_draft,
    publish_draft,
    recover_stale_jobs,
    restore_version,
    submit_draft_upload,
)
from app.core.embeddings import create_embedder
from app.core.ingest import IngestError, check_tesseract_status, delete_document, ingest_pdf
from app.core.rag import answer, record_feedback
from app.core.recommend import (
    create_scholarship,
    get_scholarship_recommendations,
    list_all_scholarships,
    retrieve_resources_or_support,
    set_recommendation_status,
    verify_scholarship,
)
from app.core.safety import InputValidationError
from app.core.tickets import (
    InvalidTransitionError,
    RateLimitError,
    TicketAccessError,
    authenticate_student,
    create_student_profile,
    create_ticket,
    get_ticket_by_code,
    get_ticket_counts,
    list_staff_tickets,
    list_student_tickets,
    staff_update_ticket,
    student_reply_ticket,
    verify_admin_password,
)
from app.core.vectorstore import EmbeddingConfigMismatchError, init_vector_store
from app.db.models import VALID_CATEGORIES, Document
from app.db.session import create_db_engine, init_db

# Minimal UI label translations for languages in UI_LANGUAGES (capability B in lite).
_UI_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "title": "AI Student Assistance Platform",
        "ask_placeholder": "Ask a question in any language (e.g. exam rules, syllabus, credits)...",
        "ask_btn": "Ask",
        "checking": "Checking verified institutional sources...",
        "talk_staff": "Talk to staff",
        "sources": "Sources",
        "lite_banner": (
            "Profile: **lite** (retrieval-only, no LLM). Answers show verified **Original text** "
            "passages with filename and page references. Generated **Explain simpler** and "
            "machine-translated replies require `PROFILE=lite_plus`."
        ),
        "examples": "Try an example question:",
    },
    "hi": {
        "title": "AI छात्र सहायता मंच",
        "ask_placeholder": "किसी भी भाषा में प्रश्न पूछें (परीक्षा नियम, पाठ्यक्रम, क्रेडिट)...",
        "ask_btn": "पूछें",
        "checking": "सत्यापित संस्थान दस्तावेज़ खोजे जा रहे हैं...",
        "talk_staff": "स्टाफ से बात करें",
        "sources": "स्रोत (Sources)",
        "lite_banner": (
            "प्रोफ़ाइल: **lite** (केवल खोज, कोई LLM नहीं)। उत्तर दस्तावेज़ का सत्यापित **Original text** "
            "फ़ाइलनाम और पेज नंबर के साथ दिखाता है। मशीन-अनुवादित उत्तर और **Explain simpler** केवल `PROFILE=lite_plus` में उपलब्ध हैं।"
        ),
        "examples": "उदाहरण प्रश्न चुनें:",
    },
    "mr": {
        "title": "AI विद्यार्थी सहाय्य मंच",
        "ask_placeholder": "कोणत्याही भाषेत प्रश्न विचारा (परीक्षा नियम, अभ्यासक्रम, क्रेडिट्स)...",
        "ask_btn": "विचारा",
        "checking": "पडताळलेले संस्था दस्तऐवज तपासत आहे...",
        "talk_staff": "कर्मचाऱ्यांशी बोला",
        "sources": "स्रोत (Sources)",
        "lite_banner": (
            "प्रोफाईल: **lite** (केवळ शोध, LLM नाही). उत्तरे मूळ पडताळलेला **Original text** मजकूर "
            "फाईलनाव आणि पृष्ठ क्रमांकासह दाखवतात. स्वयंचलित भाषांतर आणि **Explain simpler** फक्त `PROFILE=lite_plus` मध्ये उपलब्ध आहेत."
        ),
        "examples": "उदाहरण प्रश्न निवडा:",
    },
}

_EXAMPLE_QUESTIONS = [
    "What is the passing percentage and internal-external split?",
    "पास होने के लिए न्यूनतम कितने प्रतिशत अंक चाहिए?",
    "O grade ke liye kitna SGPI chahiye?",
]


def _labels(lang: str) -> dict[str, str]:
    return _UI_LABELS.get(lang, _UI_LABELS["en"])


@st.cache_resource
def _get_resources():
    """Initialize settings, SQLite engine, Chroma vectorstore, and lazy embedder once."""
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    with Session(engine) as session:
        recover_stale_jobs(session)
    vectorstore = init_vector_store(settings=settings)
    embedder = create_embedder(settings)
    return settings, engine, vectorstore, embedder


def _render_ticket_card(view, *, show_internal: bool = False) -> None:
    badges = [f"`{view.status}`", f"Reason: `{view.reason}`"]
    if view.is_sensitive:
        badges.insert(0, "🔴 **SENSITIVE**")
    if view.is_aged:
        badges.append(f"⚠️ **Aged ({view.age_days:.1f}d)**")
    st.markdown(f"### {view.public_code}  —  " + " · ".join(badges))
    st.write(f"**Question:** {view.question}")
    if view.question_en:
        st.write(f"**English:** {view.question_en}")
    if view.ai_answer:
        st.write(f"**AI response:** {view.ai_answer}")
    meta_parts = [f"Language: `{view.language}`", f"Created: `{view.created_at}`"]
    if view.assignee:
        meta_parts.append(f"Assignee: `{view.assignee}`")
    if show_internal and view.contact:
        meta_parts.append(f"Contact: `{view.contact}`")
    st.caption(" | ".join(meta_parts))

    if view.sources:
        with st.expander("Attached sources"):
            for s in view.sources:
                st.markdown(f"- **{s.get('filename')}** (p. {s.get('page')})")

    with st.expander(f"Timeline ({len(view.events)} events)", expanded=True):
        for ev in view.events:
            st.markdown(
                f"- **{ev['actor_role']}** · `{ev['event_type']}` · "
                f"`{ev['created_at']}` — {ev['body']}"
            )


def _render_student_chat(settings, engine, vectorstore, embedder) -> None:
    if "session_id" not in st.session_state:
        st.session_state["session_id"] = uuid.uuid4().hex[:16]

    col_lang, col_cat = st.columns([1, 1])
    with col_lang:
        ui_lang = st.selectbox(
            "Language",
            options=settings.ui_language_list,
            index=0,
            key="chat_lang",
        )
    with col_cat:
        category = st.selectbox(
            "Category filter",
            options=["all", *VALID_CATEGORIES],
            index=0,
            key="chat_category",
        )

    lbl = _labels(ui_lang)
    st.info(lbl["lite_banner"])

    # Empty state with 3 example questions.
    if "last_response" not in st.session_state:
        st.caption(lbl["examples"])
        ex_cols = st.columns(3)
        for idx, ex_q in enumerate(_EXAMPLE_QUESTIONS):
            if ex_cols[idx].button(ex_q, key=f"ex_q_{idx}"):
                st.session_state["chat_input"] = ex_q

    question = st.text_area(
        "Question",
        placeholder=lbl["ask_placeholder"],
        key="chat_input",
        max_chars=settings.max_question_chars,
        height=90,
    )

    if st.button(lbl["ask_btn"], type="primary", key="chat_submit"):
        with st.spinner(lbl["checking"]):
            try:
                with Session(engine) as session:
                    resp = answer(
                        question,
                        ui_language=ui_lang,
                        category=category,
                        session=session,
                        vectorstore=vectorstore,
                        embedder=embedder,
                        settings=settings,
                        session_id=st.session_state["session_id"],
                    )
                st.session_state["last_response"] = resp
                st.session_state["last_question"] = question
                st.session_state["show_ticket_form"] = False
            except InputValidationError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"Could not process question: {exc}")

    resp = st.session_state.get("last_response")
    if resp is None:
        return

    st.divider()
    if resp.escalation_reason == "sensitive":
        st.error(resp.answer or "Sensitive query detected. Please contact human staff.")
        if resp.emergency_contact:
            st.warning(f"Emergency / Support Contact: **{resp.emergency_contact}**")
    elif not resp.answerable:
        st.warning(resp.answer or "No matching verified passage found. Please talk to staff.")
    else:
        if getattr(resp, "confidence", "high") == "low":
            st.warning(
                "Not sure — this passage is near the confidence cutoff. "
                "Please check with staff or use **Talk to staff** below."
            )
        for warn in resp.warnings:
            st.caption(f"⚠️ {warn}")
        if resp.mode == "generated" and resp.answer:
            st.markdown("#### Answer (grounded in verified sources)")
            st.write(resp.answer)
            if resp.follow_up:
                st.caption(f"Suggested follow-up: {resp.follow_up}")
        st.markdown("#### Verified passages (Original text)")
        for idx, p in enumerate(resp.passages, start=1):
            pub_str = f", published `{p.published_at[:10]}`" if p.published_at else ""
            st.markdown(
                f"**{idx}. {p.filename} — Page {p.page}** "
                f"(`{p.category}`, cosine distance `{p.distance:.4f}`, *{p.label}*{pub_str})"
            )
            st.code(p.snippet, language=None)

        with st.expander(lbl["sources"]):
            for s in resp.sources:
                pub_str = f" · published `{s.published_at[:10]}`" if s.published_at else ""
                st.markdown(
                    f"- `{s.chunk_id}` · **{s.filename}** · p. {s.page}{pub_str} · "
                    f"dist `{s.distance:.4f}` · *{s.label}*"
                )

    # Feedback + Talk to staff actions after every answer.
    fb_col1, fb_col2, fb_col3 = st.columns([1, 1, 2])
    if fb_col1.button("👍 Helpful", key=f"fb_up_{resp.log_id}"):
        with Session(engine) as session:
            record_feedback(resp.log_id, "up", session=session)
        st.toast("Thanks for your feedback!")
    if fb_col2.button("👎 Not helpful", key=f"fb_down_{resp.log_id}"):
        with Session(engine) as session:
            record_feedback(resp.log_id, "down", session=session)
        st.toast("Feedback recorded for staff review.")
    if fb_col3.button(lbl["talk_staff"], key=f"escalate_{resp.log_id}"):
        st.session_state["show_ticket_form"] = True

    if settings.profile != "lite":
        st.button("Explain simpler", disabled=True, help="Wired in Milestone 6 (lite_plus).")

    # Inline ticket creation form.
    if st.session_state.get("show_ticket_form"):
        with st.form("create_ticket_form"):
            st.markdown("#### Create a staff support ticket")
            contact = st.text_input("Optional contact (email or phone for staff follow-up)")
            extra_note = st.text_area(
                "Question / details",
                value=st.session_state.get("last_question", ""),
                max_chars=settings.max_question_chars,
            )
            submitted = st.form_submit_button("Submit ticket")
            if submitted:
                reason = resp.escalation_reason or "user_request"
                src_dicts = [
                    {"chunk_id": s.chunk_id, "filename": s.filename, "page": s.page}
                    for s in resp.sources
                ]
                try:
                    with Session(engine) as session:
                        created = create_ticket(
                            question=extra_note,
                            reason=reason,
                            language=ui_lang,
                            contact=contact,
                            student_id=st.session_state.get("student_id"),
                            ai_answer=resp.answer,
                            sources=src_dicts,
                            session=session,
                            settings=settings,
                        )
                    st.success(
                        f"Ticket created! Save your tracking code: **`{created.public_code}`**"
                    )
                    st.session_state["show_ticket_form"] = False
                except InputValidationError as exc:
                    st.error(str(exc))


def _render_track_ticket(settings, engine) -> None:
    st.subheader("Track a ticket by public code")
    code = st.text_input("Public code (e.g. TKT-ABCD-EFGH)", key="track_code_input")
    if st.button("Look up ticket", key="track_code_btn"):
        with Session(engine) as session:
            view = get_ticket_by_code(code, session=session, settings=settings)
        if view is None:
            st.warning("No ticket found with that code.")
        else:
            _render_ticket_card(view, show_internal=False)


def _render_my_space(settings, engine, vectorstore, embedder) -> None:
    st.subheader("My Space (opt-in)")
    st.caption(
        "Anonymous use always works without a profile. Creating a profile generates a "
        "one-time access code stored only as a SHA-256 hash — it cannot be recovered if lost."
    )

    if st.session_state.get("student_id"):
        student_id = st.session_state["student_id"]
        top_c1, top_c2 = st.columns([4, 1])
        top_c1.success("Signed in to My Space.")
        if top_c2.button("Sign out", key="ms_signout"):
            st.session_state.pop("student_id", None)
            st.rerun()

        ms_ov, ms_rec, ms_cl, ms_req = st.tabs(
            ["Overview", "Recommendations", "Checklists", "My requests"]
        )

        with ms_ov:
            with Session(engine) as session:
                ov = get_student_overview(student_id, session=session, settings=settings)
            m1, m2, m3 = st.columns(3)
            m1.metric("Open requests", ov["ticket_counts"]["open"])
            m2.metric("Active checklists", len(ov["checklists"]))
            m3.metric("Saved / applied scholarships", len(ov["saved_scholarships"]))

            st.markdown("#### Saved scholarships")
            if not ov["saved_scholarships"]:
                st.caption("No saved scholarships yet.")
            for rec in ov["saved_scholarships"]:
                soon = " · ⏰ **Closes soon**" if rec.closes_soon else ""
                st.markdown(
                    f"- **{rec.name}** (`{rec.saved_status}`) — Deadline: `{rec.deadline or 'N/A'}`{soon}"
                )

            st.markdown("#### Checklist progress")
            if not ov["checklists"]:
                st.caption("No checklists started yet.")
            for cl in ov["checklists"]:
                st.write(f"**{cl.title}** ({cl.completed}/{cl.total})")
                st.progress(cl.progress_pct / 100.0)

        with ms_rec:
            st.markdown("#### Verified scholarships matching your profile")
            with Session(engine) as session:
                recs = get_scholarship_recommendations(student_id=student_id, session=session)
            if not recs:
                st.info("No active verified scholarships match right now.")
            for rec in recs:
                with st.container(border=True):
                    soon = " · ⏰ **Closes soon**" if rec.closes_soon else ""
                    st.markdown(f"**{rec.name}** — {rec.provider}{soon}")
                    if rec.description:
                        st.write(rec.description)
                    st.caption(
                        f"Deadline: `{rec.deadline or 'Not specified'}` | "
                        f"Match reasons: {'; '.join(rec.match_reasons)}"
                    )
                    if rec.apply_url:
                        st.markdown(f"[Official link]({rec.apply_url})")
                    if rec.source_filename:
                        st.caption(f"Source: {rec.source_filename} (p. {rec.source_page})")
                    b1, b2, b3 = st.columns(3)
                    if b1.button("Save", key=f"rec_save_{rec.scholarship_id}"):
                        with Session(engine) as session:
                            set_recommendation_status(student_id, rec.scholarship_id, "saved", session=session)
                        st.rerun()
                    if b2.button("Applied", key=f"rec_app_{rec.scholarship_id}"):
                        with Session(engine) as session:
                            set_recommendation_status(student_id, rec.scholarship_id, "applied", session=session)
                        st.rerun()
                    if b3.button("Dismiss", key=f"rec_dis_{rec.scholarship_id}"):
                        with Session(engine) as session:
                            set_recommendation_status(student_id, rec.scholarship_id, "dismissed", session=session)
                        st.rerun()

            st.divider()
            st.markdown("#### Learning resources & support services")
            if st.button("Load matching resources & support", key="load_res_sup"):
                resources = retrieve_resources_or_support("resource", embedder=embedder, vectorstore=vectorstore)
                supports = retrieve_resources_or_support("support", embedder=embedder, vectorstore=vectorstore)
                st.write("**Resources:**", resources or "None indexed yet.")
                st.write("**Support services:**", supports or "None indexed yet.")

        with ms_cl:
            st.markdown("#### Start a checklist from a staff template")
            with Session(engine) as session:
                templates = list_checklist_templates(session=session)
            if templates:
                tpl_map = {f"{t.title} ({t.topic})": t.template_id for t in templates}
                choice = st.selectbox("Choose process template", list(tpl_map.keys()))
                if st.button("Start checklist", key="start_cl_btn"):
                    with Session(engine) as session:
                        create_checklist_from_template(student_id, tpl_map[choice], session=session)
                    st.rerun()
            else:
                st.caption("No checklist templates added by staff yet.")

            st.divider()
            with Session(engine) as session:
                my_cls = list_student_checklists(student_id, session=session)
            for cl in my_cls:
                with st.container(border=True):
                    st.markdown(f"#### {cl.title} (`{cl.completed}/{cl.total}` — {cl.progress_pct:.0f}%)")
                    st.progress(cl.progress_pct / 100.0)
                    for item in cl.items:
                        label = item["task"]
                        if item["required_doc"]:
                            label += f"  *(Doc: {item['required_doc']})*"
                        checked = st.checkbox(label, value=item["done"], key=f"cl_{cl.checklist_id}_{item['item_id']}")
                        if checked != item["done"]:
                            with Session(engine) as session:
                                toggle_checklist_item(cl.checklist_id, item["item_id"], student_id, checked, session=session)
                            st.rerun()

        with ms_req:
            with Session(engine) as session:
                my_tickets = list_student_tickets(student_id, session=session, settings=settings)
            if not my_tickets:
                st.info("You have not linked any tickets to this profile yet.")
            for view in my_tickets:
                with st.container(border=True):
                    _render_ticket_card(view, show_internal=False)
                    reply_txt = st.text_input(
                        "Send follow-up (reopens resolved tickets)",
                        key=f"stu_reply_in_{view.ticket_id}",
                    )
                    if st.button("Send follow-up", key=f"stu_reply_btn_{view.ticket_id}"):
                        try:
                            with Session(engine) as session:
                                student_reply_ticket(
                                    view.ticket_id,
                                    student_id,
                                    reply_txt,
                                    session=session,
                                    settings=settings,
                                )
                            st.success("Follow-up sent.")
                            st.rerun()
                        except (InputValidationError, TicketAccessError, InvalidTransitionError) as exc:
                            st.error(str(exc))
        return

    tab_login, tab_create = st.tabs(["Sign in with access code", "Create opt-in profile"])
    with tab_login:
        code_in = st.text_input("Access code", type="password", key="ms_access_code")
        if st.button("Sign in", key="ms_login_btn"):
            try:
                with Session(engine) as session:
                    profile = authenticate_student(
                        code_in,
                        session=session,
                        client_ip="local-streamlit",
                        settings=settings,
                    )
                if profile is None:
                    st.error("Invalid access code.")
                else:
                    st.session_state["student_id"] = profile.student_id
                    st.rerun()
            except RateLimitError as exc:
                st.error(str(exc))

    with tab_create:
        with st.form("ms_create_form"):
            pref_lang = st.selectbox("Preferred language", settings.ui_language_list)
            degree = st.text_input("Degree level (optional, e.g. UG, PG)")
            cat = st.text_input("Category (optional)")
            state = st.text_input("State (optional)")
            interests_raw = st.text_input("Interests (comma-separated, optional)")
            create_btn = st.form_submit_button("Create profile & generate access code")
            if create_btn:
                interests = [x.strip() for x in interests_raw.split(",") if x.strip()]
                with Session(engine) as session:
                    profile, raw_code = create_student_profile(
                        session=session,
                        language=pref_lang,
                        degree_level=degree,
                        category=cat,
                        state=state,
                        interests=interests,
                    )
                st.warning(
                    "Save this access code NOW — it is shown ONLY ONCE and cannot be recovered:"
                )
                st.code(raw_code, language=None)
                st.session_state["student_id"] = profile.student_id


def _admin_gate(settings, key_prefix: str) -> bool:
    if st.session_state.get("admin_authenticated"):
        return True
    pwd = st.text_input("Admin / staff password", type="password", key=f"{key_prefix}_pwd")
    if st.button("Unlock", key=f"{key_prefix}_unlock"):
        if verify_admin_password(pwd, settings=settings):
            st.session_state["admin_authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password.")
    return False


def _render_admin_docs(settings, engine, vectorstore, embedder) -> None:
    st.subheader("Admin Documents (Daily Draft / Canary / Publish Workflow)")
    if not _admin_gate(settings, "docs"):
        return

    from sqlalchemy.orm import sessionmaker

    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with Session(engine) as session:
        docs = session.execute(select(Document).order_by(Document.updated_at.desc())).scalars().all()
    doc_options = {"(New document)": None, **{f"{d.filename} ({d.doc_id}, v{d.version})": d.doc_id for d in docs}}

    with st.form("upload_pdf_form"):
        uploaded = st.file_uploader("Upload PDF (creates DRAFT version)", type=["pdf"])
        c1, c2, c3 = st.columns(3)
        category = c1.selectbox("Category", VALID_CATEGORIES)
        lang = c2.selectbox("Document language", settings.ui_language_list)
        target_label = c3.selectbox("Target document", list(doc_options.keys()))
        submit_up = st.form_submit_button("Upload Draft")
        if submit_up and uploaded is not None:
            try:
                sub = submit_draft_upload(
                    pdf_bytes=uploaded.getvalue(),
                    filename=uploaded.name,
                    category=category,
                    language=lang,
                    uploaded_by="admin",
                    doc_id=doc_options[target_label],
                    session_factory=sf,
                    vectorstore=vectorstore,
                    embedder=embedder,
                    settings=settings,
                    run_async=False,
                    wait_for_lock=False,
                )
                if sub.status == "unchanged":
                    st.info(sub.message)
                elif sub.status == "matches_archived":
                    st.warning(sub.message)
                else:
                    st.session_state["last_job_id"] = sub.job_id
                    st.success(f"{sub.message} (doc=`{sub.doc_id}`, v`{sub.version}`)")
            except Exception as exc:
                st.error(f"Upload failed: {exc}")

    last_job_id = st.session_state.get("last_job_id")
    if last_job_id:
        with Session(engine) as session:
            job = get_job(last_job_id, session=session)
        if job:
            st.progress(min(1.0, float(job["progress_pct"]) / 100.0))
            st.caption(
                f"Job `{job['job_id']}` · `{job['status']}` · "
                f"reused=`{job['reused_chunks']}` embedded=`{job['embedded_chunks']}` — {job['message']}"
            )
            if job["error"]:
                st.error(f"Job error: {job['error']}")

    with Session(engine) as session:
        recent_jobs = list_recent_jobs(session, limit=10)
    if recent_jobs:
        with st.expander(f"Recent ingest jobs ({len(recent_jobs)})", expanded=any(j["status"] == "failed" for j in recent_jobs)):
            for j in recent_jobs:
                st.markdown(
                    f"- `{j['job_id']}` · doc `{j['doc_id']}` v{j['version']} · "
                    f"**`{j['status']}`** ({j['progress_pct']:.0f}%) — {j['message']}"
                )
                if j["error"]:
                    st.caption(f"Error: `{j['error']}`")

    st.divider()
    if not docs:
        st.info("No documents uploaded yet.")
        return

    for doc in docs:
        with st.container(border=True):
            c1, c2 = st.columns([4, 1])
            c1.markdown(
                f"**{doc.filename}** (`{doc.doc_id}`) · `{doc.category}` · "
                f"active v{doc.version} · {doc.chunk_count} chunks · `{doc.status}`"
            )
            if c2.button("Delete Doc", key=f"del_{doc.doc_id}"):
                with Session(engine) as session:
                    delete_document(doc.doc_id, session=session, vectorstore=vectorstore, settings=settings)
                st.rerun()

            with Session(engine) as session:
                versions = list_versions(doc.doc_id, session=session)
            for ver in versions:
                with st.expander(
                    f"v{ver['version']} — `{ver['status']}` "
                    f"(chunks={ver['chunk_count']}, reused={ver['reused_chunks']}, embedded={ver['embedded_chunks']})",
                    expanded=(ver["status"] == "draft"),
                ):
                    if ver["change_summary"]:
                        st.write("**Change summary:**", ver["change_summary"])
                    if ver["canary_results"]:
                        st.write("**Canary gate:**", {k: v for k, v in ver["canary_results"].items() if k != "items"})
                    if ver["status"] == "draft":
                        pq = st.text_input("Preview question (draft only)", key=f"pq_{doc.doc_id}_{ver['version']}")
                        if st.button("Preview draft", key=f"pbtn_{doc.doc_id}_{ver['version']}") and pq.strip():
                            st.json(preview_draft(doc.doc_id, ver["version"], pq, vectorstore=vectorstore, embedder=embedder))
                        ov = st.checkbox("Override blocked canary", key=f"ov_{doc.doc_id}_{ver['version']}")
                        ov_reason = st.text_input("Override reason (required if overriding)", key=f"ovr_{doc.doc_id}_{ver['version']}")
                        if st.button("Publish Draft", type="primary", key=f"pub_{doc.doc_id}_{ver['version']}"):
                            try:
                                with Session(engine) as session:
                                    pub = publish_draft(
                                        doc.doc_id,
                                        ver["version"],
                                        actor="admin",
                                        override_canary=ov,
                                        override_reason=ov_reason,
                                        session=session,
                                        vectorstore=vectorstore,
                                        settings=settings,
                                    )
                                st.success(f"Published v{ver['version']}! Affected dependents flagged: {pub['affected']}")
                                st.rerun()
                            except (CanaryBlockedError, WorkflowError) as exc:
                                st.error(str(exc))
                    elif ver["status"] == "archived":
                        if st.button("Restore v" + str(ver["version"]), key=f"rst_{doc.doc_id}_{ver['version']}"):
                            try:
                                r = restore_version(
                                    doc.doc_id,
                                    ver["version"],
                                    actor="admin",
                                    session_factory=sf,
                                    vectorstore=vectorstore,
                                    embedder=embedder,
                                    settings=settings,
                                )
                                st.success(f"Restored as v{r['version']}!")
                                st.rerun()
                            except (IntegrityMismatchError, WorkflowError) as exc:
                                st.error(str(exc))
                    if ver["status"] != "active":
                        if st.button("Delete v" + str(ver["version"]), key=f"delv_{doc.doc_id}_{ver['version']}"):
                            with Session(engine) as session:
                                delete_version(doc.doc_id, ver["version"], actor="admin", session=session, vectorstore=vectorstore)
                            st.rerun()


def _render_admin_catalog(settings, engine, vectorstore, embedder) -> None:
    st.subheader("Admin FAQ, Scholarships & Checklist Templates")
    if not _admin_gate(settings, "catalog"):
        return

    c_faq, c_sch, c_cl = st.tabs(["Verified FAQs", "Scholarships", "Checklist Templates"])

    with c_faq:
        with st.form("add_faq_form"):
            flang = st.selectbox("Language", settings.ui_language_list, key="faq_lang")
            fq = st.text_input("Question")
            fa = st.text_area("Simple-language verified answer")
            fver = st.text_input("Verified by (leave blank to keep unverified/unindexed)")
            if st.form_submit_button("Add FAQ"):
                try:
                    with Session(engine) as session:
                        create_faq_entry(
                            language=flang,
                            question=fq,
                            answer_simple=fa,
                            verified_by=fver or None,
                            session=session,
                            vectorstore=vectorstore,
                            embedder=embedder,
                        )
                    st.success("FAQ saved.")
                    st.rerun()
                except InputValidationError as exc:
                    st.error(str(exc))

        with Session(engine) as session:
            faqs = list_faq_entries(session=session)
        for faq in faqs:
            col1, col2, col3 = st.columns([4, 1, 1])
            col1.markdown(
                f"**[{faq.language}] {faq.question}** — verified_by=`{faq.verified_by}` · active=`{faq.is_active}`"
            )
            if not faq.verified_by:
                if col2.button("Verify", key=f"faq_ver_{faq.faq_id}"):
                    with Session(engine) as session:
                        verify_faq_entry(faq.faq_id, "admin", session=session, vectorstore=vectorstore, embedder=embedder)
                    st.rerun()
            else:
                if col2.button("Toggle", key=f"faq_tog_{faq.faq_id}"):
                    with Session(engine) as session:
                        set_faq_active(faq.faq_id, not faq.is_active, session=session, vectorstore=vectorstore, embedder=embedder)
                    st.rerun()
            if col3.button("Delete", key=f"faq_del_{faq.faq_id}"):
                with Session(engine) as session:
                    delete_faq_entry(faq.faq_id, session=session, vectorstore=vectorstore)
                st.rerun()

    with c_sch:
        with st.form("add_sch_form"):
            sname = st.text_input("Scholarship name")
            sprov = st.text_input("Provider")
            sdesc = st.text_area("Description")
            sdl = st.text_input("Deadline (YYYY-MM-DD, optional)")
            surl = st.text_input("Official application URL (optional)")
            sver = st.text_input("Verified by (leave blank to keep hidden from students)")
            if st.form_submit_button("Add scholarship"):
                try:
                    with Session(engine) as session:
                        create_scholarship(
                            name=sname,
                            provider=sprov,
                            description=sdesc,
                            deadline=sdl or None,
                            apply_url=surl,
                            verified_by=sver or None,
                            session=session,
                        )
                    st.success("Scholarship saved.")
                    st.rerun()
                except InputValidationError as exc:
                    st.error(str(exc))

        with Session(engine) as session:
            all_sch = list_all_scholarships(session=session)
        for sch in all_sch:
            col1, col2 = st.columns([4, 1])
            col1.markdown(
                f"**{sch.name}** ({sch.provider}) · deadline=`{sch.deadline or 'N/A'}` · verified_by=`{sch.verified_by}`"
            )
            if not sch.verified_by and col2.button("Verify", key=f"sch_ver_{sch.scholarship_id}"):
                with Session(engine) as session:
                    verify_scholarship(sch.scholarship_id, "admin", session=session)
                st.rerun()

    with c_cl:
        with st.form("add_tpl_form"):
            ttopic = st.text_input("Topic (e.g. admission, scholarship)")
            ttitle = st.text_input("Template title")
            tsteps = st.text_area("Steps (one per line: Task | Required Document)")
            if st.form_submit_button("Create checklist template"):
                parsed_items = []
                for line in tsteps.splitlines():
                    if not line.strip():
                        continue
                    parts = [p.strip() for p in line.split("|", 1)]
                    parsed_items.append({"task": parts[0], "required_doc": parts[1] if len(parts) > 1 else ""})
                try:
                    with Session(engine) as session:
                        create_checklist_template(
                            topic=ttopic,
                            title=ttitle,
                            items=parsed_items,
                            session=session,
                        )
                    st.success("Template created.")
                    st.rerun()
                except InputValidationError as exc:
                    st.error(str(exc))


def _render_staff_tickets(settings, engine) -> None:
    st.subheader("Staff Dashboard & Tickets")
    if not _admin_gate(settings, "staff"):
        return

    with Session(engine) as session:
        counts = get_ticket_counts(session=session, settings=settings)
        stats = get_staff_dashboard_stats(session=session, settings=settings)
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Open", counts["open"])
    m2.metric("In Review", counts["in_review"])
    m3.metric("Resolved", counts["resolved"])
    m4.metric("Sensitive (open)", counts["sensitive_open"])
    m5.metric(f"Aged (>{settings.ticket_age_warn_days}d)", counts["aged_open"])

    with st.expander("Analytics (no personal data)", expanded=False):
        a1, a2, a3 = st.columns(3)
        a1.json({"answer_quality": stats["answer_quality"]})
        a2.json({"knowledge_gaps": stats["knowledge_gaps"], "content_upkeep": stats["content_upkeep"]})
        a3.json({"aggregate_usage": stats["aggregate_usage"], "tesseract_ocr": check_tesseract_status()})

    status_filter = st.selectbox("Filter status", ["all", "open", "in_review", "resolved"])
    with Session(engine) as session:
        board = list_staff_tickets(session=session, status=status_filter, settings=settings)

    if not board:
        st.info("No tickets match this filter.")
        return

    for view in board:
        with st.container(border=True):
            _render_ticket_card(view, show_internal=True)
            assignee = st.text_input(
                "Assignee",
                value=view.assignee or "",
                key=f"st_asg_{view.ticket_id}",
            )
            reply = st.text_area(
                "Staff reply (required to resolve)",
                key=f"st_rep_{view.ticket_id}",
                height=75,
            )
            b1, b2, b3 = st.columns(3)
            if b1.button("Mark In Review", key=f"st_rev_{view.ticket_id}"):
                try:
                    with Session(engine) as session:
                        staff_update_ticket(
                            view.ticket_id,
                            actor_role="staff",
                            reply_body=reply or None,
                            new_status="in_review",
                            assignee=assignee,
                            session=session,
                            settings=settings,
                        )
                    st.success("Moved to in_review.")
                    st.rerun()
                except InvalidTransitionError as exc:
                    st.error(str(exc))

            if b2.button("Post Reply", key=f"st_post_{view.ticket_id}"):
                try:
                    with Session(engine) as session:
                        staff_update_ticket(
                            view.ticket_id,
                            actor_role="staff",
                            reply_body=reply,
                            assignee=assignee,
                            session=session,
                            settings=settings,
                        )
                    st.success("Reply posted.")
                    st.rerun()
                except InvalidTransitionError as exc:
                    st.error(str(exc))

            if b3.button("Resolve", type="primary", key=f"st_res_{view.ticket_id}"):
                try:
                    with Session(engine) as session:
                        staff_update_ticket(
                            view.ticket_id,
                            actor_role="staff",
                            reply_body=reply,
                            new_status="resolved",
                            assignee=assignee,
                            session=session,
                            settings=settings,
                        )
                    st.success("Ticket resolved.")
                    st.rerun()
                except InvalidTransitionError as exc:
                    st.error(str(exc))


def main() -> None:
    st.set_page_config(page_title="AI Student Assistance Platform", layout="wide")
    try:
        settings, engine, vectorstore, embedder = _get_resources()
    except EmbeddingConfigMismatchError as exc:
        st.error(f"Startup refused due to embedding config mismatch: {exc}")
        st.stop()

    st.title(_labels(settings.ui_language_list[0])["title"])
    tabs = st.tabs(
        [
            "Student Chat",
            "Track Ticket",
            "My Space",
            "Admin Documents",
            "Admin FAQ & Scholarships",
            "Staff Tickets",
        ]
    )

    with tabs[0]:
        _render_student_chat(settings, engine, vectorstore, embedder)
    with tabs[1]:
        _render_track_ticket(settings, engine)
    with tabs[2]:
        _render_my_space(settings, engine, vectorstore, embedder)
    with tabs[3]:
        _render_admin_docs(settings, engine, vectorstore, embedder)
    with tabs[4]:
        _render_admin_catalog(settings, engine, vectorstore, embedder)
    with tabs[5]:
        _render_staff_tickets(settings, engine)


if __name__ == "__main__":
    main()
