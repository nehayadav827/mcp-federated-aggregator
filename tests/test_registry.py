"""tests/test_registry.py"""
import json
import tempfile
from pathlib import Path

import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from aggregator.registry import ServerRecord, ToolRecord, ToolRegistry


@pytest.fixture
def registry(tmp_path):
    db = tmp_path / "test.db"
    # Copy schema
    schema_src = Path(__file__).parent.parent / "db" / "schema.sql"
    reg = ToolRegistry(db_path=db)
    return reg


def test_upsert_and_get_server(registry):
    rec = ServerRecord(name="test-srv", transport="stdio", command="python", args=[], env={})
    registry.upsert_server(rec)
    servers = registry.get_all_servers()
    assert any(s["name"] == "test-srv" for s in servers)


def test_upsert_and_get_tool(registry):
    registry.upsert_server(ServerRecord("srv", "stdio", "python", [], {}))
    rec = ToolRecord(
        server_name="srv",
        original_name="my_tool",
        qualified_name="srv__my_tool",
        description="A tool",
        input_schema={"type": "object"},
    )
    registry.upsert_tool(rec)
    tools = registry.get_all_tools()
    assert any(t["qualified_name"] == "srv__my_tool" for t in tools)


def test_get_tool_by_qualified_name(registry):
    registry.upsert_server(ServerRecord("s2", "stdio", "python", [], {}))
    registry.upsert_tool(ToolRecord("s2", "alpha", "s2__alpha", "desc", {}))
    t = registry.get_tool("s2__alpha")
    assert t is not None
    assert t["original_name"] == "alpha"


def test_record_conflict(registry):
    registry.record_conflict("search", ["srv-a", "srv-b"], "namespaced", "srv-a__search")
    conflicts = registry.get_all_conflicts()
    assert len(conflicts) == 1
    assert conflicts[0]["tool_name"] == "search"
    assert "srv-a" in conflicts[0]["server_names"]


def test_stats(registry):
    stats = registry.get_stats()
    assert "connected_servers" in stats
    assert "active_tools" in stats
    assert "conflicts_resolved" in stats


def test_deactivate_server_tools(registry):
    registry.upsert_server(ServerRecord("gone", "stdio", "python", [], {}))
    registry.upsert_tool(ToolRecord("gone", "t1", "gone__t1", "", {}))
    registry.deactivate_server_tools("gone")
    tools = registry.get_all_tools(active_only=True)
    assert not any(t["server_name"] == "gone" for t in tools)
