"""
Invoice Validation Orchestrator for Agent 2.

Runs all validation checks on pending invoices using MCP tools
and determines overall validation outcome.
"""

import json
import logging
import os
import sys
from typing import Any

# Ensure Agent 2 directory is on path for local imports
_agent2_dir = os.path.dirname(os.path.abspath(__file__))
if _agent2_dir not in sys.path:
    sys.path.insert(0, _agent2_dir)
import importlib

# Prefer the top-level `models` shim (created by tests) if available so
# that class identity matches across modules. If importing it fails,
# fall back to loading Agent 2's local `models.py` directly.
try:
    import models as top_models
    CheckResult = top_models.CheckResult
    ValidationResult = top_models.ValidationResult
except Exception:
    _models_spec = importlib.util.spec_from_file_location(
        "agent2_models",
        os.path.join(_agent2_dir, "models.py")
    )
    _models_mod = importlib.util.module_from_spec(_models_spec)
    _models_spec.loader.exec_module(_models_mod)
    CheckResult = _models_mod.CheckResult
    ValidationResult = _models_mod.ValidationResult

logger = logging.getLogger(__name__)


class InvoiceValidator:
    """Orchestrates validation of invoices via MCP tool calls.

    Args:
        mcp_client: An MCPClient instance (already connected).
    """

    def __init__(self, mcp_client):
        self.mcp = mcp_client

    async def validate_all_pending(self) -> list[ValidationResult]:
        """Fetch all pending invoices and validate each one.

        Returns:
            List of ValidationResult for each processed invoice.
        """
        try:
            response = await self.mcp.call_tool("get_pending_invoices", {})
        except Exception as e:
            logger.error(f"Failed to fetch pending invoices: {e}")
            return []

        if response.get("status") == "ERROR":
            logger.error(f"get_pending_invoices returned ERROR: {response.get('message')}")
            return []

        invoices = response.get("invoices", [])
        logger.info(f"Found {len(invoices)} pending invoices to validate")

        results = []
        for invoice in invoices:
            result = await self.validate_invoice(invoice)
            results.append(result)

        return results

    async def validate_invoice(self, invoice: dict) -> ValidationResult:
        """Run all validation checks on a single invoice.

        The validation sequence:
        1. lookup_vendor → check FOUND + APPROVED
        2. lookup_po → check FOUND + OPEN + vendor_id matches
        3. validate_amount_variance → check within_tolerance
        4. check_duplicate → check is_duplicate is False
        5. lookup_gl_code → check FOUND + is_active
        6. check_budget → check has_budget

        Args:
            invoice: Dictionary with invoice data (from get_pending_invoices or test input).

        Returns:
            ValidationResult with all check outcomes and overall status.
        """
        invoice_id = self._extract_invoice_id(invoice)
        checks: list[CheckResult] = []

        # Parse extracted_json to get invoice fields
        fields = self._parse_invoice_fields(invoice)
        vendor_name = fields.get("vendor_name", "")
        po_number = fields.get("po_number", "")
        invoice_amount = fields.get("invoice_amount", 0)
        invoice_date = fields.get("invoice_date", "")
        invoice_number = fields.get("invoice_number", "")

        # --- Check 1: Vendor Lookup ---
        vendor_id = None
        try:
            vendor_result = await self.mcp.call_tool("lookup_vendor", {"vendor_name": vendor_name})
            check = self._check_vendor(vendor_result)
            checks.append(check)
            if not check.passed:
                return self._build_flagged_result(invoice_id, checks)
            vendor_id = vendor_result.get("vendor_id")
        except Exception as e:
            checks.append(CheckResult(
                check_name="vendor_lookup",
                passed=False,
                message=f"Error calling lookup_vendor: {e}"
            ))
            return self._build_flagged_result(invoice_id, checks)

        # --- Check 2: PO Lookup ---
        po_amount = None
        cost_center_id = None
        gl_code = None
        try:
            po_result = await self.mcp.call_tool("lookup_po", {"po_number": po_number})
            check = self._check_po(po_result, vendor_id)
            checks.append(check)
            if not check.passed:
                return self._build_flagged_result(invoice_id, checks)
            po_amount = po_result.get("po_amount")
            cost_center_id = po_result.get("cost_center_id")
            gl_code = po_result.get("gl_code")
        except Exception as e:
            checks.append(CheckResult(
                check_name="po_lookup",
                passed=False,
                message=f"Error calling lookup_po: {e}"
            ))
            return self._build_flagged_result(invoice_id, checks)

        # --- Check 3: Amount Variance ---
        try:
            variance_result = await self.mcp.call_tool("validate_amount_variance", {
                "po_amount": float(po_amount),
                "invoice_amount": float(invoice_amount)
            })
            check = self._check_amount_variance(variance_result)
            checks.append(check)
        except Exception as e:
            checks.append(CheckResult(
                check_name="amount_variance",
                passed=False,
                message=f"Error calling validate_amount_variance: {e}"
            ))
            return self._build_flagged_result(invoice_id, checks)

        # --- Check 4: Duplicate Detection ---
        try:
            duplicate_result = await self.mcp.call_tool("check_duplicate", {
                "vendor_id": int(vendor_id),
                "invoice_number": invoice_number,
                "invoice_amount": float(invoice_amount),
                "invoice_date": invoice_date,
                "exclude_invoice_id": invoice_id,
            })
            check = self._check_duplicate(duplicate_result)
            checks.append(check)
        except Exception as e:
            checks.append(CheckResult(
                check_name="duplicate_check",
                passed=False,
                message=f"Error calling check_duplicate: {e}"
            ))
            return self._build_flagged_result(invoice_id, checks)

        # --- Check 5: GL Code Lookup ---
        try:
            gl_result = await self.mcp.call_tool("lookup_gl_code", {"gl_code": str(gl_code)})
            check = self._check_gl_code(gl_result)
            checks.append(check)
        except Exception as e:
            checks.append(CheckResult(
                check_name="gl_code_lookup",
                passed=False,
                message=f"Error calling lookup_gl_code: {e}"
            ))
            return self._build_flagged_result(invoice_id, checks)

        # --- Check 6: Budget Check ---
        try:
            budget_result = await self.mcp.call_tool("check_budget", {
                "cost_center_id": int(cost_center_id),
                "amount": float(invoice_amount)
            })
            check = self._check_budget(budget_result)
            checks.append(check)
        except Exception as e:
            checks.append(CheckResult(
                check_name="budget_check",
                passed=False,
                message=f"Error calling check_budget: {e}"
            ))
            return self._build_flagged_result(invoice_id, checks)

        # --- Determine Outcome ---
        return self._determine_outcome(invoice_id, checks)

    # --- Private Helper Methods ---

    def _extract_invoice_id(self, invoice: dict) -> int:
        """Extract invoice_id from invoice data."""
        return invoice.get("invoice_id", 0)

    def _parse_invoice_fields(self, invoice: dict) -> dict:
        """Parse invoice fields from either nested (Agent 1 output) or flat format.

        Handles two formats:
        1. Nested: extracted_json with header_data.vendor_name.value structure
        2. Flat: direct keys like vendor_name, po_number, etc.
        """
        # First, get the extracted_json if it exists
        extracted_json = invoice.get("extracted_json")
        data = None

        if extracted_json:
            if isinstance(extracted_json, str):
                try:
                    data = json.loads(extracted_json)
                except (json.JSONDecodeError, TypeError):
                    data = None
            elif isinstance(extracted_json, dict):
                data = extracted_json
        else:
            # The invoice dict itself might contain the fields
            data = invoice

        if data is None:
            data = invoice

        # Try nested format first (Agent 1 output with header_data)
        header_data = data.get("header_data")
        if header_data and isinstance(header_data, dict):
            return self._parse_nested_format(data)

        # Fall back to flat format
        return self._parse_flat_format(data, invoice)

    def _parse_nested_format(self, data: dict) -> dict:
        """Parse the nested Agent 1 output format with header_data.field.value structure."""
        header = data.get("header_data", {})
        summary = data.get("summary_data", {})

        def get_value(section: dict, key: str, default=None):
            field_data = section.get(key, {})
            if isinstance(field_data, dict):
                return field_data.get("value", default)
            return field_data if field_data is not None else default

        vendor_name = get_value(header, "vendor_name", "")
        invoice_number = get_value(header, "invoice_id", "") or get_value(header, "invoice_number", "")
        invoice_date = get_value(header, "invoice_date", "")
        invoice_amount = get_value(header, "invoice_amount") or get_value(summary, "total_amount")
        po_number = get_value(header, "po_number", "")

        # Ensure invoice_amount is numeric
        if isinstance(invoice_amount, str):
            try:
                invoice_amount = float(invoice_amount.replace(",", "").replace("$", ""))
            except (ValueError, AttributeError):
                invoice_amount = 0

        return {
            "vendor_name": str(vendor_name) if vendor_name else "",
            "invoice_number": str(invoice_number) if invoice_number else "",
            "invoice_date": str(invoice_date) if invoice_date else "",
            "invoice_amount": float(invoice_amount) if invoice_amount else 0,
            "po_number": str(po_number) if po_number else "",
        }

    def _parse_flat_format(self, data: dict, invoice: dict) -> dict:
        """Parse flat format where fields are direct keys."""
        # Try to get values from data first, fall back to invoice
        vendor_name = data.get("vendor_name") or invoice.get("vendor_name", "")
        invoice_number = data.get("invoice_number") or invoice.get("invoice_number", "")
        invoice_date = data.get("invoice_date") or invoice.get("invoice_date", "")
        invoice_amount = data.get("invoice_amount") or invoice.get("invoice_amount", 0)
        po_number = data.get("po_number") or invoice.get("po_number", "")

        # Ensure invoice_amount is numeric
        if isinstance(invoice_amount, str):
            try:
                invoice_amount = float(invoice_amount.replace(",", "").replace("$", ""))
            except (ValueError, AttributeError):
                invoice_amount = 0

        return {
            "vendor_name": str(vendor_name) if vendor_name else "",
            "invoice_number": str(invoice_number) if invoice_number else "",
            "invoice_date": str(invoice_date) if invoice_date else "",
            "invoice_amount": float(invoice_amount) if invoice_amount else 0,
            "po_number": str(po_number) if po_number else "",
        }

    def _check_vendor(self, result: dict) -> CheckResult:
        """Validate vendor lookup result: must be FOUND and APPROVED."""
        if result.get("status") == "ERROR":
            return CheckResult(
                check_name="vendor_lookup",
                passed=False,
                message=f"Vendor lookup error: {result.get('message', 'Unknown error')}"
            )

        if result.get("status") != "FOUND":
            return CheckResult(
                check_name="vendor_lookup",
                passed=False,
                message=f"Vendor not found in vendor master"
            )

        vendor_status = result.get("status_vendor", "")
        if vendor_status != "APPROVED":
            return CheckResult(
                check_name="vendor_lookup",
                passed=False,
                message=f"Vendor status is '{vendor_status}', expected 'APPROVED'"
            )

        return CheckResult(
            check_name="vendor_lookup",
            passed=True,
            message=f"Vendor '{result.get('vendor_name')}' found and APPROVED"
        )

    def _check_po(self, result: dict, expected_vendor_id: int) -> CheckResult:
        """Validate PO lookup result: must be FOUND, OPEN, and vendor_id matches."""
        if result.get("status") == "ERROR":
            return CheckResult(
                check_name="po_lookup",
                passed=False,
                message=f"PO lookup error: {result.get('message', 'Unknown error')}"
            )

        if result.get("status") != "FOUND":
            return CheckResult(
                check_name="po_lookup",
                passed=False,
                message=f"PO not found in purchase orders"
            )

        po_status = result.get("status_po", "")
        if po_status != "OPEN":
            return CheckResult(
                check_name="po_lookup",
                passed=False,
                message=f"PO status is '{po_status}', expected 'OPEN'"
            )

        po_vendor_id = result.get("vendor_id")
        if po_vendor_id != expected_vendor_id:
            return CheckResult(
                check_name="po_lookup",
                passed=False,
                message=f"PO vendor_id ({po_vendor_id}) does not match invoice vendor_id ({expected_vendor_id})"
            )

        return CheckResult(
            check_name="po_lookup",
            passed=True,
            message=f"PO '{result.get('po_number')}' found, OPEN, and vendor matches"
        )

    def _check_amount_variance(self, result: dict) -> CheckResult:
        """Validate amount variance result: must be within tolerance."""
        if result.get("status") == "ERROR":
            return CheckResult(
                check_name="amount_variance",
                passed=False,
                message=f"Amount variance error: {result.get('message', 'Unknown error')}"
            )

        within_tolerance = result.get("within_tolerance", False)
        variance_percent = result.get("variance_percent", 0)

        if not within_tolerance:
            return CheckResult(
                check_name="amount_variance",
                passed=False,
                message=f"Invoice amount exceeds PO tolerance ({variance_percent}% variance)"
            )

        return CheckResult(
            check_name="amount_variance",
            passed=True,
            message=f"Amount within tolerance ({variance_percent}% variance)"
        )

    def _check_duplicate(self, result: dict) -> CheckResult:
        """Validate duplicate check result: is_duplicate must be False."""
        if result.get("status") == "ERROR":
            return CheckResult(
                check_name="duplicate_check",
                passed=False,
                message=f"Duplicate check error: {result.get('message', 'Unknown error')}"
            )

        is_duplicate = result.get("is_duplicate", False)

        if is_duplicate:
            match_type = result.get("match_type", "unknown")
            existing_id = result.get("existing_invoice_id", "unknown")
            return CheckResult(
                check_name="duplicate_check",
                passed=False,
                message=f"Duplicate detected (match_type: {match_type}, existing_invoice_id: {existing_id})"
            )

        return CheckResult(
            check_name="duplicate_check",
            passed=True,
            message="No duplicate invoice found"
        )

    def _check_gl_code(self, result: dict) -> CheckResult:
        """Validate GL code lookup result: must be FOUND and is_active."""
        if result.get("status") == "ERROR":
            return CheckResult(
                check_name="gl_code_lookup",
                passed=False,
                message=f"GL code lookup error: {result.get('message', 'Unknown error')}"
            )

        if result.get("status") != "FOUND":
            return CheckResult(
                check_name="gl_code_lookup",
                passed=False,
                message=f"GL code not found in chart of accounts"
            )

        is_active = result.get("is_active", 0)
        if not is_active:
            return CheckResult(
                check_name="gl_code_lookup",
                passed=False,
                message=f"GL code '{result.get('gl_code')}' is inactive"
            )

        return CheckResult(
            check_name="gl_code_lookup",
            passed=True,
            message=f"GL code '{result.get('gl_code')}' found and active"
        )

    def _check_budget(self, result: dict) -> CheckResult:
        """Validate budget check result: must have sufficient budget."""
        if result.get("status") == "ERROR":
            return CheckResult(
                check_name="budget_check",
                passed=False,
                message=f"Budget check error: {result.get('message', 'Unknown error')}"
            )

        if result.get("status") == "NOT_FOUND":
            return CheckResult(
                check_name="budget_check",
                passed=False,
                message=f"Cost center not found"
            )

        has_budget = result.get("has_budget", False)

        if not has_budget:
            shortfall = result.get("shortfall", 0)
            return CheckResult(
                check_name="budget_check",
                passed=False,
                message=f"Insufficient budget (shortfall: {shortfall})"
            )

        return CheckResult(
            check_name="budget_check",
            passed=True,
            message=f"Budget available (remaining: {result.get('available', 0)})"
        )

    def _determine_outcome(self, invoice_id: int, checks: list[CheckResult]) -> ValidationResult:
        """Determine overall validation outcome from all check results.

        All checks pass → VALIDATED with AUTO_APPROVE recommendation.
        Any check fails → FLAGGED with ROUTE_TO_HUMAN_REVIEW recommendation.
        """
        failed_checks = [c for c in checks if not c.passed]

        if not failed_checks:
            return ValidationResult(
                invoice_id=invoice_id,
                overall_status="VALIDATED",
                checks=checks,
                flags=[],
                recommendation="AUTO_APPROVE"
            )
        else:
            return ValidationResult(
                invoice_id=invoice_id,
                overall_status="FLAGGED",
                checks=checks,
                flags=[c.message for c in failed_checks],
                recommendation="ROUTE_TO_HUMAN_REVIEW"
            )

    def _build_flagged_result(self, invoice_id: int, checks: list[CheckResult]) -> ValidationResult:
        """Build a FLAGGED result when a check fails or errors occur (early exit).

        Used when error handling triggers early termination of the validation sequence.
        """
        failed_checks = [c for c in checks if not c.passed]
        return ValidationResult(
            invoice_id=invoice_id,
            overall_status="FLAGGED",
            checks=checks,
            flags=[c.message for c in failed_checks],
            recommendation="ROUTE_TO_HUMAN_REVIEW"
        )
