"""M41 F1 L4 probe: sub-agents share the pooled MCP connection of their parent's name, so two
tool calls in flight on one connection must each return their own result.

Runs against the repo's stdio hello server through the same ``MCPClient`` the pool hands out.
"""

from __future__ import annotations

import asyncio

import pytest

from the_one.db.models import MCPSource
from the_one.mcp.client import MCPClient


@pytest.mark.timeout(30)
async def test_concurrent_calls_on_one_connection_each_get_their_own_result(
    mcp_fixture_stdio_params,
) -> None:
    p = mcp_fixture_stdio_params
    source = MCPSource(
        id="src-probe",
        name="probe",
        type="stdio",
        config={"command": p["command"], "args": p["args"], "env": p["env"], "cwd": p["cwd"]},
        secrets={},
    )
    client = MCPClient(source)
    await client.connect()
    try:
        calls = [client.call_tool("add", {"a": i, "b": 100}) for i in range(8)]
        calls += [client.call_tool("echo", {"message": f"m{i}"}) for i in range(8)]
        results = await asyncio.gather(*calls)
    finally:
        await client.disconnect()
    assert [r.text for r in results[:8]] == [str(i + 100) for i in range(8)]
    assert [r.text for r in results[8:]] == [f"m{i}" for i in range(8)]
    assert not any(r.is_error for r in results)
