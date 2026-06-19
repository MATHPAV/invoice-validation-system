"""
End-to-End Integration Tests for the Agent 1 → MCP → Agent 2 Pipeline.

Verifies the full flow:
1. Seed an invoice via create_invoice + store_extracted_invoice (Agent 1 path)
2. Retrieve it via get_pending_invoices (Agent 2 path)
3. Validate it with InvoiceValidator
4. Update status via update_validation_result
5. Full pipeline: VALID invoice → VALIDATED
6. Full pipeline: FAILING invoice → FLAGGED

Run with:
    python -m pytest tests/test_e2e_pipeline.py -v
"""

import unittest
import json
import os
import sys
import asyncio
import sqlite3
import tempfile
from unittest.mock import patch

# --- Path Setup ---
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "shared"))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "Agent 2"))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "Database"))

# Import MCP server tool functions (direct call for seeding)
from mock_erp_mcp_server import (
    create_invoice,
    store_extracted_invoice,
    get_pending_invoices,
    update_validation_result,
)

# Import Agent 2 validator and models
from validator import InvoiceValidator
from models import ValidationResult, CheckResult

# Import shared MCP client
from shared.mcp_client import MCPClient, MCPClientError

# --- Constants ---
DATABASE_DIR = os.path.join(PROJECT_ROOT, "Database")
MCP_SERVER_PATH = os.path.join(DATABASE_DIR, "mock_erp_mcp_server.py")
SCHEMA_PATH = os.path.join(DATABASE_DIR, "mock_erp_schema.sql")


# --- Helpers ---

def _run_async(coro):
    """Run an async coroutine in a fresh event loop."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _create_test_db():
    """Create a temporary test database with schema and seed data.

    Seeds:
    - Vendor: ABC Supplies Inc. (vendor_id=1, APPROVED)
    - PO: PO-0001 (OPEN, vendor_id=1, po_amount=5000, cost_center_id=1, gl_code=4100)
    - Cost Center: CC001 (budget=500000, spent=150000)
    - GL Code: 4100 (active)
    """
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_path = tmp.name

    conn = sqlite3.connect(db_path)

    # Load schema
    with open(SCHEMA_PATH, "r") as f:
        conn.executescript(f.read())

    # Seed test data
    conn.execute(
        "INSERT INTO vendors (vendor_id, vendor_code, vendor_name, payment_terms, status, country, gst_registration_number) "
        "VALUES (1, '600001', 'ABC Supplies Inc.', 'NET_30', 'APPROVED', 'India', '18AABCU9603R1Z0')"
    )
    conn.execute(
        "INSERT INTO cost_centers (cost_center_id, cost_center_code, cost_center_name, manager_name, budget, spent, fiscal_year, is_active) "
        "VALUES (1, 'CC001', 'Finance Department', 'John Smith', 500000, 150000, 2026, 1)"
    )
    conn.execute(
        "INSERT INTO gl_codes (gl_code, gl_description, account_type, is_active) "
        "VALUES ('4100', 'Office Supplies Expense', 'EXPENSE', 1)"
    )
    conn.execute(
        "INSERT INTO purchase_orders (po_id, po_number, vendor_id, po_date, po_amount, status, approval_status, cost_center_id, gl_code) "
        "VALUES (1, 'PO-0001', 1, '2026-05-01', 5000, 'OPEN', 'APPROVED', 1, '4100')"
    )
    conn.commit()
    conn.close()
    return db_path


# =============================================================================
# End-to-End Integration Test Class
# =============================================================================

class TestE2EPipeline(unittest.TestCase):
    """End-to-end integration tests for Agent 1 → MCP → Agent 2 pipeline."""

    def setUp(self):
        """Create a fresh temporary test database for each test."""
        self.test_db = _create_test_db()
        self.patcher = patch("mock_erp_mcp_server.DB_PATH", self.test_db)
        self.patcher.start()
        # Build env dict for subprocess-based MCPClient
        # Include all current env vars plus our custom DB path override
        self._mcp_env = {**os.environ, "MOCK_ERP_DB_PATH": self.test_db}

    def tearDown(self):
        """Clean up temporary test database."""
        self.patcher.stop()
        os.unlink(self.test_db)

    # -------------------------------------------------------------------------
    # 7.1 Seed an invoice via create_invoice and store_extracted_invoice
    # -------------------------------------------------------------------------
    def test_seed_invoice_via_mcp_tools(self):
        """7.1: Seed an invoice via create_invoice + store_extracted_invoice MCP tools."""
        # Step 1: Create invoice (Agent 1 path)
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-E2E-001",
            invoice_date="2026-06-15",
            invoice_amount=5100.0,
            currency="INR",
            po_number="PO-0001",
            file_name="e2e_test.pdf",
            file_path="/uploads/e2e_test.pdf",
        ))
        self.assertEqual(result["status"], "CREATED")
        invoice_id = result["invoice_id"]
        self.assertIsInstance(invoice_id, int)
        self.assertGreater(invoice_id, 0)

        # Step 2: Store extracted invoice data
        extracted_json = json.dumps({
            "vendor_name": "ABC Supplies Inc.",
            "invoice_number": "INV-E2E-001",
            "invoice_date": "2026-06-15",
            "invoice_amount": 5100.0,
            "po_number": "PO-0001",
        })
        result2 = json.loads(store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        ))
        self.assertEqual(result2["status"], "CREATED")
        self.assertIn("id", result2)
        self.assertGreater(result2["id"], 0)

        # Verify DB state
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, extraction_status FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row["status"], "EXTRACTED")
        self.assertEqual(row["extraction_status"], "SUCCESS")

    # -------------------------------------------------------------------------
    # 7.2 Verify seeded invoice appears in get_pending_invoices
    # -------------------------------------------------------------------------
    def test_seeded_invoice_appears_in_pending(self):
        """7.2: Seeded invoice appears in get_pending_invoices results."""
        # Seed
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-E2E-002",
            invoice_date="2026-06-15",
            invoice_amount=5100.0,
            currency="INR",
            po_number="PO-0001",
            file_name="e2e_pending.pdf",
            file_path="/uploads/e2e_pending.pdf",
        ))
        invoice_id = result["invoice_id"]

        extracted_json = json.dumps({
            "vendor_name": "ABC Supplies Inc.",
            "invoice_number": "INV-E2E-002",
            "invoice_date": "2026-06-15",
            "invoice_amount": 5100.0,
            "po_number": "PO-0001",
        })
        store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        )

        # Verify it appears in pending
        pending_result = json.loads(get_pending_invoices())
        self.assertEqual(pending_result["status"], "OK")
        self.assertGreaterEqual(pending_result["count"], 1)

        # Find our specific invoice
        invoice_ids = [inv["invoice_id"] for inv in pending_result["invoices"]]
        self.assertIn(invoice_id, invoice_ids)

        # Verify extracted_json is included
        our_invoice = next(inv for inv in pending_result["invoices"] if inv["invoice_id"] == invoice_id)
        self.assertEqual(our_invoice["extracted_json"], extracted_json)
        self.assertEqual(our_invoice["overall_confidence"], 0.95)

    # -------------------------------------------------------------------------
    # 7.3 Run Agent 2 validation and verify per-check results
    # -------------------------------------------------------------------------
    def test_agent2_validation_per_check_results(self):
        """7.3: Run Agent 2 validation against seeded invoice and verify per-check results."""
        _run_async(self._async_test_validation_per_check())

    async def _async_test_validation_per_check(self):
        """Async helper: validate a seeded invoice and verify check details."""
        # Seed invoice with valid data
        # Use a different invoice_number AND invoice_date in DB vs extracted_json
        # to avoid the duplicate check finding the invoice itself (self-match).
        # The duplicate check matches on (vendor_id, invoice_number) OR
        # (vendor_id, invoice_amount, invoice_date), so we vary both.
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-DB-003",
            invoice_date="2026-06-01",
            invoice_amount=5100.0,
            currency="INR",
            po_number="PO-0001",
            file_name="e2e_checks.pdf",
            file_path="/uploads/e2e_checks.pdf",
        ))
        invoice_id = result["invoice_id"]

        extracted_json = json.dumps({
            "vendor_name": "ABC Supplies Inc.",
            "invoice_number": "INV-E2E-003",
            "invoice_date": "2026-06-15",
            "invoice_amount": 5100.0,
            "po_number": "PO-0001",
        })
        store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        )

        # Connect MCPClient with validator role
        async with MCPClient(MCP_SERVER_PATH, agent_role="validator", env=self._mcp_env) as client:
            validator = InvoiceValidator(client)

            # Build invoice dict as get_pending_invoices would return
            invoice_data = {
                "invoice_id": invoice_id,
                "vendor_id": 1,
                "invoice_number": "INV-E2E-003",
                "invoice_date": "2026-06-15",
                "invoice_amount": 5100.0,
                "po_number": "PO-0001",
                "extracted_json": extracted_json,
                "overall_confidence": 0.95,
            }

            validation_result = await validator.validate_invoice(invoice_data)

        # Verify it's a ValidationResult
        self.assertIsInstance(validation_result, ValidationResult)
        self.assertEqual(validation_result.invoice_id, invoice_id)

        # Should have 6 checks (all pass for valid data within 5% tolerance)
        self.assertEqual(len(validation_result.checks), 6)

        # Verify each check name
        check_names = [c.check_name for c in validation_result.checks]
        self.assertIn("vendor_lookup", check_names)
        self.assertIn("po_lookup", check_names)
        self.assertIn("amount_variance", check_names)
        self.assertIn("duplicate_check", check_names)
        self.assertIn("gl_code_lookup", check_names)
        self.assertIn("budget_check", check_names)

        # Verify all checks passed (5100 vs 5000 = 2% variance, within tolerance)
        for check in validation_result.checks:
            self.assertTrue(check.passed, f"Check '{check.check_name}' should pass: {check.message}")

    # -------------------------------------------------------------------------
    # 7.4 Verify update_validation_result updates status and removes from pending
    # -------------------------------------------------------------------------
    def test_update_validation_removes_from_pending(self):
        """7.4: update_validation_result updates invoice status and removes from pending."""
        # Seed
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-E2E-004",
            invoice_date="2026-06-15",
            invoice_amount=5100.0,
            currency="INR",
            po_number="PO-0001",
            file_name="e2e_update.pdf",
            file_path="/uploads/e2e_update.pdf",
        ))
        invoice_id = result["invoice_id"]

        extracted_json = json.dumps({
            "vendor_name": "ABC Supplies Inc.",
            "invoice_number": "INV-E2E-004",
            "invoice_date": "2026-06-15",
            "invoice_amount": 5100.0,
            "po_number": "PO-0001",
        })
        store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        )

        # Verify appears in pending
        pending = json.loads(get_pending_invoices())
        invoice_ids = [inv["invoice_id"] for inv in pending["invoices"]]
        self.assertIn(invoice_id, invoice_ids)

        # Update validation result to VALIDATED
        update_result = json.loads(update_validation_result(
            invoice_id=invoice_id,
            status="VALIDATED",
            validation_flags="[]",
        ))
        self.assertEqual(update_result["status"], "UPDATED")
        self.assertEqual(update_result["invoice_id"], invoice_id)

        # Verify no longer in pending
        pending_after = json.loads(get_pending_invoices())
        invoice_ids_after = [inv["invoice_id"] for inv in pending_after["invoices"]]
        self.assertNotIn(invoice_id, invoice_ids_after)

        # Verify DB status is VALIDATED
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, validated_at FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row["status"], "VALIDATED")
        self.assertIsNotNone(row["validated_at"])

    # -------------------------------------------------------------------------
    # 7.5 Full pipeline: VALID invoice passes all checks → VALIDATED
    # -------------------------------------------------------------------------
    def test_full_pipeline_valid_invoice(self):
        """7.5: Full pipeline with valid invoice → VALIDATED."""
        _run_async(self._async_test_full_pipeline_valid())

    async def _async_test_full_pipeline_valid(self):
        """Async helper: complete pipeline for a VALID invoice."""
        # Step 1: Agent 1 creates invoice
        # Use a different invoice_number AND invoice_date in DB vs extracted_json
        # to avoid the duplicate check finding the invoice itself (self-match).
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-DB-VALID-001",
            invoice_date="2026-06-01",
            invoice_amount=5100.0,
            currency="INR",
            po_number="PO-0001",
            file_name="e2e_valid.pdf",
            file_path="/uploads/e2e_valid.pdf",
        ))
        self.assertEqual(result["status"], "CREATED")
        invoice_id = result["invoice_id"]

        # Step 2: Agent 1 stores extraction
        extracted_json = json.dumps({
            "vendor_name": "ABC Supplies Inc.",
            "invoice_number": "INV-E2E-VALID-001",
            "invoice_date": "2026-06-15",
            "invoice_amount": 5100.0,
            "po_number": "PO-0001",
        })
        store_result = json.loads(store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        ))
        self.assertEqual(store_result["status"], "CREATED")

        # Step 3: Agent 2 connects and validates
        async with MCPClient(MCP_SERVER_PATH, agent_role="validator", env=self._mcp_env) as client:
            validator = InvoiceValidator(client)

            # Fetch pending invoices (as Agent 2 would)
            pending = await client.call_tool("get_pending_invoices", {})
            self.assertEqual(pending["status"], "OK")
            self.assertGreaterEqual(pending["count"], 1)

            # Find our invoice
            our_invoice = next(
                inv for inv in pending["invoices"]
                if inv["invoice_id"] == invoice_id
            )

            # Validate the invoice
            validation_result = await validator.validate_invoice(our_invoice)

            # Verify VALIDATED outcome
            self.assertEqual(validation_result.overall_status, "VALIDATED")
            self.assertEqual(validation_result.invoice_id, invoice_id)
            self.assertEqual(len(validation_result.checks), 6)
            self.assertEqual(len(validation_result.flags), 0)
            self.assertEqual(validation_result.recommendation, "AUTO_APPROVE")

            # All 6 checks should pass
            for check in validation_result.checks:
                self.assertTrue(check.passed, f"Check '{check.check_name}' failed: {check.message}")

            # Step 4: Agent 2 updates result via MCP
            flags_json = json.dumps([])
            update_resp = await client.call_tool("update_validation_result", {
                "invoice_id": invoice_id,
                "status": "VALIDATED",
                "validation_flags": flags_json,
            })
            self.assertEqual(update_resp["status"], "UPDATED")

        # Step 5: Verify final DB state
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, validation_flags, validated_at FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row["status"], "VALIDATED")
        self.assertEqual(row["validation_flags"], "[]")
        self.assertIsNotNone(row["validated_at"])

        # Verify no longer pending
        pending_after = json.loads(get_pending_invoices())
        invoice_ids = [inv["invoice_id"] for inv in pending_after["invoices"]]
        self.assertNotIn(invoice_id, invoice_ids)

    # -------------------------------------------------------------------------
    # 7.6 Full pipeline: FAILING invoice → FLAGGED with correct flags
    # -------------------------------------------------------------------------
    def test_full_pipeline_failing_invoice(self):
        """7.6: Full pipeline with failing invoice → FLAGGED with correct flags."""
        _run_async(self._async_test_full_pipeline_failing())

    async def _async_test_full_pipeline_failing(self):
        """Async helper: complete pipeline for a FAILING invoice.

        Fails because:
        - Amount 10000 vs PO amount 5000 = 100% variance (exceeds 5% tolerance)
        """
        # Step 1: Agent 1 creates invoice with excessive amount
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-E2E-FAIL-001",
            invoice_date="2026-06-15",
            invoice_amount=10000.0,  # 100% over PO amount of 5000
            currency="INR",
            po_number="PO-0001",
            file_name="e2e_fail.pdf",
            file_path="/uploads/e2e_fail.pdf",
        ))
        self.assertEqual(result["status"], "CREATED")
        invoice_id = result["invoice_id"]

        # Step 2: Agent 1 stores extraction
        extracted_json = json.dumps({
            "vendor_name": "ABC Supplies Inc.",
            "invoice_number": "INV-E2E-FAIL-001",
            "invoice_date": "2026-06-15",
            "invoice_amount": 10000.0,
            "po_number": "PO-0001",
        })
        store_result = json.loads(store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.90,
            total_fields_flagged=1,
        ))
        self.assertEqual(store_result["status"], "CREATED")

        # Step 3: Agent 2 connects and validates
        async with MCPClient(MCP_SERVER_PATH, agent_role="validator", env=self._mcp_env) as client:
            validator = InvoiceValidator(client)

            # Fetch pending
            pending = await client.call_tool("get_pending_invoices", {})
            our_invoice = next(
                inv for inv in pending["invoices"]
                if inv["invoice_id"] == invoice_id
            )

            # Validate the invoice
            validation_result = await validator.validate_invoice(our_invoice)

            # Verify FLAGGED outcome
            self.assertEqual(validation_result.overall_status, "FLAGGED")
            self.assertEqual(validation_result.invoice_id, invoice_id)
            self.assertEqual(validation_result.recommendation, "ROUTE_TO_HUMAN_REVIEW")

            # Flags should include amount_variance failure
            self.assertGreater(len(validation_result.flags), 0)
            variance_flags = [f for f in validation_result.flags if "variance" in f.lower() or "tolerance" in f.lower()]
            self.assertGreater(len(variance_flags), 0, "Expected amount variance flag in results")

            # The amount_variance check specifically should fail
            amount_check = next(
                (c for c in validation_result.checks if c.check_name == "amount_variance"),
                None
            )
            self.assertIsNotNone(amount_check)
            self.assertFalse(amount_check.passed)

            # Vendor and PO checks should still pass (first two checks)
            vendor_check = next(c for c in validation_result.checks if c.check_name == "vendor_lookup")
            po_check = next(c for c in validation_result.checks if c.check_name == "po_lookup")
            self.assertTrue(vendor_check.passed)
            self.assertTrue(po_check.passed)

            # Step 4: Agent 2 updates result via MCP
            flags_json = json.dumps([
                {"check": c.check_name, "message": c.message}
                for c in validation_result.checks if not c.passed
            ])
            update_resp = await client.call_tool("update_validation_result", {
                "invoice_id": invoice_id,
                "status": "FLAGGED",
                "validation_flags": flags_json,
            })
            self.assertEqual(update_resp["status"], "UPDATED")

        # Step 5: Verify final DB state
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, validation_flags, validated_at FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row["status"], "FLAGGED")
        self.assertIsNotNone(row["validated_at"])

        # Verify flags were stored
        stored_flags = json.loads(row["validation_flags"])
        self.assertIsInstance(stored_flags, list)
        self.assertGreater(len(stored_flags), 0)
        flag_checks = [f["check"] for f in stored_flags]
        self.assertIn("amount_variance", flag_checks)


# =============================================================================
# Entry point
# =============================================================================

if __name__ == "__main__":
    unittest.main()
