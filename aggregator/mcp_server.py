"""
aggregator/mcp_server.py
Exposes the aggregated tool registry as a single MCP server.

Any MCP client (Claude Desktop, another aggregator, etc.) can connect
to this server and see all upstream tools under their qualified names.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolResult,
    TextContent,
    Tool,
)

log = logging.getLogger(__name__)


async def run_mcp_server(core):  # core: AggregatorCore
    """Run the aggregator as an MCP server on stdio."""
    server = Server("mcp-aggregator")

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        tools = core.get_tools()
        result = []
        for t in tools:
            try:
                schema = t["input_schema"] if isinstance(t["input_schema"], dict) else {}
                result.append(
                    Tool(
                        name=t["qualified_name"],
                        description=f"[{t['server_name']}] {t['description']}",
                        inputSchema=schema,
                    )
                )
            except Exception as e:
                log.warning("Skipping tool %s: %s", t.get("qualified_name"), e)
        return result

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> list[TextContent]:
        try:
            result = await core.call_tool(name, arguments)
            content = result.get("content", [])
            texts = []
            for block in content:
                if block.get("type") == "text":
                    texts.append(TextContent(type="text", text=block["text"]))
                else:
                    texts.append(TextContent(type="text", text=json.dumps(block)))
            if not texts:
                texts = [TextContent(type="text", text="(no output)")]
            return texts
        except Exception as exc:
            return [TextContent(type="text", text=f"Error: {exc}")]

    log.info("Starting MCP aggregator server on stdio...")
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())
