"""
Test suite for Mock ERP MCP Server.

Contains:
- Unit tests: Direct function calls against mock_erp.db
- Integration tests: Full MCP protocol over stdio transport

Run with:
    python test_mock_erp_mcp.py
    pytest test_mock_erp_mcp.py -v
"""

import unittest
import json
import os
import sys
import asyncio
import sqlite3
import tempfile
from unittest.mock import patch

# Ensure the Database directory is on the path and we work from the correct dir
TEST_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TEST_DIR)
os.chdir(TEST_DIR)

# Import tool functions directly from the MCP server module
from mock_erp_mcp_server import (
    lookup_vendor,
    lookup_po,
    lookup_gl_code,
    check_budget,
    check_duplicate,
    validate_amount_variance,
    create_invoice,
    store_extracted_invoice,
    get_pending_invoices,
    update_validation_result,
)


# =============================================================================
# Unit Tests - Direct function calls
# =============================================================================

class TestLookupVendor(unittest.TestCase):
    """Unit tests for the lookup_vendor tool."""

    def test_vendor_found(self):
        """Test lookup of existing vendor 'ABC Supplies Inc.'"""
        result = json.loads(lookup_vendor("ABC Supplies Inc."))
        self.assertEqual(result["status"], "FOUND")
        self.assertEqual(result["vendor_id"], 1)
        self.assertEqual(result["vendor_code"], "600001")
        self.assertEqual(result["status_vendor"], "APPROVED")

    def test_vendor_not_found(self):
        """Test lookup of non-existent vendor returns NOT_FOUND."""
        result = json.loads(lookup_vendor("Unknown Vendor"))
        self.assertEqual(result["status"], "NOT_FOUND")
        self.assertIn("message", result)


class TestLookupPO(unittest.TestCase):
    """Unit tests for the lookup_po tool."""

    def test_po_found(self):
        """Test lookup of existing PO 'PO-0001'."""
        result = json.loads(lookup_po("PO-0001"))
        self.assertEqual(result["status"], "FOUND")
        self.assertEqual(result["po_id"], 1)
        self.assertEqual(result["po_amount"], 5000)
        self.assertEqual(result["status_po"], "OPEN")

    def test_po_not_found(self):
        """Test lookup of non-existent PO returns NOT_FOUND."""
        result = json.loads(lookup_po("PO-9999"))
        self.assertEqual(result["status"], "NOT_FOUND")


class TestLookupGLCode(unittest.TestCase):
    """Unit tests for the lookup_gl_code tool."""

    def test_gl_code_found(self):
        """Test lookup of existing GL code '4100'."""
        result = json.loads(lookup_gl_code("4100"))
        self.assertEqual(result["status"], "FOUND")
        self.assertEqual(result["gl_description"], "Office Supplies Expense")
        self.assertEqual(result["is_active"], 1)

    def test_gl_code_not_found(self):
        """Test lookup of non-existent GL code returns NOT_FOUND."""
        result = json.loads(lookup_gl_code("9999"))
        self.assertEqual(result["status"], "NOT_FOUND")


class TestCheckBudget(unittest.TestCase):
    """Unit tests for the check_budget tool."""

    def test_budget_sufficient(self):
        """Test budget check with amount within available budget."""
        result = json.loads(check_budget(1, 10000))
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["available"], 350000)
        self.assertTrue(result["has_budget"])

    def test_budget_insufficient(self):
        """Test budget check with amount exceeding available budget."""
        result = json.loads(check_budget(1, 500000))
        self.assertEqual(result["status"], "OK")
        self.assertFalse(result["has_budget"])
        self.assertIn("shortfall", result)
        self.assertEqual(result["shortfall"], 500000 - 350000)

    def test_budget_not_found(self):
        """Test budget check for non-existent cost center."""
        result = json.loads(check_budget(99, 1000))
        self.assertEqual(result["status"], "NOT_FOUND")


class TestCheckDuplicate(unittest.TestCase):
    """Unit tests for the check_duplicate tool."""

    def test_no_duplicate(self):
        """Test duplicate check when no matching invoice exists."""
        result = json.loads(check_duplicate(1, "INV-99999", 5000, "2026-05-01"))
        self.assertEqual(result["status"], "OK")
        self.assertFalse(result["is_duplicate"])


class TestValidateAmountVariance(unittest.TestCase):
    """Unit tests for the validate_amount_variance tool."""

    def test_within_tolerance(self):
        """Test variance within 5% tolerance (4% variance)."""
        result = json.loads(validate_amount_variance(5000, 5200))
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["variance_percent"], 4.0)
        self.assertTrue(result["within_tolerance"])

    def test_outside_tolerance(self):
        """Test variance exceeding 5% tolerance (20% variance)."""
        result = json.loads(validate_amount_variance(5000, 6000))
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["variance_percent"], 20.0)
        self.assertFalse(result["within_tolerance"])

    def test_zero_po_amount(self):
        """Test division by zero when po_amount is 0."""
        result = json.loads(validate_amount_variance(0, 5000))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("message", result)


# =============================================================================
# Unit Tests - create_invoice
# =============================================================================

def _create_test_db():
    """Create a temporary test database with schema and minimal seed data."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_path = tmp.name

    conn = sqlite3.connect(db_path)
    # Load schema
    schema_path = os.path.join(TEST_DIR, "mock_erp_schema.sql")
    with open(schema_path, "r") as f:
        conn.executescript(f.read())

    # Seed minimal data: one vendor, one PO, one cost center, one GL code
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


class TestCreateInvoice(unittest.TestCase):
    """Unit tests for the create_invoice tool."""

    def setUp(self):
        """Create a fresh test database for each test."""
        self.test_db = _create_test_db()
        self.patcher = patch("mock_erp_mcp_server.DB_PATH", self.test_db)
        self.patcher.start()

    def tearDown(self):
        """Remove temporary test database."""
        self.patcher.stop()
        os.unlink(self.test_db)

    def test_create_invoice_success(self):
        """Valid params → returns CREATED with invoice_id."""
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-TEST-001",
            invoice_date="2026-06-01",
            invoice_amount=5000.0,
            currency="INR",
            po_number="PO-0001",
            file_name="test_invoice.pdf",
            file_path="/uploads/test_invoice.pdf",
        ))
        self.assertEqual(result["status"], "CREATED")
        self.assertIn("invoice_id", result)
        self.assertIsInstance(result["invoice_id"], int)
        self.assertGreater(result["invoice_id"], 0)

    def test_create_invoice_invalid_vendor_id(self):
        """vendor_id=0 → returns ERROR."""
        result = json.loads(create_invoice(
            vendor_id=0,
            invoice_number="INV-TEST-002",
            invoice_date="2026-06-01",
            invoice_amount=5000.0,
            currency="INR",
            po_number="PO-0001",
            file_name="test.pdf",
            file_path="/uploads/test.pdf",
        ))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("vendor_id", result["message"])

    def test_create_invoice_empty_invoice_number(self):
        """Empty invoice_number → returns ERROR."""
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="",
            invoice_date="2026-06-01",
            invoice_amount=5000.0,
            currency="INR",
            po_number="PO-0001",
            file_name="test.pdf",
            file_path="/uploads/test.pdf",
        ))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("invoice_number", result["message"])

    def test_create_invoice_invalid_amount(self):
        """invoice_amount=0 → returns ERROR."""
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-TEST-003",
            invoice_date="2026-06-01",
            invoice_amount=0,
            currency="INR",
            po_number="PO-0001",
            file_name="test.pdf",
            file_path="/uploads/test.pdf",
        ))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("invoice_amount", result["message"])

    def test_create_invoice_empty_po_number(self):
        """Empty po_number → returns ERROR."""
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-TEST-004",
            invoice_date="2026-06-01",
            invoice_amount=5000.0,
            currency="INR",
            po_number="",
            file_name="test.pdf",
            file_path="/uploads/test.pdf",
        ))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("po_number", result["message"])


# =============================================================================
# Unit Tests - store_extracted_invoice
# =============================================================================

class TestStoreExtractedInvoice(unittest.TestCase):
    """Unit tests for the store_extracted_invoice tool."""

    def setUp(self):
        """Create a fresh test database for each test."""
        self.test_db = _create_test_db()
        self.patcher = patch("mock_erp_mcp_server.DB_PATH", self.test_db)
        self.patcher.start()

    def tearDown(self):
        """Remove temporary test database."""
        self.patcher.stop()
        os.unlink(self.test_db)

    def _create_test_invoice(self):
        """Helper: create an invoice and return its ID."""
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number="INV-EXTRACT-001",
            invoice_date="2026-06-01",
            invoice_amount=5000.0,
            currency="INR",
            po_number="PO-0001",
            file_name="extract_test.pdf",
            file_path="/uploads/extract_test.pdf",
        ))
        return result["invoice_id"]

    def test_store_extracted_invoice_success(self):
        """Create an invoice first, then store extraction → returns CREATED with id, invoice status becomes EXTRACTED."""
        invoice_id = self._create_test_invoice()
        extracted_json = json.dumps({"vendor_name": "ABC Supplies Inc.", "total": 5000})

        result = json.loads(store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        ))
        self.assertEqual(result["status"], "CREATED")
        self.assertIn("id", result)
        self.assertIsInstance(result["id"], int)
        self.assertGreater(result["id"], 0)

        # Verify invoice status was updated
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, extraction_status FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row["status"], "EXTRACTED")
        self.assertEqual(row["extraction_status"], "SUCCESS")

    def test_store_extracted_invoice_nonexistent_invoice(self):
        """invoice_id=999999 → returns ERROR 'Invoice 999999 not found'."""
        extracted_json = json.dumps({"vendor_name": "Test", "total": 100})

        result = json.loads(store_extracted_invoice(
            invoice_id=999999,
            extracted_json=extracted_json,
            overall_confidence=0.80,
            total_fields_flagged=2,
        ))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("Invoice 999999 not found", result["message"])

    def test_store_extracted_invoice_updates_status(self):
        """Verify invoices.status = 'EXTRACTED' and extraction_status = 'SUCCESS' after storage."""
        invoice_id = self._create_test_invoice()

        # Verify initial status is RECEIVED
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, extraction_status FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        self.assertEqual(row["status"], "RECEIVED")
        self.assertIsNone(row["extraction_status"])
        conn.close()

        # Store extraction
        extracted_json = json.dumps({"vendor_name": "ABC Supplies Inc.", "total": 5000})
        store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.92,
            total_fields_flagged=1,
        )

        # Verify status updated
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, extraction_status FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row["status"], "EXTRACTED")
        self.assertEqual(row["extraction_status"], "SUCCESS")


# =============================================================================
# Unit Tests - get_pending_invoices
# =============================================================================

class TestGetPendingInvoices(unittest.TestCase):
    """Unit tests for the get_pending_invoices tool."""

    def setUp(self):
        """Create a fresh test database for each test."""
        self.test_db = _create_test_db()
        self.patcher = patch("mock_erp_mcp_server.DB_PATH", self.test_db)
        self.patcher.start()

    def tearDown(self):
        """Remove temporary test database."""
        self.patcher.stop()
        os.unlink(self.test_db)

    def _create_test_invoice(self, invoice_number="INV-PENDING-001"):
        """Helper: create an invoice and return its ID."""
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number=invoice_number,
            invoice_date="2026-06-01",
            invoice_amount=5000.0,
            currency="INR",
            po_number="PO-0001",
            file_name="pending_test.pdf",
            file_path="/uploads/pending_test.pdf",
        ))
        return result["invoice_id"]

    def test_get_pending_invoices_empty(self):
        """No invoices with status EXTRACTED → returns empty list with count 0."""
        result = json.loads(get_pending_invoices())
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["invoices"], [])
        self.assertEqual(result["count"], 0)

    def test_get_pending_invoices_returns_extracted(self):
        """Create invoice, store extraction → get_pending_invoices returns 1 invoice with extracted_json."""
        invoice_id = self._create_test_invoice()
        extracted_json = json.dumps({"vendor_name": "ABC Supplies Inc.", "total": 5000})

        store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        )

        result = json.loads(get_pending_invoices())
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["count"], 1)
        self.assertEqual(len(result["invoices"]), 1)

        invoice = result["invoices"][0]
        self.assertEqual(invoice["invoice_id"], invoice_id)
        self.assertEqual(invoice["extracted_json"], extracted_json)
        self.assertEqual(invoice["overall_confidence"], 0.95)

    def test_get_pending_invoices_excludes_validated(self):
        """Create invoice, store extraction, then validate → get_pending_invoices returns empty."""
        invoice_id = self._create_test_invoice()
        extracted_json = json.dumps({"vendor_name": "ABC Supplies Inc.", "total": 5000})

        store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        )

        # Mark invoice as VALIDATED
        update_validation_result(
            invoice_id=invoice_id,
            status="VALIDATED",
            validation_flags="[]",
        )

        result = json.loads(get_pending_invoices())
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["invoices"], [])
        self.assertEqual(result["count"], 0)


# =============================================================================
# Unit Tests - update_validation_result
# =============================================================================

class TestUpdateValidationResult(unittest.TestCase):
    """Unit tests for the update_validation_result tool."""

    def setUp(self):
        """Create a fresh test database for each test."""
        self.test_db = _create_test_db()
        self.patcher = patch("mock_erp_mcp_server.DB_PATH", self.test_db)
        self.patcher.start()

    def tearDown(self):
        """Remove temporary test database."""
        self.patcher.stop()
        os.unlink(self.test_db)

    def _create_extracted_invoice(self, invoice_number="INV-VAL-001"):
        """Helper: create an invoice, store extraction, and return the invoice_id."""
        result = json.loads(create_invoice(
            vendor_id=1,
            invoice_number=invoice_number,
            invoice_date="2026-06-01",
            invoice_amount=5000.0,
            currency="INR",
            po_number="PO-0001",
            file_name="val_test.pdf",
            file_path="/uploads/val_test.pdf",
        ))
        invoice_id = result["invoice_id"]
        extracted_json = json.dumps({"vendor_name": "ABC Supplies Inc.", "total": 5000})
        store_extracted_invoice(
            invoice_id=invoice_id,
            extracted_json=extracted_json,
            overall_confidence=0.95,
            total_fields_flagged=0,
        )
        return invoice_id

    def test_update_validation_result_success(self):
        """status=VALIDATED → returns UPDATED with invoice_id."""
        invoice_id = self._create_extracted_invoice()

        result = json.loads(update_validation_result(
            invoice_id=invoice_id,
            status="VALIDATED",
            validation_flags="[]",
        ))
        self.assertEqual(result["status"], "UPDATED")
        self.assertEqual(result["invoice_id"], invoice_id)

    def test_update_validation_result_flagged(self):
        """status=FLAGGED → returns UPDATED with invoice_id."""
        invoice_id = self._create_extracted_invoice("INV-VAL-002")

        flags = json.dumps([{"check": "amount_variance", "message": "Exceeds 5% tolerance"}])
        result = json.loads(update_validation_result(
            invoice_id=invoice_id,
            status="FLAGGED",
            validation_flags=flags,
        ))
        self.assertEqual(result["status"], "UPDATED")
        self.assertEqual(result["invoice_id"], invoice_id)

    def test_update_validation_result_invalid_status(self):
        """status=INVALID → returns ERROR with appropriate message."""
        invoice_id = self._create_extracted_invoice("INV-VAL-003")

        result = json.loads(update_validation_result(
            invoice_id=invoice_id,
            status="INVALID",
            validation_flags="[]",
        ))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("Invalid status. Must be VALIDATED or FLAGGED", result["message"])

    def test_update_validation_result_nonexistent_invoice(self):
        """invoice_id=999999 → returns ERROR 'Invoice 999999 not found'."""
        result = json.loads(update_validation_result(
            invoice_id=999999,
            status="VALIDATED",
            validation_flags="[]",
        ))
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("Invoice 999999 not found", result["message"])

    def test_update_validation_result_stores_flags(self):
        """Verify validation_flags is stored in DB after update."""
        invoice_id = self._create_extracted_invoice("INV-VAL-004")
        flags = json.dumps([{"check": "duplicate", "message": "Possible duplicate found"}])

        update_validation_result(
            invoice_id=invoice_id,
            status="FLAGGED",
            validation_flags=flags,
        )

        # Verify in database
        conn = sqlite3.connect(self.test_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, validation_flags FROM invoices WHERE invoice_id = ?",
            (invoice_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row["status"], "FLAGGED")
        self.assertEqual(row["validation_flags"], flags)


# =============================================================================
# Integration Tests - MCP protocol over stdio
# =============================================================================

def _run_async(coro):
    """Run an async coroutine in a fresh event loop (avoids pytest-anyio conflicts)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestMCPIntegration(unittest.TestCase):
    """Integration tests using the MCP client library over stdio transport."""

    def test_mcp_tool_invocation(self):
        """Test invoking a tool via MCP protocol over stdio."""
        _run_async(self._run_mcp_tool_test())

    def test_mcp_multiple_sequential_requests(self):
        """Test that the server handles multiple sequential requests without crashing."""
        _run_async(self._run_mcp_sequential_test())

    async def _run_mcp_tool_test(self):
        """Start MCP server as subprocess and invoke lookup_vendor tool."""
        from mcp import ClientSession
        from mcp.client.stdio import stdio_client, StdioServerParameters

        server_params = StdioServerParameters(
            command="python",
            args=["mock_erp_mcp_server.py"],
            cwd=TEST_DIR,
        )

        async with stdio_client(server_params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                # List available tools
                tools_result = await session.list_tools()
                tool_names = [t.name for t in tools_result.tools]
                self.assertIn("lookup_vendor", tool_names)
                self.assertIn("lookup_po", tool_names)
                self.assertIn("check_budget", tool_names)

                # Invoke lookup_vendor
                result = await session.call_tool(
                    "lookup_vendor",
                    arguments={"vendor_name": "ABC Supplies Inc."},
                )
                # MCP returns content list; parse first text block
                response_text = result.content[0].text
                data = json.loads(response_text)
                self.assertEqual(data["status"], "FOUND")
                self.assertEqual(data["vendor_id"], 1)
                self.assertEqual(data["vendor_code"], "600001")

    async def _run_mcp_sequential_test(self):
        """Send multiple tool calls sequentially and verify all succeed."""
        from mcp import ClientSession
        from mcp.client.stdio import stdio_client, StdioServerParameters

        server_params = StdioServerParameters(
            command="python",
            args=["mock_erp_mcp_server.py"],
            cwd=TEST_DIR,
        )

        async with stdio_client(server_params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                # Request 1: lookup_vendor
                r1 = await session.call_tool(
                    "lookup_vendor",
                    arguments={"vendor_name": "ABC Supplies Inc."},
                )
                data1 = json.loads(r1.content[0].text)
                self.assertEqual(data1["status"], "FOUND")

                # Request 2: lookup_po
                r2 = await session.call_tool(
                    "lookup_po",
                    arguments={"po_number": "PO-0001"},
                )
                data2 = json.loads(r2.content[0].text)
                self.assertEqual(data2["status"], "FOUND")
                self.assertEqual(data2["po_id"], 1)

                # Request 3: validate_amount_variance
                r3 = await session.call_tool(
                    "validate_amount_variance",
                    arguments={"po_amount": 5000, "invoice_amount": 5200},
                )
                data3 = json.loads(r3.content[0].text)
                self.assertEqual(data3["status"], "OK")
                self.assertTrue(data3["within_tolerance"])

                # Request 4: check_budget
                r4 = await session.call_tool(
                    "check_budget",
                    arguments={"cost_center_id": 1, "amount": 10000},
                )
                data4 = json.loads(r4.content[0].text)
                self.assertEqual(data4["status"], "OK")
                self.assertTrue(data4["has_budget"])


# =============================================================================
# Entry point for running with `python test_mock_erp_mcp.py`
# =============================================================================

if __name__ == "__main__":
    unittest.main()
