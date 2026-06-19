"""Configuration for Agent 3 - Approval Notification Agent."""

import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


class Settings:
    """Email and MCP settings."""

    # Gmail SMTP
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    sender_email: str = os.getenv("SENDER_EMAIL", "your-email@gmail.com")
    sender_password: str = os.getenv("SENDER_PASSWORD", "your-app-password")

    # Approver (receives VALIDATED invoices for approval)
    approver_email: str = os.getenv("APPROVER_EMAIL", "approver@example.com")
    approver_name: str = os.getenv("APPROVER_NAME", "Finance Approver")

    # Uploader/User (receives FLAGGED invoices back for correction)
    uploader_email: str = os.getenv("UPLOADER_EMAIL", "uploader@example.com")
    uploader_name: str = os.getenv("UPLOADER_NAME", "Invoice Uploader")

    # MCP server path
    mcp_server_path: str = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "..", "Database", "mock_erp_mcp_server.py"
    )


settings = Settings()
