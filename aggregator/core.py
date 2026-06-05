"""
aggregator/core.py
AggregatorCore — the heart of the system.

Responsibilities
----------------
1. Connect to every configured MCP server in parallel.
2. Harvest tool definitions from each server.
3. Run conflict resolution (namespacing).
4. Write everything to the SQLite registry.
5. Route call_tool requests to the correct upstream server.
6. Health-check loop (background).
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Optional

from aggregator.conflict import ConflictResolver, RawTool
from aggregator.mcp_client import MCPClientWrapper
from aggregator.registry import ServerRecord, ToolRegistry
from servers.config import get_server_configs, ServerConfig

log = logging.getLogger(__name__)


class AggregatorCore:
    def __init__(self):
        self.registry = ToolRegistry()
        self.resolver = ConflictResolver(self.registry)
        # name → MCPClientWrapper
        self._clients: dict[str, MCPClientWrapper] = {}
        # qualified_name → MCPClientWrapper
        self._tool_router: dict[str, MCPClientWrapper] = {}
        self._health_task: Optional[asyncio.Task] = None

    # ──────────────────────────── Startup ────────────────────────────

    async def startup(self):
        """Connect to all configured servers and build the registry."""
        configs: list[ServerConfig] = get_server_configs()
        log.info("Starting aggregator with %d configured servers", len(configs))

        # Persist server records
        for cfg in configs:
            self.registry.upsert_server(
                ServerRecord(
                    name=cfg.name,
                    transport=cfg.transport,
                    command=cfg.command,
                    args=cfg.args,
                    env=cfg.env,
                )
            )

        # Connect in parallel
        tasks = [self._connect_server(cfg) for cfg in configs]
        await asyncio.gather(*tasks, return_exceptions=True)

        # Build unified registry
        await self._build_registry()

        # Start background health checks
        self._health_task = asyncio.create_task(self._health_loop())

        connected = sum(1 for c in self._clients.values() if c.connected)
        log.info(
            "Aggregator ready: %d/%d servers connected, %d tools available",
            connected,
            len(configs),
            len(self._tool_router),
        )

    async def shutdown(self):
        if self._health_task:
            self._health_task.cancel()
        for client in self._clients.values():
            await client.disconnect()

    # ──────────────────────────── Connect ────────────────────────────

    async def _connect_server(self, cfg: ServerConfig):
        from mcp import StdioServerParameters

        params = StdioServerParameters(
            command=cfg.command,
            args=cfg.args,
            env=cfg.env or None,
        )
        client = MCPClientWrapper(
            name=cfg.name,
            params=params,
            priority=cfg.priority,
        )
        self._clients[cfg.name] = client
        ok = await client.connect()
        status = "connected" if ok else "error"
        self.registry.update_server_status(cfg.name, status)

    # ──────────────────────────── Registry ────────────────────────────

    async def _build_registry(self):
        """Harvest tools, resolve conflicts, write registry."""
        raw_tools: list[RawTool] = []
        for name, client in self._clients.items():
            if not client.connected:
                continue
            tools = await client.list_tools()
            for t in tools:
                raw_tools.append(
                    RawTool(
                        server_name=name,
                        name=t.name,
                        description=t.description or "",
                        input_schema=t.inputSchema if isinstance(t.inputSchema, dict)
                                     else (t.inputSchema.model_dump() if t.inputSchema else {}),
                        priority=client.priority,
                    )
                )

        records = self.resolver.resolve(raw_tools)
        for record in records:
            self.registry.upsert_tool(record)
            self.registry.update_server_status(
                record.server_name,
                "connected",
                tool_count=sum(1 for r in records if r.server_name == record.server_name),
            )

        # Build routing table
        self._tool_router = {}
        for record in records:
            client = self._clients.get(record.server_name)
            if client and client.connected:
                self._tool_router[record.qualified_name] = client

        log.info("Registry built: %d tools from %d servers", len(records), len(self._clients))

    # ──────────────────────────── Routing ────────────────────────────

    async def call_tool(self, qualified_name: str, arguments: dict) -> dict:
        """
        Route a tool call to the correct upstream server.
        qualified_name is ``server__tool`` format.
        """
        client = self._tool_router.get(qualified_name)
        if client is None:
            raise ValueError(f"Tool {qualified_name!r} not found in registry")

        tool_record = self.registry.get_tool(qualified_name)
        original_name = tool_record["original_name"] if tool_record else qualified_name.split("__", 1)[-1]

        t0 = time.monotonic()
        success = True
        error = None
        result = None
        try:
            result = await client.call_tool(original_name, arguments)
            return result
        except Exception as exc:
            success = False
            error = str(exc)
            raise
        finally:
            latency_ms = (time.monotonic() - t0) * 1000
            self.registry.record_execution(
                tool_name=qualified_name,
                arguments=arguments,
                result=result,
                success=success,
                latency_ms=latency_ms,
                error=error,
            )

    def get_tools(self) -> list[dict]:
        return self.registry.get_all_tools()

    def get_stats(self) -> dict:
        return self.registry.get_stats()

    # ──────────────────────────── Health ────────────────────────────

    async def _health_loop(self):
        """Ping each server every 30 seconds."""
        while True:
            await asyncio.sleep(30)
            for name, client in self._clients.items():
                if not client.connected:
                    # Attempt reconnect
                    log.info("[health] attempting reconnect: %s", name)
                    ok = await client.connect()
                    if ok:
                        await self._build_registry()
                    else:
                        self.registry.update_server_status(name, "offline")
                else:
                    # Lightweight ping via list_tools
                    tools = await client.list_tools()
                    status = "connected" if tools is not None else "offline"
                    self.registry.update_server_status(name, status, len(tools or []))
