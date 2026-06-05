"""
servers/custom/echo_server.py
A trivial MCP server demonstrating custom server authorship.
Tools: echo, reverse_string, word_count
"""
import asyncio
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("echo-server")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="echo",
            description="Echoes the input text back to the caller.",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to echo"}
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="reverse_string",
            description="Reverses a string character by character.",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to reverse"}
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="word_count",
            description="Counts words, characters, and lines in text.",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to count"}
                },
                "required": ["text"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    text = arguments.get("text", "")
    if name == "echo":
        return [TextContent(type="text", text=text)]
    elif name == "reverse_string":
        return [TextContent(type="text", text=text[::-1])]
    elif name == "word_count":
        words = len(text.split())
        chars = len(text)
        lines = text.count("\n") + 1
        return [TextContent(
            type="text",
            text=f"Words: {words}\nCharacters: {chars}\nLines: {lines}"
        )]
    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
