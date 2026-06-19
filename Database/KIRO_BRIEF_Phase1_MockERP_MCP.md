# KIRO BRIEF: Phase 1 - Mock ERP SQLite + MCP Server

**Goal:** Create a separate mock ERP system that Agent 2 will query through MCP tools

**Deliverable:** SQLite database + working MCP server with 6 lookup tools

---

## Part A: SQLite Database Setup

### Task 1: Create and populate SQLite database

**File:** `mock_erp.db` (new SQLite database)

**Steps:**
1. Use the schema from `/mnt/project/mock_erp_schema.sql`
2. Load test data from `/mnt/project/mock_erp_test_data.sql`
3. Verify all 10 tables exist with data:
   - vendors (5 records)
   - purchase_orders (25 records)
   - invoices (empty initially - for duplicates)
   - po_line_items (optional for POC)
   - gl_codes (8 records)
   - cost_centers (5 records)
   - payment_terms (5 records)
   - validation_rules (6 records)
   - extracted_invoices (will be populated by Agent 1)
   - invoice_line_items (optional for POC)

**Success Criteria:**
- `mock_erp.db` file exists in project root
- All tables created with data
- Can query: `SELECT COUNT(*) FROM vendors` → returns 5
- Can query: `SELECT COUNT(*) FROM purchase_orders` → returns 25

---

## Part B: MCP Server Implementation

### Task 2: Create MCP server that wraps SQLite lookups

**File:** `mock_erp_mcp_server.py` (new file)

**Framework:** Use Claude's Python MCP library (reference: https://github.com/anthropics/python-sdk)

**Structure:**
```python
# mock_erp_mcp_server.py

from mcp.server import Server
from mcp.types import Tool
import sqlite3
import json

app = Server("mock-erp-server")

# Connect to mock_erp.db
DB_PATH = "./mock_erp.db"

@app.tool()
def lookup_vendor(vendor_name: str) -> dict:
    """
    Search for vendor by name in vendor master.
    Returns vendor details if found.
    """
    # Query mock_erp.db
    # SELECT * FROM vendors WHERE LOWER(vendor_name) LIKE LOWER(vendor_name)
    # Return: {vendor_id, vendor_code, vendor_name, payment_terms, status, gst_number}
    # If not found: {status: "NOT_FOUND", message: "Vendor not in system"}

@app.tool()
def lookup_po(po_number: str) -> dict:
    """
    Search for PO by number.
    Returns PO details including vendor, amount, and status.
    """
    # Query: SELECT * FROM purchase_orders WHERE po_number = po_number
    # Return: {po_id, po_number, vendor_id, vendor_name, po_amount, status, gl_code, cost_center_id}
    # If not found: {status: "NOT_FOUND", message: "PO not in system"}

@app.tool()
def lookup_gl_code(gl_code: str) -> dict:
    """
    Lookup GL code in chart of accounts.
    Returns GL details if found.
    """
    # Query: SELECT * FROM gl_codes WHERE gl_code = gl_code
    # Return: {gl_code, gl_description, account_type, is_active}
    # If not found: {status: "NOT_FOUND", message: "GL code not in system"}

@app.tool()
def check_budget(cost_center_id: int, amount: float) -> dict:
    """
    Check if cost center has budget for this amount.
    Returns budget status and available amount.
    """
    # Query: SELECT budget, spent FROM cost_centers WHERE cost_center_id = cost_center_id
    # Calculate: available = budget - spent
    # Return: {cost_center_id, budget, spent, available, has_budget: boolean}
    # If insufficient: {has_budget: false, shortfall: amount - available}

@app.tool()
def check_duplicate(vendor_id: int, invoice_amount: float, invoice_date: str) -> dict:
    """
    Check if similar invoice already exists (duplicate detection).
    Searches for same vendor + amount + date.
    """
    # Query: SELECT * FROM invoices 
    #        WHERE vendor_id = vendor_id 
    #          AND invoice_amount = invoice_amount 
    #          AND invoice_date = invoice_date 
    #          AND status != 'REJECTED'
    # Return: {is_duplicate: boolean, existing_invoice_id, existing_invoice_date, existing_po}
    # If found: Show details of potential duplicate
    # If not found: {is_duplicate: false}

@app.tool()
def validate_amount_variance(po_amount: float, invoice_amount: float) -> dict:
    """
    Check if invoice amount matches PO amount within tolerance (5%).
    """
    # Calculate: variance_percent = ABS((invoice_amount - po_amount) / po_amount) * 100
    # Tolerance: 5%
    # Return: {variance_percent, within_tolerance: boolean, message}
    # Example: {variance_percent: 4.0, within_tolerance: true, message: "Amount within 5% tolerance"}
```

**Requirements:**
- Install: `pip install mcp`
- Server must start without errors
- Each tool must handle errors gracefully (e.g., connection issues, missing data)
- Return consistent JSON format
- Log tool calls to console (for debugging)

**Success Criteria:**
- `mock_erp_mcp_server.py` runs without errors
- Server starts on port (default MCP port)
- Can test each tool manually via MCP client
- Returns proper JSON responses

---

## Part C: Testing

### Task 3: Create test script to verify MCP server

**File:** `test_mock_erp_mcp.py` (new file)

**Tests:**
```python
# Test 1: lookup_vendor() finds "ABC Supplies Inc."
# Expected: {vendor_id: 1, vendor_code: 'VEN001', status: 'APPROVED'}

# Test 2: lookup_vendor() fails on "Unknown Vendor"
# Expected: {status: 'NOT_FOUND', message: '...'}

# Test 3: lookup_po("PO-0001") finds PO
# Expected: {po_id: 1, po_number: 'PO-0001', po_amount: 5000, status: 'OPEN'}

# Test 4: lookup_gl_code("4100") finds GL code
# Expected: {gl_code: '4100', gl_description: 'Office Supplies Expense', is_active: 1}

# Test 5: check_budget(1, 10000) checks CC001 budget
# Expected: {available: 350000, has_budget: true} (budget 500K - spent 150K)

# Test 6: check_duplicate(1, 5000, "2026-05-01") 
# Expected: {is_duplicate: false} (no invoices in table yet)

# Test 7: validate_amount_variance(5000, 5200)
# Expected: {variance_percent: 4.0, within_tolerance: true}
```

**Success Criteria:**
- All 7 tests pass
- No errors in console
- JSON responses are valid and complete

---

## Acceptance Criteria (For Kiro)

✅ `mock_erp.db` file created with all tables + test data  
✅ `mock_erp_mcp_server.py` implements 6 tools  
✅ Server starts without errors  
✅ All 7 tests pass  
✅ No external dependencies beyond MCP + sqlite3  
✅ Code is commented and readable  

---

## Next Phase (Will be Phase 2)

Once this is complete, we will:
1. Define Agent 2 requirements
2. Agent 2 will call these MCP tools to validate extracted invoices
3. Agent 2 will output validation results + flags

---

## Files to Reference

- `/mnt/project/mock_erp_schema.sql` → Database schema
- `/mnt/project/mock_erp_test_data.sql` → Test data (5 suppliers, 25 POs)
- `/mnt/project/Agent2_Validation_Rules.md` → What Agent 2 will validate (FYI, not needed yet)

---

## Questions for Kiro

If you need clarification on:
- MCP implementation → Check: https://github.com/anthropics/python-sdk
- SQLite queries → Provide examples
- Tool signatures → I can provide detailed specs

Just ask!
