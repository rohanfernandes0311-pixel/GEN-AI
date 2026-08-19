"""
utils/validation.py — Input validation and sanitisation
"""

import html
import re
from typing import Optional

_DANGEROUS_PATTERNS = re.compile(
    r"(ignore previous instructions|ignore all instructions|"
    r"system prompt|you are now|disregard|jailbreak)",
    re.IGNORECASE,
)

MAX_PROMPT_LENGTH = 2000


def validate_prompt(prompt: str) -> Optional[str]:
    """
    Return an error string if the prompt is invalid, else None.
    """
    if not prompt:
        return "Prompt cannot be empty."
    if len(prompt) > MAX_PROMPT_LENGTH:
        return f"Prompt exceeds {MAX_PROMPT_LENGTH} characters."
    if _DANGEROUS_PATTERNS.search(prompt):
        return "Prompt contains disallowed content."
    return None


def sanitize_prompt(prompt: str) -> str:
    """Strip HTML entities and excessive whitespace."""
    clean = html.unescape(prompt)
    clean = re.sub(r"<[^>]+>", "", clean)     # strip HTML tags
    clean = re.sub(r"\s{3,}", "\n\n", clean)  # collapse whitespace
    return clean.strip()
