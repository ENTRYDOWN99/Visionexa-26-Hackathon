# AI Student Assistance Platform

Zero-cost, offline-first institutional Q&A, recommendation, checklist, and staff-escalation platform built with open-source software only.

## Status: All 8 Milestones + Daily Document Workflow Complete

- **Milestone 1:** Repository skeleton, pinned dependencies, typed config, SQLite ORM schema (WAL + foreign keys + automatic schema migration, including rebuilding legacy `ck_documents_status` constraints to allow `draft`/`failed`), ChromaDB `institutional_docs` (`cosine`, `embedding_function=None`, startup mismatch guard + `state` metadata coverage check).
- **Milestone 2:** PDF ingestion (`pypdf` magic-byte check, size cap, encryption rejection, UUID filenames, SHA-256 idempotent re-ingest, `pdfplumber` compact data-grid table replacement, cross-page continuation handling, page-boundary `RecursiveCharacterTextSplitter(1000, 150)`, heading prepend, sparse-page flag, injection-phrase flag, versioning, deletion) + `scripts/benchmark_embeddings.py`.
- **Milestone 3:** Unified RAG pipeline (`core/rag.py`), safety/sanitization/multilingual sensitive keywords/PII redaction (`core/safety.py`), allow-listed Chroma filters (strictly requiring `state="active"` for students), two-level distance policy (`CONFIDENT_DISTANCE` / `MAX_DISTANCE`), server-side citation & numeric grounding verifiers, `chat_logs`.
- **Milestone 4:** Ticket state machine & event timelines (`core/tickets.py`), opt-in My Space access codes (SHA-256 hashed, shown once, rate-limited), staff ticket board, and Streamlit sprint UI (`sprint_ui/streamlit_app.py`).
- **Milestone 5:** 66-item multilingual real-PDF golden set (`backend/tests/eval/golden_set.jsonl`), 12-item canary set (`backend/tests/eval/canary.jsonl`), offline evaluation runner (`backend/scripts/eval_retrieval.py`), and data-driven `CONFIDENT_DISTANCE` / `MAX_DISTANCE` tuning.
- **Milestone 6:** Verified SQL scholarships (`Save`/`Applied`/`Dismiss`), template-based checklists, FAQ vector lifecycle (`faq:{faq_id}:v1:0`), full Student & Staff dashboards (`core/dashboard.py`), `scripts/rebuild_index.py` (sets `state="active"`), Tesseract OCR status check, and optional `lite_plus` scaffolding (`core/prompts.py`, `core/translate.py`, `core/llm.py`, `scripts/benchmark_llm.py`).
- **Milestone 7:** FastAPI thin wrappers under `/api` with Argon2id + JWT access/refresh tokens, `users` table, default-deny RBAC, uniform `{"error":{"code","message"}}` errors, CORS allow-list, security headers, rate limits, and automated `/api/admin/*` RBAC tests.
- **Milestone 8:** React + Vite + TypeScript + Tailwind frontend (`frontend/`), `docker-compose.yml` + Dockerfiles + Nginx config, WAL-safe backup & restore script (`backend/scripts/backup.ps1`, **restore tested**), GitHub Actions CI (`.github/workflows/ci.yml`), and go-live checklist below.
- **Daily Document Update Workflow (`core/doc_workflow.py`):** Draft/publish pipeline, single-job ingest lock (always released in `try/finally`, stale `queued`/`processing` jobs marked `failed` on startup), incremental vector reuse by `(embed_model, chunk_hash)`, change summary (pages added/changed/removed, chunk delta warning, `scanned_pages`, flagged chunks), canary gate, admin-only draft preview, atomic publish with rollback, `restore_version()` rollback with stored PDF SHA-256 verification, `VERSION_RETENTION`, `needs_reverification` flagging for dependent scholarships/FAQs/checklists, identical-file no-op / restore hint, and `published_at` dates on student-facing sources.

## Daily Document Update & Canary Gate

- **Draft isolation:** Uploaded PDFs become `draft` versions stored in the same Chroma collection with `state="draft"`. Student search always requires `state="active"`; only admin preview queries `state="draft"`.
- **Single ingest lock:** Only one ingest job runs at a time (`_INGEST_LOCK`), guarded by `try/finally` so exceptions never leak the lock. On server/Streamlit startup, `recover_stale_jobs()` marks any jobs left in `queued` or `processing` as `failed`.
- **Canary gate (`backend/tests/eval/canary.jsonl`):** Runs against the draft **when the draft is created/indexed** and stores its output in `DocumentVersion.canary_results_json` (including `"matched_by": "page" | "facts" | None`). `publish_draft()` reads that stored result and does **not** re-run the canary at publish time — if canary rules or `canary.jsonl` change, delete the existing draft and re-upload the PDF to re-evaluate it.
  - A canary question **passes** if either `expected_page` is in the retrieved pages (`matched_by="page"`) **OR** at least one single retrieved chunk contains **all** `expected_key_facts` after lowercasing and collapsing whitespace (`matched_by="facts"`). Facts split across different chunks do not pass.
  - Publishing is blocked when the draft has zero chunks, is encrypted, or exceeds `CANARY_MAX_FAIL` (default `2`) failures. Admins can override only with an explicit reason, which is audit-logged.
  - `MAX_DISTANCE` is never modified automatically; distance drift only emits a warning (`drift_warning`).
- **Admin UI & API:** Available in the Streamlit **Admin Documents** tab (including upload error reporting and a **Recent ingest jobs** panel) and under `/api/admin/documents/...` (`draft`, `jobs/{job_id}`, `{doc_id}/versions`, `{doc_id}/versions/{version}/{preview,publish,restore}`, `DELETE {doc_id}/versions/{version}`).

## Important Limits (`PROFILE=lite`)

- `PROFILE=lite` (default) runs **without an LLM**. It performs retrieval-only answers, showing verified passages as **Original text** with filename, page, and snippet, plus a **Talk to staff** escalation button.
- In `lite`, multilingual support is delivered via:
  1. Multilingual vector retrieval,
  2. UI labels translated into languages listed in `UI_LANGUAGES` (`en`, `hi`, `mr`), and
  3. Staff-written, verified simple-language FAQ entries (`faq_entries` table, `category="faq"`).
- **Generated "Explain simpler" explanations and machine-translated replies are NOT available in `lite`.** They require optional `PROFILE=lite_plus`, enabled only after `scripts/benchmark_llm.py` proves a candidate model fits `LLM_RAM_BUDGET_GB` and latency targets. No LLM weights were downloaded.
- **Tesseract OCR:** Not installed on this laptop (`check_tesseract_status()` returns `installed=False`); scanned PDFs are flagged in `scanned_pages` for admin review.

## Single-Process Warning (ChromaDB)

Always run **exactly ONE** API/writer process (`uvicorn ... --workers 1`). ChromaDB's `PersistentClient` is not safe across multiple concurrent processes accessing the same `CHROMA_PATH`.

## Measured Laptop Benchmarks (CPU-only, `HF_HUB_OFFLINE=1`, real PDF, 66-item golden set)

Evaluated on `6.9-N-B.Sc.-Information-Technology-Sem.-III-IV_MAJOR.pdf` (`98` chunks, `scanned_pages=[4, 5, 17, 18, 29, 30, 33]`, `flagged_chunks=0`, `p3_credit_table_hit5=100%`, `p40_41_slip_hit5=100%`; raw reports in `backend/tests/eval/after_{e5_small,bge_m3}.json`):

| Metric | `intfloat/multilingual-e5-small` (384-dim) | `BAAI/bge-m3` (1024-dim) |
|---|---:|---:|
| Cold offline load | **12.98 s** | 13.46 s |
| Ingest (43-page real PDF) | **16.75 s** | 110.48 s |
| Query latency (`p50` / `p95`) | **28.63 / 36.42 ms** | 233.13 / 257.32 ms |
| Peak RSS (`RAM delta`) | **1448.1 MB** (`+1335.8 MB`) | 2187.3 MB (`+2074.6 MB`) |
| `hit@1` / **`hit@5`** | 60.71% / **85.71%** | **69.64%** / 83.93% |
| Tuned `MAX_DISTANCE` | `0.1881` | **`0.4948`** |
| Recall / OOS refusal @ tuned | **94.64%** / 80.00% | 91.07% / **90.00%** |
| Balanced accuracy @ tuned | 87.32% | **90.54%** |

**Data-driven laptop recommendation (PROVISIONAL):**
- Active `backend/.env` is configured with `EMBED_MODEL=BAAI/bge-m3`, `EMBED_DIM=1024`, **`CONFIDENT_DISTANCE=0.4604` (PROVISIONAL)**, and **`MAX_DISTANCE=0.4948` (PROVISIONAL)** (real-PDF values).
  - `distance <= CONFIDENT_DISTANCE`: normal answer (`confidence="high"`).
  - `CONFIDENT_DISTANCE < distance <= MAX_DISTANCE`: answerable with a **"not sure, please check with staff"** notice and **Talk to staff** ticket button (`confidence="low"`, `needs_human=True`).
  - `distance > MAX_DISTANCE`: refused (`answerable=False`, `confidence="none"`, offers ticket).
- Alternative lighter model: `EMBED_MODEL=intfloat/multilingual-e5-small`, `EMBED_DIM=384` (7–8× faster, ~740 MB lower RAM, wider relative overlap). If you switch models in `.env`, run `python -m scripts.rebuild_index` (sets `state="active"` on all rebuilt vectors).

## Dependency Licenses

Verified from installed package metadata in `backend/.venv` (all permissive open-source licenses):

| Package | Version | License |
|---|---|---|
| `argon2-cffi` | `25.1.0` | MIT |
| `chromadb` | `1.5.9` | Apache-2.0 (`Apache Software License`) |
| `fastapi` | `0.168.3` | MIT |
| `langchain-text-splitters` | `1.2.0` | MIT |
| `pdfplumber` | `0.11.11` | MIT |
| `psutil` | `7.2.2` | BSD-3-Clause |
| `pydantic` | `2.14.4` | MIT |
| `pydantic-settings` | `2.16.4` | MIT |
| `pyjwt` | `2.15.1` | MIT |
| `pypdf` | `7.4.2` | BSD-3-Clause |
| `pytest` | `9.2.0` | MIT |
| `python-dotenv` | `1.2.4` | BSD-3-Clause |
| `sentence-transformers` | `6.3.0` | Apache-2.0 |
| `sqlalchemy` | `2.1.10` | MIT |
| `streamlit` | `1.68.0` | Apache-2.0 |
| `torch` (CPU) | `2.16.0+cpu` | SPDX: `Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib` |
| `uvicorn` | `0.58.0` | BSD-3-Clause |
| `BAAI/bge-m3` (model) | HF cached | MIT |
| `intfloat/multilingual-e5-small` (model) | HF cached | MIT |
| `react`, `react-dom`, `vite`, `tailwindcss`, `typescript` | `frontend/package.json` | MIT / Apache-2.0 (verify via `npm ls` / license checker on server stage) |

## Sole Test Document

All scripts, evaluations, benchmarks, and canary checks read exclusively from **`SAMPLE_PDF_PATH`** (default: `backend/tests/sample_pdfs/6.9-N-B.Sc.-Information-Technology-Sem.-III-IV_MAJOR.pdf`). The synthetic corpus (`tests/eval/corpus.py`) has been removed, and every script fails with a clear error if `SAMPLE_PDF_PATH` is missing. *(Test PDFs matching `backend/tests/sample_pdfs/*.pdf` are git-ignored.)*

### How to upload the test PDF
1. **Via Streamlit (laptop pilot):** Open the **Admin Documents** tab, unlock with `ADMIN_PASSWORD`, choose `6.9-N-B.Sc.-Information-Technology-Sem.-III-IV_MAJOR.pdf`, select category `general` and language `en`, click **Upload Draft**, inspect the change summary, canary results, and **Preview draft**, then click **Publish Draft**.
2. **Via FastAPI (server stage):** Authenticate as an `admin` user at `POST /api/auth/login`, then upload multipart form data (`file`, `category=general`, `language=en`) to `POST /api/admin/documents/draft`, poll `GET /api/admin/documents/jobs/{job_id}`, and publish via `POST /api/admin/documents/{doc_id}/versions/{version}/publish`.

## Running Locally (PowerShell, from `student-assist/backend/`)

```powershell
Set-Location "d:\projects\hack vision\student-assist\backend"
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env          # first time only
$env:HF_HUB_OFFLINE = "1"

# 1. Startup guard check
python -m app.main

# 2. Run all unit & integration tests (69 passing)
python -m pytest -v

# 3. Laptop pilot UI (Streamlit, single process)
streamlit run ..\sprint_ui\streamlit_app.py --browser.gatherUsageStats false

# 4. Server-stage FastAPI (MUST use --workers 1)
uvicorn app.api.server:get_app --factory --host 127.0.0.1 --port 8000 --workers 1

# 5. Rebuild Chroma index after changing EMBED_MODEL / EMBED_DIM
python -m scripts.rebuild_index

# 6. Nightly WAL-safe backup (to external disk) & restore
.\scripts\backup.ps1 -BackupRoot "E:\student_assist_backups"
.\scripts\backup.ps1 -RestoreFrom "E:\student_assist_backups\<timestamp>"
```

## Deployment Notes

- **Laptop pilot:** Run natively on Windows (no Docker or Ollama required), plugged in, sleep disabled, nightly `scripts/backup.ps1` to an external disk. Backup + restore was **tested** on live SQLite WAL + ChromaDB cosine vectors (`BEFORE_BACKUP: vectors=1 space=cosine` → `AFTER_RESTORE: doc=rules.pdf vectors=1 space=cosine`).
- **Server stage (`docker-compose.yml`):** *Unverified on this laptop (no Docker required/run here).* Requires a dedicated always-on machine; measured runtime footprint on CPU with `e5-small` is ~1.45 GB peak RSS (`~2.19 GB` with `bge-m3`), plus OS/Nginx/DB overhead.

## Go-Live Checklist

- [ ] Set strong unique `ADMIN_PASSWORD` and persistent random `JWT_SECRET` in `.env` (never commit `.env`).
- [ ] Configure `EMERGENCY_CONTACT` for harassment/ragging/mental-health/fee-dispute escalation alerts.
- [ ] Set `CORS_ORIGINS` strictly to your institutional frontend origin(s).
- [ ] Re-run `scripts/eval_retrieval.py` on your real institutional PDFs and update `MAX_DISTANCE` from data.
- [ ] Confirm `uvicorn` / Docker runs with **`--workers 1`**.
- [ ] Schedule nightly `scripts/backup.ps1` to an external disk and verify one restore periodically.
- [ ] Verify HTTPS termination in front of Nginx/Uvicorn if exposed beyond a trusted campus LAN.
- [ ] Review `scanned_pages` and `flagged_chunk_ids` after every admin PDF upload.
- [ ] Keep `PROFILE=lite` and `LLM_BACKEND=none` unless an optional local LLM passes `scripts/benchmark_llm.py` within `LLM_RAM_BUDGET_GB`.
