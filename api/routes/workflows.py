"""api/routes/workflows.py — Workflow execution endpoints."""
from __future__ import annotations

import json
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from api.models import WorkflowRunRequest, WorkflowRunResponse
from orchestration.chains import CHAIN_REGISTRY, get_chain_input
from orchestration.graph import build_graph
from orchestration.state import WorkflowState

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("")
async def list_workflows():
    """List all available pre-built workflow chains."""
    return {
        "workflows": list(CHAIN_REGISTRY.keys()),
        "description": {
            "echo_reverse":  "echo text → reverse it (2-step dependency chain)",
            "math_pipeline": "add → multiply → compute_expression (3-step math chain)",
            "file_analysis": "read file → word_count → LLM summary",
            "time_and_hash": "get_time → hash the timestamp (output chaining demo)",
            "conflict_demo": "call BOTH search tools to show namespaced routing",
        },
    }


@router.post("/run", response_model=WorkflowRunResponse)
async def run_workflow(body: WorkflowRunRequest, request: Request):
    """Run a named workflow chain synchronously."""
    core = request.app.state.core

    if body.workflow not in CHAIN_REGISTRY:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown workflow: {body.workflow!r}. Available: {list(CHAIN_REGISTRY)}",
        )

    t0 = time.monotonic()
    try:
        messages = get_chain_input(body.workflow, body.input)
        initial_state: WorkflowState = {
            "messages": messages,
            "tool_results": {},
            "called_tools": [],
            "workflow_name": body.workflow,
            "step_count": 0,
            "steps": [],
        }

        graph = build_graph(core)
        final_state = await graph.ainvoke(initial_state)
        latency_ms = (time.monotonic() - t0) * 1000

        output = final_state.get("llm_response") or final_state.get("final_output")
        steps = final_state.get("steps", [])

        # Persist to DB
        core.registry.record_workflow(
            workflow_name=body.workflow,
            input_data=body.input,
            output_data=output,
            steps=steps,
            success=not bool(final_state.get("error")),
            latency_ms=latency_ms,
        )

        return WorkflowRunResponse(
            workflow=body.workflow,
            success=not bool(final_state.get("error")),
            output=output,
            steps=steps,
            latency_ms=round(latency_ms, 2),
            error=final_state.get("error"),
        )
    except Exception as exc:
        latency_ms = (time.monotonic() - t0) * 1000
        return WorkflowRunResponse(
            workflow=body.workflow,
            success=False,
            output=None,
            steps=[],
            latency_ms=round(latency_ms, 2),
            error=str(exc),
        )


@router.post("/run/stream")
async def run_workflow_stream(body: WorkflowRunRequest, request: Request):
    """Run a workflow and stream step-by-step events via SSE."""
    core = request.app.state.core

    if body.workflow not in CHAIN_REGISTRY:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown workflow: {body.workflow!r}",
        )

    async def event_generator():
        messages = get_chain_input(body.workflow, body.input)
        initial_state: WorkflowState = {
            "messages": messages,
            "tool_results": {},
            "called_tools": [],
            "workflow_name": body.workflow,
            "step_count": 0,
            "steps": [],
        }

        yield f"data: {json.dumps({'event': 'start', 'workflow': body.workflow})}\n\n"

        graph = build_graph(core)
        async for chunk in graph.astream(initial_state):
            for node_name, state_update in chunk.items():
                steps = state_update.get("steps", [])
                last_step = steps[-1] if steps else {}
                payload = {
                    "event": "step",
                    "node": node_name,
                    "step": last_step,
                    "called_tools": state_update.get("called_tools", []),
                }
                yield f"data: {json.dumps(payload)}\n\n"

        yield f"data: {json.dumps({'event': 'done'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/history")
async def workflow_history(request: Request, limit: int = 20):
    """Recent workflow execution history."""
    core = request.app.state.core
    with core.registry._conn() as conn:
        rows = conn.execute(
            "SELECT * FROM workflows ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
