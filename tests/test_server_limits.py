"""The server's wait for open connections at shutdown is bounded (sortie 35, DD1; squawk 0545)."""

from __future__ import annotations

import functools
import signal
import socket
import sys
import threading
import webbrowser
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import uvicorn

import the_one.interfaces.desktop.shell as shell_mod
import the_one.interfaces.web.app as web_app
from the_one import main
from the_one.interfaces import server_limits
from the_one.interfaces.desktop import host as desktop_host
from the_one.interfaces.desktop import takeover, window_control
from the_one.interfaces.desktop.session_state import state


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def browser_session(monkeypatch):
    """``run_desktop`` in its browser branch: no window library, no real browser, a free port."""
    monkeypatch.setattr(shell_mod.settings, "port", shell_mod.settings.port)  # run() writes it
    monkeypatch.setattr(takeover, "_select_port", lambda host, port: (_free_port(), False))
    monkeypatch.setattr(shell_mod, "_webview_available", lambda: False)
    monkeypatch.setattr(desktop_host, "send_notification", lambda title, body: None)
    monkeypatch.setattr(signal, "signal", lambda *a: None)  # run() is not on the main thread


def test_serve_passes_the_limit(monkeypatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(main.uvicorn, "run", lambda app, **kw: calls.append(kw))
    monkeypatch.setattr(sys, "argv", ["the-one", "serve"])
    main.cli_entry()
    (kwargs,) = calls
    assert kwargs["timeout_graceful_shutdown"] == server_limits.CONNECTION_WAIT_SECONDS


def test_the_desktop_app_passes_the_limit(monkeypatch, browser_session) -> None:
    configs: list[uvicorn.Config] = []

    def server(config):
        configs.append(config)
        window_control.quit_desktop()  # recorded while booting: run() returns early
        return MagicMock()

    monkeypatch.setattr(uvicorn, "Server", server)
    shell_mod.run_desktop()
    (config,) = configs
    assert config.timeout_graceful_shutdown == server_limits.CONNECTION_WAIT_SECONDS


class _Server:
    """A server whose thread ends when released, not when asked to."""

    def __init__(self) -> None:
        self.should_exit = False
        self.release = threading.Event()

    def run(self) -> None:
        self.release.wait(20)


@pytest.mark.parametrize("ending", ["finished", "timed-out", "interrupted"])
def test_the_session_records_whether_its_server_finished(
    monkeypatch, browser_session, ending
) -> None:
    """What the exit timer reads (``exit_timer.grace_seconds``), for every way the drain ends."""
    server = _Server()

    def make(config):
        window_control.quit_desktop()  # recorded while booting: run() returns early
        return server

    def drain(srv, thread) -> None:
        if ending == "interrupted":
            raise KeyboardInterrupt
        if ending == "finished":
            srv.release.set()
            thread.join(timeout=10)

    monkeypatch.setattr(uvicorn, "Server", make)
    monkeypatch.setattr(shell_mod, "_graceful_shutdown", drain)
    try:
        if ending == "interrupted":
            with pytest.raises(KeyboardInterrupt):
                shell_mod.run_desktop()
        else:
            shell_mod.run_desktop()
        assert state.server_unfinished is (ending != "finished")
    finally:
        server.release.set()


def test_a_window_only_client_has_no_unfinished_server(monkeypatch, browser_session) -> None:
    state.server_unfinished = True  # left by an earlier session: run() resets it
    monkeypatch.setattr(takeover, "_select_port", lambda host, port: (_free_port(), True))
    monkeypatch.setattr(takeover, "_takeover", lambda host, port, quiet: (port, True))
    shell_mod.run_desktop()
    assert state.server_unfinished is False


def test_a_connection_that_never_closes_does_not_hold_the_shutdown(
    monkeypatch, browser_session
) -> None:
    """The real desktop session and server, with asyncio's connection count stuck above zero:
    what a failed ``_call_connection_lost`` leaves behind on Windows."""
    steps: list[str] = []
    stuck: list = []

    async def app(scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            await receive()
            await send({"type": "lifespan.startup.complete"})
            await receive()
            steps.append("lifespan shutdown")
            await send({"type": "lifespan.shutdown.complete"})
            return
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    seen = SimpleNamespace(thread=None)

    def opened(url: str) -> None:  # the server is up: stick a connection, then quit
        seen.thread = state.thread
        for server in state.server.servers:
            try:
                server._attach()
            except TypeError:  # Python 3.13+: the count is a set of transports
                transport = MagicMock()
                server._attach(transport)
                stuck.append(transport)
        steps.append("quit")
        window_control.quit_desktop()

    monkeypatch.setattr(web_app, "app", app)
    monkeypatch.setattr(webbrowser, "open", opened)
    # uvloop has no such count to stick, so the server runs on Python's own event loop.
    monkeypatch.setattr(uvicorn, "Config", functools.partial(uvicorn.Config, loop="asyncio"))
    monkeypatch.setattr(server_limits, "CONNECTION_WAIT_SECONDS", 1)

    session = threading.Thread(target=shell_mod.run_desktop, daemon=True)
    session.start()
    session.join(timeout=12)
    assert steps == ["quit", "lifespan shutdown"]
    assert not session.is_alive()
    assert not seen.thread.is_alive()
