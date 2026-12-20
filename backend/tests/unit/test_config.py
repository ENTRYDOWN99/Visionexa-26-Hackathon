"""Unit tests for configuration validation and architecture constraints."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import BACKEND_DIR, Settings


def test_default_settings_are_lite_and_offline() -> None:
    cfg = Settings(_env_file=None)
    assert cfg.profile == "lite"
    assert cfg.embed_backend == "sentence_transformers"
    assert cfg.embed_model == "BAAI/bge-m3"
    assert cfg.embed_dim == 1024
    assert cfg.embed_batch_size == 8
    assert cfg.llm_backend == "none"
    assert cfg.max_concurrent_generations == 1
    assert cfg.translation_mode == "off"
    assert cfg.ui_language_list == ["en", "hi", "mr"]
    assert cfg.sample_pdf_path == (
        "tests/sample_pdfs/6.9-N-B.Sc.-Information-Technology-Sem.-III-IV_MAJOR.pdf"
    )


def test_require_sample_pdf_path_fails_clearly_when_missing(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.pdf"
    cfg = Settings(_env_file=None, sample_pdf_path=str(missing))
    with pytest.raises(FileNotFoundError, match="SAMPLE_PDF_PATH"):
        cfg.require_sample_pdf_path()


def test_top_k_use_cannot_exceed_top_k_retrieve() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, top_k_retrieve=3, top_k_use=5)


def test_max_distance_must_be_ge_confident_distance() -> None:
    with pytest.raises(ValidationError, match="MAX_DISTANCE"):
        Settings(_env_file=None, confident_distance=0.50, max_distance=0.40)


def test_empty_embed_model_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, embed_model="   ")


def test_core_modules_do_not_import_ui_or_api_frameworks() -> None:
    forbidden = {"streamlit", "fastapi", "langchain"}
    core_dir = BACKEND_DIR / "app" / "core"
    for py_file in sorted(core_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_pkg = alias.name.split(".")[0]
                    assert top_pkg not in forbidden, (
                        f"{py_file.name} must not import '{alias.name}'"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                top_pkg = node.module.split(".")[0]
                assert top_pkg not in forbidden, (
                    f"{py_file.name} must not import from '{node.module}'"
                )
