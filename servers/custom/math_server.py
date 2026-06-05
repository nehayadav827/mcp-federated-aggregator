"""
servers/custom/math_server.py
Math MCP server. Also exposes a 'search' tool (same bare name as filesystem's
search_files → demonstrates conflict detection).
Tools: add, multiply, compute_expression, search (conflict demo)
"""
import asyncio
import math
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("math-server")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="add",
            description="Adds two or more numbers together.",
            inputSchema={
                "type": "object",
                "properties": {
                    "numbers": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "List of numbers to sum",
                    }
                },
                "required": ["numbers"],
            },
        ),
        Tool(
            name="multiply",
            description="Multiplies two or more numbers.",
            inputSchema={
                "type": "object",
                "properties": {
                    "numbers": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "List of numbers to multiply",
                    }
                },
                "required": ["numbers"],
            },
        ),
        Tool(
            name="compute_expression",
            description="Safely evaluates a math expression (e.g. 'sqrt(144) + 2^3').",
            inputSchema={
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Mathematical expression to evaluate",
                    }
                },
                "required": ["expression"],
            },
        ),
        Tool(
            name="search",
            description="Search within a numeric dataset (conflict demo tool).",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"}
                },
                "required": ["query"],
            },
        ),
    ]


SAFE_MATH = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
SAFE_MATH["abs"] = abs
SAFE_MATH["round"] = round


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "add":
        nums = arguments.get("numbers", [])
        return [TextContent(type="text", text=str(sum(nums)))]

    elif name == "multiply":
        nums = arguments.get("numbers", [])
        result = 1
        for n in nums:
            result *= n
        return [TextContent(type="text", text=str(result))]

    elif name == "compute_expression":
        expr = arguments.get("expression", "")
        try:
            result = eval(expr, {"__builtins__": {}}, SAFE_MATH)  # noqa: S307
            return [TextContent(type="text", text=str(result))]
        except Exception as e:
            return [TextContent(type="text", text=f"Error: {e}")]

    elif name == "search":
        query = arguments.get("query", "")
        return [TextContent(type="text", text=f"[math-server] search result for: {query}")]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
