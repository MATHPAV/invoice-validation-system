# Phase 2 — Agent 2 Validation Requirements & Architecture

## Overview

Agent 2 is the **Validation Agent**. It reads extracted invoice data from the shared database (`mock_erp.db`) and validates each invoice against ERP master data using MCP tools. It follows CCA (Claude Certified Architect) best practices for agentic architecture, tool use, and safety.

---

## Architecture — Single DB, Single MCP Server, Two Agents

```
┌─────────────────┐                         ┌─────────────────┐
│   Agent 1       │                         │   Agent 2       │
│  (Extraction)   │                         │  (Validation)   │
│                 │                         │                 │
│  WRITE tools:   │                         │  READ tools:    │
│  • create_      │                         │  • get_pending_ │
│    invoice()    │                         │    invoices()   │
│  • store_       │                         │  • lookup_      │
│    extracted_   │                         │    vendor()     │
│    invoice()    │                         │  • lookup_po()  │
│                 │                         │  • lookup_      │
│                 │                         │    gl_code()    │
│                 │                         │  • check_       │
│                 │                         │    budget()     │
│                 │                         │  • check_       │
│                 │                         │    duplicate()  │
│                 │                         │  • validate_    │
│                 │                         │    amount_      │
│                 │                         │    variance()   │
│                 │                         │  • update_      │
│                 │                         │    validation_  │
│                 │                         │    result()     │
└────────┬────────┘                         └────────┬────────┘
         │ stdio                                     │ stdio
         ▼                                           ▼
┌──────────────────────────────────────────────────────────────┐
│              MCP Server (mock_erp_mcp_server.py)              │
│                                                              │
│  ALL database access goes through MCP tools                  │
│  No agent has direct DB connection                           │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
                    ┌──────────────┐
                    │  mock_erp.db │
                    │ (single DB)  │
                    └──────────────┘
```

---

## Data Flow: Agent 1 → DB → Agent 2

| Step | Actor | Action | MCP Tool |
|------|-------|--------|----------|
| 1 | Agent 1 | Extracts invoice data from PDF/image | (external — OCR/AI) |
| 2 | Agent 1 | Creates invoice record in DB | `create_invoice()` |
| 3 | Agent 1 | Stores extracted JSON in DB | `store_extracted_invoice()` |
| 4 | Agent 2 | Fetches unvalidated invoices | `get_pending_invoices()` |
| 5 | Agent 2 | Validates vendor exists & is approved | `lookup_vendor()` |
| 6 | Agent 2 | Validates PO exists, is open, correct vendor | `lookup_po()` |
| 7 | Agent 2 | Checks amount within 5% tolerance | `validate_amount_variance()` |
| 8 | Agent 2 | Checks for duplicate invoice | `check_duplicate()` |
| 9 | Agent 2 | Checks GL code is valid & active | `lookup_gl_code()` |
| 10 | Agent 2 | Checks cost center has budget | `check_budget()` |
| 11 | Agent 2 | Writes validation result back to DB | `update_validation_result()` |

---

## Agent 2 Requirements

### Requirement 1: Read Pending Invoices from DB

Agent 2 SHALL call `get_pending_invoices()` to retrieve all extracted invoices that have not yet been validated.

**Acceptance Criteria:**
- Returns invoices where `invoices.status = 'EXTRACTED'` and no validation result exists
- Returns the full `extracted_json` for each invoice
- Returns invoice_id, vendor info, PO number, amount, date

### Requirement 2: Validate Vendor

Agent 2 SHALL verify the extracted vendor name exists in the vendor master and is APPROVED.

**Validation Rules:**
- Call `lookup_vendor(vendor_name)` with the extracted vendor name
- PASS: status = "FOUND" AND status_vendor = "APPROVED"
- FAIL: status = "NOT_FOUND" OR status_vendor != "APPROVED"
- Flag: "Vendor not in system" or "Vendor not approved"

### Requirement 3: Validate Purchase Order

Agent 2 SHALL verify the extracted PO number exists, is OPEN, and belongs to the correct vendor.

**Validation Rules:**
- Call `lookup_po(po_number)` with the extracted PO number
- PASS: status = "FOUND" AND status_po = "OPEN" AND vendor_id matches
- FAIL: PO not found, PO closed/cancelled, or vendor mismatch
- Flag: "PO not in system", "PO not open", or "PO vendor mismatch"

### Requirement 4: Validate Amount Variance

Agent 2 SHALL verify the invoice amount is within 5% of the PO amount.

**Validation Rules:**
- Call `validate_amount_variance(po_amount, invoice_amount)`
- PASS: within_tolerance = true (variance ≤ 5%)
- FAIL: within_tolerance = false (variance > 5%)
- Flag: "Amount exceeds 5% tolerance (X% variance)"

### Requirement 5: Check for Duplicates

Agent 2 SHALL verify no existing invoice matches the same vendor + amount + date.

**Validation Rules:**
- Call `check_duplicate(vendor_id, invoice_amount, invoice_date)`
- PASS: is_duplicate = false
- FAIL: is_duplicate = true
- Flag: "Potential duplicate — existing invoice ID: X"

### Requirement 6: Validate GL Code

Agent 2 SHALL verify the GL code from the PO exists and is active.

**Validation Rules:**
- Call `lookup_gl_code(gl_code)` using the gl_code from the PO lookup result
- PASS: status = "FOUND" AND is_active = 1
- FAIL: GL code not found or inactive
- Flag: "GL code not in chart of accounts" or "GL code inactive"

### Requirement 7: Check Budget Availability

Agent 2 SHALL verify the cost center has sufficient budget for the invoice amount.

**Validation Rules:**
- Call `check_budget(cost_center_id, invoice_amount)` using cost_center_id from PO
- PASS: has_budget = true
- FAIL: has_budget = false
- Flag: "Insufficient budget — shortfall: ₹X"

### Requirement 8: Write Validation Result

Agent 2 SHALL write the validation outcome back to the database.

**Acceptance Criteria:**
- Call `update_validation_result(invoice_id, status, flags, details)`
- Update `invoices.status` to "VALIDATED" (all pass) or "FLAGGED" (any fail)
- Store individual check results (pass/fail + message for each rule)

### Requirement 9: GST Calculation Validation

Agent 2 SHALL verify GST is calculated correctly (18% standard rate).

**Validation Rules:**
- Extract subtotal and GST amount from extracted_json
- Calculate: expected_gst = subtotal × 0.18
- PASS: actual GST matches expected within ₹1 tolerance
- FAIL: GST mismatch
- Flag: "GST calculation incorrect — expected ₹X, got ₹Y"

### Requirement 10: Math Validation

Agent 2 SHALL verify line totals sum correctly.

**Validation Rules:**
- Sum of line_totals = subtotal
- subtotal + tax = total
- PASS: Math checks out
- FAIL: Arithmetic error detected
- Flag: "Line totals don't sum to subtotal" or "Subtotal + tax ≠ total"

---

## New MCP Tools Required

### Tools for Agent 1 (WRITE)

```python
@mcp.tool()
def create_invoice(vendor_id: int, invoice_number: str, invoice_date: str, 
                   invoice_amount: float, po_number: str) -> str:
    """
    Create a new invoice record in the invoices table.
    Called by Agent 1 after extracting invoice data.
    Returns the new invoice_id.
    """

@mcp.tool()
def store_extracted_invoice(invoice_id: int, extracted_json: str, 
                            overall_confidence: float, 
                            total_fields_flagged: int) -> str:
    """
    Store the full extracted JSON from Agent 1 into extracted_invoices table.
    Called after create_invoice() — invoice_id must exist.
    """
```

### Tools for Agent 2 (READ + one WRITE)

```python
@mcp.tool()
def get_pending_invoices() -> str:
    """
    Fetch all extracted invoices that haven't been validated yet.
    Returns list of invoices where status = 'EXTRACTED'.
    Agent 2 calls this to know what to validate.
    """

@mcp.tool()
def update_validation_result(invoice_id: int, status: str, 
                              validation_flags: str) -> str:
    """
    Write validation result back to DB.
    Called by Agent 2 after completing all validation checks.
    status: 'VALIDATED' (all pass) or 'FLAGGED' (any fail)
    validation_flags: JSON string with per-check results
    """
```

---

## CCA Best Practices — DB Connection Through MCP

### Principle 1: No Direct DB Access

Neither agent connects to `mock_erp.db` directly. All access goes through the MCP server. This provides:
- **Input validation** — parameterized queries prevent SQL injection
- **Access control** — each agent only gets tools appropriate to its role
- **Audit trail** — all tool calls logged to stderr
- **Single point of control** — change DB logic once, both agents benefit

### Principle 2: stop_reason Controls the Agent Loop

```python
# Agent 2 orchestrator loop
while True:
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        tools=agent2_tools,
        messages=messages
    )
    
    if response.stop_reason == "end_turn":
        break  # All invoices validated — done
    
    if response.stop_reason == "tool_use":
        # Execute MCP tool call
        tool_result = execute_mcp_tool(response.content)
        messages.append(tool_result)
        continue
    
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Increase max_tokens")
```

### Principle 3: PreToolUse Hook — Validate Before Execution

```python
def pre_tool_use(tool_name, tool_input, agent_role):
    """Block invalid tool calls before they reach MCP server."""
    
    # Agent 2 cannot call write tools meant for Agent 1
    if agent_role == "validator" and tool_name in ["create_invoice", "store_extracted_invoice"]:
        return {"blocked": True, "reason": "Validator has no write access to invoice creation"}
    
    # Agent 1 cannot call validation tools
    if agent_role == "extractor" and tool_name in ["get_pending_invoices", "update_validation_result"]:
        return {"blocked": True, "reason": "Extractor cannot trigger validation"}
    
    # Enforce: cannot update validation if invoice doesn't exist
    if tool_name == "update_validation_result":
        invoice_id = tool_input.get("invoice_id")
        if not invoice_exists(invoice_id):
            return {"blocked": True, "reason": f"Invoice {invoice_id} does not exist"}
    
    return {"blocked": False}
```

### Principle 4: PostToolUse Hook — Clean Output Before Claude Reads It

```python
def post_tool_use(tool_name, tool_result):
    """Normalize and validate tool results after MCP server responds."""
    
    result = json.loads(tool_result)
    
    # Ensure every response has a status field
    if "status" not in result:
        result["status"] = "ERROR"
        result["message"] = "Malformed response"
    
    # Flag anomalies for Agent 2 to notice
    if tool_name == "lookup_vendor" and result.get("status_vendor") == "BLOCKED":
        result["_alert"] = "BLOCKED vendor detected — requires human review"
    
    if tool_name == "check_budget" and result.get("available", 0) < 0:
        result["_alert"] = "Negative budget — data integrity issue"
    
    return json.dumps(result)
```

### Principle 5: Programmatic Enforcement — Code Guarantees Sequence

```python
def complete_validation(invoice_id, results):
    """Enforce: ALL checks must run before writing final result."""
    
    required_checks = ["vendor", "po", "amount", "duplicate", "gl_code", "budget"]
    
    for check in required_checks:
        if check not in results:
            raise Error(f"Cannot complete validation — '{check}' check not performed")
    
    # All checks done — now write result
    final_status = "VALIDATED" if all(r["pass"] for r in results.values()) else "FLAGGED"
    update_validation_result(invoice_id, final_status, json.dumps(results))
```

### Principle 6: Minimal Footprint — Scoped Permissions

| Agent | Allowed Tools | Rationale |
|-------|---------------|-----------|
| Agent 1 | `create_invoice`, `store_extracted_invoice` | Write-only for extraction output |
| Agent 2 | `get_pending_invoices`, `lookup_vendor`, `lookup_po`, `lookup_gl_code`, `check_budget`, `check_duplicate`, `validate_amount_variance`, `update_validation_result` | Read + validate + write result only |

No agent gets raw SQL access. No agent gets tools outside its role.

### Principle 7: Output Contract — Clean JSON from Every Tool

Every MCP tool returns one of these statuses:

| Status | Meaning | Used by |
|--------|---------|---------|
| `FOUND` | Entity exists in DB | lookup_vendor, lookup_po, lookup_gl_code |
| `OK` | Calculation/check completed | check_budget, check_duplicate, validate_amount_variance |
| `NOT_FOUND` | Entity doesn't exist | All lookup tools |
| `ERROR` | System error or invalid input | All tools |
| `CREATED` | Record successfully inserted | create_invoice, store_extracted_invoice |
| `UPDATED` | Record successfully modified | update_validation_result |

### Principle 8: Human-in-the-Loop (HITL) — When to Pause

| Situation | Action |
|-----------|--------|
| All 6 validation checks PASS | Auto-approve → status = "VALIDATED" |
| 1-2 minor flags (e.g., 4.9% variance) | Auto-flag → status = "FLAGGED" for review |
| Critical flags (vendor blocked, PO cancelled) | PAUSE → route to human approver |
| Contradictory results (vendor approved but PO has different vendor) | PAUSE → human must resolve |
| System error during validation | PAUSE → do not auto-approve |

---

## Validation Output Format

Agent 2 produces this JSON for each invoice:

```json
{
    "invoice_id": 42,
    "overall_status": "FLAGGED",
    "checks": {
        "vendor": {"pass": true, "message": "Vendor 600001 found and APPROVED"},
        "po": {"pass": true, "message": "PO-0001 found, OPEN, correct vendor"},
        "amount": {"pass": false, "message": "Amount exceeds 5% tolerance (8.2% variance)"},
        "duplicate": {"pass": true, "message": "No duplicate found"},
        "gl_code": {"pass": true, "message": "GL 4100 active"},
        "budget": {"pass": true, "message": "Budget available: ₹350,000"},
        "gst": {"pass": true, "message": "GST 18% correct"},
        "math": {"pass": true, "message": "Line totals sum correctly"}
    },
    "flags": ["Amount exceeds 5% tolerance (8.2% variance)"],
    "recommendation": "ROUTE_TO_HUMAN_REVIEW"
}
```

---

## File Structure (Target)

```
c:\Invoice Validation Project\
├── Agent1\                    ← Extraction agent code
│   └── (extraction logic)
├── Agent2\                    ← Validation agent code (Phase 2)
│   └── (validation logic)
├── Database\                  ← Shared DB + MCP server (Phase 1 ✅)
│   ├── mock_erp.db           ← Single shared database
│   ├── mock_erp_mcp_server.py ← MCP server (gateway for both agents)
│   ├── mock_erp_schema.sql
│   ├── mock_erp_test_data.sql
│   ├── init_db.py
│   └── test_mock_erp_mcp.py
└── Orchestrator\              ← Top-level orchestrator (Phase 3)
    └── (agent loop, hooks, routing)
```

---

## Next Steps

1. **Add 4 new MCP tools** to `mock_erp_mcp_server.py`: `create_invoice`, `store_extracted_invoice`, `get_pending_invoices`, `update_validation_result`
2. **Build Agent 2 validation logic** — the orchestrator loop that calls tools in sequence
3. **Add PreToolUse/PostToolUse hooks** in the orchestrator
4. **Add HITL checkpoints** for critical flags
5. **Test end-to-end** — seed a test invoice via Agent 1 tools, validate via Agent 2 tools
