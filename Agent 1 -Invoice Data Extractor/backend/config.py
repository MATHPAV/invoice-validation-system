"""Configuration module for Invoice Data Extractor backend."""

from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # API Keys
    anthropic_api_key: str = ""

    # Model settings
    anthropic_model: str = "claude-sonnet-4-20250514"

    # CORS
    allowed_origins: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Confidence thresholds
    critical_field_threshold: int = 80
    line_item_threshold: int = 70
    rejection_confidence_threshold: int = 60

    # File constraints
    max_file_size_bytes: int = 10 * 1024 * 1024  # 10MB
    supported_extensions: List[str] = [
        ".pdf", ".tiff", ".tif", ".jpg", ".jpeg", ".png"
    ]

    # Database — points to central mock_erp.db
    database_url: str = "sqlite:///../../Database/mock_erp.db"

    # MCP server path — path to the central MCP server script
    mcp_server_path: str = "../../Database/mock_erp_mcp_server.py"

    # Bulk processing
    max_bulk_files: int = 50
    extraction_timeout_seconds: int = 30

    # Handwriting reference
    handwriting_reference_dir: str = "./handwriting_references"

    # Multi-page scanned PDF
    max_vision_pages: int = 5

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }
