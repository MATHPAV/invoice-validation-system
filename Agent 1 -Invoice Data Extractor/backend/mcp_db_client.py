"""MCP database client for Agent 1 (Invoice Data Extractor).

Wraps the shared MCPClient with Agent 1-specific helper methods for
creating invoices and storing extraction results via MCP tool calls.
"""

import logging
import sys
import os

# Add project root to sys.path so 'shared' is importable
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from shared.mcp_client import MCPClient, MCPClientError

logger = logging.getLogger(__name__)


class MCPDBClient:
    """Agent 1 MCP client wrapper for database write operations.

    Provides typed helper methods around the generic MCPClient.call_tool()
    for invoice creation and extraction storage.
    """

    def __init__(self, server_script_path: str):
        """Initialize with path to the MCP server script.

        Args:
            server_script_path: Relative or absolute path to mock_erp_mcp_server.py.
        """
        self._client = MCPClient(server_script_path)

    async def connect(self) -> None:
        """Establish connection to the MCP server subprocess."""
        await self._client.connect()

    async def disconnect(self) -> None:
        """Terminate the MCP server subprocess."""
        await self._client.disconnect()

    async def create_invoice(
        self,
        vendor_id: int | None,
        invoice_number: str | None,
        invoice_date: str | None,
        invoice_amount: float | None,
        currency: str = "INR",
        po_number: str | None = None,
        file_name: str | None = None,
        file_path: str | None = None,
    ) -> int | None:
        """Create an invoice record via MCP tool call.

        Args:
            vendor_id: Vendor ID (can be None for initial upload).
            invoice_number: Invoice number or file name for tracking.
            invoice_date: Invoice date string.
            invoice_amount: Invoice amount.
            currency: Currency code (default INR).
            po_number: Purchase order number.
            file_name: Original uploaded file name.
            file_path: Path where file is stored on disk.

        Returns:
            The invoice_id of the created record, or None if the call failed.
        """
        try:
            arguments = {
                "vendor_id": vendor_id or 0,
                "invoice_number": invoice_number or "",
                "invoice_date": invoice_date or "",
                "invoice_amount": invoice_amount or 0.0,
                "currency": currency,
                "po_number": po_number or "",
                "file_name": file_name or "",
                "file_path": file_path or "",
            }
            result = await self._client.call_tool("create_invoice", arguments)

            if result.get("status") == "CREATED":
                invoice_id = result.get("invoice_id")
                logger.info(f"MCP create_invoice succeeded: invoice_id={invoice_id}")
                return invoice_id
            else:
                logger.error(f"MCP create_invoice returned non-CREATED status: {result}")
                return None

        except MCPClientError as e:
            logger.error(f"MCP create_invoice failed: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in create_invoice: {e}")
            return None

    async def store_extraction(
        self,
        invoice_id: int,
        extracted_json: str,
        overall_confidence: float | None,
        total_fields_flagged: int = 0,
    ) -> bool:
        """Store extraction result via MCP tool call.

        Args:
            invoice_id: The invoice ID to associate the extraction with.
            extracted_json: JSON string of the extraction result.
            overall_confidence: Overall confidence score (0-100).
            total_fields_flagged: Number of fields flagged as low-confidence.

        Returns:
            True if the extraction was stored successfully, False otherwise.
        """
        try:
            arguments = {
                "invoice_id": invoice_id,
                "extracted_json": extracted_json,
                "overall_confidence": overall_confidence or 0.0,
                "total_fields_flagged": total_fields_flagged,
            }
            result = await self._client.call_tool("store_extracted_invoice", arguments)

            if result.get("status") == "CREATED":
                logger.info(f"MCP store_extraction succeeded: invoice_id={invoice_id}")
                return True
            else:
                logger.error(f"MCP store_extraction returned non-CREATED status: {result}")
                return False

        except MCPClientError as e:
            logger.error(f"MCP store_extraction failed: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error in store_extraction: {e}")
            return False
