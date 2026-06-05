"""
servers/config.py
Defines every MCP server the aggregator should connect to.

To add a new server: add a ServerConfig entry to SERVERS list.
The aggregator will auto-discover its tools on startup.

Scalability note
----------------
This list currently has 8 servers (3 custom + 5 npx-based).
To scale to 50+ servers, simply add more ServerConfig entries —
the aggregator's async connection pool and conflict resolver handle
any number. Connection failures are isolated and non-fatal.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).parent.parent


@dataclass
class ServerConfig:
    name: str
    command: str
    args: list[str]
    transport: str = "stdio"
    env: dict = field(default_factory=dict)
    priority: int = 0          # higher = preferred in conflicts
    required: bool = False     # if True, failure is fatal


def _mock_servers(count: int = 50) -> list[ServerConfig]:
    python = sys.executable
    script = str(PROJECT_ROOT / "servers" / "custom" / "mock_server.py")

    return [
        ServerConfig(
            name=f"mock-{i:02d}",
            command=python,
            args=[script],
            env={"SERVER_ID": f"mock-{i:02d}"},
            priority=1,
        )
        for i in range(1, count + 1)
    ]


def get_server_configs() -> list[ServerConfig]:
    """
    Returns all server configurations.

    Custom (always available, no external deps):
      echo-server, math-server, utility-server, mock-01 ... mock-50

    External (require npx / env vars — skip gracefully if unavailable):
      filesystem, git, fetch, sqlite, brave-search, memory
    """
    python = sys.executable
    custom_dir = str(PROJECT_ROOT / "servers" / "custom")

    configs: list[ServerConfig] = [
        # ── Custom servers (always available) ──────────────────────────
        ServerConfig(
            name="echo-server",
            command=python,
            args=[str(PROJECT_ROOT / "servers" / "custom" / "echo_server.py")],
            priority=10,
        ),
        ServerConfig(
            name="math-server",
            command=python,
            args=[str(PROJECT_ROOT / "servers" / "custom" / "math_server.py")],
            priority=10,
        ),
        ServerConfig(
            name="utility-server",
            command=python,
            args=[str(PROJECT_ROOT / "servers" / "custom" / "utility_server.py")],
            priority=5,
        ),

        # ── Official MCP servers (require npx) ─────────────────────────
        # Uncomment / add API keys as needed.

        ServerConfig(
            name="filesystem",
            command="npx",
            args=["-y", "@modelcontextprotocol/server-filesystem", str(PROJECT_ROOT)],
            priority=8,
        ),
        ServerConfig(
            name="git",
            command="npx",
            args=["-y", "@modelcontextprotocol/server-git", "--repository", str(PROJECT_ROOT)],
            priority=7,
        ),
        ServerConfig(
            name="fetch",
            command="npx",
            args=["-y", "@modelcontextprotocol/server-fetch"],
            priority=6,
        ),
        ServerConfig(
            name="sqlite",
            command="npx",
            args=[
                "-y",
                "@modelcontextprotocol/server-sqlite",
                "--db-path",
                str(PROJECT_ROOT / "db" / "aggregator.db"),
            ],
            priority=6,
        ),
        ServerConfig(
            name="memory",
            command="npx",
            args=["-y", "@modelcontextprotocol/server-memory"],
            priority=5,
        ),
        # brave-search requires BRAVE_API_KEY env var:
        # ServerConfig(
        #     name="brave-search",
        #     command="npx",
        #     args=["-y", "@modelcontextprotocol/server-brave-search"],
        #     env={"BRAVE_API_KEY": os.getenv("BRAVE_API_KEY", "")},
        #     priority=7,
        # ),

        # ── Example: how to add more servers (GitHub, Slack, AWS…) ─────
        # ServerConfig(
        #     name="github",
        #     command="npx",
        #     args=["-y", "@modelcontextprotocol/server-github"],
        #     env={"GITHUB_PERSONAL_ACCESS_TOKEN": os.getenv("GITHUB_TOKEN", "")},
        #     priority=8,
        # ),
        # ServerConfig(
        #     name="slack",
        #     command="npx",
        #     args=["-y", "@modelcontextprotocol/server-slack"],
        #     env={"SLACK_BOT_TOKEN": os.getenv("SLACK_BOT_TOKEN", "")},
        #     priority=8,
        # ),
        # ServerConfig(
        #     name="aws",
        #     command="npx",
        #     args=["-y", "mcp-server-aws"],
        #     env={
        #         "AWS_ACCESS_KEY_ID": os.getenv("AWS_ACCESS_KEY_ID", ""),
        #         "AWS_SECRET_ACCESS_KEY": os.getenv("AWS_SECRET_ACCESS_KEY", ""),
        #     },
        #     priority=8,
        # ),
    ]

    configs.extend(_mock_servers(50))

    return configs
