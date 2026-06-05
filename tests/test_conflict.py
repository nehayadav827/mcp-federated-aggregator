"""tests/test_conflict.py"""
import tempfile
from pathlib import Path

import pytest
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from aggregator.conflict import ConflictResolver, RawTool
from aggregator.registry import ToolRegistry


@pytest.fixture
def resolver(tmp_path):
    registry = ToolRegistry(db_path=tmp_path / "test.db")
    return ConflictResolver(registry)


def make_tool(server, name, priority=0):
    return RawTool(server_name=server, name=name, description=f"{name} desc", input_schema={}, priority=priority)


def test_no_conflict_single_server(resolver):
    raw = [make_tool("s1", "echo"), make_tool("s1", "reverse")]
    records = resolver.resolve(raw)
    assert len(records) == 2
    names = {r.qualified_name for r in records}
    assert "s1__echo" in names
    assert "s1__reverse" in names


def test_conflict_creates_namespaced_records(resolver):
    raw = [make_tool("s1", "search"), make_tool("s2", "search")]
    records = resolver.resolve(raw)
    # Both servers get qualified names
    names = {r.qualified_name for r in records}
    assert "s1__search" in names
    assert "s2__search" in names


def test_conflict_stored_in_registry(resolver):
    raw = [make_tool("a", "find"), make_tool("b", "find"), make_tool("c", "find")]
    resolver.resolve(raw)
    conflicts = resolver.registry.get_all_conflicts()
    assert len(conflicts) == 1
    assert conflicts[0]["tool_name"] == "find"
    assert len(conflicts[0]["server_names"]) == 3


def test_priority_winner(resolver):
    raw = [make_tool("low", "search", priority=0), make_tool("high", "search", priority=10)]
    resolver.resolve(raw)
    conflicts = resolver.registry.get_all_conflicts()
    # winner should be high-priority server
    assert conflicts[0]["winner"] == "high__search"


def test_no_duplicate_qualified_names(resolver):
    raw = [make_tool("s1", "a"), make_tool("s2", "a"), make_tool("s3", "b")]
    records = resolver.resolve(raw)
    names = [r.qualified_name for r in records]
    assert len(names) == len(set(names)), "Duplicate qualified names!"
