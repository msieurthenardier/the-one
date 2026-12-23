"""The conftest guard against unit tests reaching the operator's ports (M32 F2 L05).

Both HTTP libraries are covered: ``httpx`` (our own calls) and ``httpx2`` (the Claude and
OpenAI SDKs, MCP).

No test here opens a connection (squawk 0542): the default transports are replaced with a stub
that answers 200, so a missing or broken guard sends nothing to a running instance.
"""

from __future__ import annotations

import httpx
import httpx2
import pytest

LIBRARIES = pytest.mark.parametrize("library", [httpx, httpx2], ids=["httpx", "httpx2"])


@pytest.fixture
def answered(monkeypatch, library):
    """Answer at the transport and record it; the guard sits above, in ``send``."""
    seen: list[tuple[str, int | None]] = []

    def answer(transport, request):
        seen.append((request.method, request.url.port))
        return library.Response(200)

    async def answer_async(transport, request):
        return answer(transport, request)

    monkeypatch.setattr(library.HTTPTransport, "handle_request", answer)
    monkeypatch.setattr(library.AsyncHTTPTransport, "handle_async_request", answer_async)
    return seen


@LIBRARIES
@pytest.mark.parametrize("port", [8484, 8485])
def test_sync_requests_to_operator_ports_are_refused(library, port, answered):
    with pytest.raises(AssertionError, match="operator's port"):
        library.get(f"http://127.0.0.1:{port}/api/live", timeout=0.2)
    with pytest.raises(AssertionError, match="operator's port"):
        library.post(f"http://localhost:{port}/api/window/quit", timeout=0.2)
    assert answered == []


@LIBRARIES
@pytest.mark.parametrize("port", [8484, 8485])
async def test_async_requests_to_operator_ports_are_refused(library, port, answered):
    async with library.AsyncClient() as c:
        with pytest.raises(AssertionError, match="operator's port"):
            await c.get(f"http://127.0.0.1:{port}/api/live")
    assert answered == []


@LIBRARIES
async def test_other_ports_are_untouched(library, answered):
    assert library.get("http://127.0.0.1:9/api/live", timeout=0.2).status_code == 200
    async with library.AsyncClient() as c:
        assert (await c.get("http://127.0.0.1:9/api/live")).status_code == 200
    assert answered == [("GET", 9), ("GET", 9)]
