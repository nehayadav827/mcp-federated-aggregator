"""
aggregator/mcp_client.py
Async wrapper around the MCP Python SDK.

Manages the full lifecycle of an stdio MCP server connection:
  connect → keep-alive → list_tools / call_tool → disconnect
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import Tool

log = logging.getLogger(__name__)

CONNECT_TIMEOUT = 15  # seconds
CALL_TIMEOUT    = 30  # seconds


@dataclass
class MCPClientWrapper:
    """Wraps a single MCP server connection."""

    name: str
    params: StdioServerParameters
    priority: int = 0

    # internal state
    _session: Optional[ClientSession] = field(default=None, repr=False, init=False)
    _exit_stack: Optional[AsyncExitStack] = field(default=None, repr=False, init=False)
    _tools: list[Tool] = field(default_factory=list, repr=False, init=False)
    connected: bool = field(default=False, repr=False, init=False)
    error: Optional[str] = field(default=None, repr=False, init=False)

    async def connect(self) -> bool:
        """Start the subprocess and initialise the MCP session."""
        try:
            self._exit_stack = AsyncExitStack()
            read, write = await asyncio.wait_for(
                self._exit_stack.enter_async_context(stdio_client(self.params)),
                timeout=CONNECT_TIMEOUT,
            )
            self._session = await self._exit_stack.enter_async_context(
                ClientSession(read, write)
            )
            await asyncio.wait_for(self._session.initialize(), timeout=CONNECT_TIMEOUT)
            self.connected = True
            log.info("[%s] connected", self.name)
            return True
        except Exception as exc:
            self.error = str(exc)
            self.connected = False
            log.warning("[%s] connection failed: %s", self.name, exc)
            return False

    async def disconnect(self):
        if self._exit_stack:
            await self._exit_stack.aclose()
            self._exit_stack = None
            self._session = None
            self.connected = False

    async def list_tools(self) -> list[Tool]:
        """Return list of Tool objects from this server."""
        if not self.connected or self._session is None:
            return []
        try:
            result = await asyncio.wait_for(
                self._session.list_tools(), timeout=CALL_TIMEOUT
            )
            self._tools = result.tools
            return self._tools
        except Exception as exc:
            log.warning("[%s] list_tools failed: %s", self.name, exc)
            return []

    async def call_tool(self, name: str, arguments: dict) -> dict:
        """Call a tool by its *original* (un-namespaced) name."""
        if not self.connected or self._session is None:
            raise RuntimeError(f"Server {self.name!r} is not connected")
        try:
            result = await asyncio.wait_for(
                self._session.call_tool(name, arguments),
                timeout=CALL_TIMEOUT,
            )
            # Normalise to a plain dict
            content = []
            for block in result.content:
                if hasattr(block, "text"):
                    content.append({"type": "text", "text": block.text})
                elif hasattr(block, "data"):
                    content.append({"type": "blob", "data": str(block.data)})
                else:
                    content.append({"type": "unknown", "raw": str(block)})
            return {"content": content, "isError": result.isError}
        except Exception as exc:
            log.error("[%s] call_tool %r failed: %s", self.name, name, exc)
            raise
