"""api/models.py — Pydantic request/response schemas."""
from __future__ import annotations
from typing import Any, Optional
from pydantic import BaseModel


class ToolCallRequest(BaseModel):
    arguments: dict[str, Any] = {}


class ToolCallResponse(BaseModel):
    tool: str
    success: bool
    content: list[dict]
    latency_ms: Optional[float] = None
    error: Optional[str] = None


class WorkflowRunRequest(BaseModel):
    workflow: str
    input: dict[str, Any] = {}


class WorkflowRunResponse(BaseModel):
    workflow: str
    success: bool
    output: Any
    steps: list[dict]
    latency_ms: float
    error: Optional[str] = None


class ToolSchema(BaseModel):
    qualified_name: str
    original_name: str
    server_name: str
    description: str
    input_schema: dict
    is_active: bool
    priority: int


class ConflictSchema(BaseModel):
    id: int
    tool_name: str
    server_names: list[str]
    resolution: str
    winner: Optional[str]
    created_at: str


class StatsSchema(BaseModel):
    connected_servers: int
    active_tools: int
    conflicts_resolved: int
    total_executions: int
    total_workflows: int
