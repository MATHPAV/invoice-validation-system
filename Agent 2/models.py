"""
Data models for Agent 2 validation results.
"""

from dataclasses import dataclass, field


@dataclass
class CheckResult:
    """Result of a single validation check."""

    check_name: str
    passed: bool
    message: str


@dataclass
class ValidationResult:
    """Complete validation result for a single invoice."""

    invoice_id: int
    overall_status: str  # "VALIDATED" or "FLAGGED"
    checks: list[CheckResult] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    recommendation: str = ""
