"""Keeps tests off the network (sortie 34, DD4). Registered by ``tests/conftest.py``; a scratch
pytest run loads it with ``-p tests._net_guard``.

Two parts:

* The four default transports (``HTTPTransport`` and ``AsyncHTTPTransport`` of ``httpx`` and
  ``httpx2``) raise their library's ``ConnectError`` for a host that is not loopback, and for any
  host when the transport was built with a proxy that is not loopback (the request would leave
  through it; the proxy is read from the constructor's ``proxy`` argument, which is how a client
  passes ``HTTP_PROXY`` on). Installed once, never removed; a ``live`` item lifts it through a
  flag the wrappers read, so the methods are never swapped between tests
  (``tests/test_evals_harness.py`` checks their identity).
  Not covered: raw sockets, ``websockets``, ``urllib``, ``requests``, direct ``httpcore`` use, a
  transport that does not call ``super()``, DNS lookups made before the transport, a loopback
  proxy that forwards outward, and server subprocesses; ``scripts/run-tests.sh``'s network
  namespace covers those.
* Inside that namespace (``THE_ONE_TEST_IN_NETNS=1``) a run that selected a ``live`` item ends
  with exit code 4 before any test runs.
"""

from __future__ import annotations

import functools
import ipaddress
import os
from collections.abc import Generator

import httpx
import httpx2
import pytest

REFUSAL = "network guard: refused a connection to"
LIVE_REFUSAL = (
    "live tests cannot run inside the network namespace: run them with THE_ONE_TEST_NETNS=0 "
    "and set THE_ONE_TEST_URL to a dev instance (never port 8484 or 8485)"
)
_INSTALLED = "_the_one_net_guard"
_PROXY_HOST = "_the_one_proxy_host"
_LOOPBACK_V4 = ipaddress.ip_network("127.0.0.0/8")
_LOOPBACK_V6 = ipaddress.ip_address("::1")

_live_item_running = False


def is_loopback(host: str) -> bool:
    """``localhost``, ``127.0.0.0/8`` or ``::1`` (``URL.host`` has no brackets)."""
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address == _LOOPBACK_V6 or address in _LOOPBACK_V4


def _check(library, transport, request) -> None:
    if _live_item_running:
        return
    host = request.url.host
    proxy = getattr(transport, _PROXY_HOST, None)
    via = ""
    if proxy is not None and not is_loopback(proxy):
        via = f" through the proxy {proxy!r}"
    if via or not is_loopback(host):
        raise library.ConnectError(
            f"{REFUSAL} {host!r}{via} (only localhost, 127.0.0.0/8 and ::1 outside live tests)",
            request=request,
        )


def _record_proxy(library, cls) -> None:
    original = cls.__init__

    @functools.wraps(original)
    def __init__(transport, *args, **kwargs):  # noqa: N807 (replaces the class's own)
        original(transport, *args, **kwargs)
        proxy = kwargs.get("proxy")
        if proxy is not None:
            # A URL, a string or a ``Proxy``, which holds its ``url``.
            host = library.URL(getattr(proxy, "url", proxy)).host
            setattr(transport, _PROXY_HOST, host)

    cls.__init__ = __init__


def _guard_sync(library) -> None:
    cls = library.HTTPTransport
    if _INSTALLED in cls.__dict__:
        return
    original = cls.handle_request

    def handle_request(transport, request):
        _check(library, transport, request)
        return original(transport, request)

    _record_proxy(library, cls)
    cls.handle_request = handle_request
    setattr(cls, _INSTALLED, True)


def _guard_async(library) -> None:
    cls = library.AsyncHTTPTransport
    if _INSTALLED in cls.__dict__:
        return
    original = cls.handle_async_request

    async def handle_async_request(transport, request):
        _check(library, transport, request)
        return await original(transport, request)

    _record_proxy(library, cls)
    cls.handle_async_request = handle_async_request
    setattr(cls, _INSTALLED, True)


def install() -> None:
    """Wrap the four transports. Safe to call more than once."""
    for library in (httpx, httpx2):
        _guard_sync(library)
        _guard_async(library)


def pytest_configure(config: pytest.Config) -> None:
    install()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(
    item: pytest.Item, nextitem: pytest.Item | None
) -> Generator[None, object, object]:
    global _live_item_running
    _live_item_running = item.get_closest_marker("live") is not None
    try:
        return (yield)
    finally:
        _live_item_running = False


# ── `live` items inside the namespace ──
# Under xdist the controller collects nothing and an exception raised in a worker is an internal
# error, so a worker drops its items and reports a flag, and the controller sets the status.

_REFUSED = "_the_one_live_refused"


# trylast: the items left are the ones `-m` and `-k` selected.
@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("THE_ONE_TEST_IN_NETNS") != "1":
        return
    if not any(item.get_closest_marker("live") for item in items):
        return
    if not hasattr(config, "workerinput"):
        raise pytest.UsageError(LIVE_REFUSAL)
    config.workeroutput[_REFUSED] = True
    items[:] = []


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node, error) -> None:
    if getattr(node, "workeroutput", {}).get(_REFUSED):
        setattr(node.config, _REFUSED, True)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if getattr(session.config, _REFUSED, False):
        session.exitstatus = pytest.ExitCode.USAGE_ERROR


def pytest_terminal_summary(terminalreporter, config: pytest.Config) -> None:
    if getattr(config, _REFUSED, False):
        terminalreporter.write_line(f"ERROR: {LIVE_REFUSAL}", red=True)
