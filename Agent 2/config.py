"""
Configuration settings for Agent 2 Validation Orchestrator.
"""

import os


class Settings:
    """Settings for the validation agent."""

    # Path to the MCP server script (relative to Agent 2/ directory)
    mcp_server_path: str = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "..", "Database", "mock_erp_mcp_server.py"
    )

    # Timeout for MCP tool calls in seconds
    mcp_timeout: float = 10.0

    # Validation thresholds
    amount_variance_tolerance_percent: float = 5.0

    # Vendor status required for approval
    required_vendor_status: str = "APPROVED"

    # PO status required for validation
    required_po_status: str = "OPEN"


settings = Settings()
