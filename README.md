# AI Student Assistance Platform — Project Overview

> A complete product, architecture, API, workflow, UI wireframe, and setup guide for `student-assist`.
> Jump straight to [Setup Instructions](#11-setup-instructions) to run the platform locally.

---

## 1. What This Project Is About

**AI Student Assistance Platform** is a **zero-cost, offline-first, institutional Q&A, scholarship discovery, checklist, and human-escalation platform** built exclusively with permissive open-source software.

It helps colleges and universities answer student questions in **English (`en`), Hindi (`hi`), Marathi (`mr`), and romanized Hinglish**, backed strictly by **verified institutional PDFs and staff-curated FAQs** — running locally on CPU without paid cloud APIs, external LLM subscriptions, or student data leaving campus.

---

## 2. What Was the Problem

Colleges and students face recurring operational and trust gaps:

1. **Fragmented, hard-to-search notices & syllabi:** Critical rules (passing percentages, credit tables, internal/external splits, exam forms, scholarship deadlines, practical slips) are buried inside long PDFs and multi-page tables.
2. **Language barriers:** Many students prefer asking in Hindi, Marathi, or Hinglish, while official circulars are usually published in formal English.
3. **Unreliable / hallucinating chatbots:** Generic LLM chatbots invent policy numbers, dates, and eligibility criteria — unacceptable for academic or financial rules — and send student questions to third-party APIs.
4. **High repetitive workload for staff:** Administrative staff repeatedly answer identical routine questions while urgent/sensitive cases (ragging, harassment, mental health, fee disputes) risk getting lost in general queues.
5. **Risky document updates:** Overwriting a live syllabus or notice directly can break student answers mid-semester with no preview, quality check, rollback, or tracking of dependent FAQs/scholarships.
6. **Budget & privacy constraints:** Public and smaller institutions often cannot afford GPU servers, SaaS licenses, or forced student accounts.

---

## 3. What Was the Solution

We built a **grounded, retrieval-first platform** (`PROFILE=lite` default, no LLM required) paired with a safe human-in-the-loop workflow:

- **Strict Grounding (Zero Hallucination by Design):** Answers return verified **Original text** passages with exact `filename`, `page`, and version `published_at` date. Server-side verifiers enforce citation and numeric grounding; out-of-scope questions are refused instead of guessed.
- **Two-Level Distance Confidence Policy:**
  - `distance <= CONFIDENT_DISTANCE` (`0.4604` provisional for `BAAI/bge-m3`): confident answer.
  - `CONFIDENT_DISTANCE < distance <= MAX_DISTANCE` (`0.4948` provisional): answerable with a *"not sure, please check with staff"* warning + ticket escalation button.
  - `distance > MAX_DISTANCE`: refused cleanly with **Talk to staff**.
- **Safety & Privacy First:** Input sanitization, injection-phrase detection, multilingual sensitive-keyword screening (escalates immediately with `EMERGENCY_CONTACT`), and PII redaction before writing `chat_logs`.
- **Safe Daily Document Updates:** New PDF uploads enter as isolated **`draft`** versions (`state="draft"` in Chroma), reuse unchanged chunk embeddings incrementally, generate a page-level change summary, pass a **page-or-single-chunk-facts canary gate** (`tests/eval/canary.jsonl`), allow admin-only preview, and publish atomically with instant rollback and dependent item re-verification flags.
- **Opt-In Continuity (No Forced Login):** Students can ask anonymously and track tickets via a public code (`TKT-XXXX-XXXX`), or optionally create a **My Space** profile secured by a one-time access code (only its SHA-256 hash is stored).
- **100% Free & Offline-Capable:** Runs locally on Windows or Linux CPU with `HF_HUB_OFFLINE=1` using SQLite (WAL) + single-collection ChromaDB (`cosine`) + Streamlit pilot UI or React + FastAPI production stack.

---

## 4. Who Are the Users & What They Will Do

| User Role | Auth Mechanism | What They Can Do |
|---|---|---|
| **Student (Anonymous / Public)** | None required | Ask questions in `en`/`hi`/`mr`/Hinglish filtered by category; view verified passages with filename, page, and publish date; give feedback; escalate to a support ticket; track ticket status & timeline using a `TKT-...` public code. |
| **Student (Opt-in "My Space")** | One-time access code → JWT (`role="student"`) | Everything above, plus view personal overview dashboard, browse matched **verified scholarships** (`Save` / `Applied` / `Dismiss`), start & check off **process checklists**, view/reply to only their own tickets. |
| **Staff** | Email + Argon2id password → JWT (`role="staff"`) | View staff analytics dashboard; triage ticket board (sensitive & aged tickets prioritized); reply, assign, and transition ticket statuses; view documents, scholarships, FAQs, and checklist templates; verify scholarships and FAQs. |
| **Admin** | Email + Argon2id password → JWT (`role="admin"`) | Everything Staff can do, plus upload PDF **drafts**, monitor ingest jobs, inspect change summaries & canary results, **preview drafts**, **publish** (or override blocked canary with logged reason), **restore/rollback** archived versions, delete non-active versions or whole documents, create scholarships/checklist templates, and delete FAQs. |

---

## 5. Core Functionalities

1. **Multilingual Grounded Q&A (`core/rag.py`)**
   - Supports `en`, `hi`, `mr`, and Hinglish via `BAAI/bge-m3` (1024-dim, active default) or `intfloat/multilingual-e5-small` (384-dim).
   - Category allow-list filtering (`general`, `scholarship`, `procedure`, `support`, `resource`, `faq`).
   - Strictly queries `state="active"` vectors for students — draft and archived content is never exposed.
   - Records thumbs-up/down feedback linked to redacted `chat_logs`.
2. **Safety, Escalation & PII Redaction (`core/safety.py`)**
   - Strips control/invisible characters and enforces length caps.
   - Detects prompt-injection phrases inside uploaded PDFs (flagged per chunk) and user queries.
   - Screens multilingual triggers (`ragging`, `harassment`, `mental_health`, `fee_dispute`) to escalate immediately with emergency contact details.
   - Redacts emails, phone numbers, PAN, and ID-like tokens before logging.
3. **PDF Ingestion & Smart Parsing (`core/ingest.py`)**
   - Magic-byte check, file size cap, encryption rejection, UUID-suffixed stored filenames.
   - `pdfplumber` compact data-grid table extraction (converts structured tables such as credit tables into Markdown).
   - Cross-page continuation handling for split items across page boundaries.
   - Page-boundary chunking (`RecursiveCharacterTextSplitter(1000, 150)`) with heading prepend and sparse/scanned page detection (`scanned_pages`).
4. **Daily Document Lifecycle (`core/doc_workflow.py`)**
   - Draft creation with background job tracking (`queued` → `processing` → `ready` / `failed`), serialized by a `try/finally`-guarded process-wide `_INGEST_LOCK`.
   - Startup `recover_stale_jobs()` marks interrupted `queued`/`processing` jobs as `failed`.
   - Incremental vector reuse via per-chunk `sha256(embed_model + '\x00' + text)`.
   - Change summary (pages added/changed/removed, chunk delta warning, `scanned_pages`, flagged chunks).
   - **Canary quality gate** (`tests/eval/canary.jsonl`, stored at draft creation time): passes per question if `expected_page` matches **OR** a single chunk contains all `expected_key_facts`; blocks publish above `CANARY_MAX_FAIL` unless admin overrides with an audit-logged reason; emits drift warnings without altering `MAX_DISTANCE`.
   - Identical file handling (no-op if matching active; offers Restore if matching archived).
   - Atomic publish with automatic rollback on failure; `restore_version()` verifies stored PDF SHA-256; enforces `VERSION_RETENTION`.
   - Automatically flags dependent scholarships, FAQs, and checklist templates as `needs_reverification` on publish/rollback (never deletes them).
5. **Tickets & Escalation (`core/tickets.py`)**
   - Strict ticket lifecycle state machine with event timelines (`created`, replies, status changes, assignee updates).
   - Public code lookup (`TKT-...`) + rate-limited My Space access-code authentication.
   - Staff board automatically sorts sensitive cases first and flags aged tickets.
6. **Scholarships, FAQs & Checklists (`core/recommend.py`, `core/dashboard.py`, `core/checklist.py`)**
   - Verified SQL scholarships matched against opt-in student profiles with deadline/closes-soon indicators and `saved`/`applied`/`dismissed` tracking.
   - Staff-written verified simple-language FAQs indexed into Chroma (`category="faq"`).
   - Reusable process checklist templates converted into per-student interactive progress checklists.
7. **Security, Operations & Optional `lite_plus`**
   - Argon2id password hashing, JWT access/refresh tokens, default-deny RBAC on all `/api/student/*` and `/api/admin/*` endpoints.
   - Uniform error envelope `{"error": {"code": "...", "message": "..."}}`, strict CORS allow-list, security headers, `Cache-Control: no-store` on private routes, IP rate limiting.
   - WAL-safe backup & restore script (`backend/scripts/backup.ps1`), index rebuild (`scripts/rebuild_index.py`), offline retrieval evaluator (`scripts/eval_retrieval.py`), and benchmarking scripts.
   - Optional `PROFILE=lite_plus` scaffolding (`prompts.py`, `translate.py`, `llm.py`) ready if a local LLM passes hardware benchmarks.

---

## 6. Workflow Diagrams

### 6.1 Student Question, Safety & Escalation Flow

```mermaid
flowchart TD
    A["Student asks question (en / hi / mr / Hinglish)"] --> B["Sanitize & validate input"]
    B --> C{"Sensitive keyword detected?"}
    C -- Yes --> D["Immediate escalation + show EMERGENCY_CONTACT"]
    D --> E["Offer 'Talk to staff' ticket"]
    C -- No --> F["Embed query (offline CPU model)"]
    F --> G["ChromaDB cosine search (filter: state='active' + optional category)"]
    G --> H{"Top distance check"}
    H -- "> MAX_DISTANCE" --> I["Refuse cleanly (confidence='none') + offer ticket"]
    H -- "CONFIDENT < d <= MAX" --> J["Show Original text + 'Not sure, check with staff' notice (confidence='low')"]
    H -- "<= CONFIDENT_DISTANCE" --> K["Show verified Original text passages + filename, page, published_at (confidence='high')"]
    J --> L["Redact PII -> log to chat_logs"]
    K --> L
    I --> L
    L --> M{"Student satisfied?"}
    M -- Yes --> N["Optional thumbs-up feedback"]
    M -- No / Needs help --> E
    E --> O["Ticket created (TKT-XXXX-XXXX) -> Track anytime"]
```

### 6.2 Admin Daily Document Update Workflow (Draft → Canary → Publish → Rollback)

```mermaid
flowchart TD
    U["Admin uploads PDF"] --> V["Validate magic bytes, size, encryption, SHA-256"]
    V --> W{"Matches existing PDF hash?"}
    W -- "Active version" --> W1["No-op ('unchanged')"]
    W -- "Archived version" --> W2["Prompt Restore instead of new version"]
    W -- "New / Changed" --> L["Acquire _INGEST_LOCK (try/finally safe)"]
    L --> J["Create DocumentVersion (draft) + IngestJob (queued)"]
    J --> E["Extract text, pdfplumber tables & page hashes"]
    E --> R["Compute chunk_hash -> reuse matching vectors, embed only new/changed chunks"]
    R --> C["Upsert draft vectors (state='draft') to Chroma"]
    C --> S["Build change summary (pages added/changed/removed, delta %, scanned_pages, flags)"]
    S --> G["Run canary gate (canary.jsonl): pass if expected_page OR 1 chunk has all key facts"]
    G --> ST["Store canary_results_json, release _INGEST_LOCK, job='ready'"]
    ST --> P{"Admin reviews & previews draft"}
    P -- "Preview only" --> PV["Query strictly state='draft'"]
    P -- "Delete draft" --> DEL["Remove draft vectors, rows & PDF"]
    P -- "Publish" --> B{"Canary blocked?"}
    B -- "Yes, no override reason" --> BLK["Blocked (409 canary_blocked)"]
    B -- "Yes, override + reason" --> OV["Audit-log canary_override"]
    OV --> PUB
    B -- No --> PUB["Atomic publish: flip draft->active, SQL commit, archive prev, flag dependents needs_reverification"]
    PUB -- "Failure injected / error" --> RB["Rollback: revert draft vectors to state='draft', old active stays live"]
    PUB -- Success --> CLEAN["Delete old active vectors from Chroma + apply VERSION_RETENTION"]
```

### 6.3 Ticket Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> open : Student / system creates ticket
    open --> in_review : Staff / admin assigns or reviews
    open --> resolved : Staff / admin resolves (reply required)
    in_review --> resolved : Staff / admin resolves (reply required)
    resolved --> open : Student follow-up reply
```

*(Sensitive tickets always sort to the top of the staff board; aged tickets display warning badges.)*

---

## 7. API Endpoints Reference

Base prefix: `/api`. All error responses follow `{"error": {"code": "...", "message": "..."}}`.
Run Uvicorn with **`--workers 1`** for ChromaDB single-process safety.

### 7.1 Public, Auth, Chat & Ticket Tracking (`routes_public.py`)

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/health` | Public | Server status, active profile, embed model, distance space, vector count (exempt from rate limit). |
| `POST` | `/api/auth/login` | Public | Staff/admin email + password login; returns JWT access & refresh tokens. |
| `POST` | `/api/auth/refresh` | Refresh JWT | Exchange valid refresh token for a new access token. |
| `POST` | `/api/student/profile` | Public | Create opt-in student profile; returns one-time `access_code` + student JWT. |
| `POST` | `/api/student/access-login` | Public (rate-limited) | Exchange student access code for student JWT. |
| `POST` | `/api/chat` | Public | Submit multilingual student question; returns grounded answer, confidence, passages, sources, or escalation. |
| `POST` | `/api/feedback` | Public | Record student feedback on a `chat_logs` entry. |
| `POST` | `/api/tickets` | Public / Optional Student JWT | Create a support ticket (linked to student if JWT supplied); returns `public_code`. |
| `GET` | `/api/tickets/track/{public_code}` | Public | Track ticket status and event timeline by `TKT-...` code. |

### 7.2 Authenticated Student — My Space (`routes_student.py`, default-deny `role="student"`)

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/student/overview` | `student` | Open tickets, counts, checklists, and saved scholarships summary. |
| `GET` | `/api/student/tickets` | `student` | List only the authenticated student's tickets. |
| `GET` | `/api/student/tickets/{ticket_id}` | `student` | Detail view for one owned ticket (404/403 if not owned). |
| `POST` | `/api/student/tickets/{ticket_id}/reply` | `student` | Post a reply on an owned ticket. |
| `GET` | `/api/student/recommendations` | `student` | Verified scholarships matched against the student's profile. |
| `POST` | `/api/student/recommendations/{scholarship_id}/status` | `student` | Mark scholarship as `saved`, `applied`, or `dismissed`. |
| `GET` | `/api/student/checklists` | `student` | List the student's active checklists and item completion. |
| `POST` | `/api/student/checklists/from-template/{template_id}` | `student` | Start a personal checklist from a staff template. |
| `PATCH` | `/api/student/checklists/{checklist_id}/items/{item_id}` | `student` | Toggle completion state of an owned checklist item. |

### 7.3 Staff & Admin (`routes_admin.py`, default-deny RBAC)

| Method | Endpoint | Role | Purpose |
|---|---|---|---|
| `GET` | `/api/admin/dashboard` | `staff`, `admin` | Staff operational metrics and analytics summary. |
| `GET` | `/api/admin/tickets` | `staff`, `admin` | List all tickets (optional `status_filter`), sensitive/aged prioritized. |
| `PATCH` | `/api/admin/tickets/{ticket_id}` | `staff`, `admin` | Reply, assign, or change status of a ticket. |
| `GET` | `/api/admin/documents` | `staff`, `admin` | List documents and active metadata. |
| `POST` | `/api/admin/documents` | `admin` | Direct PDF ingest endpoint (legacy/immediate). |
| `DELETE` | `/api/admin/documents/{doc_id}` | `admin` | Delete document, chunks, and Chroma vectors. |
| `POST` | `/api/admin/documents/draft` | `admin` | Upload PDF as **draft** (`202 Accepted`); queues background ingest job. |
| `GET` | `/api/admin/documents/jobs/{job_id}` | `admin` | Poll ingest job status, progress, reused/embedded counts, and errors. |
| `GET` | `/api/admin/documents/{doc_id}/versions` | `admin` | Full version history with change summaries and canary results. |
| `POST` | `/api/admin/documents/{doc_id}/versions/{version}/preview` | `admin` | Ask a preview question scoped strictly to one draft version. |
| `POST` | `/api/admin/documents/{doc_id}/versions/{version}/publish` | `admin` | Atomically publish a draft (supports explicit audit-logged `override_canary` + `override_reason`). |
| `POST` | `/api/admin/documents/{doc_id}/versions/{version}/restore` | `admin` | Verify stored PDF SHA-256 and rollback/re-publish an archived version. |
| `DELETE` | `/api/admin/documents/{doc_id}/versions/{version}` | `admin` | Delete a non-active (`draft`, `archived`, or `failed`) version. |
| `GET` | `/api/admin/scholarships` | `staff`, `admin` | List all scholarships (verified and unverified). |
| `POST` | `/api/admin/scholarships` | `admin` | Create a scholarship record. |
| `POST` | `/api/admin/scholarships/{scholarship_id}/verify` | `staff`, `admin` | Mark a scholarship verified (visible to students). |
| `GET` | `/api/admin/faqs` | `staff`, `admin` | List all FAQ entries. |
| `POST` | `/api/admin/faqs` | `staff`, `admin` | Create an FAQ entry (indexed only once verified). |
| `POST` | `/api/admin/faqs/{faq_id}/verify` | `staff`, `admin` | Verify and index an FAQ entry into Chroma (`category="faq"`). |
| `DELETE` | `/api/admin/faqs/{faq_id}` | `admin` | Delete an FAQ entry and remove its vector. |
| `GET` | `/api/admin/checklist-templates` | `staff`, `admin` | List checklist templates. |
| `POST` | `/api/admin/checklist-templates` | `admin` | Create a reusable checklist template. |

---

## 8. Tech Stack

| Layer | Technology / Library | Version | Role |
|---|---|---|---|
| **Runtime** | Python | `3.12.13` | Backend, ingestion, RAG, evaluation |
| **API Framework** | FastAPI + Uvicorn | `0.168.3` / `0.58.0` | Thin HTTP wrappers (`--workers 1`), OpenAPI |
| **Validation / Config** | Pydantic + `pydantic-settings` + `python-dotenv` | `2.14.4` / `2.16.4` / `1.2.4` | Typed settings, request/response schemas |
| **Auth / Security** | `argon2-cffi` + `pyjwt` | `25.1.0` / `2.15.1` | Argon2id password hashing, JWT RBAC |
| **Relational DB** | SQLite (WAL + FK) via SQLAlchemy | `2.1.10` | 17 relational tables + auto schema migration |
| **Vector DB** | ChromaDB (`PersistentClient`, `cosine`) | `1.5.9` | Single `institutional_docs` collection |
| **Embeddings** | `sentence-transformers` + CPU PyTorch | `6.3.0` / `2.16.0+cpu` | Local offline embeddings (`BAAI/bge-m3` 1024-dim / `multilingual-e5-small` 384-dim) |
| **PDF & Chunking** | `pypdf` + `pdfplumber` + `langchain-text-splitters` | `7.4.2` / `0.11.11` / `1.2.0` | PDF validation, table extraction, page-boundary splitting |
| **Pilot UI** | Streamlit | `1.68.0` | Rapid single-process laptop pilot UI (`sprint_ui/`) |
| **Production UI** | React + TypeScript + Vite + Tailwind CSS | `19` / `5.7` / `6.2` / `4` | SPA web frontend (`frontend/`) |
| **Testing & Ops** | `pytest`, `psutil`, PowerShell backup, Docker Compose, GitHub Actions | `9.2.0` / `7.2.2` | 81 automated tests, WAL backups, CI, container deploy |

---

## 9. System Design & Architecture

### 9.1 High-Level Architecture

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        STU["Student Browser<br/>(Help Chat / Track / My Space)"]
        ADM["Staff / Admin Browser<br/>(Docs / Catalog / Tickets)"]
    end

    subgraph Presentation["Presentation Layer"]
        FE["React + Vite + Tailwind<br/>(Production UI)"]
        ST["Streamlit Sprint UI<br/>(Laptop Pilot)"]
    end

    subgraph API["API Layer (single process, --workers 1)"]
        FA["FastAPI<br/>routes_public / routes_student / routes_admin<br/>RBAC + Rate Limit + Security Headers"]
    end

    subgraph Core["Shared Core (app/core — no UI/API imports)"]
        RAG["rag.py + safety.py"]
        WF["doc_workflow.py + ingest.py"]
        TK["tickets.py + checklist.py"]
        REC["recommend.py + dashboard.py"]
        EMB["embeddings.py<br/>(HF_HUB_OFFLINE=1, CPU)"]
    end

    subgraph Storage["Local Persistent Storage"]
        SQL["SQLite (WAL + FK)<br/>17 tables"]
        CHR["ChromaDB<br/>institutional_docs (cosine)"]
        PDF["Versioned PDFs<br/>(backend/data/uploads/)"]
    end

    STU --> FE
    ADM --> FE
    STU --> ST
    ADM --> ST
    FE --> FA
    FA --> RAG & WF & TK & REC
    ST --> RAG & WF & TK & REC
    RAG & WF & REC --> EMB
    RAG & WF & REC --> CHR
    RAG & WF & TK & REC --> SQL
    WF --> PDF
```

### 9.2 Storage Design

- **SQLite (`backend/data/app.db`, WAL mode + foreign keys, 17 tables):**
  - *Documents & Workflow:* `documents`, `document_versions`, `chunks`, `ingest_jobs`, `audit_logs`
  - *Support & Logs:* `tickets`, `ticket_events`, `chat_logs`
  - *Students & Guidance:* `student_profiles`, `scholarships`, `saved_recommendations`, `faq_entries`, `checklist_templates`, `checklist_template_items`, `checklists`, `checklist_items`
  - *Auth:* `users`
- **ChromaDB (`backend/data/chroma/`, single collection `institutional_docs`):**
  - Configured explicitly with `hnsw.space = "cosine"` and `embedding_function = None`.
  - Startup guard refuses to start if `embed_model`, `embed_dim`, `embed_backend`, or distance space mismatches config.
  - Every chunk carries metadata including `doc_id`, `version`, `filename`, `page`, `category`, `language`, `content_hash`, `chunk_hash`, `embed_model`, **`state` (`active` | `draft`)**, `published_at`, and `flagged`.

### 9.3 Architectural Invariants

- **Strict layer separation:** `app/core/*` never imports `fastapi` or `streamlit` (enforced by automated unit test).
- **Single-writer safety:** Always run **1 worker** for ChromaDB `PersistentClient`.
- **Default-deny security:** Every `/api/student/*` and `/api/admin/*` route requires an explicit role check (verified by automated 401/403 route tests).
- **Fail-closed startup:** Checks embedding config, DB schema migrations, stale ingest jobs, and Chroma `state` metadata coverage before serving.

---

## 10. UI & System Wireframes

### 10.1 Navigation & Layout (Common Shell)

```text
+-----------------------------------------------------------------------------+
| AI Student Assistance Platform   [Help Chat] [Track Ticket] [My Space]      |
|                                  [Admin Docs*] [Catalog*] [Staff Tickets*]  |
+-----------------------------------------------------------------------------+
  (* Streamlit pilot shows 6 top-level tabs; React SPA groups Staff/Admin.)
```

### 10.2 Student Help Chat Tab

```text
+-----------------------------------------------------------------------------+
| [i] Profile: lite (retrieval-only, no LLM). Shows verified Original text    |
|     with filename, page, and publish date.                                  |
|                                                                             |
|  Language: [English (en) v]        Category filter: [all v]                 |
|                                                                             |
|  Try an example:                                                            |
|  (Passing % & split?)  (न्यूनतम प्रतिशत अंक?)  (O grade SGPI?)              |
|                                                                             |
|  +-----------------------------------------------------------------------+  |
|  | Ask a question in any language...                                     |  |
|  +-----------------------------------------------------------------------+  |
|  [ Ask ]                                                                    |
|                                                                             |
|  -- Result Card (High / Low Confidence / Refused / Sensitive Alert) ------  |
|  | [!] If low confidence: "Not sure - please verify with staff."         |  |
|  | [!] If sensitive: Red alert + EMERGENCY_CONTACT                       |  |
|  |                                                                       |  |
|  | +-------------------------------------------------------------------+ |  |
|  | | syllabus.pdf - Page 3 (Published: 2026-12-20)   dist: 0.3412      | |  |
|  | | Original text: | Course | Credits | Internal | External | ...     | |  |
|  | +-------------------------------------------------------------------+ |  |
|  |                                                                       |  |
|  | Optional contact: [______________________]  [ Talk to staff ]         |  |
|  | Helpful? [ Thumbs Up ] [ Thumbs Down ]                                |  |
|  +-----------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------+
```

### 10.3 Track Ticket & Opt-In My Space

```text
+----------------------------- Track Ticket ----------------------------------+
|  Enter ticket code: [ TKT-ABCD-EFGH               ]  [ Track ]              |
|                                                                             |
|  TKT-ABCD-EFGH   [in_review]    Reason: low_confidence                      |
|  Question: What is the practical exam passing rule?                         |
|  Timeline:                                                                  |
|   - student  (created)    : Ticket submitted                                |
|   - staff    (reply)      : Please check Sem III-IV syllabus page 42.       |
+-----------------------------------------------------------------------------+

+--------------------------- My Space (Opt-in) -------------------------------+
|  [ Overview ]   [ Recommendations ]   [ Checklists ]   [ My requests ]      |
|  +-----------------+ +---------------------+ +---------------------------+  |
|  | Open Requests 2 | | Active Checklists 1 | | Saved Scholarships 3      |  |
|  +-----------------+ +---------------------+ +---------------------------+  |
|  Verified Scholarship Card:                                                 |
|   Merit Grant - Deadline: 2027-01-31 [Closes soon]                          |
|   [ Save ]  [ Applied ]  [ Dismiss ]                                        |
|  Checklist Card: Exam Form Checklist (2/4 - 50%)                            |
|   [x] Check syllabus rules   [ ] Pay exam fee (Doc: Fee receipt)            |
+-----------------------------------------------------------------------------+
```

### 10.4 Admin Documents Tab (Draft / Canary / Publish / Rollback)

```text
+----------------- Admin Documents (Password / Admin JWT) --------------------+
|  Upload PDF (creates DRAFT version)                                         |
|  [ Drop PDF or Browse... ]                                                  |
|  Category: [general v]   Language: [en v]   Target: [(New document) v]      |
|  [ Upload Draft ]                                                           |
|                                                                             |
|  Progress: [==============================] 100%  ready                     |
|  Job abc123 · reused=95 · embedded=3 · canary_failed=0                      |
|  [v] Recent ingest jobs (3)                                                 |
|-----------------------------------------------------------------------------|
|  6.9-N-B.Sc.-IT...pdf (doc_id) · general · active v1 · 98 chunks  [Delete]  |
|   [v] v2 - draft (chunks=98, reused=95, embedded=3)                         |
|       Change summary: added=[], changed=[2], removed=[], warnings=[]        |
|       Canary gate: total=12, passed=11, failed=1, blocked=False             |
|       Preview question: [______________________] [ Preview draft ]          |
|       [ ] Override blocked canary  Reason: [_______________________]        |
|       [ Publish Draft ]   [ Delete v2 ]                                     |
|   [>] v1 - active   (Restore/Delete disabled on active)                     |
|   [>] v0 - archived [ Restore v0 ]  [ Delete v0 ]                           |
+-----------------------------------------------------------------------------+
```

### 10.5 Staff Tickets & Admin Catalog

```text
+----------------------------- Staff Tickets ---------------------------------+
|  Filters: Status [all v]   Priority: SENSITIVE first, then aged tickets     |
|  +-----------------------------------------------------------------------+  |
|  | [RED] SENSITIVE · TKT-9X1P · [open] · [!] Aged (3.2d)                 |  |
|  | Question: ...   Assignee: [__________]                                |  |
|  | Reply: [____________________________________]                         |  |
|  | [ Post Reply ]  [ Mark In Review ]  [ Resolve ]                       |  |
|  +-----------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------+

+-------------------- Admin FAQ, Scholarships & Templates --------------------+
|  [ Verified FAQs ]   [ Scholarships ]   [ Checklist Templates ]             |
|  - Add/verify/toggle/delete FAQs (indexed to Chroma only when verified)     |
|  - Add/verify scholarships (visible to students only when verified)         |
|  - Create checklist templates (Task | Required Document per line)           |
+-----------------------------------------------------------------------------+
```

### 10.6 Deployment Topology Wireframe

```text
  Laptop Pilot (Offline, Single Windows PC)
  +--------------------------------------------------------------------+
  | Browser -> Streamlit (1 process) -> app/core -> SQLite + ChromaDB  |
  |                                              -> data/uploads/*.pdf |
  | Nightly: scripts/backup.ps1  --->  External Drive                  |
  +--------------------------------------------------------------------+

  Campus Server Stage (docker-compose.yml)
  +--------------------------------------------------------------------+
  | Browser --HTTPS--> Nginx (static React SPA + /api reverse proxy)   |
  |                        |                                           |
  |                        v                                           |
  |                   Uvicorn (--workers 1) / FastAPI                  |
  |                        |                                           |
  |                        +--> SQLite (WAL)  +  ChromaDB  +  PDFs     |
  +--------------------------------------------------------------------+
```

---

## 11. Setup Instructions

### 11.1 Prerequisites
- **Python 3.11+** (tested with `3.12.13`)
- **Node.js 18+ / npm** (for the React + Vite frontend)
- *(Optional)* A **Google AI Studio Gemini API key** in `backend/.env` if enabling grounded natural-language summaries (`PROFILE=lite_plus`). Default `PROFILE=lite` runs fully offline with retrieval-only verified passages.

### 11.2 First-Time Setup (run once)

```powershell
# 1. Backend virtual environment & dependencies
Set-Location "d:\projects\hack vision\student-assist\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env          # edit ADMIN_PASSWORD, JWT_SECRET, EMERGENCY_CONTACT, etc.

# 2. Frontend dependencies
Set-Location "d:\projects\hack vision\student-assist\frontend"
npm install
```

> **Never commit `backend/.env` or `backend/tests/sample_pdfs/*.pdf`** — both are git-ignored.

### 11.3 Start the Application Locally (2 PowerShell Terminals)

**Terminal 1 — FastAPI Backend** *(always keep `--workers 1` for ChromaDB safety)*:
```powershell
Set-Location "d:\projects\hack vision\student-assist\backend"
.\.venv\Scripts\Activate.ps1
$env:HF_HUB_OFFLINE = "1"
uvicorn app.api.server:get_app --factory --host 127.0.0.1 --port 8000 --workers 1 --reload
```

**Terminal 2 — React Web App** *(proxies `/api` to port `8000`)*:
```powershell
Set-Location "d:\projects\hack vision\student-assist\frontend"
npm run dev
```

### 11.4 Open in Browser
- **Web App:** http://localhost:5173
- **API Docs (Swagger):** http://127.0.0.1:8000/docs

### 11.5 Useful Maintenance & Verification Commands

```powershell
Set-Location "d:\projects\hack vision\student-assist\backend"
.\.venv\Scripts\Activate.ps1
$env:HF_HUB_OFFLINE = "1"

# Startup guard check (SQLite migrations, Chroma metadata, stale job recovery)
python -m app.main

# Run all unit & integration tests (81 passing)
python -m pytest -v

# Production-style FastAPI server (drop --reload; keep --workers 1)
uvicorn app.api.server:get_app --factory --host 127.0.0.1 --port 8000 --workers 1

# Optional laptop pilot UI (Streamlit, single process)
streamlit run ..\sprint_ui\streamlit_app.py --browser.gatherUsageStats false

# Rebuild Chroma index after switching EMBED_MODEL / EMBED_DIM
python -m scripts.rebuild_index

# Production build of React frontend
Set-Location "..\frontend"
npm run build

# WAL-safe backup & restore (run from backend/)
Set-Location "..\backend"
.\scripts\backup.ps1 -BackupRoot "E:\student_assist_backups"
.\scripts\backup.ps1 -RestoreFrom "E:\student_assist_backups\<timestamp>"
```
