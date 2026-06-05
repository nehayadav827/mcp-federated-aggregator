"""
orchestration/state.py
TypedDict for LangGraph WorkflowState.
"""
from __future__ import annotations

from typing import Any, Optional, TypedDict


class WorkflowState(TypedDict, total=False):
    # Conversation / LLM messages (OpenAI-style list)
    messages: list[dict]

    # Accumulated tool results  {qualified_name: result}
    tool_results: dict[str, Any]

    # Which tools have been called so far
    called_tools: list[str]

    # Current LLM response text
    llm_response: str

    # Final output of the workflow
    final_output: Any

    # Metadata / bookkeeping
    workflow_name: str
    step_count: int
    error: Optional[str]
    steps: list[dict]   # audit trail of every step

    # Internal orchestration fields
    _pending_tool_calls: list[dict]
    _fallback_params: dict[str, Any]
