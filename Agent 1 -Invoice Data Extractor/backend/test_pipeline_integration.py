"""Integration tests for the full extraction pipeline (POST /api/extract).

Tests the complete pipeline with mocked Claude API responses to verify:
- SUCCESS path: file validation → parsing → extraction → formatting
- REJECTED path: quality rejections from Claude propagate correctly
- Error propagation: all exceptions flow through the global handler
"""

import io
import json
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from main import app
from extraction_engine import ExtractionResult


client = TestClient(app)


def _make_pdf_bytes() -> bytes:
    """Create a minimal valid PDF for testing."""
    # Minimal PDF structure that pdfplumber can open
    pdf_content = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>
endobj
4 0 obj
<< /Length 44 >>
stream
BT /F1 12 Tf 100 700 Td (Invoice #123) Tj ET
endstream
endobj
5 0 obj
<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>
endobj
xref
0 6
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000266 00000 n 
0000000360 00000 n 
trailer
<< /Size 6 /Root 1 0 R >>
startxref
433
%%EOF"""
    return pdf_content


def _make_success_extraction_result() -> ExtractionResult:
    """Create a mock successful ExtractionResult."""
    return ExtractionResult(
        status="SUCCESS",
        fields={
            "header": {
                "vendor_name": {"value": "Acme Corp", "confidence": 95},
                "vendor_code": {"value": "V-12345", "confidence": 90},
                "invoice_id": {"value": "INV-2024-001", "confidence": 92},
                "invoice_date": {"value": "2024-01-15", "confidence": 88},
                "invoice_amount": {"value": 1250.00, "confidence": 91},
                "po_number": {"value": "PO-98765", "confidence": 85},
            },
            "line_items": [
                {
                    "product_description": {"value": "Widget A", "confidence": 88},
                    "quantity": {"value": 10, "confidence": 90},
                    "unit_price": {"value": 100.00, "confidence": 85},
                    "line_total": {"value": 1000.00, "confidence": 92},
                },
                {
                    "product_description": {"value": "Service Fee", "confidence": 82},
                    "quantity": {"value": 1, "confidence": 95},
                    "unit_price": {"value": 250.00, "confidence": 87},
                    "line_total": {"value": 250.00, "confidence": 90},
                },
            ],
            "summary": {
                "subtotal": {"value": 1250.00, "confidence": 90},
                "tax_amount": {"value": 125.00, "confidence": 85},
                "discount_amount": {"value": 0.00, "confidence": 80},
                "total_amount": {"value": 1375.00, "confidence": 92},
            },
            "quality_issues": [],
        },
        rejection_reason=None,
        rejection_code=None,
    )


def _make_rejected_extraction_result(code: str = "QA_002", reason: str = "Document blurred") -> ExtractionResult:
    """Create a mock rejected ExtractionResult."""
    return ExtractionResult(
        status="REJECTED",
        fields=None,
        rejection_reason=reason,
        rejection_code=code,
    )


class TestSuccessPipeline:
    """Test the full SUCCESS path through the extraction pipeline."""

    @patch("main.extraction_engine.extract")
    def test_successful_extraction_returns_success_json(self, mock_extract):
        """A valid PDF with successful extraction returns a complete SUCCESS response."""
        mock_extract.return_value = _make_success_extraction_result()

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "SUCCESS"

        # Verify all required top-level sections
        assert "extraction_metadata" in data
        assert "header_data" in data
        assert "line_items" in data
        assert "summary_data" in data
        assert "extraction_quality" in data

    @patch("main.extraction_engine.extract")
    def test_extraction_metadata_fields(self, mock_extract):
        """Extraction metadata should include file info and overall confidence."""
        mock_extract.return_value = _make_success_extraction_result()

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("test_invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        data = response.json()
        metadata = data["extraction_metadata"]
        assert metadata["file_name"] == "test_invoice.pdf"
        assert metadata["file_type"] == "pdf"
        assert metadata["pages_processed"] >= 1
        assert "extraction_timestamp" in metadata
        assert 0 <= metadata["overall_confidence"] <= 100

    @patch("main.extraction_engine.extract")
    def test_header_fields_have_correct_structure(self, mock_extract):
        """Each header field should have value, confidence, and flagged properties."""
        mock_extract.return_value = _make_success_extraction_result()

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        data = response.json()
        header = data["header_data"]

        required_fields = ["vendor_name", "vendor_code", "invoice_id", "invoice_date", "invoice_amount", "po_number"]
        for field_name in required_fields:
            assert field_name in header
            field = header[field_name]
            assert "value" in field
            assert "confidence" in field
            assert "flagged" in field

    @patch("main.extraction_engine.extract")
    def test_line_items_included_in_response(self, mock_extract):
        """Line items should be included with sequential line numbers."""
        mock_extract.return_value = _make_success_extraction_result()

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        data = response.json()
        line_items = data["line_items"]
        assert len(line_items) == 2
        assert line_items[0]["line_number"] == 1
        assert line_items[1]["line_number"] == 2

    @patch("main.extraction_engine.extract")
    def test_summary_data_fields(self, mock_extract):
        """Summary data should have all required fields."""
        mock_extract.return_value = _make_success_extraction_result()

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        data = response.json()
        summary = data["summary_data"]
        for field_name in ["subtotal", "tax_amount", "discount_amount", "total_amount"]:
            assert field_name in summary
            assert "value" in summary[field_name]
            assert "confidence" in summary[field_name]
            assert "flagged" in summary[field_name]


class TestRejectedPipeline:
    """Test the REJECTED path through the extraction pipeline."""

    @patch("main.extraction_engine.extract")
    def test_claude_rejection_returns_rejected_response(self, mock_extract):
        """When Claude rejects a document, the response should be REJECTED."""
        mock_extract.return_value = _make_rejected_extraction_result("QA_002", "Document blurred")

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "QA_002"
        assert "error_message" in data
        assert "supplier_action" in data

    @patch("main.extraction_engine.extract")
    def test_handwritten_rejection(self, mock_extract):
        """QA_004 (handwritten) rejection from Claude flows through correctly."""
        mock_extract.return_value = _make_rejected_extraction_result("QA_004", "Handwritten invoice")

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        assert response.status_code == 422
        data = response.json()
        assert data["error_code"] == "QA_004"

    @patch("main.extraction_engine.extract")
    def test_multiple_documents_rejection(self, mock_extract):
        """QA_005 (multiple documents) rejection from Claude flows through correctly."""
        mock_extract.return_value = _make_rejected_extraction_result("QA_005", "Multiple documents")

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        assert response.status_code == 422
        data = response.json()
        assert data["error_code"] == "QA_005"

    @patch("main.extraction_engine.extract")
    def test_missing_critical_field_triggers_rejection(self, mock_extract):
        """When a critical field is null, OutputFormatter raises MissingFieldError."""
        result = _make_success_extraction_result()
        # Set vendor_name to null to trigger EXTRACT_001
        result.fields["header"]["vendor_name"]["value"] = None

        mock_extract.return_value = result

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "EXTRACT_001"

    @patch("main.extraction_engine.extract")
    def test_low_confidence_triggers_qa001_rejection(self, mock_extract):
        """When overall confidence < 60, QA_001 rejection is triggered."""
        result = _make_success_extraction_result()
        # Set all header confidences below 60
        for field in result.fields["header"].values():
            field["confidence"] = 40

        mock_extract.return_value = result

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "QA_001"


class TestErrorPropagation:
    """Test that all exceptions propagate through the global handler."""

    def test_format_001_file_extension_error(self):
        """Invalid extension triggers FORMAT_001 through global handler."""
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.doc", io.BytesIO(b"content"), "application/octet-stream")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "FORMAT_001"
        assert "details" in data
        assert "timestamp" in data["details"]

    def test_size_001_too_large_error(self):
        """Oversized file triggers SIZE_001 through global handler."""
        content = b"x" * (10 * 1024 * 1024 + 1)
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(content), "application/pdf")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["error_code"] == "SIZE_001"

    def test_size_002_empty_file_error(self):
        """Empty file triggers SIZE_002 through global handler."""
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(b""), "application/pdf")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["error_code"] == "SIZE_002"

    @patch("main.extraction_engine.extract")
    def test_extraction_api_error_propagates(self, mock_extract):
        """ExtractionAPIError from Claude API failure propagates correctly."""
        from exceptions import ExtractionAPIError

        mock_extract.side_effect = ExtractionAPIError(error_code="EXTRACT_001")

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "EXTRACT_001"

    def test_corrupted_pdf_triggers_format_002(self):
        """A corrupted PDF file triggers FORMAT_002 through the parser."""
        corrupted_bytes = b"not a valid PDF at all - random garbage content"
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(corrupted_bytes), "application/pdf")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "FORMAT_002"


class TestRejectionResponseStructure:
    """Test that all rejection responses have the complete required structure."""

    @patch("main.extraction_engine.extract")
    def test_rejection_response_has_all_fields(self, mock_extract):
        """Every REJECTED response includes all spec-required fields."""
        mock_extract.return_value = _make_rejected_extraction_result("QA_003", "Document cut off")

        pdf_bytes = _make_pdf_bytes()
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )

        data = response.json()
        assert data["status"] == "REJECTED"
        assert "error_code" in data
        assert "error_message" in data
        assert len(data["error_message"]) > 0
        assert "supplier_action" in data
        assert len(data["supplier_action"]) > 0
        assert "details" in data
        assert "affected_fields" in data["details"]
        assert "timestamp" in data["details"]
