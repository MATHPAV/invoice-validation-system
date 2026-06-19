"""
Reusable async MCP client that spawns the MCP server subprocess
and communicates over stdio transport.

Usage:
    async with MCPClient("path/to/mock_erp_mcp_server.py") as client:
        tools = await client.list_tools()
        result = await client.call_tool("lookup_vendor", {"vendor_name": "ABC"})

    # With hooks for access control:
    async with MCPClient("path/to/server.py", agent_role="extractor") as client:
        result = await client.call_tool("create_invoice", {...})
"""

import asyncio
import json
import os
import sys
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters

from shared.hooks import pre_tool_use, post_tool_use


class MCPClientError(Exception):
    """Raised when the MCP client encounters a timeout, connection failure, or server crash."""
    pass


class MCPClient:
    """Async MCP client that manages a server subprocess over stdio transport.

    Args:
        server_script_path: Absolute or relative path to the MCP server Python script.
        timeout: Timeout in seconds for tool calls (default: 10).
        agent_role: Optional role ("extractor" or "validator") to enable
            access control hooks. If None, hooks are skipped (backward compatible).
    """

    def __init__(self, server_script_path: str, timeout: float = 10.0, agent_role: str | None = None, env: dict[str, str] | None = None):
        self.server_script_path = os.path.abspath(server_script_path)
        self.timeout = timeout
        self.agent_role = agent_role
        self.env = env
        self._session: ClientSession | None = None
        self._stdio_context = None
        self._session_context = None

    async def connect(self) -> None:
        """Spawn server subprocess and establish stdio connection."""
        if self._session is not None:
            return  # Already connected

        server_dir = os.path.dirname(self.server_script_path)
        server_file = os.path.basename(self.server_script_path)

        # Use the same Python interpreter that's running the tests to
        # spawn the MCP server subprocess. This avoids PATH issues and
        # ensures the venv environment is used.
        server_params = StdioServerParameters(
            command=sys.executable,
            args=[server_file],
            cwd=server_dir,
            env=self.env,
        )

        try:
            self._stdio_context = stdio_client(server_params)
            read_stream, write_stream = await self._stdio_context.__aenter__()

            self._session_context = ClientSession(read_stream, write_stream)
            self._session = await self._session_context.__aenter__()

            await asyncio.wait_for(self._session.initialize(), timeout=self.timeout)
        except asyncio.TimeoutError:
            await self._cleanup()
            raise MCPClientError("Timed out while connecting to MCP server")
        except Exception as e:
            await self._cleanup()
            raise MCPClientError(f"Failed to connect to MCP server: {e}") from e

    async def disconnect(self) -> None:
        """Terminate server subprocess gracefully."""
        await self._cleanup()

    async def call_tool(self, tool_name: str, arguments: dict) -> dict:
        """Invoke an MCP tool and return parsed JSON response.

        Args:
            tool_name: Name of the MCP tool to invoke.
            arguments: Dictionary of tool arguments.

        Returns:
            Parsed JSON response from the tool as a dictionary.

        Raises:
            MCPClientError: If the call is blocked by hooks, times out,
                the server crashes, or the response cannot be parsed.
        """
        if self._session is None:
            raise MCPClientError("Not connected. Call connect() first.")

        # Run pre_tool_use hook if agent_role is set
        if self.agent_role is not None:
            hook_result = pre_tool_use(tool_name, arguments, self.agent_role)
            if hook_result.get("blocked"):
                raise MCPClientError(hook_result["reason"])

        try:
            result = await asyncio.wait_for(
                self._session.call_tool(tool_name, arguments=arguments),
                timeout=self.timeout,
            )
        except asyncio.TimeoutError:
            raise MCPClientError(
                f"Tool call '{tool_name}' timed out after {self.timeout}s"
            )
        except Exception as e:
            raise MCPClientError(
                f"Tool call '{tool_name}' failed: {e}"
            ) from e

        # Parse the response — MCP returns content as a list of content blocks
        try:
            if result.content and len(result.content) > 0:
                response_text = result.content[0].text
                parsed = json.loads(response_text)
            else:
                raise MCPClientError(
                    f"Tool '{tool_name}' returned empty content"
                )
        except (json.JSONDecodeError, AttributeError, IndexError) as e:
            raise MCPClientError(
                f"Failed to parse response from tool '{tool_name}': {e}"
            ) from e

        # Run post_tool_use hook if agent_role is set
        if self.agent_role is not None:
            parsed = post_tool_use(tool_name, parsed)

        return parsed

    async def list_tools(self) -> list[dict]:
        """Return list of available tool definitions.

        Returns:
            List of dictionaries with tool name, description, and input schema.

        Raises:
            MCPClientError: If not connected or the request fails.
        """
        if self._session is None:
            raise MCPClientError("Not connected. Call connect() first.")

        try:
            tools_result = await asyncio.wait_for(
                self._session.list_tools(),
                timeout=self.timeout,
            )
        except asyncio.TimeoutError:
            raise MCPClientError("list_tools timed out")
        except Exception as e:
            raise MCPClientError(f"list_tools failed: {e}") from e

        return [
            {
                "name": tool.name,
                "description": getattr(tool, "description", None),
                "inputSchema": getattr(tool, "inputSchema", None),
            }
            for tool in tools_result.tools
        ]

    async def _cleanup(self) -> None:
        """Internal cleanup — close session and stdio contexts."""
        try:
            if self._session_context is not None:
                await self._session_context.__aexit__(None, None, None)
        except Exception:
            pass
        finally:
            self._session = None
            self._session_context = None

        try:
            if self._stdio_context is not None:
                await self._stdio_context.__aexit__(None, None, None)
        except Exception:
            pass
        finally:
            self._stdio_context = None

    # --- Context Manager Support ---

    async def __aenter__(self) -> "MCPClient":
        """Support async with MCPClient(...) as client: usage."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Disconnect on context exit."""
        await self.disconnect()
