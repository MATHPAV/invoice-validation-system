"""File Parser module for Invoice Data Extractor.

Detects file type and extracts content from invoice files (PDF, TIFF, JPG, PNG).
Uses pdfplumber for PDF text extraction and Pillow for image handling.
"""

from dataclasses import dataclass
from typing import Literal
import base64
import io

import pdfplumber
from PIL import Image

from exceptions import FileParseError


@dataclass
class ParseResult:
    """Result from parsing an invoice file."""

    content_type: Literal["text", "image"]
    content: str  # Raw text or base64-encoded image
    confidence_base: int  # Base confidence from extraction method
    pages_processed: int
    file_type: str


class FileParser:
    """Detects file type and extracts content from invoice files."""

    SUPPORTED_EXTENSIONS = {".pdf", ".tiff", ".tif", ".jpg", ".jpeg", ".png"}
    IMAGE_EXTENSIONS = {".tiff", ".tif", ".jpg", ".jpeg", ".png"}

    def parse(self, file_bytes: bytes, filename: str) -> ParseResult:
        """
        Parse an uploaded file into extractable content.

        Args:
            file_bytes: Raw bytes of the uploaded file
            filename: Original filename for extension detection

        Returns:
            ParseResult with content ready for extraction engine

        Raises:
            FileParseError: If file cannot be parsed (FORMAT_002)
        """
        file_type = self._detect_file_type(filename)

        if file_type == "pdf":
            return self._extract_pdf_text(file_bytes)
        else:
            return self._process_image(file_bytes, file_type)

    def _detect_file_type(self, filename: str) -> str:
        """Determine file type from extension."""
        # Extract extension (case-insensitive)
        dot_index = filename.rfind(".")
        if dot_index == -1:
            raise FileParseError(error_code="FORMAT_002")

        extension = filename[dot_index:].lower()

        if extension == ".pdf":
            return "pdf"
        elif extension in self.IMAGE_EXTENSIONS:
            return extension.lstrip(".")
        else:
            raise FileParseError(error_code="FORMAT_002")

    def _is_meaningful_text(self, text: str) -> bool:
        """Check if extracted PDF text is meaningful (not garbled OCR junk).
        
        Returns True if the text appears to contain real words/numbers.
        Returns False if it's mostly special characters or gibberish.
        """
        if len(text) < 20:
            return False

        # Count alphanumeric vs special characters
        alnum_count = sum(1 for c in text if c.isalnum())
        total_chars = len(text.replace(" ", "").replace("\n", ""))

        if total_chars == 0:
            return False

        # If less than 40% of characters are alphanumeric, it's likely garbled
        alnum_ratio = alnum_count / total_chars
        if alnum_ratio < 0.4:
            return False

        # Check for common invoice keywords as additional signal
        keywords = ["invoice", "vendor", "amount", "total", "date", "order", "number", "price", "qty", "tax"]
        text_lower = text.lower()
        has_keyword = any(kw in text_lower for kw in keywords)

        # If very short text with no keywords, probably not meaningful
        if len(text) < 100 and not has_keyword:
            return False

        return True

    def _extract_pdf_text(self, file_bytes: bytes) -> ParseResult:
        """
        Extract text from PDF using pdfplumber.
        Falls back to image processing if no text is found.
        """
        try:
            pdf_stream = io.BytesIO(file_bytes)
            with pdfplumber.open(pdf_stream) as pdf:
                pages_processed = len(pdf.pages)
                text_parts = []

                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)

                combined_text = "\n".join(text_parts).strip()

                if combined_text and self._is_meaningful_text(combined_text):
                    # Text-based PDF with real readable text - high confidence
                    return ParseResult(
                        content_type="text",
                        content=combined_text,
                        confidence_base=95,
                        pages_processed=pages_processed,
                        file_type="pdf",
                    )
                else:
                    # No meaningful text found - fall back to image processing
                    return self._pdf_to_image(file_bytes, pages_processed)

        except FileParseError:
            raise
        except Exception as e:
            raise FileParseError(error_code="FORMAT_002") from e

    def _pdf_to_image(self, file_bytes: bytes, pages_processed: int) -> ParseResult:
        """Convert a scanned PDF to PNG images for Vision processing.
        
        Renders up to 5 pages and combines them vertically into one image.
        """
        try:
            import pypdfium2 as pdfium
            from PIL import Image as PILImage

            pdf = pdfium.PdfDocument(file_bytes)
            num_pages = min(len(pdf), 5)  # Cap at 5 pages

            page_images = []
            for page_idx in range(num_pages):
                page = pdf[page_idx]
                bitmap = page.render(scale=200/72)  # 200 DPI
                pil_image = bitmap.to_pil()
                page_images.append(pil_image)

            # Combine pages vertically if multiple
            if len(page_images) == 1:
                combined = page_images[0]
            else:
                total_width = max(img.width for img in page_images)
                total_height = sum(img.height for img in page_images)
                combined = PILImage.new("RGB", (total_width, total_height), "white")
                y_offset = 0
                for img in page_images:
                    combined.paste(img, (0, y_offset))
                    y_offset += img.height

            # Convert to PNG base64
            buffer = io.BytesIO()
            combined.save(buffer, format="PNG")
            buffer.seek(0)
            base64_str = base64.b64encode(buffer.read()).decode("utf-8")

            return ParseResult(
                content_type="image",
                content=base64_str,
                confidence_base=80,
                pages_processed=num_pages,
                file_type="png",
            )
        except Exception as e:
            # If rendering fails, try sending raw bytes as last resort
            base64_str = base64.b64encode(file_bytes).decode("utf-8")
            return ParseResult(
                content_type="image",
                content=base64_str,
                confidence_base=70,
                pages_processed=pages_processed,
                file_type="png",
            )

    def _process_image(self, file_bytes: bytes, file_type: str) -> ParseResult:
        """Load image with Pillow, convert to base64 for Claude Vision."""
        try:
            image_stream = io.BytesIO(file_bytes)
            image = Image.open(image_stream)
            # Verify the image is valid by loading it
            image.verify()

            # Re-open the image since verify() closes it
            image_stream.seek(0)
            image = Image.open(image_stream)
            image.load()

            # Convert to base64
            buffer = io.BytesIO()
            # Normalize format for output
            output_format = self._get_output_format(file_type)
            image.save(buffer, format=output_format)
            buffer.seek(0)
            base64_str = base64.b64encode(buffer.read()).decode("utf-8")

            return ParseResult(
                content_type="image",
                content=base64_str,
                confidence_base=80,
                pages_processed=1,
                file_type=file_type,
            )

        except FileParseError:
            raise
        except Exception as e:
            raise FileParseError(error_code="FORMAT_002") from e

    def _get_output_format(self, file_type: str) -> str:
        """Map file type to Pillow output format."""
        format_map = {
            "jpg": "JPEG",
            "jpeg": "JPEG",
            "png": "PNG",
            "tiff": "TIFF",
            "tif": "TIFF",
        }
        return format_map.get(file_type, "PNG")
