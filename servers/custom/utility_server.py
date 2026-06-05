"""
servers/custom/utility_server.py
Utility MCP server.
Tools: get_time, format_json, hash_text, search (conflict demo)
"""
import asyncio
import hashlib
import json
from datetime import datetime, timezone
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("utility-server")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_time",
            description="Returns the current UTC datetime.",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="format_json",
            description="Pretty-prints a JSON string.",
            inputSchema={
                "type": "object",
                "properties": {
                    "json_string": {"type": "string", "description": "Raw JSON string"},
                    "indent": {"type": "integer", "description": "Indent spaces", "default": 2},
                },
                "required": ["json_string"],
            },
        ),
        Tool(
            name="hash_text",
            description="Computes SHA-256 or MD5 hash of a string.",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "algorithm": {"type": "string", "enum": ["sha256", "md5"], "default": "sha256"},
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="search",
            description="Full-text search utility (conflict demo — same name as math-server search).",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "case_sensitive": {"type": "boolean", "default": False},
                },
                "required": ["query"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "get_time":
        now = datetime.now(timezone.utc).isoformat()
        return [TextContent(type="text", text=now)]

    elif name == "format_json":
        raw = arguments.get("json_string", "{}")
        indent = arguments.get("indent", 2)
        try:
            obj = json.loads(raw)
            return [TextContent(type="text", text=json.dumps(obj, indent=indent))]
        except Exception as e:
            return [TextContent(type="text", text=f"JSON error: {e}")]

    elif name == "hash_text":
        text = arguments.get("text", "")
        algo = arguments.get("algorithm", "sha256")
        h = hashlib.new(algo, text.encode()).hexdigest()
        return [TextContent(type="text", text=h)]

    elif name == "search":
        query = arguments.get("query", "")
        return [TextContent(type="text", text=f"[utility-server] search result for: {query}")]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
