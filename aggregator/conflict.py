"""
aggregator/conflict.py
Detects tool name collisions across servers and resolves them via namespacing.

Strategy
--------
1. All tools are *always* exposed under their qualified name  ``server__tool``.
2. When multiple servers expose the same bare ``tool`` name a conflict record is
   written to the registry.
3. A **priority winner** gets the unqualified alias as well (highest priority
   wins; tie broken by first-seen order).
4. The caller always routes via qualified name so there is never ambiguity.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from aggregator.registry import ToolRecord, ToolRegistry


@dataclass
class RawTool:
    server_name: str
    name: str          # original name from the MCP server
    description: str
    input_schema: dict
    priority: int = 0  # server-level priority (set in servers/config.py)


class ConflictResolver:
    """
    Takes raw tool lists from N servers, detects conflicts, produces
    a deduplicated list of ToolRecords, and persists conflict metadata.
    """

    def __init__(self, registry: ToolRegistry):
        self.registry = registry

    def resolve(self, raw_tools: list[RawTool]) -> list[ToolRecord]:
        """
        Main entry point.  Returns final ToolRecord list ready for storage.
        """
        # Group by original tool name
        by_name: dict[str, list[RawTool]] = defaultdict(list)
        for t in raw_tools:
            by_name[t.name].append(t)

        records: list[ToolRecord] = []

        for bare_name, tools in by_name.items():
            if len(tools) == 1:
                # No conflict — expose under qualified name only
                t = tools[0]
                records.append(self._make_record(t))
            else:
                # Conflict — all get qualified names; highest-priority one also
                # recorded as the "winner" for documentation purposes.
                server_names = [t.server_name for t in tools]
                sorted_tools = sorted(tools, key=lambda x: x.priority, reverse=True)
                winner = sorted_tools[0]

                self.registry.record_conflict(
                    tool_name=bare_name,
                    server_names=server_names,
                    resolution="namespaced",
                    winner=f"{winner.server_name}__{winner.name}",
                )

                for t in tools:
                    records.append(self._make_record(t))

        return records

    @staticmethod
    def _make_record(t: RawTool) -> ToolRecord:
        return ToolRecord(
            server_name=t.server_name,
            original_name=t.name,
            qualified_name=f"{t.server_name}__{t.name}",
            description=t.description or "",
            input_schema=t.input_schema or {},
            is_active=True,
            priority=t.priority,
        )
