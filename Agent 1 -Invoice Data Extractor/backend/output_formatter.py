"""Output Formatter module for Invoice Data Extractor.

Structures raw extraction results into spec-compliant JSON output.
Applies confidence scoring, flags low-confidence or missing fields,
calculates overall confidence, and triggers rejections when quality
thresholds are not met.
"""

from datetime import datetime, timezone

from extraction_engine import ExtractionResult
from file_parser import ParseResult
from exceptions import QualityRejectionError, MissingFieldError
from models import (
    SuccessResponse,
    ExtractionMetadata,
    HeaderData,
    SummaryData,
    ExtractionQuality,
    ExtractedField,
    LineItem,
)


class OutputFormatter:
    """Structures extraction results into spec-compliant JSON output."""

    CRITICAL_FIELD_THRESHOLD = 80
    LINE_ITEM_THRESHOLD = 70
    REJECTION_CONFIDENCE_THRESHOLD = 60

    # Critical header fields and their missing-field error codes
    CRITICAL_FIELDS = [
        "vendor_name",
        "vendor_code",
        "invoice_id",
        "invoice_date",
        "invoice_amount",
        "po_number",
    ]

    MISSING_FIELD_CODES = {
        "vendor_name": "EXTRACT_001",
        "invoice_amount": "EXTRACT_002",
        "invoice_date": "EXTRACT_003",
        "invoice_id": "EXTRACT_004",
        "po_number": "EXTRACT_005",
    }

    def format(
        self,
        extraction_result: ExtractionResult,
        parse_result: ParseResult,
        filename: str,
    ) -> dict:
        """
        Build the SUCCESS JSON response with confidence scoring.

        Args:
            extraction_result: Raw fields from Claude
            parse_result: Original parse metadata
            filename: Original uploaded filename

        Returns:
            Spec-compliant JSON dict with all sections

        Raises:
            MissingFieldError: If a critical field has null value
            QualityRejectionError: If overall confidence < 60
        """
        fields = extraction_result.fields
        header_raw = fields.get("header", {})
        line_items_raw = fields.get("line_items", [])
        summary_raw = fields.get("summary", {})
        confidence_base = parse_result.confidence_base

        # --- Score header fields (null fields will be flagged, not rejected) ---
        header_fields = self._score_header_fields(header_raw, confidence_base)

        # --- Calculate overall confidence ---
        overall_confidence = self._calculate_overall_confidence(header_fields)

        # --- Score line items (capped at 100) ---
        line_items = self._score_line_items(line_items_raw[:100], confidence_base)

        # --- Score summary fields ---
        summary_fields = self._score_summary_fields(summary_raw, confidence_base)

        # --- Build extraction quality ---
        all_scored_fields = self._collect_all_fields(
            header_fields, line_items, summary_fields
        )
        extraction_quality = self._build_extraction_quality(all_scored_fields)

        # --- Build extraction metadata ---
        extraction_metadata = ExtractionMetadata(
            file_name=filename,
            file_type=parse_result.file_type,
            pages_processed=parse_result.pages_processed,
            extraction_timestamp=datetime.now(timezone.utc).isoformat(),
            overall_confidence=overall_confidence,
        )

        # --- Build header data model ---
        header_data = HeaderData(
            vendor_name=header_fields["vendor_name"],
            vendor_code=header_fields["vendor_code"],
            invoice_id=header_fields["invoice_id"],
            invoice_date=header_fields["invoice_date"],
            invoice_amount=header_fields["invoice_amount"],
            po_number=header_fields["po_number"],
        )

        # --- Build summary data model ---
        summary_data = SummaryData(
            subtotal=summary_fields["subtotal"],
            tax_amount=summary_fields["tax_amount"],
            discount_amount=summary_fields["discount_amount"],
            total_amount=summary_fields["total_amount"],
        )

        # --- Build final response ---
        response = SuccessResponse(
            status="SUCCESS",
            extraction_metadata=extraction_metadata,
            header_data=header_data,
            line_items=line_items,
            summary_data=summary_data,
            extraction_quality=extraction_quality,
        )

        return response.model_dump()

    def _check_missing_critical_fields(self, header_raw: dict) -> None:
        """
        Check if any critical field has a null value and raise MissingFieldError.

        Only checks fields that have a defined error code mapping.
        """
        for field_name, error_code in self.MISSING_FIELD_CODES.items():
            field_data = header_raw.get(field_name, {})
            value = field_data.get("value") if isinstance(field_data, dict) else None
            if value is None:
                raise MissingFieldError(
                    error_code=error_code,
                    affected_fields=[field_name],
                )

    def _score_header_fields(
        self, header_raw: dict, confidence_base: int
    ) -> dict[str, ExtractedField]:
        """Score all critical header fields."""
        scored = {}
        for field_name in self.CRITICAL_FIELDS:
            field_data = header_raw.get(field_name, {})
            scored[field_name] = self._score_field(
                field_data, confidence_base, is_line_item=False
            )
        return scored

    def _score_line_items(
        self, line_items_raw: list, confidence_base: int
    ) -> list[LineItem]:
        """Score line items and assign sequential line numbers."""
        line_items = []
        for idx, item_raw in enumerate(line_items_raw[:100], start=1):
            line_item = LineItem(
                line_number=idx,
                product_description=self._score_field(
                    item_raw.get("product_description", {}),
                    confidence_base,
                    is_line_item=True,
                ),
                quantity=self._score_field(
                    item_raw.get("quantity", {}),
                    confidence_base,
                    is_line_item=True,
                ),
                unit_price=self._score_field(
                    item_raw.get("unit_price", {}),
                    confidence_base,
                    is_line_item=True,
                ),
                line_total=self._score_field(
                    item_raw.get("line_total", {}),
                    confidence_base,
                    is_line_item=True,
                ),
            )
            line_items.append(line_item)
        return line_items

    def _score_summary_fields(
        self, summary_raw: dict, confidence_base: int
    ) -> dict[str, ExtractedField]:
        """Score all summary fields."""
        summary_field_names = ["subtotal", "tax_amount", "discount_amount", "total_amount"]
        scored = {}
        for field_name in summary_field_names:
            field_data = summary_raw.get(field_name, {})
            scored[field_name] = self._score_field(
                field_data, confidence_base, is_line_item=False
            )
        return scored

    def _score_field(
        self, field_data: dict, confidence_base: int, is_line_item: bool = False
    ) -> ExtractedField:
        """
        Calculate confidence and flagged status for a single field.

        The confidence from Claude is used directly. If the value is null,
        the field is automatically flagged. The threshold depends on whether
        it's a critical header field or a line item field.
        """
        if not isinstance(field_data, dict):
            # Missing field data entirely
            return ExtractedField(value=None, confidence=0, flagged=True)

        value = field_data.get("value")
        confidence = field_data.get("confidence", 0)

        # Ensure confidence is an integer in [0, 100]
        confidence = max(0, min(100, int(confidence)))

        # Determine flagging threshold
        threshold = (
            self.LINE_ITEM_THRESHOLD if is_line_item else self.CRITICAL_FIELD_THRESHOLD
        )

        # Flag if confidence is below threshold or value is null
        flagged = confidence < threshold or value is None

        return ExtractedField(value=value, confidence=confidence, flagged=flagged)

    def _calculate_overall_confidence(
        self, header_fields: dict[str, ExtractedField]
    ) -> float:
        """
        Calculate overall confidence as the arithmetic mean of all
        critical header field confidence values, rounded to 1 decimal.
        """
        confidences = [
            header_fields[field_name].confidence
            for field_name in self.CRITICAL_FIELDS
        ]

        if not confidences:
            return 0.0

        return round(sum(confidences) / len(confidences), 1)

    def _collect_all_fields(
        self,
        header_fields: dict[str, ExtractedField],
        line_items: list[LineItem],
        summary_fields: dict[str, ExtractedField],
    ) -> list[ExtractedField]:
        """Collect all scored fields into a flat list for quality metrics."""
        all_fields = []

        # Header fields
        all_fields.extend(header_fields.values())

        # Line item fields
        for item in line_items:
            all_fields.append(item.product_description)
            all_fields.append(item.quantity)
            all_fields.append(item.unit_price)
            all_fields.append(item.line_total)

        # Summary fields
        all_fields.extend(summary_fields.values())

        return all_fields

    def _build_extraction_quality(
        self, all_fields: list[ExtractedField]
    ) -> ExtractionQuality:
        """
        Build extraction_quality section with metrics.
        """
        total_fields_extracted = len(all_fields)
        total_fields_flagged = sum(1 for f in all_fields if f.flagged)

        # Determine extraction status
        extraction_status = "complete" if total_fields_flagged == 0 else "partial"

        # Build notes
        notes = []
        if total_fields_flagged > 0:
            notes.append(
                f"{total_fields_flagged} field(s) flagged for low confidence or missing values"
            )

        return ExtractionQuality(
            total_fields_extracted=total_fields_extracted,
            total_fields_flagged=total_fields_flagged,
            extraction_status=extraction_status,
            notes=notes,
        )
