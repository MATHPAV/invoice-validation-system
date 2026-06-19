"""
Agent 3 - Approval Notification Agent

Reads validated/flagged invoices from DB and sends email notifications
to the approver with invoice PDF attached and validation results.

Can be triggered:
- Standalone: python main.py (processes all invoices needing notification)
- Inline: called from Agent 1 after validation completes
"""

import asyncio
import json
import logging
import os
import sys

# Add project root for shared imports
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shared.mcp_client import MCPClient, MCPClientError
from config import settings
from email_sender import send_approval_email

logging.basicConfig(level=logging.INFO, format="[Agent3] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


async def notify_for_invoice(
    mcp_client,
    invoice_id: int,
    invoice_number: str,
    vendor_name: str,
    invoice_amount: float,
    invoice_date: str,
    po_number: str,
    validation_status: str,
    validation_checks: list[dict],
    validation_flags: list[str],
    pdf_path: str | None = None,
) -> bool:
    """Send approval notification email for a single invoice.

    Returns True if email sent successfully.
    """
    logger.info(f"Sending notification for invoice {invoice_number} (status: {validation_status})")

    success = send_approval_email(
        invoice_number=invoice_number,
        vendor_name=vendor_name,
        invoice_amount=invoice_amount,
        invoice_date=invoice_date,
        po_number=po_number,
        validation_status=validation_status,
        validation_checks=validation_checks,
        validation_flags=validation_flags,
        pdf_path=pdf_path,
    )

    if success:
        # Update invoice status to APPROVED (or keep as-is for FLAGGED)
        if validation_status == "VALIDATED":
            try:
                await mcp_client.call_tool("update_validation_result", {
                    "invoice_id": invoice_id,
                    "status": "VALIDATED",  # Keep as VALIDATED, approval is manual
                    "validation_flags": json.dumps(validation_flags),
                })
            except Exception as e:
                logger.warning(f"Could not update invoice status after notification: {e}")
        logger.info(f"✅ Email sent for invoice {invoice_number}")
    else:
        logger.error(f"❌ Failed to send email for invoice {invoice_number}")

    return success


async def process_pending_notifications():
    """Standalone mode: fetch all validated/flagged invoices and send notifications."""
    logger.info("Starting notification processing...")

    async with MCPClient(settings.mcp_server_path) as client:
        # Get all invoices that are VALIDATED or FLAGGED (needing notification)
        try:
            result = await client.call_tool("get_pending_invoices", {})
        except MCPClientError as e:
            logger.error(f"Failed to fetch invoices: {e}")
            return

        # For standalone, query DB directly for VALIDATED/FLAGGED invoices
        # Since get_pending_invoices only returns EXTRACTED, we'll use it differently
        # For now, this is mainly used inline from Agent 1
        logger.info("Standalone notification processing not yet implemented — use inline trigger from Agent 1")


if __name__ == "__main__":
    asyncio.run(process_pending_notifications())
