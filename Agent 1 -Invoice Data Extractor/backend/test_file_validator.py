"""Unit tests for file validation logic in the POST /api/extract endpoint."""

import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from io import BytesIO

from main import app
from extraction_engine import ExtractionResult


client = TestClient(app)


def _mock_success_result():
    """Create a mock successful ExtractionResult for bypassing Claude API."""
    return ExtractionResult(
        status="SUCCESS",
        fields={
            "header": {
                "vendor_name": {"value": "Test Vendor", "confidence": 90},
                "vendor_code": {"value": "V-001", "confidence": 85},
                "invoice_id": {"value": "INV-001", "confidence": 92},
                "invoice_date": {"value": "2024-01-01", "confidence": 88},
                "invoice_amount": {"value": 100.00, "confidence": 91},
                "po_number": {"value": "PO-001", "confidence": 85},
            },
            "line_items": [],
            "summary": {
                "subtotal": {"value": 100.00, "confidence": 90},
                "tax_amount": {"value": 10.00, "confidence": 85},
                "discount_amount": {"value": 0.00, "confidence": 80},
                "total_amount": {"value": 110.00, "confidence": 92},
            },
            "quality_issues": [],
        },
        rejection_reason=None,
        rejection_code=None,
    )


class TestFileExtensionValidation:
    """Tests for file extension validation (Requirement 1.1, 1.2)."""

    @pytest.mark.parametrize("ext", ["pdf", "tiff", "tif", "jpg", "jpeg", "png"])
    @patch("main.extraction_engine.extract")
    def test_valid_extensions_accepted(self, mock_extract, ext):
        """Valid file extensions should pass validation (not rejected with FORMAT_001)."""
        mock_extract.return_value = _mock_success_result()
        content = b"fake file content for testing"
        response = client.post(
            "/api/extract",
            files={"invoice_file": (f"invoice.{ext}", BytesIO(content), "application/octet-stream")},
        )
        # Should not get FORMAT_001 - the file passes extension validation
        # It may fail later in parsing (FORMAT_002), but that's expected for fake content
        if response.status_code == 422:
            data = response.json()
            assert data["error_code"] != "FORMAT_001"

    @pytest.mark.parametrize("ext", ["PDF", "TIFF", "TIF", "JPG", "JPEG", "PNG"])
    @patch("main.extraction_engine.extract")
    def test_valid_extensions_case_insensitive(self, mock_extract, ext):
        """Extensions should be validated case-insensitively."""
        mock_extract.return_value = _mock_success_result()
        content = b"fake file content for testing"
        response = client.post(
            "/api/extract",
            files={"invoice_file": (f"invoice.{ext}", BytesIO(content), "application/octet-stream")},
        )
        # Should not get FORMAT_001
        if response.status_code == 422:
            data = response.json()
            assert data["error_code"] != "FORMAT_001"

    @pytest.mark.parametrize("ext", ["doc", "xlsx", "txt", "bmp", "gif", "svg", "webp"])
    def test_invalid_extensions_rejected(self, ext):
        """Invalid extensions should be rejected with FORMAT_001."""
        content = b"fake file content"
        response = client.post(
            "/api/extract",
            files={"invoice_file": (f"invoice.{ext}", BytesIO(content), "application/octet-stream")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "FORMAT_001"

    def test_no_extension_rejected(self):
        """Files without extensions should be rejected with FORMAT_001."""
        content = b"fake file content"
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice", BytesIO(content), "application/octet-stream")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["error_code"] == "FORMAT_001"


class TestFileSizeValidation:
    """Tests for file size validation (Requirement 1.3, 1.4)."""

    def test_empty_file_rejected(self):
        """Empty files (0 bytes) should be rejected with SIZE_002."""
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", BytesIO(b""), "application/octet-stream")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "SIZE_002"

    def test_file_exceeding_10mb_rejected(self):
        """Files larger than 10MB should be rejected with SIZE_001."""
        # Create content slightly over 10MB
        content = b"x" * (10 * 1024 * 1024 + 1)
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", BytesIO(content), "application/octet-stream")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "SIZE_001"

    def test_file_exactly_10mb_accepted(self):
        """Files exactly 10MB should not be rejected with SIZE_001."""
        content = b"x" * (10 * 1024 * 1024)
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", BytesIO(content), "application/octet-stream")},
        )
        # Should not get SIZE_001 - may fail in parsing but not size check
        if response.status_code == 422:
            data = response.json()
            assert data["error_code"] != "SIZE_001"

    @patch("main.extraction_engine.extract")
    def test_small_valid_file_accepted(self, mock_extract):
        """Small valid files should pass validation."""
        mock_extract.return_value = _mock_success_result()
        content = b"valid pdf content"
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", BytesIO(content), "application/octet-stream")},
        )
        # Should not get SIZE_001 or SIZE_002
        if response.status_code == 422:
            data = response.json()
            assert data["error_code"] not in ("SIZE_001", "SIZE_002")


class TestNoFileProvided:
    """Tests for missing file handling (Requirement 8.3)."""

    def test_no_file_returns_422(self):
        """When no file is provided, FastAPI returns HTTP 422 (validation error)."""
        response = client.post("/api/extract")
        assert response.status_code == 422


class TestRejectionResponseStructure:
    """Tests that rejection responses have the required structure."""

    def test_format_rejection_has_required_fields(self):
        """FORMAT_001 rejection should have all required response fields."""
        content = b"some content"
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.doc", BytesIO(content), "application/octet-stream")},
        )
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "FORMAT_001"
        assert "error_message" in data
        assert "supplier_action" in data
        assert "details" in data
        assert "timestamp" in data["details"]

    def test_size_rejection_has_required_fields(self):
        """SIZE_002 rejection should have all required response fields."""
        response = client.post(
            "/api/extract",
            files={"invoice_file": ("invoice.pdf", BytesIO(b""), "application/octet-stream")},
        )
        data = response.json()
        assert data["status"] == "REJECTED"
        assert data["error_code"] == "SIZE_002"
        assert "error_message" in data
        assert "supplier_action" in data
        assert "details" in data
        assert "timestamp" in data["details"]
