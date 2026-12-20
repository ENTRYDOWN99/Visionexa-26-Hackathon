"""LLM backend interface and optional local implementations (lite_plus / standard).

All LLM calls live in this module behind ``LLMClient`` so backends can be swapped
by config. No model is hard-coded, and models are NEVER loaded at import time.

In ``PROFILE=lite`` (default), ``LLM_BACKEND=none`` and ``NoOpLLMClient`` is used.
Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.config import Settings, get_settings


class LLMBackendError(RuntimeError):
    """Raised when an LLM backend is unavailable or fails during generation."""


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response returned by any LLM backend."""

    text: str
    tokens_in: int = 0
    tokens_out: int = 0


@runtime_checkable
class LLMClient(Protocol):
    """Protocol implemented by optional local LLM backends."""

    @property
    def backend_name(self) -> str:
        ...

    @property
    def model_name(self) -> str:
        ...

    def generate(self, system_prompt: str, user_prompt: str, timeout_s: int) -> LLMResponse:
        ...

    def unload(self) -> None:
        ...


class NoOpLLMClient:
    """Placeholder client used in ``PROFILE=lite`` (``LLM_BACKEND=none``)."""

    @property
    def backend_name(self) -> str:
        return "none"

    @property
    def model_name(self) -> str:
        return ""

    def generate(self, system_prompt: str, user_prompt: str, timeout_s: int) -> LLMResponse:
        raise LLMBackendError(
            "No LLM backend is configured (LLM_BACKEND=none). "
            "Profile 'lite' runs retrieval-only without an LLM."
        )

    def unload(self) -> None:
        return None


class OllamaLLMClient:
    """Local Ollama HTTP adapter (optional, never required; no sampling params sent by default)."""

    def __init__(self, model_name: str, base_url: str = "http://127.0.0.1:11434") -> None:
        if not model_name.strip():
            raise LLMBackendError("LLM_MODEL must be set when LLM_BACKEND=ollama.")
        self._model_name = model_name.strip()
        self._base_url = base_url.rstrip("/")

    @property
    def backend_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate(self, system_prompt: str, user_prompt: str, timeout_s: int) -> LLMResponse:
        payload = {
            "model": self._model_name,
            "system": system_prompt,
            "prompt": user_prompt,
            "stream": False,
            "format": "json",
        }
        req = urllib.request.Request(
            f"{self._base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise LLMBackendError(f"Ollama generation failed: {exc}") from exc

        return LLMResponse(
            text=str(data.get("response", "")),
            tokens_in=int(data.get("prompt_eval_count") or 0),
            tokens_out=int(data.get("eval_count") or 0),
        )

    def unload(self) -> None:
        return None


class LlamaCppLLMClient:
    """Lazy-loaded local GGUF adapter via ``llama-cpp-python`` (optional, CPU-only)."""

    def __init__(self, model_path: str, n_ctx: int = 2048) -> None:
        if not model_path.strip():
            raise LLMBackendError("LLM_MODEL (path to GGUF file) must be set when LLM_BACKEND=llama_cpp.")
        self._model_name = model_path.strip()
        self._n_ctx = n_ctx
        self._llm = None

    @property
    def backend_name(self) -> str:
        return "llama_cpp"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _load(self):
        if self._llm is None:
            try:
                from llama_cpp import Llama
            except ImportError as exc:
                raise LLMBackendError(
                    "llama-cpp-python is not installed. Install it only if enabling optional lite_plus."
                ) from exc
            self._llm = Llama(model_path=self._model_name, n_ctx=self._n_ctx, verbose=False)
        return self._llm

    def generate(self, system_prompt: str, user_prompt: str, timeout_s: int) -> LLMResponse:
        llm = self._load()
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        # Avoid sending unsupported sampling params unless verified for chosen backend/model.
        result = llm.create_chat_completion(messages=messages)
        text = str(result["choices"][0]["message"]["content"])
        usage = result.get("usage") or {}
        return LLMResponse(
            text=text,
            tokens_in=int(usage.get("prompt_tokens") or 0),
            tokens_out=int(usage.get("completion_tokens") or 0),
        )

    def unload(self) -> None:
        self._llm = None


def create_llm_client(settings: Settings | None = None) -> LLMClient:
    """Instantiate the configured LLM client without loading model weights."""
    cfg = settings or get_settings()
    if cfg.llm_backend == "none":
        return NoOpLLMClient()
    if cfg.llm_backend == "ollama":
        return OllamaLLMClient(model_name=cfg.llm_model)
    if cfg.llm_backend == "llama_cpp":
        return LlamaCppLLMClient(model_path=cfg.llm_model)
    raise LLMBackendError(f"Unsupported LLM_BACKEND: {cfg.llm_backend!r}.")
