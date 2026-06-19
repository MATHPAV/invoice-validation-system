"""Pydantic data models for Invoice Data Extractor request/response validation."""

from pydantic import BaseModel, Field
from typing import Optional


# --- Field-level models ---


class ExtractedField(BaseModel):
    """A single extracted field with confidence metadata."""

    value: Optional[str | float] = None
    confidence: int = Field(ge=0, le=100)
    flagged: bool = False


class LineItem(BaseModel):
    """A single invoice line item."""

    line_number: int
    product_description: ExtractedField
    quantity: ExtractedField
    unit_price: ExtractedField
    line_total: ExtractedField


# --- Response section models ---


class ExtractionMetadata(BaseModel):
    """Metadata about the extraction process."""

    file_name: str
    file_type: str
    pages_processed: int
    extraction_timestamp: str  # ISO 8601
    overall_confidence: float = Field(ge=0, le=100)


class HeaderData(BaseModel):
    """Extracted invoice header fields."""

    vendor_name: ExtractedField
    vendor_code: ExtractedField
    invoice_id: ExtractedField
    invoice_date: ExtractedField
    invoice_amount: ExtractedField
    po_number: ExtractedField


class SummaryData(BaseModel):
    """Extracted invoice summary totals."""

    subtotal: ExtractedField
    tax_amount: ExtractedField
    discount_amount: ExtractedField
    total_amount: ExtractedField


class ExtractionQuality(BaseModel):
    """Quality metrics about the extraction."""

    total_fields_extracted: int
    total_fields_flagged: int
    extraction_status: str  # "complete", "partial"
    notes: list[str] = []


# --- Top-level response models ---


class SuccessResponse(BaseModel):
    """Complete successful extraction response."""

    status: str = "SUCCESS"
    extraction_metadata: ExtractionMetadata
    header_data: HeaderData
    line_items: list[LineItem] = []
    summary_data: SummaryData
    extraction_quality: ExtractionQuality


class RejectionDetails(BaseModel):
    """Details section of a rejection response."""

    affected_fields: list[str] = []
    quality_score: Optional[float] = None
    timestamp: str  # ISO 8601


class RejectionResponse(BaseModel):
    """Rejection response when invoice cannot be processed."""

    status: str = "REJECTED"
    error_code: str
    error_message: str
    supplier_action: str
    details: RejectionDetails


# --- Bulk upload and status models ---


class BulkUploadResponse(BaseModel):
    """Response from bulk extraction endpoint."""

    total: int
    extracted: int
    failed: int
    job_id: str


class StatusResponse(BaseModel):
    """Response from status query endpoint."""

    total: int
    extracted: int
    validated: int
    approved: int
    posted: int
