"""
aggregator/registry.py
SQLite-backed tool registry. Stores servers, tools, conflicts, and execution history.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent.parent / "db" / "aggregator.db"
SCHEMA_PATH = Path(__file__).parent.parent / "db" / "schema.sql"


@dataclass
class ToolRecord:
    server_name: str
    original_name: str
    qualified_name: str
    description: str
    input_schema: dict
    is_active: bool = True
    priority: int = 0


@dataclass
class ServerRecord:
    name: str
    transport: str
    command: Optional[str]
    args: list
    env: dict
    status: str = "pending"
    tool_count: int = 0


class ToolRegistry:
    """SQLite-backed registry for all discovered tools and servers."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        schema = SCHEMA_PATH.read_text()
        with self._conn() as conn:
            conn.executescript(schema)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ──────────────────────────── Servers ────────────────────────────

    def upsert_server(self, record: ServerRecord):
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO servers (name, transport, command, args, env, status)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    status=excluded.status,
                    last_seen=CURRENT_TIMESTAMP
                """,
                (
                    record.name,
                    record.transport,
                    record.command,
                    json.dumps(record.args),
                    json.dumps(record.env),
                    record.status,
                ),
            )

    def update_server_status(self, name: str, status: str, tool_count: int = 0):
        with self._conn() as conn:
            conn.execute(
                """UPDATE servers SET status=?, tool_count=?, last_seen=CURRENT_TIMESTAMP
                   WHERE name=?""",
                (status, tool_count, name),
            )

    def get_all_servers(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM servers ORDER BY name").fetchall()
            return [dict(r) for r in rows]

    # ──────────────────────────── Tools ────────────────────────────

    def upsert_tool(self, record: ToolRecord):
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO tools
                    (server_name, original_name, qualified_name, description, input_schema, is_active, priority)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(qualified_name) DO UPDATE SET
                    description=excluded.description,
                    input_schema=excluded.input_schema,
                    is_active=excluded.is_active
                """,
                (
                    record.server_name,
                    record.original_name,
                    record.qualified_name,
                    record.description,
                    json.dumps(record.input_schema),
                    int(record.is_active),
                    record.priority,
                ),
            )

    def get_all_tools(self, active_only: bool = True) -> list[dict]:
        with self._conn() as conn:
            query = "SELECT * FROM tools"
            if active_only:
                query += " WHERE is_active=1"
            query += " ORDER BY server_name, qualified_name"
            rows = conn.execute(query).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["input_schema"] = json.loads(d["input_schema"] or "{}")
                result.append(d)
            return result

    def get_tool(self, qualified_name: str) -> Optional[dict]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM tools WHERE qualified_name=? AND is_active=1",
                (qualified_name,),
            ).fetchone()
            if row:
                d = dict(row)
                d["input_schema"] = json.loads(d["input_schema"] or "{}")
                return d
        return None

    def deactivate_server_tools(self, server_name: str):
        with self._conn() as conn:
            conn.execute(
                "UPDATE tools SET is_active=0 WHERE server_name=?", (server_name,)
            )

    # ──────────────────────────── Conflicts ────────────────────────────

    def record_conflict(self, tool_name: str, server_names: list[str], resolution: str, winner: str):
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO conflicts (tool_name, server_names, resolution, winner)
                VALUES (?, ?, ?, ?)
                """,
                (tool_name, json.dumps(server_names), resolution, winner),
            )

    def get_all_conflicts(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM conflicts ORDER BY created_at DESC"
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["server_names"] = json.loads(d["server_names"])
                result.append(d)
            return result

    # ──────────────────────────── Executions ────────────────────────────

    def record_execution(
        self,
        tool_name: str,
        arguments: dict,
        result: object,
        success: bool,
        latency_ms: float,
        error: Optional[str] = None,
    ):
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO executions (tool_name, arguments, result, success, latency_ms, error)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    tool_name,
                    json.dumps(arguments),
                    json.dumps(result) if result is not None else None,
                    int(success),
                    latency_ms,
                    error,
                ),
            )

    def record_workflow(
        self,
        workflow_name: str,
        input_data: dict,
        output_data: object,
        steps: list,
        success: bool,
        latency_ms: float,
    ):
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO workflows (workflow_name, input, output, steps, success, latency_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    workflow_name,
                    json.dumps(input_data),
                    json.dumps(output_data) if output_data is not None else None,
                    json.dumps(steps),
                    int(success),
                    latency_ms,
                ),
            )

    def get_stats(self) -> dict:
        with self._conn() as conn:
            servers     = conn.execute("SELECT COUNT(*) FROM servers WHERE status='connected'").fetchone()[0]
            total_tools = conn.execute("SELECT COUNT(*) FROM tools WHERE is_active=1").fetchone()[0]
            conflicts   = conn.execute("SELECT COUNT(*) FROM conflicts").fetchone()[0]
            executions  = conn.execute("SELECT COUNT(*) FROM executions").fetchone()[0]
            workflows   = conn.execute("SELECT COUNT(*) FROM workflows").fetchone()[0]
            return {
                "connected_servers": servers,
                "active_tools": total_tools,
                "conflicts_resolved": conflicts,
                "total_executions": executions,
                "total_workflows": workflows,
            }

    def get_execution_history(self, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM executions ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["arguments"] = json.loads(d["arguments"] or "{}")
                result.append(d)
            return result
