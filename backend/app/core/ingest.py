"""PDF ingestion, validation, page-boundary chunking, and idempotent upsert pipeline.

Design rules:
- Validate PDFs by magic bytes (``%PDF-``), not just filename extension.
- Enforce ``MAX_UPLOAD_MB`` and reject encrypted PDFs.
- Store uploaded PDFs under a random UUID filename (never trusting user filenames on disk).
- Skip re-ingest (no-op) if SHA-256 ``content_hash`` matches the active document.
- Extract text page by page with ``pypdf``; pages with fewer than 50 non-whitespace
  characters are flagged in ``scanned_pages`` (OCR fallback is Phase 2 / Milestone 6).
- Chunk with ``RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)``
  strictly within each page (never crossing a page boundary).
- Prepend document title and nearest detected heading before embedding.
- Flag chunks containing instruction-like (prompt-injection) phrases for admin review.
- Deterministic chunk IDs: ``{doc_id}:v{version}:{chunk_index}``.
- Update rule: upsert new version's vectors FIRST, commit SQL, THEN delete older versions.
- Delete by ``doc_id`` removes all Chroma vectors, SQL rows (cascade), and stored PDFs.

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
import pdfplumber
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.embeddings import Embedder
from app.core.safety import detect_injection_phrase
from app.core.vectorstore import VectorStore
from app.db.models import VALID_CATEGORIES, Chunk, Document, utc_now_iso

PDF_MAGIC_BYTES = b"%PDF-"
MIN_TEXT_CHARS_PER_PAGE = 50
CHUNK_SIZE_CHARS = 1000
CHUNK_OVERLAP_CHARS = 150

_HEADING_PREFIX_RE = re.compile(
    r"^(title of paper\s*[:\-]?|module\s+\d+|section\s+\d+|chapter\s+\d+|\d+\.\s+[A-Z]|unit\s+\d+)",
    re.IGNORECASE,
)

# Patterns indicating a page begins mid-list / mid-table as a continuation of the previous page.
_CONTINUATION_START_RE = re.compile(
    r"^(Q\s*[2-9]\d*\.|\([b-z]\)|[b-z]\.\s+|continued\b)",
    re.IGNORECASE,
)


def _format_markdown_table(raw_table: list[list[str | None]]) -> str:
    """Convert a pdfplumber extracted table into a compact Markdown table."""
    cleaned_rows: list[list[str]] = []
    for row in raw_table:
        cells = [" ".join((c or "").split()) for c in row]
        if any(cells):
            cleaned_rows.append(cells)
    if len(cleaned_rows) < 3:
        return ""
    max_cols = max(len(r) for r in cleaned_rows)
    if max_cols < 4:
        return ""

    # Normalize row widths and drop columns that are empty in every row.
    padded = [r + [""] * (max_cols - len(r)) for r in cleaned_rows]
    keep_cols = [idx for idx in range(max_cols) if any(r[idx] for r in padded)]
    if len(keep_cols) < 4:
        return ""

    norm = [[r[idx] for idx in keep_cols] for r in padded]
    # Only convert true compact data grids (not prose syllabus pages wrapped in box borders).
    non_empty_cells = [cell for row in norm for cell in row if cell]
    if not non_empty_cells:
        return ""
    avg_cell_len = sum(len(c) for c in non_empty_cells) / len(non_empty_cells)
    if avg_cell_len > 45:
        return ""

    lines = ["| " + " | ".join(norm[0]) + " |"]
    lines.append("| " + " | ".join("---" for _ in keep_cols) + " |")
    for row in norm[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _extract_tables_markdown(data: bytes) -> dict[int, tuple[str, list[str]]]:
    """Extract compact structured data-grid tables per 1-based page using pdfplumber.

    Returns ``{page_num: (outside_table_text, [markdown_table, ...])}`` so the caller
    REPLACES flattened table text instead of duplicating it.
    """
    tables_by_page: dict[int, tuple[str, list[str]]] = {}
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                found = page.find_tables() or []
                formatted: list[str] = []
                bboxes: list[tuple[float, float, float, float]] = []
                for tbl in found:
                    md = _format_markdown_table(tbl.extract() or [])
                    if md:
                        formatted.append(md)
                        bboxes.append(tbl.bbox)
                if formatted:
                    def _outside_tables(obj: dict[str, Any]) -> bool:
                        if "top" not in obj or "bottom" not in obj:
                            return True
                        cy = (obj["top"] + obj["bottom"]) / 2.0
                        cx = (obj["x0"] + obj["x1"]) / 2.0
                        return not any(
                            b[0] <= cx <= b[2] and b[1] <= cy <= b[3]
                            for b in bboxes
                        )

                    outside = (page.filter(_outside_tables).extract_text() or "").strip()
                    tables_by_page[page_num] = (outside, formatted)
    except Exception:
        # Fail soft: if pdfplumber cannot inspect tables, fall back cleanly to pypdf text.
        return {}
    return tables_by_page


class IngestError(RuntimeError):
    """Raised when a PDF fails validation, parsing, or persistence during ingestion."""


@dataclass(frozen=True)
class PreparedChunk:
    """In-memory chunk prepared from a single PDF page before embedding."""

    chunk_id: str
    page: int
    chunk_index: int
    text: str
    flagged: bool


@dataclass(frozen=True)
class IngestResult:
    """Summary returned by ``ingest_pdf``."""

    status: str  # "ingested" | "updated" | "unchanged"
    doc_id: str
    filename: str
    version: int
    chunk_count: int
    content_hash: str
    scanned_pages: list[int] = field(default_factory=list)
    flagged_chunk_ids: list[str] = field(default_factory=list)
    stored_path: str | None = None


def compute_sha256(data: bytes) -> str:
    """Return lowercase hex SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def validate_pdf_bytes(data: bytes, max_upload_mb: int) -> None:
    """Validate non-empty size, ``MAX_UPLOAD_MB`` cap, and PDF magic bytes."""
    if not data:
        raise IngestError("Uploaded file is empty.")
    max_bytes = max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise IngestError(
            f"PDF exceeds MAX_UPLOAD_MB ({max_upload_mb} MB): got {len(data) / (1024 * 1024):.2f} MB."
        )
    if not data.lstrip()[:5].startswith(PDF_MAGIC_BYTES):
        raise IngestError("File is not a valid PDF (missing %PDF- magic bytes).")


def _clean_title(raw_title: str | None, fallback_filename: str) -> str:
    """Return a clean human-readable document title for chunk prepending."""
    if raw_title:
        cleaned = " ".join(str(raw_title).split()).strip()
        if cleaned and len(cleaned) <= 120:
            return cleaned
    stem = Path(fallback_filename).stem.replace("_", " ").replace("-", " ")
    cleaned = " ".join(stem.split()).strip()
    return cleaned[:120] or "Document"


def _detect_heading(page_text: str) -> str:
    """Heuristically extract the nearest heading from a page's opening lines."""
    lines = [" ".join(line.split()) for line in page_text.splitlines()]
    non_empty = [line for line in lines if line]
    if not non_empty:
        return ""

    for line in non_empty[:8]:
        if _HEADING_PREFIX_RE.match(line) and len(line) <= 120:
            return line

    # Fall back to the first concise title-like line.
    for line in non_empty[:5]:
        if 3 <= len(line) <= 80 and not line.endswith("."):
            return line
    return ""


def compute_chunk_hash(text: str, embed_model: str) -> str:
    """Hash exact embedded text plus embedding model name for safe vector reuse."""
    payload = f"{embed_model}\x00{text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def extract_page_hashes(data: bytes) -> dict[str, str]:
    """Compute SHA-256 hash of each page's normalized text (1-based page keys)."""
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise IngestError("Encrypted PDFs are rejected.")
    hashes: dict[str, str] = {}
    for page_num, page in enumerate(reader.pages, start=1):
        txt = " ".join((page.extract_text() or "").split())
        hashes[str(page_num)] = compute_sha256(txt.encode("utf-8"))
    return hashes


def _split_pages_into_chunks(
    data: bytes,
    doc_id: str,
    version: int,
    filename: str,
) -> tuple[list[PreparedChunk], list[int]]:
    """Parse PDF page by page, detect sparse pages, and split without crossing pages."""
    try:
        reader = PdfReader(io.BytesIO(data))
    except PdfReadError as exc:
        raise IngestError(f"Failed to parse PDF '{filename}': {exc}") from exc
    except Exception as exc:
        raise IngestError(f"Corrupt or unreadable PDF '{filename}': {exc}") from exc

    if reader.is_encrypted:
        raise IngestError(f"Encrypted PDFs are rejected: '{filename}'.")

    pdf_title = None
    if reader.metadata is not None:
        pdf_title = getattr(reader.metadata, "title", None)
    doc_title = _clean_title(pdf_title, filename)

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE_CHARS,
        chunk_overlap=CHUNK_OVERLAP_CHARS,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    prepared: list[PreparedChunk] = []
    scanned_pages: list[int] = []
    chunk_index = 0
    tables_by_page = _extract_tables_markdown(data)

    prev_tail = ""
    prev_paper_heading = ""
    prev_compact_len = 0

    for page_num, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:
            raise IngestError(f"Failed extracting text from '{filename}' page {page_num}: {exc}") from exc

        compact_len = len("".join(raw_text.split()))
        non_empty_lines = [" ".join(ln.split()) for ln in raw_text.splitlines() if ln.strip()]
        first_line = non_empty_lines[0] if non_empty_lines else ""

        # Detect genuine cross-page continuation (e.g., Q2./Q3. continuing a split table from p. N-1).
        is_continuation = (
            page_num >= 2
            and prev_compact_len >= MIN_TEXT_CHARS_PER_PAGE
            and bool(first_line)
            and bool(_CONTINUATION_START_RE.match(first_line))
        )

        if compact_len < MIN_TEXT_CHARS_PER_PAGE and not is_continuation:
            scanned_pages.append(page_num)
            if compact_len == 0:
                prev_compact_len = 0
                prev_tail = ""
                continue

        # Track document-level paper/section heading across pages.
        detected_heading = _detect_heading(raw_text)
        paper_heading_match = next(
            (ln for ln in non_empty_lines[:10] if ln.lower().startswith("title of paper")),
            "",
        )
        if paper_heading_match:
            prev_paper_heading = paper_heading_match
        heading = (
            f"{prev_paper_heading} (continued)"
            if is_continuation and prev_paper_heading
            else (detected_heading or prev_paper_heading)
        )
        prefix = f"[{doc_title} | {heading}]\n" if heading and heading != doc_title else f"[{doc_title}]\n"

        page_body = raw_text.strip()
        if page_num in tables_by_page:
            outside_text, md_tables = tables_by_page[page_num]
            md_block = "\n\n".join(md_tables)
            page_body = f"{outside_text}\n\n{md_block}".strip() if outside_text else md_block

        if is_continuation and prev_tail:
            page_body = f"[Continued from page {page_num - 1}]\n{prev_tail}\n---\n{page_body}"

        # Never cross an arbitrary page boundary (continuation carries only the tail context).
        page_chunks = splitter.split_text(page_body)
        for piece in page_chunks:
            body = piece.strip()
            if not body:
                continue
            full_text = f"{prefix}{body}"
            flagged = detect_injection_phrase(body)
            prepared.append(
                PreparedChunk(
                    chunk_id=f"{doc_id}:v{version}:{chunk_index}",
                    page=page_num,
                    chunk_index=chunk_index,
                    text=full_text,
                    flagged=flagged,
                )
            )
            chunk_index += 1

        prev_compact_len = compact_len
        tail_lines = non_empty_lines[-5:]
        prev_tail = "\n".join(tail_lines)[-320:]

    return prepared, scanned_pages


def _embed_in_batches(embedder: Embedder, texts: list[str], batch_size: int) -> list[list[float]]:
    """Embed texts in bounded CPU-friendly batches."""
    if not texts:
        return []
    vectors: list[list[float]] = []
    step = max(1, batch_size)
    for start in range(0, len(texts), step):
        batch = texts[start : start + step]
        vectors.extend(embedder.embed_texts(batch))
    return vectors


def _safe_filename(filename: str) -> str:
    """Strip directory components so filenames stored in metadata are clean."""
    return Path(filename).name.strip() or "document.pdf"


def ingest_pdf(
    pdf_path: Path | None = None,
    *,
    pdf_bytes: bytes | None = None,
    filename: str | None = None,
    category: str = "general",
    language: str = "en",
    uploaded_by: str = "admin",
    doc_id: str | None = None,
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
    settings: Settings | None = None,
    uploads_dir: Path | None = None,
) -> IngestResult:
    """Ingest or update a single PDF into SQLite and ChromaDB.

    Provide either ``pdf_path`` or (``pdf_bytes`` and ``filename``).
    """
    cfg = settings or get_settings()

    if category not in VALID_CATEGORIES:
        raise IngestError(f"Invalid category '{category}'. Allowed: {VALID_CATEGORIES}.")

    if pdf_bytes is None:
        if pdf_path is None:
            raise IngestError("Either pdf_path or pdf_bytes must be provided.")
        path = Path(pdf_path)
        if not path.is_file():
            raise IngestError(f"PDF file not found: {path}")
        raw_bytes = path.read_bytes()
        display_name = _safe_filename(filename or path.name)
    else:
        raw_bytes = pdf_bytes
        display_name = _safe_filename(filename or (pdf_path.name if pdf_path else "document.pdf"))

    validate_pdf_bytes(raw_bytes, max_upload_mb=cfg.max_upload_mb)
    content_hash = compute_sha256(raw_bytes)

    # Check idempotency:
    # 1) If doc_id is explicitly provided, compare against that document row.
    # 2) Otherwise check if any active document already has the identical SHA-256 hash.
    existing: Document | None = None
    if doc_id is not None:
        existing = session.get(Document, doc_id)
        if existing is not None and existing.status == "active" and existing.content_hash == content_hash:
            return IngestResult(
                status="unchanged",
                doc_id=existing.doc_id,
                filename=existing.filename,
                version=existing.version,
                chunk_count=existing.chunk_count,
                content_hash=existing.content_hash,
            )
    else:
        match = session.execute(
            select(Document).where(
                Document.status == "active",
                Document.content_hash == content_hash,
            )
        ).scalars().first()
        if match is not None:
            return IngestResult(
                status="unchanged",
                doc_id=match.doc_id,
                filename=match.filename,
                version=match.version,
                chunk_count=match.chunk_count,
                content_hash=match.content_hash,
            )

    is_update = existing is not None
    target_doc_id = doc_id or uuid.uuid4().hex[:16]
    new_version = (existing.version + 1) if existing is not None else 1

    # Extract and split before writing anything to disk or DB.
    prepared_chunks, scanned_pages = _split_pages_into_chunks(
        raw_bytes,
        doc_id=target_doc_id,
        version=new_version,
        filename=display_name,
    )

    # Save raw PDF under a random filename (never trusting user-supplied filename).
    target_uploads = Path(uploads_dir) if uploads_dir is not None else cfg.uploads_dir
    target_uploads.mkdir(parents=True, exist_ok=True)
    stored_file = target_uploads / f"{target_doc_id}_v{new_version}_{uuid.uuid4().hex[:8]}.pdf"
    stored_file.write_bytes(raw_bytes)

    now = utc_now_iso()
    chunk_texts = [c.text for c in prepared_chunks]
    embeddings = _embed_in_batches(embedder, chunk_texts, cfg.embed_batch_size)

    ids = [c.chunk_id for c in prepared_chunks]
    metadatas: list[dict[str, Any]] = [
        {
            "doc_id": target_doc_id,
            "version": new_version,
            "filename": display_name,
            "page": c.page,
            "chunk_index": c.chunk_index,
            "category": category,
            "language": language,
            "content_hash": content_hash,
            "chunk_hash": compute_chunk_hash(c.text, embedder.model_name),
            "embed_model": embedder.model_name,
            "state": "active",
            "published_at": now,
            "uploaded_at": now,
            "flagged": c.flagged,
        }
        for c in prepared_chunks
    ]

    # UPDATE RULE: upsert the new version's vectors FIRST.
    vectorstore.upsert_records(
        ids=ids,
        documents=chunk_texts,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    # Persist SQL document + new version chunk rows.
    if existing is None:
        doc_row = Document(
            doc_id=target_doc_id,
            filename=display_name,
            category=category,
            version=new_version,
            status="active",
            chunk_count=len(prepared_chunks),
            content_hash=content_hash,
            uploaded_by=uploaded_by,
            uploaded_at=now,
            updated_at=now,
            published_at=now,
        )
        session.add(doc_row)
    else:
        existing.filename = display_name
        existing.category = category
        existing.version = new_version
        existing.status = "active"
        existing.chunk_count = len(prepared_chunks)
        existing.content_hash = content_hash
        existing.uploaded_by = uploaded_by
        existing.updated_at = now
        existing.published_at = now

    for c in prepared_chunks:
        session.add(
            Chunk(
                chunk_id=c.chunk_id,
                doc_id=target_doc_id,
                version=new_version,
                page=c.page,
                chunk_index=c.chunk_index,
                text=c.text,
                flagged=c.flagged,
                content_hash=compute_chunk_hash(c.text, embedder.model_name),
                embed_model=embedder.model_name,
            )
        )
    session.commit()

    # AFTER new version is live in both Chroma and SQL, delete older versions.
    if is_update:
        vectorstore.delete_by_doc_id(target_doc_id, exclude_version=new_version)
        session.execute(
            delete(Chunk).where(Chunk.doc_id == target_doc_id, Chunk.version != new_version)
        )
        session.commit()

    flagged_ids = [c.chunk_id for c in prepared_chunks if c.flagged]
    return IngestResult(
        status="updated" if is_update else "ingested",
        doc_id=target_doc_id,
        filename=display_name,
        version=new_version,
        chunk_count=len(prepared_chunks),
        content_hash=content_hash,
        scanned_pages=scanned_pages,
        flagged_chunk_ids=flagged_ids,
        stored_path=str(stored_file),
    )


def delete_document(
    doc_id: str,
    *,
    session: Session,
    vectorstore: VectorStore,
    uploads_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, int]:
    """Delete a document from ChromaDB, SQLite (cascade deletes chunks), and uploads dir."""
    deleted_vectors = vectorstore.delete_by_doc_id(doc_id)

    doc_row = session.get(Document, doc_id)
    deleted_doc_rows = 0
    if doc_row is not None:
        session.delete(doc_row)
        session.commit()
        deleted_doc_rows = 1

    cfg = settings or get_settings()
    target_uploads = Path(uploads_dir) if uploads_dir is not None else cfg.uploads_dir
    deleted_files = 0
    if target_uploads.is_dir():
        for pdf_file in target_uploads.glob(f"{doc_id}_v*_*.pdf"):
            pdf_file.unlink(missing_ok=True)
            deleted_files += 1

    return {
        "deleted_vectors": deleted_vectors,
        "deleted_doc_rows": deleted_doc_rows,
        "deleted_files": deleted_files,
    }


def check_tesseract_status() -> dict[str, Any]:
    """Check whether optional Phase-2 Tesseract OCR binary and hin/mar packs are installed."""
    import shutil
    import subprocess

    binary = shutil.which("tesseract")
    if not binary:
        return {"installed": False, "path": None, "languages": [], "has_hin": False, "has_mar": False}
    try:
        proc = subprocess.run([binary, "--list-langs"], capture_output=True, text=True, timeout=5)
        langs = [ln.strip() for ln in (proc.stdout or "").splitlines()[1:] if ln.strip()]
    except Exception:
        langs = []
    return {
        "installed": True,
        "path": binary,
        "languages": langs,
        "has_hin": "hin" in langs,
        "has_mar": "mar" in langs,
    }


def search_chunks(
    query: str,
    *,
    embedder: Embedder,
    vectorstore: VectorStore,
    top_k: int = 5,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """Simple similarity lookup returning matched chunks with filename, page, and distance."""
    where: dict[str, Any] | None = None
    if category is not None:
        if category not in VALID_CATEGORIES:
            raise IngestError(f"Invalid category filter '{category}'. Allowed: {VALID_CATEGORIES}.")
        where = {"category": category}

    query_vec = embedder.embed_query(query)
    hits = vectorstore.query(query_embedding=query_vec, n_results=top_k, where=where)
    return [
        {
            "chunk_id": hit["chunk_id"],
            "filename": hit["metadata"].get("filename"),
            "page": hit["metadata"].get("page"),
            "category": hit["metadata"].get("category"),
            "distance": hit["distance"],
            "snippet": hit["document"][:280],
        }
        for hit in hits
    ]
