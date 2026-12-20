# Complete Walkthrough — AI Student Assistance Platform

This guide explains **how the platform works end-to-end** and walks step-by-step through every action for:
1. **Anonymous / Public Student**
2. **Opt-In Student ("My Space")**
3. **College Staff**
4. **Administrator**

> For setup, environment variables, and benchmarks see [README.md](README.md). For architecture, API tables, and wireframes see [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md).

---

## 0. Starting the Platform Locally

Open **two** PowerShell terminals:

**Terminal 1 — FastAPI Backend (always use `--workers 1` for ChromaDB safety):**
```powershell
Set-Location "d:\projects\hack vision\student-assist\backend"
.\.venv\Scripts\Activate.ps1
$env:HF_HUB_OFFLINE = "1"
uvicorn app.api.server:get_app --factory --host 127.0.0.1 --port 8000 --workers 1
```

**Terminal 2 — React Web App (proxies `/api` to port `8000`):**
```powershell
Set-Location "d:\projects\hack vision\student-assist\frontend"
npm run dev
```

Open **http://localhost:5173** in your browser (also works on mobile screen sizes).

*(Optional laptop-only alternative: `streamlit run ..\sprint_ui\streamlit_app.py --browser.gatherUsageStats false` from `backend/`.)*

---

## 1. How the Platform Works (Under the Hood)

Every single feature follows **one rule: never guess, never expose unverified drafts, and always give humans final control.**

### A. Grounded Question Answering (`POST /api/chat`)
1. **Safety check runs first:** Strips control characters, checks length caps, detects prompt-injection phrases, and screens for **sensitive keywords** (`ragging`, `harassment`, `mental_health`, `fee_dispute` in English, Hindi, Marathi, and Hinglish).
   - If sensitive → **never sent to Gemini**. Escalates immediately with `EMERGENCY_CONTACT` and a priority ticket option.
2. **Semantic retrieval:** Embeds the question offline using `BAAI/bge-m3` and searches ChromaDB (`cosine`) strictly filtering **`state="active"`** (plus optional category). Draft and archived PDF versions are **never** returned to students.
3. **Two-level confidence gate:**
   - `distance <= CONFIDENT_DISTANCE` (`0.4604` provisional): **High confidence** answer.
   - `CONFIDENT_DISTANCE < distance <= MAX_DISTANCE` (`0.4948` provisional): **Low confidence** answer — shows *"Not fully certain. Please verify this with the college staff."* + **Talk to Staff**.
   - `distance > MAX_DISTANCE`: **Refused** cleanly — does **not** call Gemini and offers **Talk to Staff**.
4. **Grounded generation (`PROFILE=lite_plus` with `gemini-3.5-flash-lite`):**
   - Wraps retrieved chunks and the question in `<untrusted_document>` / `<untrusted_question>` delimiters.
   - Replies in the student's selected language (**English**, **Hindi**, **Marathi**, or **Hinglish**).
   - Clicking **Explain simpler** re-runs the request using `SYSTEM_EXPLAIN_SIMPLER` (short plain-language sentences preserving every number/date/percentage).
5. **Server-side verification (fail-closed):**
   - Verifies **every cited `chunk_id`** was actually retrieved in that turn.
   - Verifies **every number** in the generated answer appears in the cited chunks.
   - If verification, JSON parsing, network, or quota fails → discards the AI text and shows verified **Original text** excerpts instead.
6. **PII-redacted logging:** Masks emails, phone numbers, PAN, and IDs before writing `chat_logs`.

### B. Safe Daily Document Lifecycle
- Uploading a PDF **never** overwrites live student answers. It creates an isolated **`draft`** (`state="draft"`), reuses embeddings for unchanged chunks incrementally, builds a **change summary**, and runs the **canary quality gate** (`backend/tests/eval/canary.jsonl`).
- A canary question passes if the expected page is retrieved **OR** a single chunk contains all `expected_key_facts`.
- Publishing swaps `draft → active` atomically, archives the old version, removes old active vectors from Chroma, enforces `VERSION_RETENTION`, and flags dependent scholarships, FAQs, and checklists as `needs_reverification`.
- If any step fails during publish, the draft reverts to `state="draft"` and the old live version stays fully searchable.

---

## 2. Walkthrough — Anonymous / Public Student

**Goal:** Ask questions, check simple-language explanations, and escalate/track a query — **no account required**.

1. Open **http://localhost:5173** → you land on **Help Chat** (`/#/`).
2. *(Optional)* Choose your **Language** (`English`, `हिंदी`, `मराठी`, or `Hinglish`) and **Category** (`All`, `General`, `Scholarship`, `Procedure`, `Support`, `Resources`, `FAQs`).
3. Click an example question card or type your own question (e.g., *"What is the CO of Python?"* or *"पास होने के लिए कितने प्रतिशत अंक चाहिए?"*) and press **Enter** or click **Ask**.
4. **Read the result card:**
   - Check the badge: **High confidence**, **Low confidence — Verify**, **No reliable source**, or **Sensitive — Escalated**.
   - Read the grounded summary (when `PROFILE=lite_plus`).
   - Expand any **Verified source** card below it to inspect the exact **Original text**, `filename`, `page`, and `Published` date.
5. **Want it simpler?** Click **Explain simpler** on any answerable card to get a plain-language explanation in your selected language.
6. **Rate the answer:** Click **Helpful** or **Not helpful** (logged anonymously for staff analytics).
7. **Need a human?** Click **Talk to Staff**:
   - Review/edit your question details and add an optional email/phone (visible only to staff).
   - Click **Submit ticket**.
   - Copy the generated tracking code (e.g., `TKT-ABCD-EFGH`).
8. **Track your request anytime:**
   - Click **Track status** on the confirmation banner (or open **Track Ticket** `/#/track`).
   - Paste your `TKT-...` code and click **Track status**.
   - View the live status (**Open** → **In Review** → **Resolved**) and full chronological timeline of staff replies.

---

## 3. Walkthrough — Opt-In Student ("My Space")

**Goal:** Save scholarships, discover learning resources & support services, generate personalized checklists, and reply to your own tickets.

### Creating or Opening My Space
1. Click **My Space** (`/#/student`) in the top bar.
2. **First time:** Switch to the **Create opt-in profile** tab.
   - Select preferred language and (optionally) enter degree level, category, state, and family income for scholarship matching.
   - Click **Generate one-time access code**.
   - **Important:** Copy and save the access code immediately — it is shown **once** and stored only as a SHA-256 hash.
   - Click **I saved my code — Open My Space**.
3. **Returning:** Enter your saved code on the **Use access code** tab and click **Sign in to My Space**.

### Using My Space Sidebar
1. **Overview (`/#/student`):** See your live counts of open requests, active checklists, and saved scholarships, plus quick links.
2. **AI Help Assistant (`/#/student/chat`):** Same grounded chat experience inside your dashboard; any ticket you open here is automatically linked to your My Space profile.
3. **Scholarships & Resources (`/#/student/scholarships`):**
   - **Scholarships tab:** Browse **verified**, non-expired scholarships matched to your eligibility profile. See why each matched and whether it **Closes soon**. Click **Save**, **Applied**, or **Dismiss**, or open the official application link.
   - **Learning Resources tab:** View institutional study guides/materials indexed under `category="resource"`.
   - **Support Services tab:** View counseling, grievance, and student help guides indexed under `category="support"`.
4. **My Checklists (`/#/student/checklists`):**
   - **Generate personalized checklist (AI + grounded):** Type any procedure/topic (e.g., *"Internal assessment & practical exam rules"*), pick a language, and click **Generate**. Every generated step is strictly verified against active institutional PDFs — hallucinated steps are dropped automatically.
   - **Start from a staff template:** Choose a pre-verified checklist template from the dropdown and click **Start template checklist**.
   - **Track progress:** Click any item checkbox to tick/untick it; the completion bar updates immediately and saves to SQLite.
5. **My Requests (`/#/student/requests`):**
   - Select any ticket linked to your profile (strictly isolated — other students cannot view or reply to your tickets).
   - Read the full conversation timeline and post a follow-up reply. Replying to a **Resolved** ticket automatically reopens it as **Open** for staff review.

---

## 4. Walkthrough — College Staff

**Goal:** Triage escalated student queries, verify scholarships and FAQs, and monitor service quality.

1. Click **Staff Login** (`/#/login/staff`) and sign in with your staff email and password.
2. **Staff Dashboard (`/#/staff`):**
   - Review real-time aggregate KPIs: Total, Open, In Review, Resolved, **Sensitive Open**, and **Aged Tickets**.
   - Inspect **Answer Quality** (total queries, refusal rate, thumbs up/down, avg distance, p50/p95 latency).
   - Check **Content Upkeep** (documents count, unverified scholarships, flagged chunks, deadlines in the next 30 days) and **Knowledge Gaps** (which documents generate unanswered queries).
   - *(No personal student emails, phones, or raw questions appear in dashboard aggregates.)*
3. **Ticket Management (`/#/staff/tickets`):**
   - **Priority order is automatic:** **Sensitive** escalations appear first with red priority badges, followed by **Aged** tickets.
   - Filter by status (`Open`, `In Review`, `Resolved`), priority (`Sensitive only`, `Aged only`), or search keyword/code/assignee.
   - Click a ticket to inspect the student question, optional contact, previous AI response, and event timeline.
   - Enter an **Assignee**, type a **Staff reply**, and choose:
     - **Save reply / assignee** (keeps current status),
     - **Mark In Review** (`open → in_review`), or
     - **Resolve ticket** (**reply is required**; transitions to `resolved`).
4. **Documents (`/#/staff/documents`):** Read-only view of indexed institutional documents.
5. **Scholarships (`/#/staff/scholarships`):** Filter pending scholarships and click **Verify** to make verified scholarships visible to students.
6. **FAQs (`/#/staff/faqs`):** Click **Create FAQ** to author a concise simple-language answer (`en`/`hi`/`mr`). Click **Verify & Index** to embed it into ChromaDB (`category="faq"`, `state="active"`). Unverified FAQs stay hidden from students.
7. **Checklist Templates (`/#/staff/templates`):** View templates and copy template IDs if needed.

---

## 5. Walkthrough — Administrator

Administrators have **all Staff capabilities** plus full **Document Lifecycle, Content Creation, and Deletion** controls.

### Updating or Publishing a Document (`/#/staff/documents`)
1. **Upload PDF Draft:**
   - Drag and drop a PDF (or click **browse files**).
   - Select **Category** (`general`, `scholarship`, `procedure`, `support`, `resource`, `faq`), **Language**, and **Target document** (`(New document)` or an existing document to publish a new version).
   - Click **Upload Draft**. The file is queued safely under a single ingest lock (`_INGEST_LOCK`).
   - *(If the PDF matches the active version identically → no-op. If it matches an archived version → you'll be prompted to use Restore instead.)*
2. **Monitor Ingestion Job:**
   - Watch live progress in **Recent ingestion jobs** (`queued` → `processing` → `ready` / `failed`), showing **reused chunks** vs **newly embedded chunks** and any error message.
3. **Review Version History:**
   - Click **Versions** next to the document.
   - For the new **Draft**, inspect:
     - **Change summary:** pages added/changed/removed, chunk count delta %, `scanned_pages`, and flagged instruction-like chunks.
     - **Canary quality gate:** total/passed/failed tests, per-question `matched_by` (`page` or `facts`), and any distance drift warning. *(Note: canary results are computed and saved at draft creation time. If you edit `canary.jsonl`, delete the draft and re-upload.)*
4. **Preview the Draft:**
   - Type a test question in **Draft Preview** and click **Preview draft**. This searches **only** the selected draft version — never affecting live students.
5. **Publish or Override:**
   - Click **Publish Draft** → confirm in the dialog.
   - If the canary gate is **blocked**, publishing is prevented unless you explicitly check **Admin override** and enter a meaningful reason (permanently audit-logged).
   - On success, the draft becomes **`active`**, the previous version moves to **`archived`**, old vectors are deleted from Chroma, `VERSION_RETENTION` is applied, and dependent scholarships/FAQs/checklists are flagged `needs_reverification`.
6. **Rollback (Restore an Archived Version):**
   - Open **Versions**, locate an **`archived`** version, and click **Restore vX**.
   - The system verifies the stored PDF's SHA-256 hash, reuses matching embeddings, and atomically republishes it.
7. **Delete Non-Active Versions or Whole Documents:**
   - Delete individual `draft`, `archived`, or `failed` versions with confirmation. Active versions cannot be deleted directly — publish another version first or delete the entire document.

### Additional Admin Catalog Actions
- **Scholarships:** Click **Add scholarship** to create records (hidden until verified).
- **FAQs:** Delete outdated FAQs (immediately removes their vector from Chroma).
- **Checklist Templates:** Click **Create template**, add tasks + optional required documents, and save — students see it immediately in their My Space dropdown.

---

## 6. Quick Troubleshooting

| Issue | What to Do |
|---|---|
| `"Another document ingest job is currently running"` | Wait a few seconds for the active background job to finish. If the server crashed mid-ingest, restarting the server automatically marks stale `queued`/`processing` jobs as `failed` and clears the lock. |
| Gemini quota/429 or offline network | Answers automatically fail closed to verified **Original text** excerpts with a warning — students never see a blank crash or hallucinated answer. |
| Valid Hinglish syllabus query refused | Check `top_distance` shown on the card; `MAX_DISTANCE=0.4948` is provisional for `BAAI/bge-m3`. Re-run `python -m scripts.eval_retrieval` after expanding your corpus or golden set before tuning thresholds. |
| Changed `EMBED_MODEL` or `EMBED_DIM` | Run `python -m scripts.rebuild_index` from `backend/` so Chroma matches `.env` (startup guard refuses mismatched configs). |
| After changing `backend/.env` | Restart the FastAPI server (or Streamlit) so updated settings take effect. |
