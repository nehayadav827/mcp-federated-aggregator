"""api/routes/registry.py — Registry inspection endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Request

from api.models import ConflictSchema, StatsSchema

router = APIRouter(prefix="/registry", tags=["registry"])


@router.get("/stats", response_model=StatsSchema)
async def get_stats(request: Request):
    """Aggregation statistics."""
    core = request.app.state.core
    return core.get_stats()


@router.get("/conflicts", response_model=list[ConflictSchema])
async def get_conflicts(request: Request):
    """All detected tool name conflicts and how they were resolved."""
    core = request.app.state.core
    return core.registry.get_all_conflicts()


@router.get("/servers")
async def get_servers(request: Request):
    """All configured servers and their current status."""
    core = request.app.state.core
    return core.registry.get_all_servers()


@router.get("/history")
async def get_execution_history(request: Request, limit: int = 50):
    """Recent tool execution history."""
    core = request.app.state.core
    return core.registry.get_execution_history(limit=limit)
