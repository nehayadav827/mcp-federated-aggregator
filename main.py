"""
main.py — MCP Federated Aggregator entry point.

Usage
-----
  python main.py                   # start HTTP server (default port 8000)
  python main.py --port 9000       # custom port
  python main.py --mcp-stdio       # expose aggregator as MCP server on stdio
                                   # (for connecting via Claude Desktop)
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("main")


def parse_args():
    p = argparse.ArgumentParser(description="MCP Federated Aggregator")
    p.add_argument("--host", default=os.getenv("HOST", "0.0.0.0"))
    p.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
    p.add_argument("--reload", action="store_true", help="Hot-reload (dev only)")
    p.add_argument("--mcp-stdio", action="store_true",
                   help="Run as MCP stdio server instead of HTTP")
    return p.parse_args()


async def run_mcp_mode():
    """Connect to all upstream servers then expose as MCP stdio server."""
    from aggregator.core import AggregatorCore
    from aggregator.mcp_server import run_mcp_server

    core = AggregatorCore()
    await core.startup()
    try:
        await run_mcp_server(core)
    finally:
        await core.shutdown()


def run_http_mode(host: str, port: int, reload: bool):
    """Start FastAPI + uvicorn."""
    import uvicorn

    log.info("Starting HTTP server on %s:%d", host, port)
    uvicorn.run(
        "api.app:create_app",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
    )


if __name__ == "__main__":
    args = parse_args()

    if args.mcp_stdio:
        asyncio.run(run_mcp_mode())
    else:
        run_http_mode(args.host, args.port, args.reload)
