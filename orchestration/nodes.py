"""
orchestration/nodes.py
LangGraph node implementations.

Nodes
-----
llm_call_node   — sends messages to Claude, extracts tool_use blocks
tool_call_node  — dispatches tool calls through AggregatorCore
router_node     — decides whether to call more tools or finish
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

import anthropic

from orchestration.state import WorkflowState

log = logging.getLogger(__name__)

_anthropic_client: anthropic.AsyncAnthropic | None = None


def _get_client() -> anthropic.AsyncAnthropic:
    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.AsyncAnthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY", "")
        )
    return _anthropic_client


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


# ──────────────────────────── LLM Node ───────────────────────────────────────

async def llm_call_node(state: WorkflowState, core) -> WorkflowState:
    """Call Claude with the current message history and available tools."""
    messages = state.get("messages", [])
    tools = core.get_tools()
    tool_specs = _build_tool_specs(tools)

    state.setdefault("steps", []).append({"node": "llm_call", "tool_count": len(tool_specs)})
    state["step_count"] = state.get("step_count", 0) + 1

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
