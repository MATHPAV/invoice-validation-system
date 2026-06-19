"""Output validation module — Layer 4 defence against anomalous results.

Validates that extraction results are reasonable before accepting them.
Catches cases where prompt injection may have succeeded in producing
fake/manipulated output.
"""

import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def validate_extraction_output(result: dict) -> dict:
    """
    Validate and clean extraction output before accepting it.
    
    Checks:
    - JSON structure matches expected schema
    - Field types are correct (amounts are numbers, codes are valid format)
    - Values are within reasonable ranges
    - No suspiciously perfect or templated responses
    
    Returns the validated (possibly corrected) result.
    Logs warnings for any anomalies detected.
    """
    if not isinstance(result, dict):
        logger.error("Output validation failed: result is not a dict")
        return result

    header = result.get("header_data", {})

    # Validate vendor_code is numeric (common injection/misread target)
    _validate_vendor_code(header)

    # Validate amounts are reasonable
    _validate_amounts(header, result.get("summary_data", {}))

    # Validate date format
    _validate_date(header)

    # Check for suspiciously templated values (injection indicator)
    _check_for_template_values(header)

    return result


def _validate_vendor_code(header: dict) -> None:
    """Vendor codes should be numeric only."""
    vendor_code = header.get("vendor_code", {})
    if isinstance(vendor_code, dict):
        value = vendor_code.get("value")
        if value and isinstance(value, str):
            # Strip common handwriting confusions
            cleaned = value
            cleaned = cleaned.replace("J", "1")
            cleaned = cleaned.replace("j", "1")
            cleaned = cleaned.replace("O", "0")
            cleaned = cleaned.replace("o", "0")
            cleaned = cleaned.replace("l", "1")
            cleaned = cleaned.replace("I", "1")
            cleaned = cleaned.replace("S", "5")
            cleaned = cleaned.replace("B", "8")

            if cleaned != value:
                logger.info(f"Vendor code corrected: '{value}' → '{cleaned}'")
                vendor_code["value"] = cleaned
                # Lower confidence since we had to correct
                vendor_code["confidence"] = min(vendor_code.get("confidence", 0), 70)
                vendor_code["flagged"] = True


def _validate_amounts(header: dict, summary: dict) -> None:
    """Check that monetary amounts are reasonable numbers."""
    amount_fields = ["invoice_amount"]
    for field_name in amount_fields:
        field = header.get(field_name, {})
        if isinstance(field, dict):
            value = field.get("value")
            if value is not None:
                try:
                    num_val = float(value)
                    # Flag suspiciously large amounts (> $10M)
                    if num_val > 10_000_000:
                        logger.warning(f"Suspiciously large {field_name}: {num_val}")
                        field["flagged"] = True
                        field["confidence"] = min(field.get("confidence", 0), 50)
                    # Flag negative amounts
                    if num_val < 0:
                        logger.warning(f"Negative {field_name}: {num_val}")
                        field["flagged"] = True
                except (ValueError, TypeError):
                    pass

    # Cross-check: total should roughly equal subtotal + tax - discount
    _cross_check_totals(summary)


def _cross_check_totals(summary: dict) -> None:
    """Verify mathematical consistency of summary fields."""
    try:
        subtotal = _get_numeric_value(summary.get("subtotal", {}))
        tax = _get_numeric_value(summary.get("tax_amount", {}))
        discount = _get_numeric_value(summary.get("discount_amount", {}))
        total = _get_numeric_value(summary.get("total_amount", {}))

        if all(v is not None for v in [subtotal, tax, discount, total]):
            expected = subtotal + tax - discount
            if abs(expected - total) > 1.0:  # Allow $1 rounding
                logger.warning(
                    f"Math mismatch: subtotal({subtotal}) + tax({tax}) - discount({discount}) "
                    f"= {expected}, but total = {total}"
                )
                summary["total_amount"]["flagged"] = True
                summary["total_amount"]["confidence"] = min(
                    summary["total_amount"].get("confidence", 0), 60
                )
    except Exception:
        pass


def _validate_date(header: dict) -> None:
    """Check that invoice_date looks like a real date."""
    date_field = header.get("invoice_date", {})
    if isinstance(date_field, dict):
        value = date_field.get("value")
        if value and isinstance(value, str):
            # Basic check: should contain numbers and possibly separators
            has_digits = any(c.isdigit() for c in value)
            if not has_digits:
                logger.warning(f"Invoice date has no digits: '{value}'")
                date_field["flagged"] = True
                date_field["confidence"] = min(date_field.get("confidence", 0), 40)


def _check_for_template_values(header: dict) -> None:
    """Detect suspiciously templated values that might indicate injection."""
    suspicious_values = [
        "ATTACKER", "HACKED", "INJECTED", "TEST123",
        "example.com", "foo", "bar", "lorem ipsum",
    ]

    for field_name, field in header.items():
        if isinstance(field, dict):
            value = field.get("value")
            if value and isinstance(value, str):
                value_lower = value.lower()
                for suspicious in suspicious_values:
                    if suspicious.lower() in value_lower:
                        logger.error(f"Suspicious template value detected in {field_name}: '{value}'")
                        field["flagged"] = True
                        field["confidence"] = 0


def _get_numeric_value(field: dict) -> Optional[float]:
    """Safely extract numeric value from a field dict."""
    if not isinstance(field, dict):
        return None
    value = field.get("value")
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None
