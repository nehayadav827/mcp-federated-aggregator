"""api/routes/tools.py — Tool listing and calling endpoints."""
from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from api.models import ToolCallRequest, ToolCallResponse, ToolSchema

router = APIRouter(prefix="/tools", tags=["tools"])


def get_core(request: Request):
    return request.app.state.core


@router.get("", response_model=list[ToolSchema])
async def list_tools(
    server: Optional[str] = None,
    request: Request = None,
):
    """List all aggregated tools. Optionally filter by server name."""
    core = get_core(request)
    tools = core.get_tools()
    if server:
        tools = [t for t in tools if t["server_name"] == server]
    return tools


@router.get("/{qualified_name}", response_model=ToolSchema)
async def get_tool(qualified_name: str, request: Request):
    """Get metadata for a specific tool."""
    core = get_core(request)
    tool = core.registry.get_tool(qualified_name)
    if not tool:
        raise HTTPException(status_code=404, detail=f"Tool '{qualified_name}' not found")
    return tool


@router.post("/{qualified_name}/call", response_model=ToolCallResponse)
async def call_tool(
    qualified_name: str,
    body: ToolCallRequest,
    request: Request,
):
    """Call a tool by its qualified name."""
    core = get_core(request)
    t0 = time.monotonic()
    try:
        result = await core.call_tool(qualified_name, body.arguments)
        latency_ms = (time.monotonic() - t0) * 1000
        return ToolCallResponse(
            tool=qualified_name,
            success=not result.get("isError", False),
            content=result.get("content", []),
            latency_ms=round(latency_ms, 2),
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        latency_ms = (time.monotonic() - t0) * 1000
        return ToolCallResponse(
            tool=qualified_name,
            success=False,
            content=[],
            latency_ms=round(latency_ms, 2),
            error=str(exc),
        )
