"""
servers/custom/mock_server.py

Reusable FastMCP mock server for scalability testing.

Each configured process runs this same file and identifies itself through
the SERVER_ID environment variable.
"""
from __future__ import annotations

import os
import re

from mcp.server.fastmcp import FastMCP

SERVER_ID = os.getenv("SERVER_ID", "mock-00")

mcp = FastMCP(SERVER_ID)


@mcp.tool(
    description=(
        f"[{SERVER_ID}] Search for files matching a query pattern. "
        "Returns simulated matching file paths."
    )
)
def search_files(query: str) -> str:
    slug = re.sub(r"\W+", "_", query.lower()).strip("_")[:40] or "query"
    return "\n".join(
        f"/mock/{SERVER_ID}/docs/{slug}_result_{i}.txt"
        for i in range(1, 4)
    )


@mcp.tool(
    description=(
        f"[{SERVER_ID}] Summarize provided text. "
        "Returns a deterministic mock extractive summary."
    )
)
def summarize(text: str) -> str:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    summary = " ".join(sentences[:3]) if sentences else text[:200]
    return f"[{SERVER_ID}] Summary:\n{summary}"


@mcp.tool(
    description=(
        f"[{SERVER_ID}] Extract named entities from text. "
        "Returns a deterministic mock entity list."
    )
)
def extract_entities(text: str) -> str:
    candidates = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", text)
    entities = list(dict.fromkeys(candidates))[:10]
    if not entities:
        return f"[{SERVER_ID}] Entities extracted:\n(none found)"
    return f"[{SERVER_ID}] Entities extracted:\n" + "\n".join(
        f"- {entity}" for entity in entities
    )


@mcp.tool(
    description=(
        f"[{SERVER_ID}] Classify text into a category. "
        "Returns a deterministic mock label and confidence score."
    )
)
def classify_text(text: str) -> str:
    labels = ("positive", "negative", "neutral")
    label = labels[len(text) % len(labels)]
    confidence = 0.60 + ((len(text) % 40) / 100)
    return f"[{SERVER_ID}] Classification: {label} (confidence: {confidence:.2f})"


if __name__ == "__main__":
    mcp.run(transport="stdio")
