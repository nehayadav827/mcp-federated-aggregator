"""
demo/run_demos.py
Automated demo script — runs all scenarios and prints formatted results.

Usage
-----
  # server must already be running on :8000
  python demo/run_demos.py

  # or start server + demos together:
  python demo/run_demos.py --start-server
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

BASE = "http://localhost:8000"
WIDTH = 72


def hr(char="─"):
    print(char * WIDTH)


def section(title: str):
    hr("═")
    print(f"  {title}")
    hr("═")


def ok(label: str, val=None):
    suffix = f": {val}" if val is not None else ""
    print(f"  ✅ {label}{suffix}")


def fail(label: str, reason=""):
    print(f"  ❌ {label}: {reason}")


async def demo_stats(client: httpx.AsyncClient):
    section("1 ▸ Aggregator Stats")
    r = await client.get(f"{BASE}/registry/stats")
    stats = r.json()
    ok("connected_servers",  stats["connected_servers"])
    ok("active_tools",       stats["active_tools"])
    ok("conflicts_resolved", stats["conflicts_resolved"])
    ok("total_executions",   stats["total_executions"])


async def demo_tool_list(client: httpx.AsyncClient):
    section("2 ▸ Tool Registry (first 10 tools)")
    r = await client.get(f"{BASE}/tools")
    tools = r.json()
    for t in tools[:10]:
        print(f"   {t['qualified_name']:40}  [{t['server_name']}]")
    if len(tools) > 10:
        print(f"   … and {len(tools) - 10} more")


async def demo_call_echo(client: httpx.AsyncClient):
    section("3 ▸ Direct Tool Call: echo-server__echo")
    payload = {"arguments": {"text": "Hello from MCP Aggregator!"}}
    r = await client.post(f"{BASE}/tools/echo-server__echo/call", json=payload)
    resp = r.json()
    if resp.get("success"):
        ok("echo result", resp["content"][0]["text"] if resp["content"] else "(empty)")
    else:
        fail("echo", resp.get("error"))


async def demo_call_math(client: httpx.AsyncClient):
    section("4 ▸ Direct Tool Call: math-server__compute_expression")
    payload = {"arguments": {"expression": "sqrt(144) + 2**3"}}
    r = await client.post(f"{BASE}/tools/math-server__compute_expression/call", json=payload)
    resp = r.json()
    if resp.get("success"):
        ok("expression result", resp["content"][0]["text"] if resp["content"] else "(empty)")
    else:
        fail("compute_expression", resp.get("error"))


async def demo_conflicts(client: httpx.AsyncClient):
    section("5 ▸ Conflict Resolution")
    r = await client.get(f"{BASE}/registry/conflicts")
    conflicts = r.json()
    if not conflicts:
        print("  (no conflicts detected — try adding more servers with duplicate tool names)")
        return
    for c in conflicts:
        print(f"  ⚠  Conflict: '{c['tool_name']}'")
        print(f"     Servers: {', '.join(c['server_names'])}")
        print(f"     Resolution: {c['resolution']}")
        print(f"     Winner: {c['winner']}")
        hr()


async def demo_workflow(client: httpx.AsyncClient, workflow: str, inp: dict):
    section(f"6 ▸ Workflow: {workflow}")
    payload = {"workflow": workflow, "input": inp}
    t0 = time.monotonic()
    r = await client.post(f"{BASE}/workflows/run", json=payload, timeout=120)
    elapsed = (time.monotonic() - t0) * 1000
    resp = r.json()
    if resp.get("success"):
        ok(f"completed in {elapsed:.0f} ms")
        print()
        print("  Steps taken:")
        for i, step in enumerate(resp.get("steps", []), 1):
            node = step.get("node", "?")
            tool = step.get("tool", "")
            label = f"[{node}] {tool}" if tool else f"[{node}]"
            print(f"    {i}. {label}")
        print()
        print("  Output:")
        output = resp.get("output", "")
        if isinstance(output, str):
            lines = output.split("\n")
            for line in lines[:20]:
                print(f"    {line}")
            if len(lines) > 20:
                print(f"    … ({len(lines) - 20} more lines)")
        else:
            print(f"    {json.dumps(output)[:400]}")
    else:
        fail(workflow, resp.get("error", "unknown"))


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-server", action="store_true",
                        help="Start the FastAPI server before running demos")
    args = parser.parse_args()

    server_proc = None
    if args.start_server:
        print("Starting server…")
        server_proc = subprocess.Popen(
            [sys.executable, str(Path(__file__).parent.parent / "main.py")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        await asyncio.sleep(8)

    print()
    print("  ╔══════════════════════════════════════════════════════════╗")
    print("  ║       MCP FEDERATED AGGREGATOR — AUTOMATED DEMOS        ║")
    print("  ╚══════════════════════════════════════════════════════════╝")
    print()

    async with httpx.AsyncClient() as client:
        for _ in range(20):
            try:
                await client.get(f"{BASE}/health", timeout=2)
                break
            except Exception:
                await asyncio.sleep(1)
        else:
            print("  ✗ Server not reachable at", BASE)
            print("    Run:  python main.py   (then retry)")
            if server_proc:
                server_proc.terminate()
            return

        await demo_stats(client)
        await demo_tool_list(client)
        await demo_call_echo(client)
        await demo_call_math(client)
        await demo_conflicts(client)
        await demo_workflow(client, "echo_reverse", {"text": "Hello MCP Aggregator"})
        await demo_workflow(client, "math_pipeline", {"a": 12, "b": 7, "c": 3})
        await demo_workflow(client, "time_and_hash", {})

    hr("═")
    print("  All demos complete. Open http://localhost:8000 for the browser UI.")
    hr("═")

    if server_proc:
        server_proc.terminate()


if __name__ == "__main__":
    asyncio.run(main())
