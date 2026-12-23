"""The conftest guard against unit tests reaching the operator's ports (M32 F2 L05).

Both HTTP libraries are covered: ``httpx`` (our own calls) and ``httpx2`` (the Claude and
OpenAI SDKs, MCP).
"""

from __future__ import annotations

import httpx
import httpx2
import pytest

LIBRARIES = pytest.mark.parametrize("library", [httpx, httpx2], ids=["httpx", "httpx2"])


@LIBRARIES
@pytest.mark.parametrize("port", [8484, 8485])
def test_sync_requests_to_operator_ports_are_refused(library, port):
    with pytest.raises(AssertionError, match="operator's port"):
        library.get(f"http://127.0.0.1:{port}/api/live", timeout=0.2)
    with pytest.raises(AssertionError, match="operator's port"):
        library.post(f"http://localhost:{port}/api/window/quit", timeout=0.2)


@LIBRARIES
@pytest.mark.parametrize("port", [8484, 8485])
async def test_async_requests_to_operator_ports_are_refused(library, port):
    async with library.AsyncClient() as c:
        with pytest.raises(AssertionError, match="operator's port"):
            await c.get(f"http://127.0.0.1:{port}/api/live")


@LIBRARIES
def test_other_ports_are_untouched(library):
    with pytest.raises(library.HTTPError):  # refused connection, not the guard
        library.get("http://127.0.0.1:9/api/live", timeout=0.2)
