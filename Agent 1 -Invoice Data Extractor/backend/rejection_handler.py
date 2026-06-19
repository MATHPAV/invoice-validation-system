"""Rejection Handler module for building structured rejection responses."""

from datetime import datetime, timezone
from typing import Optional

from models import RejectionDetails, RejectionResponse


# Error code definitions with supplier actions
ERROR_CODES: dict[str, dict[str, str]] = {
    "QA_001": {
        "message": "Text illegible / quality too low",
        "action": "Re-scan the document at higher resolution (300 DPI minimum)",
    },
    "QA_002": {
        "message": "Document blurred/out of focus",
        "action": "Re-scan or re-photograph the document ensuring it is in focus",
    },
    "QA_003": {
        "message": "Document partially cut off",
        "action": "Re-scan ensuring the entire document is visible within the frame",
    },
    "QA_004": {
        "message": "Handwritten invoice",
        "action": "Submit a typed or printed invoice; handwritten invoices are not supported",
    },
    "QA_005": {
        "message": "Multiple documents in one upload",
        "action": "Upload each invoice as a separate file",
    },
    "EXTRACT_001": {
        "message": "Critical field missing: vendor name",
        "action": "Ensure the vendor/supplier name is clearly visible on the invoice",
    },
    "EXTRACT_002": {
        "message": "Critical field missing: invoice amount",
        "action": "Ensure the invoice total/amount is clearly visible on the invoice",
    },
    "EXTRACT_003": {
        "message": "Critical field missing: invoice date",
        "action": "Ensure the invoice date is clearly visible on the invoice",
    },
    "EXTRACT_004": {
        "message": "Critical field missing: invoice ID",
        "action": "Ensure the invoice number/ID is clearly visible on the invoice",
    },
    "EXTRACT_005": {
        "message": "Critical field missing: PO number",
        "action": "Ensure the purchase order number is clearly visible on the invoice",
    },
    "FORMAT_001": {
        "message": "Unsupported file format",
        "action": "Upload the invoice in one of the supported formats: PDF, TIFF, JPG, or PNG",
    },
    "FORMAT_002": {
        "message": "File is corrupted or cannot be parsed",
        "action": "Re-export or re-scan the document and upload a valid file",
    },
    "SIZE_001": {
        "message": "File exceeds maximum size (10MB)",
        "action": "Reduce the file size (e.g., lower resolution or compress) and re-upload",
    },
    "SIZE_002": {
        "message": "File is empty (0 bytes)",
        "action": "Upload a valid non-empty invoice file",
    },
}


class RejectionHandler:
    """Builds structured rejection responses."""

    def build_rejection(
        self,
        error_code: str,
        affected_fields: Optional[list[str]] = None,
        quality_score: Optional[float] = None,
    ) -> dict:
        """
        Build a REJECTED response with all required fields.

        Args:
            error_code: One of the defined error codes (QA_*, EXTRACT_*, FORMAT_*, SIZE_*)
            affected_fields: List of field names that triggered the rejection
            quality_score: Overall quality score (0.0-1.0) if available

        Returns:
            Rejection JSON dict with status, error_code, error_message,
            supplier_action, and details (affected_fields, quality_score, timestamp)
        """
        error_info = ERROR_CODES.get(
            error_code,
            {"message": "Unknown error", "action": "Contact support"},
        )

        rejection = RejectionResponse(
            status="REJECTED",
            error_code=error_code,
            error_message=error_info["message"],
            supplier_action=error_info["action"],
            details=RejectionDetails(
                affected_fields=affected_fields or [],
                quality_score=quality_score,
                timestamp=datetime.now(timezone.utc).isoformat(),
            ),
        )

        return rejection.model_dump()
