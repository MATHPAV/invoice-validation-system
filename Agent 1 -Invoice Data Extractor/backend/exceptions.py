"""Custom exception hierarchy for Invoice Data Extractor."""


class InvoiceExtractionError(Exception):
    """Base exception for all extraction errors."""

    def __init__(
        self,
        error_code: str,
        affected_fields: list[str] | None = None,
        quality_score: float | None = None,
    ):
        self.error_code = error_code
        self.affected_fields = affected_fields or []
        self.quality_score = quality_score
        super().__init__(f"InvoiceExtractionError: {error_code}")


class FileValidationError(InvoiceExtractionError):
    """Raised during file upload validation (FORMAT_*, SIZE_*)."""

    pass


class FileParseError(InvoiceExtractionError):
    """Raised when file content cannot be parsed."""

    pass


class ExtractionAPIError(InvoiceExtractionError):
    """Raised on Claude API failures."""

    pass


class QualityRejectionError(InvoiceExtractionError):
    """Raised when document quality is insufficient."""

    pass


class MissingFieldError(InvoiceExtractionError):
    """Raised when critical fields are missing."""

    pass
