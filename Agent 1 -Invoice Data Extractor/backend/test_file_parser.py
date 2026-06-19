"""Unit tests for the FileParser module."""

import base64
import io
import pytest
from PIL import Image
from reportlab.pdfgen import canvas

from file_parser import FileParser, ParseResult
from exceptions import FileParseError


@pytest.fixture
def parser():
    return FileParser()


def _create_test_image(fmt="PNG") -> bytes:
    """Create a simple test image and return its bytes."""
    img = Image.new("RGB", (100, 100), color="red")
    buffer = io.BytesIO()
    img.save(buffer, format=fmt)
    buffer.seek(0)
    return buffer.read()


def _create_test_pdf_with_text(text: str = "Invoice #12345\nTotal: $500.00") -> bytes:
    """Create a simple PDF with text content."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)
    c.drawString(72, 700, text)
    c.save()
    buffer.seek(0)
    return buffer.read()


def _create_blank_pdf() -> bytes:
    """Create a PDF with no text content (blank page)."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)
    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.read()


class TestFileParser:
    """Tests for FileParser.parse() method."""

    def test_parse_png_image(self, parser):
        """Test parsing a valid PNG image file."""
        img_bytes = _create_test_image("PNG")
        result = parser.parse(img_bytes, "invoice.png")

        assert result.content_type == "image"
        assert result.confidence_base == 80
        assert result.pages_processed == 1
        assert result.file_type == "png"
        # Verify content is valid base64
        decoded = base64.b64decode(result.content)
        assert len(decoded) > 0

    def test_parse_jpg_image(self, parser):
        """Test parsing a valid JPEG image file."""
        img_bytes = _create_test_image("JPEG")
        result = parser.parse(img_bytes, "invoice.jpg")

        assert result.content_type == "image"
        assert result.confidence_base == 80
        assert result.pages_processed == 1
        assert result.file_type == "jpg"

    def test_parse_tiff_image(self, parser):
        """Test parsing a valid TIFF image file."""
        img_bytes = _create_test_image("TIFF")
        result = parser.parse(img_bytes, "invoice.tiff")

        assert result.content_type == "image"
        assert result.confidence_base == 80
        assert result.pages_processed == 1
        assert result.file_type == "tiff"

    def test_parse_pdf_with_text(self, parser):
        """Test parsing a PDF that contains extractable text."""
        pdf_bytes = _create_test_pdf_with_text()
        result = parser.parse(pdf_bytes, "invoice.pdf")

        assert result.content_type == "text"
        assert result.confidence_base == 95
        assert result.pages_processed >= 1
        assert result.file_type == "pdf"
        assert "Invoice" in result.content or "12345" in result.content

    def test_parse_pdf_without_text_falls_back_to_image(self, parser):
        """Test that a PDF with no text falls back to image processing."""
        pdf_bytes = _create_blank_pdf()
        result = parser.parse(pdf_bytes, "scanned.pdf")

        assert result.content_type == "image"
        assert result.confidence_base == 80
        assert result.file_type == "pdf"
        # Verify content is valid base64
        decoded = base64.b64decode(result.content)
        assert len(decoded) > 0

    def test_parse_corrupted_image_raises_error(self, parser):
        """Test that corrupted image bytes raise FileParseError."""
        with pytest.raises(FileParseError) as exc_info:
            parser.parse(b"not a valid image at all", "invoice.png")
        assert exc_info.value.error_code == "FORMAT_002"

    def test_parse_corrupted_pdf_raises_error(self, parser):
        """Test that corrupted PDF bytes raise FileParseError."""
        with pytest.raises(FileParseError) as exc_info:
            parser.parse(b"not a valid pdf content", "invoice.pdf")
        assert exc_info.value.error_code == "FORMAT_002"

    def test_parse_case_insensitive_extension(self, parser):
        """Test that file extension detection is case-insensitive."""
        img_bytes = _create_test_image("PNG")
        result = parser.parse(img_bytes, "invoice.PNG")

        assert result.content_type == "image"
        assert result.file_type == "png"

    def test_parse_jpeg_extension(self, parser):
        """Test .jpeg extension is handled correctly."""
        img_bytes = _create_test_image("JPEG")
        result = parser.parse(img_bytes, "invoice.jpeg")

        assert result.content_type == "image"
        assert result.file_type == "jpeg"

    def test_parse_tif_extension(self, parser):
        """Test .tif extension is handled correctly."""
        img_bytes = _create_test_image("TIFF")
        result = parser.parse(img_bytes, "invoice.tif")

        assert result.content_type == "image"
        assert result.file_type == "tif"

    def test_unsupported_extension_raises_error(self, parser):
        """Test that an unsupported extension raises FileParseError."""
        with pytest.raises(FileParseError) as exc_info:
            parser.parse(b"some bytes", "invoice.docx")
        assert exc_info.value.error_code == "FORMAT_002"

    def test_no_extension_raises_error(self, parser):
        """Test that a filename with no extension raises FileParseError."""
        with pytest.raises(FileParseError) as exc_info:
            parser.parse(b"some bytes", "invoice")
        assert exc_info.value.error_code == "FORMAT_002"
