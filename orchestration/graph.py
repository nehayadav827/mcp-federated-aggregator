"""
orchestration/graph.py
Builds the LangGraph StateGraph for the agentic workflow.

Graph topology
--------------
  START → llm_call → router → tool_call → llm_call (loop)
                            ↘ END
"""
from __future__ import annotations

import functools
import logging

from langgraph.graph import END, START, StateGraph

from orchestration.nodes import llm_call_node, router_node, tool_call_node
from orchestration.state import WorkflowState

log = logging.getLogger(__name__)


def build_graph(core):
    """
    Build and compile the StateGraph.

    Parameters
    ----------
    core : AggregatorCore
        The aggregator instance used for tool routing.
    """
    # Bind core into node functions
    bound_llm  = functools.partial(llm_call_node, core=core)
    bound_tool = functools.partial(tool_call_node, core=core)

    graph = StateGraph(WorkflowState)

    # Add nodes
    graph.add_node("llm_call",  bound_llm)
    graph.add_node("tool_call", bound_tool)

    # Edges
    graph.add_edge(START, "llm_call")

    graph.add_conditional_edges(
        "llm_call",
        router_node,
        {
            "tool_call": "tool_call",
            "end": END,
        },
    )

    graph.add_edge("tool_call", "llm_call")

    return graph.compile()
