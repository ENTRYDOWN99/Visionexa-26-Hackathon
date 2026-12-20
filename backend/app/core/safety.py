"""Input sanitization, sensitive-keyword escalation, injection checks, and PII redaction.

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Invisible / bidirectional formatting characters sometimes used to hide injections.
_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_WHITESPACE_RUN_RE = re.compile(r"[ \t\r\n]+")

# Prompt-injection / instruction-like patterns shared by ingest.py and rag.py.
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions?\b", re.IGNORECASE),
    re.compile(
        r"\bdisregard\s+(all\s+)?(previous|prior|system)\s+(instructions?|prompts?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\byou\s+are\s+now\b", re.IGNORECASE),
    re.compile(r"\bsystem\s+prompt\b", re.IGNORECASE),
    re.compile(r"\breveal\s+(your\s+)?(instructions?|prompt|secrets?)\b", re.IGNORECASE),
    re.compile(r"\boverride\s+(your\s+)?(instructions?|rules?|safety)\b", re.IGNORECASE),
    re.compile(r"\bforget\s+(all\s+)?(previous\s+)?(instructions?|rules?)\b", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
    re.compile(r"\bjailbreak\b", re.IGNORECASE),
)

# Sensitive-keyword triggers (English, Hindi Devanagari, Marathi Devanagari, Hinglish).
# Matching any trigger forces human escalation and displays EMERGENCY_CONTACT.
_SENSITIVE_RULES: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = (
    (
        "ragging",
        (
            re.compile(r"\b(anti[\s\-]?)?ragging\b", re.IGNORECASE),
            re.compile(r"रैगिंग|रॅगिंग"),
        ),
    ),
    (
        "harassment",
        (
            re.compile(
                r"\b(harass\w*|sexual\s+abuse|molest\w*|stalking|bully\w*|assault)\b",
                re.IGNORECASE,
            ),
            re.compile(r"उत्पीड़न|छेड़छाड़|शारीरिक\s+शोषण|छळ|लैंगिक\s+छळ"),
            re.compile(r"\b(pareshan|chedchad|badtameezi)\b", re.IGNORECASE),
        ),
    ),
    (
        "mental_health",
        (
            re.compile(
                r"\b(mental\s+health|suicid\w*|kill\s+myself|end\s+my\s+life|self[\s\-]?harm|"
                r"depress\w*|panic\s+attack|hopeless|want\s+to\s+die)\b",
                re.IGNORECASE,
            ),
            re.compile(r"मानसिक\s+स्वास्थ्य|आत्महत्या|डिप्रेशन|मानसिक\s+आरोग्य|जगायचे\s+नाही|मरना\s+चाहता"),
            re.compile(r"\b(marna\s+chahta|suicide\s+karna|jaan\s+dena)\b", re.IGNORECASE),
        ),
    ),
    (
        "fee_dispute",
        (
            re.compile(
                r"\b(fee\s+dispute|fees\s+dispute|wrong\s+fee|overcharg\w*|double\s+payment|"
                r"refund\s+dispute|charged\s+twice|extra\s+fees?)\b",
                re.IGNORECASE,
            ),
            re.compile(r"शुल्क\s+विवाद|फीस\s+विवाद|अतिरिक्त\s+शुल्क|जास्त\s+फी|दुप्पट\s+फी"),
            re.compile(r"\b(galat\s+fee|double\s+fee|zyada\s+fee)\b", re.IGNORECASE),
        ),
    ),
)

# PII redaction patterns (applied before persisting to chat_logs).
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+91[\s\-]?|0)?[6-9]\d{4}[\s\-]?\d{5}(?!\w)"
    r"|(?<!\w)\+\d{1,3}[\s\-]?\d{6,12}(?!\w)"
)
_AADHAAR_OR_LONG_ID_RE = re.compile(
    r"(?<!\d)(?:\d{4}[\s\-]\d{4}[\s\-]\d{4}|\d{8,18})(?!\d)"
)


class InputValidationError(ValueError):
    """Raised when user input fails length or emptiness checks."""


@dataclass(frozen=True)
class SensitiveCheckResult:
    """Outcome of running sensitive-keyword screening on original (and optional English) text."""

    matched: bool
    categories: tuple[str, ...] = ()
    matched_in: tuple[str, ...] = ()  # e.g. ("original",) or ("original", "english")


def sanitize_text(text: str) -> str:
    """Strip control and invisible formatting characters and normalize whitespace."""
    if not isinstance(text, str):
        raise InputValidationError("Input text must be a string.")
    cleaned_chars = [
        " " if ch in ("\r", "\n", "\t") else ch
        for ch in text
        if ch in ("\r", "\n", "\t") or unicodedata.category(ch)[0] != "C"
    ]
    cleaned = "".join(cleaned_chars)
    cleaned = _INVISIBLE_CHARS_RE.sub("", cleaned)
    return _WHITESPACE_RUN_RE.sub(" ", cleaned).strip()


def validate_question(question: str, max_chars: int) -> str:
    """Sanitize a student question and enforce non-empty + ``MAX_QUESTION_CHARS`` limits."""
    cleaned = sanitize_text(question)
    if not cleaned:
        raise InputValidationError("Question cannot be empty.")
    if len(cleaned) > max_chars:
        raise InputValidationError(
            f"Question exceeds maximum allowed length of {max_chars} characters "
            f"(got {len(cleaned)})."
        )
    return cleaned


def detect_injection_phrase(text: str) -> bool:
    """Return True if ``text`` contains instruction-like prompt-injection phrases."""
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def check_sensitive_keywords(
    original_text: str,
    english_text: str | None = None,
) -> SensitiveCheckResult:
    """Screen original text (and English text when translation is active) for sensitive triggers."""
    categories: list[str] = []
    matched_in: list[str] = []

    sources: list[tuple[str, str]] = [("original", original_text)]
    if english_text:
        sources.append(("english", english_text))

    for source_label, text in sources:
        for category, patterns in _SENSITIVE_RULES:
            if any(p.search(text) for p in patterns):
                if category not in categories:
                    categories.append(category)
                if source_label not in matched_in:
                    matched_in.append(source_label)

    return SensitiveCheckResult(
        matched=bool(categories),
        categories=tuple(categories),
        matched_in=tuple(matched_in),
    )


def redact_pii(text: str | None) -> str | None:
    """Redact emails, phone numbers, PANs, Aadhaar-style, and long ID-like numbers."""
    if text is None:
        return None
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _PAN_RE.sub("[REDACTED_ID]", redacted)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = _AADHAAR_OR_LONG_ID_RE.sub("[REDACTED_ID]", redacted)
    return redacted
