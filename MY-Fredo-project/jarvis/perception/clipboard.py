from __future__ import annotations

import re

from jarvis.kernel.logging import get_logger

logger = get_logger("perception.clipboard")

_MAX_CHARS = 8_000

# Patterns that indicate sensitive clipboard content
_SENSITIVE_PATTERNS = [
    re.compile(r"(?i)(password|passwd|secret|api[_\s]?key|token|bearer|private[_\s]?key)"),
    re.compile(r"[A-Za-z0-9+/]{40,}={0,2}"),   # base64 blobs (likely keys/tokens)
    re.compile(r"\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b"),  # card numbers
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),        # SSN pattern
]


def normalize(text: str) -> tuple[str, str]:
    """
    Normalize clipboard text.
    Returns (normalized_text, sensitivity) where sensitivity is 'normal' | 'sensitive'.
    """
    if not text or not text.strip():
        raise ValueError("Clipboard content is empty")

    text = text.strip()
    if len(text) > _MAX_CHARS:
        text = text[:_MAX_CHARS] + "\n[... truncated ...]"

    sensitivity = "normal"
    for pattern in _SENSITIVE_PATTERNS:
        if pattern.search(text):
            sensitivity = "sensitive"
            break

    logger.info("clipboard_normalized", chars=len(text), sensitivity=sensitivity)
    return text, sensitivity
