"""
Mock ERP MCP Server
Exposes 6 invoice validation tools over stdio transport, backed by a SQLite database.
"""

from mcp.server.fastmcp import FastMCP
import sqlite3
import json
import os
import sys

# --- Server Initialization ---
mcp = FastMCP("mock-erp-server")

DB_PATH = os.environ.get("MOCK_ERP_DB_PATH", "./mock_erp.db")


# --- Helpers ---

def log(message: str):
    """Log a message to stderr with server prefix."""
    print(f"[mock-erp-server] {message}", file=sys.stderr, flush=True)


def query_db(sql: str, params: tuple = ()) -> list[dict]:
    """Execute a query and return results as list of dicts."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.execute(sql, params)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def error_response(message: str) -> str:
    """Return a consistent ERROR JSON response."""
    return json.dumps({"status": "ERROR", "message": message})


# --- Tools ---

@mcp.tool()
def lookup_vendor(vendor_name: str) -> str:
    """
    Search for vendor by name in vendor master.
    Returns vendor details if found, or NOT_FOUND status.
    """
    log(f"lookup_vendor called with vendor_name='{vendor_name}'")
    try:
        results = query_db(
            "SELECT * FROM vendors WHERE LOWER(vendor_name) LIKE LOWER(?)",
            (f"%{vendor_name}%",)
        )
        if results:
            row = results[0]
            return json.dumps({
                "status": "FOUND",
                "vendor_id": row["vendor_id"],
                "vendor_code": row["vendor_code"],
                "vendor_name": row["vendor_name"],
                "payment_terms": row["payment_terms"],
                "status_vendor": row["status"],
                "gst_registration_number": row["gst_registration_number"]
            })
        else:
            return json.dumps({
                "status": "NOT_FOUND",
                "message": f"Vendor '{vendor_name}' not found in vendor master"
            })
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def lookup_po(po_number: str) -> str:
    """
    Search for PO by number.
    Returns PO details including vendor, amount, and status.
    """
    log(f"lookup_po called with po_number='{po_number}'")
    try:
        results = query_db(
            "SELECT * FROM purchase_orders WHERE po_number = ?",
            (po_number,)
        )
        if results:
            row = results[0]
            return json.dumps({
                "status": "FOUND",
                "po_id": row["po_id"],
                "po_number": row["po_number"],
                "vendor_id": row["vendor_id"],
                "po_date": row["po_date"],
                "po_amount": row["po_amount"],
                "currency": row["currency"],
                "status_po": row["status"],
                "approval_status": row["approval_status"],
                "cost_center_id": row["cost_center_id"],
                "gl_code": row["gl_code"]
            })
        else:
            return json.dumps({
                "status": "NOT_FOUND",
                "message": f"PO '{po_number}' not found in purchase orders"
            })
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def lookup_gl_code(gl_code: str) -> str:
    """
    Lookup GL code in chart of accounts.
    Returns GL details if found.
    """
    log(f"lookup_gl_code called with gl_code='{gl_code}'")
    try:
        results = query_db(
            "SELECT * FROM gl_codes WHERE gl_code = ?",
            (gl_code,)
        )
        if results:
            row = results[0]
            return json.dumps({
                "status": "FOUND",
                "gl_code": row["gl_code"],
                "gl_description": row["gl_description"],
                "account_type": row["account_type"],
                "is_active": row["is_active"]
            })
        else:
            return json.dumps({
                "status": "NOT_FOUND",
                "message": f"GL code '{gl_code}' not found in chart of accounts"
            })
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def check_budget(cost_center_id: int, amount: float) -> str:
    """
    Check if cost center has budget for this amount.
    Returns budget status and available amount.
    """
    log(f"check_budget called with cost_center_id={cost_center_id}, amount={amount}")
    try:
        results = query_db(
            "SELECT * FROM cost_centers WHERE cost_center_id = ?",
            (cost_center_id,)
        )
        if results:
            row = results[0]
            budget = row["budget"]
            spent = row["spent"]
            available = budget - spent
            has_budget = available >= amount

            response = {
                "status": "OK",
                "cost_center_id": row["cost_center_id"],
                "cost_center_code": row["cost_center_code"],
                "budget": budget,
                "spent": spent,
                "available": available,
                "has_budget": has_budget
            }
            if not has_budget:
                response["shortfall"] = amount - available
            return json.dumps(response)
        else:
            return json.dumps({
                "status": "NOT_FOUND",
                "message": f"Cost center ID {cost_center_id} not found"
            })
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def check_duplicate(vendor_id: int, invoice_number: str, invoice_amount: float, invoice_date: str, exclude_invoice_id: int = 0) -> str:
    """
    Check if similar invoice already exists (duplicate detection).
    Searches for same vendor + invoice_number, OR same vendor + amount + date,
    where status != REJECTED. Optionally excludes a specific invoice_id (the one being validated).
    """
    log(f"check_duplicate called with vendor_id={vendor_id}, invoice_number='{invoice_number}', invoice_amount={invoice_amount}, invoice_date='{invoice_date}', exclude_invoice_id={exclude_invoice_id}")
    try:
        # Check by invoice number first (exact duplicate)
        results = query_db(
            "SELECT * FROM invoices WHERE vendor_id = ? AND invoice_number = ? AND status != 'REJECTED' AND invoice_id != ?",
            (vendor_id, invoice_number, exclude_invoice_id)
        )
        if results:
            row = results[0]
            return json.dumps({
                "status": "OK",
                "is_duplicate": True,
                "match_type": "invoice_number",
                "existing_invoice_id": row["invoice_id"],
                "existing_invoice_number": row["invoice_number"],
                "existing_invoice_date": row["invoice_date"]
            })

        # Check by vendor + amount + date (probable duplicate)
        results = query_db(
            "SELECT * FROM invoices WHERE vendor_id = ? AND invoice_amount = ? AND invoice_date = ? AND status != 'REJECTED' AND invoice_id != ?",
            (vendor_id, invoice_amount, invoice_date, exclude_invoice_id)
        )
        if results:
            row = results[0]
            return json.dumps({
                "status": "OK",
                "is_duplicate": True,
                "match_type": "vendor_amount_date",
                "existing_invoice_id": row["invoice_id"],
                "existing_invoice_number": row["invoice_number"],
                "existing_invoice_date": row["invoice_date"]
            })
        else:
            return json.dumps({
                "status": "OK",
                "is_duplicate": False
            })
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def validate_amount_variance(po_amount: float, invoice_amount: float) -> str:
    """
    Check if invoice amount is acceptable against PO amount.
    Rules:
    - Invoice amount <= PO amount: PASS (partial billing allowed, multiple invoices per PO)
    - Invoice amount > PO amount but within 5% tolerance: PASS
    - Invoice amount > PO amount beyond 5% tolerance: FAIL
    """
    log(f"validate_amount_variance called with po_amount={po_amount}, invoice_amount={invoice_amount}")
    try:
        if po_amount == 0:
            return error_response("Invalid input: po_amount cannot be zero")

        # If invoice amount is less than or equal to PO amount, always pass
        if invoice_amount <= po_amount:
            return json.dumps({
                "status": "OK",
                "po_amount": po_amount,
                "invoice_amount": invoice_amount,
                "variance_percent": 0,
                "within_tolerance": True,
                "message": "Invoice amount within PO amount (partial billing acceptable)"
            })

        # If over, check if within 5% tolerance
        variance_percent = (invoice_amount - po_amount) / po_amount * 100
        within_tolerance = variance_percent <= 5.0

        if within_tolerance:
            message = f"Amount slightly over PO ({variance_percent:.1f}% over) — within 5% tolerance"
        else:
            message = f"Amount exceeds PO by {variance_percent:.1f}% (over 5% tolerance)"

        return json.dumps({
            "status": "OK",
            "po_amount": po_amount,
            "invoice_amount": invoice_amount,
            "variance_percent": round(variance_percent, 2),
            "within_tolerance": within_tolerance,
            "message": message
        })
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def create_invoice(vendor_id: int, invoice_number: str, invoice_date: str, invoice_amount: float, currency: str, po_number: str, file_name: str, file_path: str) -> str:
    """
    Create a new invoice record in the invoices table with status RECEIVED.
    Returns the new invoice_id on success.
    """
    log(f"create_invoice called with vendor_id={vendor_id}, invoice_number='{invoice_number}', invoice_date='{invoice_date}', invoice_amount={invoice_amount}, currency='{currency}', po_number='{po_number}', file_name='{file_name}', file_path='{file_path}'")

    # Input validation — must pass before any DB access
    if not isinstance(vendor_id, int) or vendor_id <= 0:
        return error_response("Missing or invalid required field: vendor_id")
    if not isinstance(invoice_number, str) or not invoice_number.strip():
        return error_response("Missing or invalid required field: invoice_number")
    if not isinstance(invoice_date, str) or not invoice_date.strip():
        return error_response("Missing or invalid required field: invoice_date")
    if not isinstance(invoice_amount, (int, float)) or invoice_amount <= 0:
        return error_response("Missing or invalid required field: invoice_amount")
    if not isinstance(po_number, str) or not po_number.strip():
        return error_response("Missing or invalid required field: po_number")

    try:
        conn = sqlite3.connect(DB_PATH)
        try:
            cursor = conn.execute(
                """INSERT INTO invoices (vendor_id, invoice_number, invoice_date, invoice_amount, currency, po_number, file_name, file_path, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'RECEIVED')""",
                (vendor_id, invoice_number, invoice_date, invoice_amount, currency, po_number, file_name, file_path)
            )
            conn.commit()
            invoice_id = cursor.lastrowid
            log(f"create_invoice succeeded: invoice_id={invoice_id}")
            return json.dumps({"status": "CREATED", "invoice_id": invoice_id})
        finally:
            conn.close()
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def store_extracted_invoice(invoice_id: int, extracted_json: str, overall_confidence: float, total_fields_flagged: int) -> str:
    """
    Store extracted invoice data from Agent 1 into extracted_invoices table.
    Updates the corresponding invoice status to EXTRACTED with extraction_status SUCCESS.
    Returns the new extracted_invoices row id on success.
    """
    log(f"store_extracted_invoice called with invoice_id={invoice_id}, overall_confidence={overall_confidence}, total_fields_flagged={total_fields_flagged}")
    try:
        conn = sqlite3.connect(DB_PATH)
        try:
            # FK validation: check that invoice_id exists in invoices table
            row = conn.execute(
                "SELECT invoice_id FROM invoices WHERE invoice_id = ?",
                (invoice_id,)
            ).fetchone()
            if row is None:
                conn.close()
                return error_response(f"Invoice {invoice_id} not found")

            cursor = conn.execute(
                """INSERT INTO extracted_invoices (invoice_id, extracted_json, overall_confidence)
                   VALUES (?, ?, ?)""",
                (invoice_id, extracted_json, overall_confidence)
            )
            conn.execute(
                """UPDATE invoices SET status = 'EXTRACTED', extraction_status = 'SUCCESS'
                   WHERE invoice_id = ?""",
                (invoice_id,)
            )
            conn.commit()
            new_id = cursor.lastrowid
            log(f"store_extracted_invoice succeeded: id={new_id}")
            return json.dumps({"status": "CREATED", "id": new_id})
        finally:
            conn.close()
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def get_pending_invoices() -> str:
    """
    Retrieve all invoices with status EXTRACTED that are pending validation.
    Joins with extracted_invoices to include the extracted_json data.
    Returns list of pending invoices with their extracted data.
    """
    log("get_pending_invoices called")
    try:
        results = query_db(
            """SELECT i.invoice_id, i.vendor_id, i.invoice_number, i.invoice_date,
                      i.invoice_amount, i.currency, i.po_number,
                      e.extracted_json, e.overall_confidence
               FROM invoices i
               JOIN extracted_invoices e ON i.invoice_id = e.invoice_id
               WHERE i.status = 'EXTRACTED'"""
        )
        log(f"get_pending_invoices found {len(results)} pending invoices")
        return json.dumps({"status": "OK", "invoices": results, "count": len(results)})
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


@mcp.tool()
def update_validation_result(invoice_id: int, status: str, validation_flags: str) -> str:
    """
    Update an invoice with validation results.
    Sets the invoice status to VALIDATED or FLAGGED, stores validation_flags JSON,
    and records the validated_at timestamp.
    Returns the updated invoice_id on success.
    """
    log(f"update_validation_result called with invoice_id={invoice_id}, status='{status}', validation_flags='{validation_flags}'")

    # Validate status value before any DB access
    if status not in ("VALIDATED", "FLAGGED"):
        return error_response("Invalid status. Must be VALIDATED or FLAGGED")

    try:
        conn = sqlite3.connect(DB_PATH)
        try:
            # Validate invoice_id exists before updating
            row = conn.execute(
                "SELECT invoice_id FROM invoices WHERE invoice_id = ?",
                (invoice_id,)
            ).fetchone()
            if row is None:
                return error_response(f"Invoice {invoice_id} not found")

            conn.execute(
                """UPDATE invoices
                   SET status = ?, validation_flags = ?, validated_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                   WHERE invoice_id = ?""",
                (status, validation_flags, invoice_id)
            )
            conn.commit()
            log(f"update_validation_result succeeded: invoice_id={invoice_id}, status={status}")
            return json.dumps({"status": "UPDATED", "invoice_id": invoice_id})
        finally:
            conn.close()
    except sqlite3.Error as e:
        return error_response(f"Database error: {str(e)}")
    except Exception as e:
        return error_response(f"Unexpected error: {str(e)}")


# --- Entry Point ---

if __name__ == "__main__":
    mcp.run(transport="stdio")
