# AI Student Assistance Platform

Zero-cost, offline-first institutional Q&A, recommendation, checklist, and staff-escalation platform built with open-source software only.

## Status: All 8 Milestones Complete

- **Milestone 1:** Repository skeleton, pinned dependencies, typed config, SQLite ORM schema (WAL + foreign keys), ChromaDB `institutional_docs` (`cosine`, `embedding_function=None`, startup mismatch guard).
- **Milestone 2:** PDF ingestion (`pypdf` magic-byte check, size cap, encryption rejection, UUID filenames, SHA-256 idempotent re-ingest, page-boundary `RecursiveCharacterTextSplitter(1000, 150)`, heading prepend, sparse-page flag, injection-phrase flag, upsert-new-then-delete-old versioning, deletion) + `scripts/benchmark_embeddings.py`.
- **Milestone 3:** Unified RAG pipeline (`core/rag.py`), safety/sanitization/multilingual sensitive keywords/PII redaction (`core/safety.py`), allow-listed Chroma filters, `MAX_DISTANCE` refusal, server-side citation & numeric grounding verifiers, `chat_logs`.
- **Milestone 4:** Ticket state machine & event timelines (`core/tickets.py`), opt-in My Space access codes (SHA-256 hashed, shown once, rate-limited), staff ticket board, and Streamlit sprint UI (`sprint_ui/streamlit_app.py`).
- **Milestone 5:** 62-item multilingual golden set (`backend/tests/eval/golden_set.jsonl`), offline evaluation runner (`backend/scripts/eval_retrieval.py`), and data-driven `MAX_DISTANCE` tuning.
- **Milestone 6:** Verified SQL scholarships (`Save`/`Applied`/`Dismiss`), template-based checklists, FAQ vector lifecycle (`faq:{faq_id}:v1:0`), full Student & Staff dashboards (`core/dashboard.py`), `scripts/rebuild_index.py`, Tesseract OCR status check, and optional `lite_plus` scaffolding (`core/prompts.py`, `core/translate.py`, `core/llm.py`, `scripts/benchmark_llm.py`).
- **Milestone 7:** FastAPI thin wrappers under `/api` with Argon2id + JWT access/refresh tokens, `users` table, default-deny RBAC, uniform `{"error":{"code","message"}}` errors, CORS allow-list, security headers, rate limits, and automated `/api/admin/*` RBAC tests.
- **Milestone 8:** React + Vite + TypeScript + Tailwind frontend (`frontend/`), `docker-compose.yml` + Dockerfiles + Nginx config, WAL-safe backup & restore script (`backend/scripts/backup.ps1`, **restore tested**), GitHub Actions CI (`.github/workflows/ci.yml`), and go-live checklist below.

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

## Measured Laptop Benchmarks (CPU-only, `HF_HUB_OFFLINE=1`, `batch_size=8`, 62-item golden set)

| Metric | `intfloat/multilingual-e5-small` (384-dim) | `BAAI/bge-m3` (1024-dim) |
|---|---:|---:|
| Cold offline load | **12.55 s** | 13.53 s |
| Ingest (43-page syllabus) | **1.98 s** | 22.19 s |
| Query latency (`p50` / `p95`) | **23.98 / 27.56 ms** | 184.77 / 200.51 ms |
| Peak RSS (`RAM delta`) | **1313.0 MB** (`+1201.3 MB`) | 2029.2 MB (`+1917.1 MB`) |
| `hit@1` / **`hit@5`** | 51.92% / **94.23%** | **63.46%** / 92.31% |
| Tuned `MAX_DISTANCE` | **`0.1842`** | **`0.5054`** |
| Recall / OOS refusal @ tuned | 92.31% / **90.00%** | **94.23%** / **90.00%** |

**Data-driven laptop recommendation:** `EMBED_MODEL=intfloat/multilingual-e5-small`, `EMBED_DIM=384`, `MAX_DISTANCE=0.1842` (note: placeholder `0.45` is far too loose for `e5-small`). If you switch models in `.env`, run `python -m scripts.rebuild_index` (or recreate `backend/data/chroma/`).

## Dependency Licenses

Verified from installed package metadata in `backend/.venv` (all permissive open-source licenses):

| Package | Version | License |
|---|---|---|
| `argon2-cffi` | `25.1.0` | MIT |
| `chromadb` | `1.5.9` | Apache-2.0 (`Apache Software License`) |
| `fastapi` | `0.168.3` | MIT |
| `langchain-text-splitters` | `1.2.0` | MIT |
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

## Running Locally (PowerShell, from `student-assist/backend/`)

```powershell
Set-Location "d:\projects\hack vision\student-assist\backend"
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env          # first time only
$env:HF_HUB_OFFLINE = "1"

# 1. Startup guard check
python -m app.main

# 2. Run all unit & integration tests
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
- **Server stage (`docker-compose.yml`):** *Unverified on this laptop (no Docker required/run here).* Requires a dedicated always-on machine; measured runtime footprint on CPU with `e5-small` is ~1.31 GB peak RSS (`~2.03 GB` with `bge-m3`), plus OS/Nginx/DB overhead.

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
