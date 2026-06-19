"""
Generate 7 test invoice PDFs with deliberate errors for validation testing.

Invoice 1: VALID - ABC Supplies, PO-0002, amount ₹3,200 (within PO ₹3,500)
Invoice 2: VALID - XYZ Logistics, PO-0006, amount ₹8,000 (within PO ₹8,500)
Invoice 3: ERROR - Amount exceeds PO (Tech Solutions, PO-0011 is ₹25,000, billing ₹28,000)
Invoice 4: ERROR - Wrong vendor for PO (Office Essentials claiming PO-0006 which belongs to XYZ Logistics)
Invoice 5: ERROR - Non-existent vendor ("Global Trading Corp" not in system)
Invoice 6: ERROR - Non-existent PO ("PO-9999" doesn't exist)
Invoice 7: VALID - Professional Services, PO-0021, amount ₹42,000 (within PO ₹45,000)
"""

from fpdf import FPDF
import os

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))


def create_invoice_pdf(filename, invoice_data):
    """Create a professional-looking invoice PDF."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Header
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 12, "TAX INVOICE", ln=True, align="C")
    pdf.ln(5)

    # Invoice details (right side)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(95, 6, f"Vendor: {invoice_data['vendor_name']}")
    pdf.cell(95, 6, f"Invoice No: {invoice_data['invoice_number']}", ln=True, align="R")
    
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(95, 6, f"Vendor Code: {invoice_data.get('vendor_code', 'N/A')}")
    pdf.cell(95, 6, f"Invoice Date: {invoice_data['invoice_date']}", ln=True, align="R")
    
    pdf.cell(95, 6, f"GST: {invoice_data.get('gst_number', 'N/A')}")
    pdf.cell(95, 6, f"PO Number: {invoice_data['po_number']}", ln=True, align="R")
    pdf.ln(8)

    # Line separator
    pdf.set_draw_color(0, 0, 0)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(5)

    # Line items table header
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(10, 8, "#", border=1)
    pdf.cell(80, 8, "Description", border=1)
    pdf.cell(25, 8, "Qty", border=1, align="C")
    pdf.cell(35, 8, "Unit Price", border=1, align="R")
    pdf.cell(40, 8, "Total", border=1, align="R")
    pdf.ln()

    # Line items
    pdf.set_font("Helvetica", "", 9)
    subtotal = 0
    for i, item in enumerate(invoice_data['line_items'], 1):
        total = item['qty'] * item['unit_price']
        subtotal += total
        pdf.cell(10, 7, str(i), border=1)
        pdf.cell(80, 7, item['description'], border=1)
        pdf.cell(25, 7, str(item['qty']), border=1, align="C")
        pdf.cell(35, 7, f"Rs. {item['unit_price']:,.2f}", border=1, align="R")
        pdf.cell(40, 7, f"Rs. {total:,.2f}", border=1, align="R")
        pdf.ln()

    pdf.ln(5)

    # Summary - show only the billed amount prominently
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(150, 8, "Invoice Amount:", align="R")
    pdf.cell(40, 8, f"Rs. {invoice_data['total_override']:,.2f}", ln=True, align="R")

    pdf.ln(10)

    # Footer
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(0, 5, "Payment Terms: NET 30 | Bank: State Bank of India | Account: 1234567890", ln=True, align="C")

    # Save
    filepath = os.path.join(OUTPUT_DIR, filename)
    pdf.output(filepath)
    print(f"  Created: {filename}")


# ============================================================================
# INVOICE DATA
# ============================================================================

invoices = [
    # Invoice 1: VALID - ABC Supplies, PO-0002 (₹3,500), billing ₹3,200
    {
        "filename": "INV_001_Valid_ABC_Supplies.pdf",
        "vendor_name": "ABC Supplies Inc.",
        "vendor_code": "600001",
        "gst_number": "18AABCU9603R1Z0",
        "invoice_number": "INV-2026-001",
        "invoice_date": "2026-06-15",
        "po_number": "PO-0002",
        "line_items": [
            {"description": "A4 Paper Reams (500 sheets)", "qty": 20, "unit_price": 120.00},
            {"description": "Printer Toner Cartridge", "qty": 2, "unit_price": 250.00},
            {"description": "Stapler Pins (Box)", "qty": 10, "unit_price": 35.00},
        ],
        "total_override": 3200.00,
    },
    # Invoice 2: VALID - XYZ Logistics, PO-0006 (₹8,500), billing ₹8,000
    {
        "filename": "INV_002_Valid_XYZ_Logistics.pdf",
        "vendor_name": "XYZ Logistics Ltd.",
        "vendor_code": "600002",
        "gst_number": "27AALCX1234R1Z5",
        "invoice_number": "INV-2026-002",
        "invoice_date": "2026-06-16",
        "po_number": "PO-0006",
        "line_items": [
            {"description": "Freight Charges - Mumbai to Delhi", "qty": 1, "unit_price": 4500.00},
            {"description": "Warehouse Storage (1 month)", "qty": 1, "unit_price": 2500.00},
            {"description": "Packaging Material", "qty": 1, "unit_price": 1000.00},
        ],
        "total_override": 8000.00,
    },
    # Invoice 3: ERROR - Amount exceeds PO (₹28,000 vs PO ₹25,000 = 12% over)
    {
        "filename": "INV_003_Error_Amount_Exceeds.pdf",
        "vendor_name": "Tech Solutions Corp.",
        "vendor_code": "600003",
        "gst_number": "29AADCT5678R1Z2",
        "invoice_number": "INV-2026-003",
        "invoice_date": "2026-06-17",
        "po_number": "PO-0011",
        "line_items": [
            {"description": "Software License - Annual", "qty": 5, "unit_price": 3500.00},
            {"description": "Cloud Hosting (3 months)", "qty": 3, "unit_price": 2500.00},
            {"description": "Technical Support Package", "qty": 1, "unit_price": 3000.00},
        ],
        "total_override": 28000.00,
    },
    # Invoice 4: ERROR - Wrong vendor for PO (Office Essentials using PO-0006 which belongs to XYZ Logistics)
    {
        "filename": "INV_004_Error_Wrong_Vendor_PO.pdf",
        "vendor_name": "Office Essentials Co.",
        "vendor_code": "600004",
        "gst_number": "06AABCO4321R1Z8",
        "invoice_number": "INV-2026-004",
        "invoice_date": "2026-06-18",
        "po_number": "PO-0006",
        "line_items": [
            {"description": "Office Chairs - Ergonomic", "qty": 5, "unit_price": 800.00},
            {"description": "Standing Desk Converter", "qty": 3, "unit_price": 1200.00},
        ],
        "total_override": 7600.00,
    },
    # Invoice 5: ERROR - Non-existent vendor
    {
        "filename": "INV_005_Error_Unknown_Vendor.pdf",
        "vendor_name": "Global Trading Corp.",
        "vendor_code": "600099",
        "gst_number": "33AABCG9999R1Z1",
        "invoice_number": "INV-2026-005",
        "invoice_date": "2026-06-19",
        "po_number": "PO-0003",
        "line_items": [
            {"description": "Imported Electronics", "qty": 10, "unit_price": 500.00},
            {"description": "Shipping & Customs", "qty": 1, "unit_price": 2200.00},
        ],
        "total_override": 7200.00,
    },
    # Invoice 6: ERROR - Non-existent PO
    {
        "filename": "INV_006_Error_Invalid_PO.pdf",
        "vendor_name": "ABC Supplies Inc.",
        "vendor_code": "600001",
        "gst_number": "18AABCU9603R1Z0",
        "invoice_number": "INV-2026-006",
        "invoice_date": "2026-06-20",
        "po_number": "PO-9999",
        "line_items": [
            {"description": "Cleaning Supplies", "qty": 50, "unit_price": 80.00},
            {"description": "Hand Sanitizer (Bulk)", "qty": 20, "unit_price": 150.00},
        ],
        "total_override": 7000.00,
    },
    # Invoice 7: VALID - Professional Services, PO-0021 (₹45,000), billing ₹42,000
    {
        "filename": "INV_007_Valid_Professional_Svc.pdf",
        "vendor_name": "Professional Services Ltd.",
        "vendor_code": "600005",
        "gst_number": "07AABCP8765R1Z3",
        "invoice_number": "INV-2026-007",
        "invoice_date": "2026-06-21",
        "po_number": "PO-0021",
        "line_items": [
            {"description": "Consulting Services - Strategy", "qty": 40, "unit_price": 750.00},
            {"description": "Market Research Report", "qty": 1, "unit_price": 8000.00},
            {"description": "Presentation Materials", "qty": 1, "unit_price": 4000.00},
        ],
        "total_override": 42000.00,
    },
]


if __name__ == "__main__":
    print("Generating 7 test invoice PDFs...")
    print()
    for inv in invoices:
        create_invoice_pdf(inv["filename"], inv)
    
    print()
    print("Summary:")
    print("  INV_001 - VALID   (ABC Supplies, PO-0002, ₹3,200 <= ₹3,500)")
    print("  INV_002 - VALID   (XYZ Logistics, PO-0006, ₹8,000 <= ₹8,500)")
    print("  INV_003 - ERROR   (Amount ₹28,000 exceeds PO-0011 ₹25,000 by 12%)")
    print("  INV_004 - ERROR   (Office Essentials using PO-0006 which belongs to XYZ Logistics)")
    print("  INV_005 - ERROR   (Vendor 'Global Trading Corp.' not in system)")
    print("  INV_006 - ERROR   (PO-9999 doesn't exist)")
    print("  INV_007 - VALID   (Professional Services, PO-0021, ₹42,000 <= ₹45,000)")
    print()
    print(f"PDFs saved to: {OUTPUT_DIR}")
