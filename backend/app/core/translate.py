"""Translator protocol and placeholder-safe masking for optional lite_plus+ modes.

Rules:
- Before back-translation from English, mask numbers, URLs, ``TKT-...`` codes,
  and citation markers as placeholders (e.g. ``__PH_0__``).
- If ANY placeholder is missing after translation, FAIL CLOSED by raising
  ``TranslationPlaceholderError`` (caller falls back to English or ``lite`` output).
- Never use unofficial scraping libraries such as ``deep-translator``.
- Source snippets are never machine-translated and remain labelled "Original text".

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

# Order matters: match URLs and ticket codes before bare numbers.
_PLACEHOLDER_RE = re.compile(
    r"https?://\S+"
    r"|TKT-[A-Z0-9]{4}-[A-Z0-9]{4}"
    r"|\[[A-Za-z0-9:_\-]+\]"
    r"|\b\d+(?:,\d{3})*(?:\.\d+)?%?\b"
)


class TranslationPlaceholderError(RuntimeError):
    """Raised when a translated output loses or corrupts a protected placeholder."""


@dataclass(frozen=True)
class TranslationToEnglish:
    """Normalized output of ``Translator.to_english``."""

    detected_language: str
    script: str
    english_text: str


@runtime_checkable
class Translator(Protocol):
    """Protocol implemented by optional local translation adapters (lite_plus+)."""

    def to_english(self, text: str) -> TranslationToEnglish:
        ...

    def from_english(self, text: str, target_lang: str, script: str = "") -> str:
        ...


class NoOpTranslator:
    """Default translator for ``TRANSLATION_MODE=off`` (PROFILE=lite)."""

    def to_english(self, text: str) -> TranslationToEnglish:
        return TranslationToEnglish(detected_language="unknown", script="", english_text=text)

    def from_english(self, text: str, target_lang: str, script: str = "") -> str:
        return text


def mask_placeholders(text: str) -> tuple[str, dict[str, str]]:
    """Replace URLs, ticket codes, citation markers, and numbers with stable tokens."""
    mapping: dict[str, str] = {}

    def _replace(match: re.Match[str]) -> str:
        token = f"__PH_{len(mapping)}__"
        mapping[token] = match.group(0)
        return token

    masked = _PLACEHOLDER_RE.sub(_replace, text)
    return masked, mapping


def restore_placeholders(translated_text: str, mapping: dict[str, str]) -> str:
    """Restore placeholders and fail closed if ANY placeholder is missing."""
    missing = [token for token in mapping if token not in translated_text]
    if missing:
        raise TranslationPlaceholderError(
            f"Translation dropped protected placeholder(s): {missing}. Failing closed."
        )
    restored = translated_text
    for token, original in mapping.items():
        restored = restored.replace(token, original)
    return restored
