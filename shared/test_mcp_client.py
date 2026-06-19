"""
Integration tests for shared.mcp_client.MCPClient.

Verifies connection lifecycle, tool listing, and tool invocation
against the live MCP server (Database/mock_erp_mcp_server.py).

Run with:
    python -m pytest shared/test_mcp_client.py -v
"""

import asyncio
import os
import sys
import unittest

# Ensure the project root is on sys.path so `shared` is importable
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from shared.mcp_client import MCPClient, MCPClientError

# Path to the MCP server script (relative to this file → ../Database/mock_erp_mcp_server.py)
SERVER_SCRIPT_PATH = os.path.join(
    os.path.dirname(__file__), "..", "Database", "mock_erp_mcp_server.py"
)


def _run_async(coro):
    """Run an async coroutine in a fresh event loop (avoids pytest-anyio conflicts)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestMCPClientIntegration(unittest.TestCase):
    """Integration tests for MCPClient against the live MCP server."""

    def test_connect_and_disconnect(self):
        """Verify MCPClient can connect and disconnect without errors."""
        _run_async(self._test_connect_and_disconnect())

    async def _test_connect_and_disconnect(self):
        client = MCPClient(SERVER_SCRIPT_PATH)
        await client.connect()
        await client.disconnect()

    def test_list_tools(self):
        """Verify list_tools() returns a list with at least 10 tools including key tool names."""
        _run_async(self._test_list_tools())

    async def _test_list_tools(self):
        async with MCPClient(SERVER_SCRIPT_PATH) as client:
            tools = await client.list_tools()

            # Should have at least 10 tools
            self.assertIsInstance(tools, list)
            self.assertGreaterEqual(len(tools), 10)

            # Extract tool names
            tool_names = [t["name"] for t in tools]

            # Key tools must be present
            self.assertIn("lookup_vendor", tool_names)
            self.assertIn("create_invoice", tool_names)
            self.assertIn("get_pending_invoices", tool_names)

    def test_call_tool_lookup_vendor(self):
        """Call lookup_vendor with vendor_name='ABC Supplies Inc.' → status=FOUND, vendor_id=1."""
        _run_async(self._test_call_tool_lookup_vendor())

    async def _test_call_tool_lookup_vendor(self):
        async with MCPClient(SERVER_SCRIPT_PATH) as client:
            result = await client.call_tool(
                "lookup_vendor", {"vendor_name": "ABC Supplies Inc."}
            )

            self.assertEqual(result["status"], "FOUND")
            self.assertEqual(result["vendor_id"], 1)

    def test_call_tool_multiple_sequential(self):
        """Make 3 tool calls on the same connection → all succeed."""
        _run_async(self._test_call_tool_multiple_sequential())

    async def _test_call_tool_multiple_sequential(self):
        async with MCPClient(SERVER_SCRIPT_PATH) as client:
            # Call 1: lookup_vendor
            r1 = await client.call_tool(
                "lookup_vendor", {"vendor_name": "ABC Supplies Inc."}
            )
            self.assertEqual(r1["status"], "FOUND")

            # Call 2: lookup_po
            r2 = await client.call_tool("lookup_po", {"po_number": "PO-0001"})
            self.assertEqual(r2["status"], "FOUND")

            # Call 3: validate_amount_variance
            r3 = await client.call_tool(
                "validate_amount_variance",
                {"po_amount": 5000, "invoice_amount": 5200},
            )
            self.assertEqual(r3["status"], "OK")
            self.assertTrue(r3["within_tolerance"])

    def test_call_tool_not_connected(self):
        """call_tool without connect() → raises MCPClientError."""
        _run_async(self._test_call_tool_not_connected())

    async def _test_call_tool_not_connected(self):
        client = MCPClient(SERVER_SCRIPT_PATH)
        # Do NOT call connect()
        with self.assertRaises(MCPClientError):
            await client.call_tool("lookup_vendor", {"vendor_name": "Test"})

    def test_context_manager(self):
        """Verify `async with MCPClient(...) as client:` works correctly."""
        _run_async(self._test_context_manager())

    async def _test_context_manager(self):
        async with MCPClient(SERVER_SCRIPT_PATH) as client:
            # Should be connected and able to make calls
            tools = await client.list_tools()
            self.assertIsInstance(tools, list)
            self.assertGreater(len(tools), 0)

        # After exiting context, client should be disconnected
        # Calling a tool should raise MCPClientError
        with self.assertRaises(MCPClientError):
            await client.call_tool("lookup_vendor", {"vendor_name": "Test"})


if __name__ == "__main__":
    unittest.main()
