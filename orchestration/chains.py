"""
orchestration/chains.py
Pre-built demo workflow chains.

Each chain is a named set of initial messages that drives the LangGraph
agent toward a specific multi-tool outcome.

Available chains
----------------
echo_reverse        : echo → reverse (basic 2-step dependency chain)
math_pipeline       : add → multiply → compute (chained math)
file_analysis       : filesystem read → LLM analysis → word_count
time_and_hash       : get_time → hash the result (demonstrates chaining)
"""
from __future__ import annotations


def get_chain_input(chain_name: str, user_input: dict) -> list[dict]:
    """
    Returns the initial messages list for a named chain.

    Parameters
    ----------
    chain_name  : one of the chains listed in CHAIN_REGISTRY
    user_input  : free-form dict; keys depend on the chain
    """
    if chain_name not in CHAIN_REGISTRY:
        raise ValueError(
            f"Unknown chain: {chain_name!r}. Available: {list(CHAIN_REGISTRY)}"
        )
    return CHAIN_REGISTRY[chain_name](user_input)


def _echo_reverse_chain(inp: dict) -> list[dict]:
    text = inp.get("text", "Hello, MCP Aggregator!")
    return [
        {
            "role": "user",
            "content": (
                f"Please do the following two steps in order:\n"
                f"1. Use the echo-server__echo tool to echo this text: '{text}'\n"
                f"2. Use the echo-server__reverse_string tool to reverse the same text.\n"
                f"Show me both results and explain the dependency chain."
            ),
        }
    ]


def _math_pipeline_chain(inp: dict) -> list[dict]:
    a = inp.get("a", 12)
    b = inp.get("b", 7)
    c = inp.get("c", 3)
    return [
        {
            "role": "user",
            "content": (
                f"Run a math pipeline:\n"
                f"Step 1: Add {a} and {b} using math-server__add.\n"
                f"Step 2: Multiply the result from Step 1 by {c} using math-server__multiply.\n"
                f"Step 3: Compute 'sqrt({a}) + {b}' using math-server__compute_expression.\n"
                f"Show all intermediate results and the final answer."
            ),
        }
    ]


def _file_analysis_chain(inp: dict) -> list[dict]:
    path = inp.get("path", "README.md")
    return [
        {
            "role": "user",
            "content": (
                f"Please analyze the file at path '{path}':\n"
                f"1. Read the file using filesystem__read_file.\n"
                f"2. Count its words using echo-server__word_count.\n"
                f"3. Provide a brief summary of the content and the word count."
            ),
        }
    ]


def _time_and_hash_chain(inp: dict) -> list[dict]:
    return [
        {
            "role": "user",
            "content": (
                "Please demonstrate a dependency chain:\n"
                "1. Get the current time using utility-server__get_time.\n"
                "2. Hash that timestamp using utility-server__hash_text with sha256.\n"
                "3. Show both values and explain how the output of step 1 became the input of step 2."
            ),
        }
    ]


def _search_conflict_demo(inp: dict) -> list[dict]:
    query = inp.get("query", "aggregator")
    return [
        {
            "role": "user",
            "content": (
                f"Demonstrate conflict resolution: both math-server and utility-server have a 'search' tool. "
                f"Call BOTH of them — math-server__search and utility-server__search — with the query '{query}', "
                f"and show how the aggregator routes each call to the correct server using namespaced names."
            ),
        }
    ]


CHAIN_REGISTRY = {
    "echo_reverse":       _echo_reverse_chain,
    "math_pipeline":      _math_pipeline_chain,
    "file_analysis":      _file_analysis_chain,
    "time_and_hash":      _time_and_hash_chain,
    "conflict_demo":      _search_conflict_demo,
}
