"""
Email sender module for Agent 3.

Sends invoice approval/review notifications via Gmail SMTP
with the invoice PDF attached and validation results included.
"""

import smtplib
import logging
import os
import importlib.util
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

# Load config from Agent 3's own config.py (avoid import conflicts)
_agent3_dir = os.path.dirname(os.path.abspath(__file__))
_config_spec = importlib.util.spec_from_file_location(
    "agent3_config", os.path.join(_agent3_dir, "config.py")
)
_config_mod = importlib.util.module_from_spec(_config_spec)
_config_spec.loader.exec_module(_config_mod)
settings = _config_mod.settings

logger = logging.getLogger(__name__)


def send_approval_email(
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
    """Send invoice notification email.

    - VALIDATED invoices → sent to APPROVER for approval
    - FLAGGED invoices → sent to UPLOADER for correction

    Args:
        invoice_number: The invoice number/ID.
        vendor_name: Vendor name from extraction.
        invoice_amount: Invoice amount.
        invoice_date: Invoice date string.
        po_number: PO number from extraction.
        validation_status: "VALIDATED" or "FLAGGED".
        validation_checks: List of check dicts [{name, passed, message}].
        validation_flags: List of flag strings (reasons for failure).
        pdf_path: Optional path to the invoice PDF file to attach.

    Returns:
        True if email sent successfully, False otherwise.
    """
    # Route to different recipients based on status
    if validation_status == "VALIDATED":
        recipient_email = settings.approver_email
    else:
        recipient_email = settings.uploader_email

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = settings.sender_email
        msg["To"] = recipient_email
        msg["Subject"] = _build_subject(invoice_number, validation_status)

        # Build HTML body
        html_body = _build_html_body(
            invoice_number=invoice_number,
            vendor_name=vendor_name,
            invoice_amount=invoice_amount,
            invoice_date=invoice_date,
            po_number=po_number,
            validation_status=validation_status,
            validation_checks=validation_checks,
            validation_flags=validation_flags,
        )
        msg.attach(MIMEText(html_body, "html"))

        # Attach PDF if available
        if pdf_path and os.path.exists(pdf_path):
            with open(pdf_path, "rb") as f:
                pdf_attachment = MIMEBase("application", "octet-stream")
                pdf_attachment.set_payload(f.read())
                encoders.encode_base64(pdf_attachment)
                pdf_filename = os.path.basename(pdf_path)
                pdf_attachment.add_header(
                    "Content-Disposition", f"attachment; filename={pdf_filename}"
                )
                msg.attach(pdf_attachment)
            logger.info(f"Attached PDF: {pdf_path}")

        # Send via SMTP
        with smtplib.SMTP(settings.smtp_server, settings.smtp_port) as server:
            server.starttls()
            server.login(settings.sender_email, settings.sender_password)
            server.sendmail(settings.sender_email, recipient_email, msg.as_string())

        logger.info(f"Email sent: invoice={invoice_number}, status={validation_status}, to={recipient_email}")
        return True

    except smtplib.SMTPAuthenticationError as e:
        logger.error(f"SMTP authentication failed: {e}")
        return False
    except smtplib.SMTPException as e:
        logger.error(f"SMTP error sending email: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error sending email: {e}")
        return False


def _build_subject(invoice_number: str, status: str) -> str:
    """Build email subject line."""
    if status == "VALIDATED":
        return f"✅ Invoice {invoice_number} — Ready for Approval"
    else:
        return f"❌ Invoice {invoice_number} — Rejected, Action Required"


def _build_html_body(
    invoice_number: str,
    vendor_name: str,
    invoice_amount: float,
    invoice_date: str,
    po_number: str,
    validation_status: str,
    validation_checks: list[dict],
    validation_flags: list[str],
) -> str:
    """Build the HTML email body."""

    # Status badge
    if validation_status == "VALIDATED":
        status_color = "#16a34a"
        status_bg = "#f0fdf4"
        status_border = "#bbf7d0"
        status_label = "✅ VALIDATED — All checks passed"
        action_text = "This invoice has passed all validation checks and is ready for your approval."
    else:
        status_color = "#dc2626"
        status_bg = "#fef2f2"
        status_border = "#fecaca"
        status_label = "❌ REJECTED — Validation failed"
        action_text = "This invoice has failed validation and cannot be processed. Please review the issues below, correct the invoice, and re-submit."

    # Checks table rows
    checks_html = ""
    for check in validation_checks:
        icon = "✅" if check.get("passed") else "❌"
        row_bg = "#f0fdf4" if check.get("passed") else "#fef2f2"
        checks_html += f"""
        <tr style="background: {row_bg};">
            <td style="padding: 8px 12px; border-bottom: 1px solid #e5e7eb;">{icon}</td>
            <td style="padding: 8px 12px; border-bottom: 1px solid #e5e7eb; font-weight: 500;">{check.get('name', 'N/A')}</td>
            <td style="padding: 8px 12px; border-bottom: 1px solid #e5e7eb; color: #4b5563;">{check.get('message', '')}</td>
        </tr>"""

    # Flags section
    flags_html = ""
    if validation_flags:
        flags_items = "".join(f"<li style='margin-bottom: 4px; color: #dc2626;'>{f}</li>" for f in validation_flags)
        flags_html = f"""
        <div style="margin-top: 16px; padding: 12px; background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px;">
            <strong style="color: #991b1b;">Issues Found:</strong>
            <ul style="margin: 8px 0 0 16px; padding: 0;">{flags_items}</ul>
        </div>"""

    return f"""
    <html>
    <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1f2937; max-width: 600px; margin: 0 auto; padding: 20px;">
        <h2 style="margin-bottom: 4px;">Invoice Approval Request</h2>
        <p style="color: #6b7280; margin-top: 0;">{action_text}</p>

        <!-- Status Badge -->
        <div style="padding: 12px 16px; background: {status_bg}; border: 1px solid {status_border}; border-radius: 8px; margin: 16px 0;">
            <span style="color: {status_color}; font-weight: 600; font-size: 14px;">{status_label}</span>
        </div>

        <!-- Invoice Details -->
        <table style="width: 100%; border-collapse: collapse; margin: 16px 0;">
            <tr>
                <td style="padding: 8px 0; color: #6b7280; width: 140px;">Invoice Number:</td>
                <td style="padding: 8px 0; font-weight: 600;">{invoice_number}</td>
            </tr>
            <tr>
                <td style="padding: 8px 0; color: #6b7280;">Vendor:</td>
                <td style="padding: 8px 0; font-weight: 600;">{vendor_name}</td>
            </tr>
            <tr>
                <td style="padding: 8px 0; color: #6b7280;">Amount:</td>
                <td style="padding: 8px 0; font-weight: 600;">₹{invoice_amount:,.2f}</td>
            </tr>
            <tr>
                <td style="padding: 8px 0; color: #6b7280;">Invoice Date:</td>
                <td style="padding: 8px 0;">{invoice_date}</td>
            </tr>
            <tr>
                <td style="padding: 8px 0; color: #6b7280;">PO Number:</td>
                <td style="padding: 8px 0;">{po_number}</td>
            </tr>
        </table>

        <!-- Validation Checks -->
        <h3 style="margin-top: 24px; margin-bottom: 8px;">Validation Checks</h3>
        <table style="width: 100%; border-collapse: collapse; border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden;">
            <thead>
                <tr style="background: #f9fafb;">
                    <th style="padding: 8px 12px; text-align: left; width: 30px;"></th>
                    <th style="padding: 8px 12px; text-align: left; font-size: 12px; color: #6b7280;">Check</th>
                    <th style="padding: 8px 12px; text-align: left; font-size: 12px; color: #6b7280;">Result</th>
                </tr>
            </thead>
            <tbody>
                {checks_html}
            </tbody>
        </table>

        {flags_html}

        <!-- Footer -->
        <hr style="margin-top: 24px; border: none; border-top: 1px solid #e5e7eb;" />
        <p style="color: #9ca3af; font-size: 12px; margin-top: 12px;">
            This is an automated notification from the Invoice Validation System.<br/>
            Invoice PDF is attached for your reference.
        </p>
    </body>
    </html>
    """
