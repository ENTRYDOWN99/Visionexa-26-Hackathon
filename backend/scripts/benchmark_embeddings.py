"""Benchmark candidate embedding models on RAM, load time, throughput, and hit@5.

Reads exclusively from ``SAMPLE_PDF_PATH`` in config (no synthetic corpus) and
evaluates against ``tests/eval/golden_set.jsonl``. Fails clearly if the PDF is missing.

Usage (from ``backend/`` with venv activated):
    $env:HF_HUB_OFFLINE = "1"
    python -m scripts.benchmark_embeddings --models BAAI/bge-m3 intfloat/multilingual-e5-small
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import psutil

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.core.embeddings import MODEL_PREFIXES
from app.core.ingest import _split_pages_into_chunks


@dataclass(frozen=True)
class ModelBenchmarkResult:
    """Measured resource and quality metrics for one embedding model."""

    model_name: str
    dimension: int
    load_time_s: float
    texts_per_sec: float
    baseline_rss_mb: float
    peak_rss_mb: float
    ram_delta_mb: float
    hit_at_5: float
    hits_by_lang: dict[str, float]


def _process_rss_mb() -> float:
    return psutil.Process().memory_info().rss / (1024 * 1024)


def _load_real_eval_data(
    pdf_path: Path,
    golden_path: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract real chunks from ``SAMPLE_PDF_PATH`` and load in-scope golden queries."""
    if not pdf_path.is_file():
        raise FileNotFoundError(
            f"Configured SAMPLE_PDF_PATH not found: {pdf_path}. "
            "Place the test PDF at that path or update SAMPLE_PDF_PATH in .env."
        )
    if not golden_path.is_file():
        raise FileNotFoundError(f"Golden set not found: {golden_path}.")

    chunks, _ = _split_pages_into_chunks(
        pdf_path.read_bytes(),
        doc_id="bench",
        version=1,
        filename=pdf_path.name,
    )
    docs = [{"id": c.chunk_id, "page": c.page, "text": c.text} for c in chunks]

    queries: list[dict[str, Any]] = []
    for line in golden_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("in_scope"):
            queries.append(
                {
                    "lang": row.get("language", "unknown"),
                    "query": row["query"],
                    "expected_page": row["expected_page"],
                }
            )
    if not docs or not queries:
        raise ValueError("Real PDF produced zero chunks or golden_set.jsonl has zero in-scope queries.")
    return docs, queries


def benchmark_model(
    model_name: str,
    *,
    docs: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    batch_size: int = 8,
) -> ModelBenchmarkResult:
    """Load one SentenceTransformers model on CPU and measure RAM, speed, and hit@5."""
    from sentence_transformers import SentenceTransformer

    query_prefix, passage_prefix = MODEL_PREFIXES.get(model_name, ("", ""))

    gc.collect()
    baseline_rss = _process_rss_mb()
    peak_rss = baseline_rss

    t0 = time.perf_counter()
    model = SentenceTransformer(model_name, device="cpu")
    load_time_s = time.perf_counter() - t0
    peak_rss = max(peak_rss, _process_rss_mb())

    doc_texts = [f"{passage_prefix}{d['text']}" for d in docs]
    query_texts = [f"{query_prefix}{q['query']}" for q in queries]

    t1 = time.perf_counter()
    doc_vecs = model.encode(
        doc_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    elapsed_encode = max(time.perf_counter() - t1, 1e-6)
    texts_per_sec = len(doc_texts) / elapsed_encode
    peak_rss = max(peak_rss, _process_rss_mb())

    query_vecs = model.encode(
        query_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    peak_rss = max(peak_rss, _process_rss_mb())

    doc_mat = np.asarray(doc_vecs, dtype=np.float32)
    q_mat = np.asarray(query_vecs, dtype=np.float32)
    dim = int(doc_mat.shape[1])

    doc_pages = [d["page"] for d in docs]
    hits_total = 0
    per_lang_hits: dict[str, list[int]] = {}

    for idx, q in enumerate(queries):
        scores = doc_mat @ q_mat[idx]
        top5_indices = np.argsort(-scores)[:5]
        top5_pages = {doc_pages[i] for i in top5_indices}
        is_hit = 1 if q["expected_page"] in top5_pages else 0
        hits_total += is_hit
        per_lang_hits.setdefault(q["lang"], []).append(is_hit)

    hits_by_lang = {lang: sum(vals) / len(vals) for lang, vals in per_lang_hits.items()}
    hit_at_5 = hits_total / len(queries) if queries else 0.0

    del model
    gc.collect()

    return ModelBenchmarkResult(
        model_name=model_name,
        dimension=dim,
        load_time_s=load_time_s,
        texts_per_sec=texts_per_sec,
        baseline_rss_mb=baseline_rss,
        peak_rss_mb=peak_rss,
        ram_delta_mb=peak_rss - baseline_rss,
        hit_at_5=hit_at_5,
        hits_by_lang=hits_by_lang,
    )


def format_markdown_table(results: list[ModelBenchmarkResult]) -> str:
    """Format benchmark results as a readable Markdown table."""
    lines = [
        "| Model | Dim | Load (s) | Texts/s | Peak RSS (MB) | RAM Delta (MB) | hit@5 | By Language |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in results:
        lang_str = ", ".join(f"{k}:{v:.0%}" for k, v in sorted(r.hits_by_lang.items()))
        lines.append(
            f"| `{r.model_name}` | {r.dimension} | {r.load_time_s:.2f} | "
            f"{r.texts_per_sec:.2f} | {r.peak_rss_mb:.1f} | {r.ram_delta_mb:.1f} | "
            f"{r.hit_at_5:.0%} | {lang_str} |"
        )
    return "\n".join(lines)


def main() -> int:
    cfg = get_settings()
    parser = argparse.ArgumentParser(description="Benchmark candidate embedding models on SAMPLE_PDF_PATH.")
    parser.add_argument(
        "--models",
        nargs="+",
        default=["BAAI/bge-m3", "intfloat/multilingual-e5-small"],
        help="Hugging Face model IDs to benchmark.",
    )
    parser.add_argument("--pdf", type=Path, default=None, help="Override SAMPLE_PDF_PATH from config.")
    parser.add_argument("--batch-size", type=int, default=cfg.embed_batch_size)
    parser.add_argument("--golden", type=Path, default=BACKEND_DIR / "tests" / "eval" / "golden_set.jsonl")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    try:
        pdf_path = args.pdf if args.pdf is not None else cfg.require_sample_pdf_path()
        docs, queries = _load_real_eval_data(pdf_path, args.golden)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"Benchmarking {len(args.models)} model(s) on {pdf_path.name} "
        f"({len(docs)} chunks / {len(queries)} queries, batch_size={args.batch_size})..."
    )
    results = [
        benchmark_model(name, docs=docs, queries=queries, batch_size=args.batch_size)
        for name in args.models
    ]

    print("\n" + format_markdown_table(results))
    if args.json_out is not None:
        args.json_out.write_text(
            json.dumps([r.__dict__ for r in results], indent=2),
            encoding="utf-8",
        )
        print(f"\nSaved JSON report to {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
