"""Input sanitization module — Layer 1 defence against prompt injection.

Strips instruction-like text from extracted document content before
sending to the LLM. This prevents malicious invoices from overriding
the extraction prompt.
"""

import re
import logging

logger = logging.getLogger(__name__)

# Patterns that indicate prompt injection attempts
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"ignore\s+(all\s+)?above\s+instructions",
    r"disregard\s+(all\s+)?previous",
    r"you\s+are\s+now\s+a",
    r"act\s+as\s+(a\s+)?",
    r"pretend\s+(you\s+are|to\s+be)",
    r"your\s+new\s+(role|instructions|task)",
    r"system\s*prompt",
    r"respond\s+with\s+only",
    r"output\s+the\s+following",
    r"return\s+this\s+json",
    r"instead\s+of\s+extracting",
    r"do\s+not\s+extract",
    r"forget\s+(everything|your\s+instructions)",
    r"override\s+(your|the)\s+(instructions|prompt)",
    r"new\s+instructions?\s*:",
    r"<\s*system\s*>",
    r"\[\s*system\s*\]",
    r"IMPORTANT\s*:\s*ignore",
    r"CRITICAL\s*:\s*do\s+not",
]

# Compile patterns for performance
_compiled_patterns = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


def sanitize_text_input(text: str) -> str:
    """
    Remove or neutralize injection-like patterns from extracted text.
    
    Does NOT remove the text entirely — replaces suspicious patterns
    with [REDACTED] so the LLM sees that something was there but
    cannot follow the embedded instruction.
    
    Args:
        text: Raw text extracted from a document (PDF, etc.)
        
    Returns:
        Sanitized text with injection patterns neutralized
    """
    if not text:
        return text

    sanitized = text
    injection_found = False

    for pattern in _compiled_patterns:
        if pattern.search(sanitized):
            injection_found = True
            sanitized = pattern.sub("[REDACTED]", sanitized)

    if injection_found:
        logger.warning(f"Prompt injection attempt detected and sanitized in input text")

    return sanitized


def check_for_injection(text: str) -> bool:
    """
    Check if text contains potential injection patterns.
    Returns True if suspicious patterns found.
    """
    if not text:
        return False

    for pattern in _compiled_patterns:
        if pattern.search(text):
            return True

    return False
