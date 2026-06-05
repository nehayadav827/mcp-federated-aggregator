"""
orchestration/nodes.py
LangGraph node implementations.

Nodes
-----
llm_call_node   — sends messages to Claude or runs deterministic fallback
tool_call_node  — dispatches tool calls through AggregatorCore
router_node     — decides whether to call more tools or finish

When ANTHROPIC_API_KEY is not configured, the graph still runs. The fallback
path below uses hard-coded workflow plans and the same tool_call_node execution
path, so workflows remain fully offline and keep the same API response shape.
"""
from __future__ import annotations

import logging
import os
from typing import Any

from orchestration.state import WorkflowState

log = logging.getLogger(__name__)

_anthropic_client: Any | None = None


def _get_client() -> Any:
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic

        _anthropic_client = anthropic.AsyncAnthropic(
            api_key=os.environ["ANTHROPIC_API_KEY"]
        )
    return _anthropic_client


def _has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


# ──────────────────────────── Helpers ────────────────────────────────────────

def _build_tool_specs(tools: list[dict]) -> list[dict]:
    """Convert registry tool records to Anthropic tool_choice format."""
    specs = []
    for t in tools:
        specs.append(
            {
                "name": t["qualified_name"],
                "description": f"[{t['server_name']}] {t['description']}",
                "input_schema": t["input_schema"] or {"type": "object", "properties": {}},
            }
        )
    return specs


def _first_user_text(messages: list[dict]) -> str:
    for message in messages:
        if message.get("role") == "user":
            content = message.get("content", "")
            return content if isinstance(content, str) else str(content)
    return ""


def _extract_quoted(text: str) -> str:
    import re

    match = re.search(r"'([^']+)'", text)
    return match.group(1) if match else ""


def _extract_numbers(text: str, defaults: tuple[float, float, float]) -> tuple[float, float, float]:
    import re

    number = r"(-?\d+(?:\.\d+)?)"
    add_match = re.search(rf"Add {number} and {number}", text, re.IGNORECASE)
    multiply_match = re.search(rf"by {number} using math-server__multiply", text, re.IGNORECASE)

    result = list(defaults)
    if add_match:
        result[0] = float(add_match.group(1))
        result[1] = float(add_match.group(2))
    if multiply_match:
        result[2] = float(multiply_match.group(1))
    return result[0], result[1], result[2]


def _as_number(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _fallback_initial_tool_calls(workflow_name: str, messages: list[dict], state: WorkflowState) -> list[dict]:
    """
    First fallback scheduling pass.

    Batch-independent workflows can enqueue all tools immediately. Chained
    workflows enqueue only the first tool here; later passes call
    _fallback_next_tool_call() after real tool_results are available.
    """
    text = _first_user_text(messages)

    if workflow_name == "echo_reverse":
        value = _extract_quoted(text) or "Hello, MCP Aggregator!"
        return [
            {"id": "fallback-1", "name": "echo-server__echo", "input": {"text": value}},
            {"id": "fallback-2", "name": "echo-server__reverse_string", "input": {"text": value}},
        ]

    if workflow_name == "math_pipeline":
        a, b, c = _extract_numbers(text, defaults=(12, 7, 3))
        state["_fallback_params"] = {"a": a, "b": b, "c": c}
        return [
            {"id": "fallback-1", "name": "math-server__add", "input": {"numbers": [a, b]}},
        ]

    if workflow_name == "time_and_hash":
        return [
            {"id": "fallback-1", "name": "utility-server__get_time", "input": {}},
        ]

    if workflow_name == "conflict_demo":
        query = _extract_quoted(text) or "aggregator"
        return [
            {"id": "fallback-1", "name": "math-server__search", "input": {"query": query}},
            {"id": "fallback-2", "name": "utility-server__search", "input": {"query": query}},
        ]

    return []


def _fallback_next_tool_call(state: WorkflowState) -> dict | None:
    """
    Schedule the next fallback tool after reading actual prior tool results.

    This is what makes math_pipeline and time_and_hash genuine dependency
    chains: downstream inputs are built from tool_results written by
    tool_call_node, not from values precomputed before execution.
    """
    workflow_name = state.get("workflow_name", "")
    tool_results = state.get("tool_results", {})
    called_tools = state.get("called_tools", [])
    params = state.get("_fallback_params", {})

    if workflow_name == "math_pipeline":
        if called_tools == ["math-server__add"]:
            add_result = _as_number(tool_results.get("math-server__add"))
            c = _as_number(params.get("c"), default=3.0)
            return {
                "id": "fallback-2",
                "name": "math-server__multiply",
                "input": {"numbers": [add_result, c]},
            }

        if called_tools == ["math-server__add", "math-server__multiply"]:
            add_result = tool_results.get("math-server__add", "0")
            multiply_result = tool_results.get("math-server__multiply", "0")
            return {
                "id": "fallback-3",
                "name": "math-server__compute_expression",
                "input": {"expression": f"sqrt({add_result}) + {multiply_result}"},
            }

    if workflow_name == "time_and_hash" and called_tools == ["utility-server__get_time"]:
        timestamp = tool_results.get("utility-server__get_time", "")
        return {
            "id": "fallback-2",
            "name": "utility-server__hash_text",
            "input": {"text": timestamp, "algorithm": "sha256"},
        }

    return None


def _fallback_summary(state: WorkflowState) -> str:
    workflow_name = state.get("workflow_name", "")
    tool_results = state.get("tool_results", {})
    called_tools = state.get("called_tools", [])

    if not tool_results:
        return f"Fallback workflow '{workflow_name}' completed with no tool results."

    lines = [f"Fallback workflow '{workflow_name}' completed.\n"]
    for tool_name in called_tools:
        result = tool_results.get(tool_name, "(no result)")
        lines.append(f"- {tool_name}:\n  {result}")
    return "\n".join(lines)


# ──────────────────────────── LLM Node ───────────────────────────────────────

async def llm_call_node(state: WorkflowState, core) -> WorkflowState:
    """Call Claude when configured; otherwise run deterministic fallback."""
    messages = state.get("messages", [])
    previous_step_count = state.get("step_count", 0)

    state.setdefault("steps", []).append({"node": "llm_call"})
    state["step_count"] = previous_step_count + 1

    if not _has_api_key():
        state["steps"][-1]["mode"] = "fallback"

        if previous_step_count == 0:
            pending = _fallback_initial_tool_calls(state.get("workflow_name", ""), messages, state)
        else:
            next_call = _fallback_next_tool_call(state)
            pending = [next_call] if next_call else []

        state["_pending_tool_calls"] = pending
        state["steps"][-1]["pending_tools"] = [call["name"] for call in pending]

        if not pending:
            state["llm_response"] = _fallback_summary(state)

        return state

    tools = core.get_tools()
    tool_specs = _build_tool_specs(tools)
    state["steps"][-1]["mode"] = "anthropic"
    state["steps"][-1]["tool_count"] = len(tool_specs)

    try:
        client = _get_client()
        response = await client.messages.create(
            model="claude-opus-4-5",
            max_tokens=4096,
            tools=tool_specs if tool_specs else [],
            messages=messages,
            system=(
                "You are an orchestration agent with access to a unified tool registry "
                "aggregating tools from multiple MCP servers. Tool names follow the pattern "
                "'server__tool_name'. Use the most appropriate tool for each task. "
                "When done, provide a clear summary of what was accomplished."
            ),
        )

        # Parse response
        text_blocks = []
        tool_use_blocks = []
        for block in response.content:
            if block.type == "text":
                text_blocks.append(block.text)
            elif block.type == "tool_use":
                tool_use_blocks.append(block)

        state["llm_response"] = "\n".join(text_blocks)

        # Add assistant turn to message history
        messages.append({"role": "assistant", "content": response.content})
        state["messages"] = messages

        # Store pending tool calls for tool_call_node
        state["_pending_tool_calls"] = [
            {"id": b.id, "name": b.name, "input": b.input} for b in tool_use_blocks
        ]

        state["steps"][-1]["stop_reason"] = response.stop_reason
        state["steps"][-1]["pending_tools"] = [b.name for b in tool_use_blocks]

    except Exception as exc:
        log.error("llm_call_node error: %s", exc)
        state["error"] = str(exc)
        state["_pending_tool_calls"] = []

    return state


# ──────────────────────────── Tool Node ──────────────────────────────────────

async def tool_call_node(state: WorkflowState, core) -> WorkflowState:
    """Execute all pending tool calls and add results to messages."""
    pending = state.get("_pending_tool_calls", [])
    if not pending:
        return state

    tool_results = state.get("tool_results", {})
    called_tools = state.get("called_tools", [])
    messages = state.get("messages", [])

    # Build the tool_result turn
    result_content = []
    for call in pending:
        name = call["name"]
        inp = call["input"]
        tool_call_id = call["id"]
        try:
            result = await core.call_tool(name, inp)
            # Flatten content blocks to text
            text = " ".join(
                b.get("text", "") for b in result.get("content", []) if b.get("type") == "text"
            )
            tool_results[name] = text
            called_tools.append(name)
            result_content.append({
                "type": "tool_result",
                "tool_use_id": tool_call_id,
                "content": text or "(empty result)",
            })
            state.setdefault("steps", []).append(
                {"node": "tool_call", "tool": name, "success": True}
            )
        except Exception as exc:
            error_msg = f"Error calling {name}: {exc}"
            tool_results[name] = error_msg
            result_content.append({
                "type": "tool_result",
                "tool_use_id": tool_call_id,
                "content": error_msg,
                "is_error": True,
            })
            state.setdefault("steps", []).append(
                {"node": "tool_call", "tool": name, "success": False, "error": str(exc)}
            )

    messages.append({"role": "user", "content": result_content})
    state["messages"] = messages
    state["tool_results"] = tool_results
    state["called_tools"] = called_tools
    state["_pending_tool_calls"] = []

    return state


# ──────────────────────────── Router Node ────────────────────────────────────

def router_node(state: WorkflowState) -> str:
    """
    Decides next step.
    Returns 'tool_call' | 'end'
    """
    pending = state.get("_pending_tool_calls", [])
    step_count = state.get("step_count", 0)
    error = state.get("error")

    if error:
        return "end"
    if step_count >= 10:          # safety circuit-breaker
        return "end"
    if pending:
        return "tool_call"
    return "end"
