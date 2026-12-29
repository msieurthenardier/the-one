"""A chat that carries on after a sign-in behaves as a running chat (sortie 40 leg 1).

A real app, the stub sign-in service (which is also the MCP server) and a scripted mock model.
The stub lists its tool to anyone and asks for a token only on ``tools/call``, so the first
call pauses the chat. **Sign in** runs the real flow in a popup, and the stub holds the
resumed ``tools/call`` until the test has looked at the chat.

Falls in the ``chats`` browser lane (``test_flow_chat*``).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
from browser import _app_spawn, _chats, _nav
from browser._credential_registry import auth_headers_for
from browser.conftest import _spawn_app, _teardown_proc, _unregister_credential
from browser.seeders import seed_mock_provider, seed_stub_connector, stub_inbound
from playwright.sync_api import Page, expect

from tests.fixtures.oauth import Gate, OAuthASStub
from the_one.db.codec import message_to_dict
from the_one.llm.base import Message

pytestmark = pytest.mark.browser

INPUT = '[data-testid="chat-input"]'
SEND = '[data-testid="chat-send-btn"]'
STOP = '[data-testid="chat-stop-btn"]'
CHIP = '[data-testid="pending-queued"]'
SIGN_IN = ".login-required-btn"
WORKING = '[data-testid="turn-work"][data-state="working"]'
USER_MSG = _chats.message_sel("user")
ASSISTANT_MSG = _chats.message_sel("assistant")
AGENT = "signer"


@dataclass
class SignInApp:
    base_url: str
    stub: OAuthASStub
    connector_id: str
    data_dir: Path

    def write_to_the_stored_chat(self, page: Page, chat_id: str, text: str) -> None:
        """Another writer adds a message to the row once the pause is in it, telling no
        window."""
        with sqlite3.connect(str(self.data_dir / "the-one.db"), timeout=10.0) as conn:
            for _ in range(100):
                (stored,) = conn.execute(
                    "SELECT messages FROM chat_sessions WHERE id = ?", (chat_id,)
                ).fetchone()
                if "is_auth_required" in stored:
                    break
                page.wait_for_timeout(100)
            assert "is_auth_required" in stored, "the pausing turn was never saved"
            messages = json.loads(stored)
            messages.append(message_to_dict(Message.user(text)))
            conn.execute(
                "UPDATE chat_sessions SET messages = ? WHERE id = ?",
                (json.dumps(messages), chat_id),
            )

    def require_a_token(self, *methods: str) -> None:
        """The JSON-RPC methods that answer 401 without a token; ``"*"`` means every one,
        which is what the sign-in itself needs."""
        self.stub._server.cfg["auth_required_methods"] = (  # type: ignore[attr-defined]
            None if methods == ("*",) else set(methods)
        )

    def hold_the_tool_call(self) -> Gate:
        gate = Gate()
        self.stub._server.cfg.update(mcp_gate=gate, mcp_gate_methods={"tools/call"})  # type: ignore[attr-defined]
        return gate


def _post(base: str, path: str, body: dict) -> dict:
    r = httpx.post(f"{base}{path}", json=body, headers=auth_headers_for(base), timeout=30.0)
    assert r.status_code in (200, 201), f"{path}: {r.status_code} {r.text}"
    return r.json()


@pytest.fixture
def signin_app(tmp_path: Path, monkeypatch) -> Iterator[SignInApp]:
    # The sign-in's redirect address carries settings.port, so the app must know its port.
    port = _app_spawn._free_port()
    monkeypatch.setattr(_app_spawn, "_free_port", lambda: port)
    with OAuthASStub(auth_required_methods={"tools/call"}) as stub:
        base, proc, _credential, data_dir = _spawn_app(
            tmp_path,
            extra_env={"THE_ONE_STUB_TEST_ENDPOINT": "1", "THE_ONE_PORT": str(port)},
        )
        try:
            source = _post(
                base,
                "/api/mcp-sources",
                {
                    "name": "stub",
                    "type": "streamable-http",
                    "config": {"url": f"{stub.base_url}/mcp"},
                    "secrets": {
                        "dcr_credentials": {
                            "client_id": "stub-client-1",
                            "redirect_uris": [f"http://127.0.0.1:{port}/api/oauth/callback"],
                        },
                    },
                },
            )["id"]
            call = {"id": "t1", "name": "mcp__stub__echo", "arguments": {}}
            provider = seed_mock_provider(
                base,
                config={
                    "responses": [
                        {"content": "Let me look.", "tool_calls": [call]},
                        {"content": "All done."},
                    ]
                },
            )
            _post(
                base,
                "/api/agents",
                {
                    "name": AGENT,
                    "provider_config_id": provider,
                    "llm_model": "mock-default",
                    "system_prompt": "You are a test agent.",
                    "mcp_source_ids": [source],
                },
            )
            connector = seed_stub_connector(base, AGENT)
            yield SignInApp(base, stub, connector, Path(data_dir))
        finally:
            _unregister_credential(base)
            _teardown_proc(proc)


def _pause(app: SignInApp, page: Page) -> None:
    """A message in the open chat stops at a sign-in."""
    app.require_a_token("tools/call")
    page.locator(INPUT).fill("go")
    page.locator(INPUT).press("Enter")
    expect(page.locator(SIGN_IN)).to_be_visible(timeout=15000)


def _sign_in(app: SignInApp, page: Page) -> None:
    app.require_a_token("*")  # the sign-in starts from a 401 on the server's first answer
    with page.expect_popup():
        page.locator(SIGN_IN).click()


def _new_chat(app: SignInApp, page: Page) -> None:
    _nav.goto(page, app.base_url, "chats")
    _chats.start_chat(page, AGENT)


def test_a_resumed_chat_shows_working_holds_messages_and_shows_the_same_elsewhere(
    signin_app: SignInApp, page: Page
) -> None:
    _new_chat(signin_app, page)
    signin_app.require_a_token("nothing")
    page.locator(INPUT).fill("hi")
    page.locator(INPUT).press("Enter")
    expect(page.locator(ASSISTANT_MSG)).to_have_count(1, timeout=15000)
    route = f"chats/{_nav.seg(_chats.current_session_id(page))}"
    # A second window that watches from before the pause: only the server's word that the
    # turn carried on can make it busy.
    watching = page.context.new_page()
    _nav.goto(watching, signin_app.base_url, route)
    expect(watching.locator(USER_MSG)).to_have_count(1)
    _pause(signin_app, page)
    expect(watching.locator(SIGN_IN)).to_be_visible()
    gate = signin_app.hold_the_tool_call()

    _sign_in(signin_app, page)

    assert gate.arrived.wait(15), "the resumed tool call never reached the server"
    for window in (page, watching):
        expect(window.locator(STOP)).to_be_visible()
        expect(window.locator(WORKING)).to_be_visible()
        expect(window.locator(SIGN_IN)).to_have_count(0)
    # Nothing has come out of the resumed turn yet: the line is still there to be read.
    expect(page.get_by_text("Resuming…")).to_be_visible()
    page.locator(INPUT).fill("next")
    page.locator(INPUT).press("Enter")
    expect(page.locator(CHIP)).to_be_visible()
    expect(page.locator(USER_MSG)).to_have_count(2)
    # A window that joins now shows the same.
    joiner = page.context.new_page()
    _nav.goto(joiner, signin_app.base_url, route)
    expect(joiner.locator(STOP)).to_be_visible()
    expect(joiner.locator(WORKING)).to_be_visible()
    expect(joiner.locator(SIGN_IN)).to_have_count(0)

    gate.release.set()

    expect(page.locator(USER_MSG)).to_have_text(["hi", "go", "next"], timeout=15000)
    expect(page.locator(ASSISTANT_MSG)).to_have_count(3, timeout=15000)
    for window in (page, watching, joiner):
        expect(window.locator(STOP)).to_be_hidden(timeout=15000)
        expect(window.get_by_text("Resuming…")).to_have_count(0)
    watching.close()
    joiner.close()


@pytest.mark.parametrize("how", ["reload", "switch", "second_window"])
def test_opening_a_waiting_chat_again_keeps_the_wait(
    signin_app: SignInApp, page: Page, how: str
) -> None:
    """Sortie 40 leg 2: the join keeps the pause, so the sign-in still carries the chat on."""
    _new_chat(signin_app, page)
    _pause(signin_app, page)
    route = f"chats/{_nav.seg(_chats.current_session_id(page))}"
    windows = [page]
    if how == "reload":
        page.reload()
        _nav.wait_router(page, route)
    elif how == "switch":
        chat_id = _chats.current_session_id(page)
        _chats.start_chat(page, AGENT)
        expect(page.locator(SIGN_IN)).to_have_count(0)
        _chats.open_chat(page, chat_id)
    else:
        second = page.context.new_page()
        _nav.goto(second, signin_app.base_url, route)
        windows = [second, page]  # sign in from the window that joined
    for window in windows:
        expect(window.locator(SIGN_IN)).to_be_visible()

    _sign_in(signin_app, windows[0])

    for window in windows:
        expect(window.locator(ASSISTANT_MSG)).to_have_text(["All done."], timeout=15000)
        expect(window.locator(STOP)).to_be_hidden(timeout=15000)
        expect(window.locator(SIGN_IN)).to_have_count(0)
        expect(window.locator(USER_MSG)).to_have_text(["go"])
        # One tool call and one result for it.
        expect(_chats.turn_items(_chats.turn_group(window), "tool")).to_have_count(2)
        expect(window.locator('[data-testid="chat-wait-ended"]')).to_have_count(0)


def test_an_overtaken_wait_no_longer_says_it_is_resuming(signin_app: SignInApp, page: Page) -> None:
    """Leg 01 review: with no re-join to redraw the log, "Resuming…" stayed above the line."""
    _new_chat(signin_app, page)
    _pause(signin_app, page)
    signin_app.write_to_the_stored_chat(page, _chats.current_session_id(page), "from elsewhere")

    _sign_in(signin_app, page)

    expect(page.locator('[data-testid="chat-wait-ended"]')).to_be_visible(timeout=15000)
    expect(page.get_by_text("Resuming…")).to_have_count(0)


def test_stop_on_a_waiting_chat_takes_the_card_away(signin_app: SignInApp, page: Page) -> None:
    _new_chat(signin_app, page)
    _pause(signin_app, page)

    page.locator(STOP).click()

    expect(page.locator('[data-testid="chat-stopped"]')).to_be_visible()
    expect(page.locator(SIGN_IN)).to_have_count(0)
    expect(page.locator(STOP)).to_be_hidden()
    expect(page.locator(SEND)).to_be_enabled()


def test_the_wait_ended_line_survives_an_error_in_the_turn_that_overtook_it(
    signin_app: SignInApp, page: Page
) -> None:
    """A turn still running when the chat is re-joined ends in an error: the line owed to the
    chat is drawn by the re-join that follows. The server's frames are scripted: the real
    sequence needs a platform turn that fails at the right moment."""
    socket: dict = {}
    armed: list[bool] = []

    def on_connect(ws) -> None:
        server = ws.connect_to_server()
        socket["page"] = ws

        def from_server(message) -> None:
            data = json.loads(message)
            if armed and data.get("type") == "session_joined":
                armed.clear()
                # Lands while the chat is joining, then the reply says a turn is running.
                ended = {"type": "done", "wait_ended": True, "session_id": data["session_id"]}
                ws.send(json.dumps(ended))
                data["is_processing"] = True
                message = json.dumps(data)
            ws.send(message)

        server.on_message(from_server)
        ws.on_message(server.send)

    page.route_web_socket("**/ws", on_connect)
    _new_chat(signin_app, page)
    signin_app.require_a_token("nothing")
    page.locator(INPUT).fill("hi")
    page.locator(INPUT).press("Enter")
    expect(page.locator(ASSISTANT_MSG)).to_have_count(1, timeout=15000)
    expect(page.locator(STOP)).to_be_hidden()
    chat_id = _chats.current_session_id(page)
    armed.append(True)
    socket["page"].send(json.dumps({"type": "session_updated", "session_id": chat_id}))
    expect(page.locator(STOP)).to_be_visible(timeout=15000)  # re-joined, a turn running
    line = page.locator('[data-testid="chat-wait-ended"]')
    expect(line).to_have_count(0)

    socket["page"].send(json.dumps({"type": "system", "content": "Error: the turn failed"}))

    expect(page.locator(STOP)).to_be_hidden(timeout=15000)
    expect(line).to_have_count(1, timeout=15000)


def test_a_stop_from_another_window_keeps_focus_on_the_page(
    signin_app: SignInApp, page: Page
) -> None:
    _new_chat(signin_app, page)
    _pause(signin_app, page)
    other = page.context.new_page()
    _nav.goto(other, signin_app.base_url, f"chats/{_nav.seg(_chats.current_session_id(page))}")
    other.locator(SIGN_IN).focus()

    page.locator(STOP).click()  # only the window that sent the message shows Stop

    expect(other.locator(SIGN_IN)).to_have_count(0)
    expect(other.locator(INPUT)).to_be_focused()
    other.close()


def test_a_wait_overtaken_by_the_platform_says_so_and_sends_the_held_message(
    signin_app: SignInApp, page: Page
) -> None:
    base = signin_app.base_url
    signin_app.require_a_token("nothing")
    stub_inbound(base, signin_app.connector_id, "hello")  # the chat, while no token is asked
    r = httpx.get(f"{base}/api/chat/sessions", headers=auth_headers_for(base), timeout=5)
    (chat,) = r.json()
    _nav.goto(page, base, f"chats/{_nav.seg(chat['id'])}")
    expect(page.locator(USER_MSG)).to_have_count(1)  # joined: the peer's message is drawn
    _pause(signin_app, page)
    page.locator(INPUT).fill("and then")
    page.locator(INPUT).press("Enter")
    expect(page.locator(CHIP)).to_be_visible()
    # The peer's turn holds the chat while the sign-in finishes: its end asks this window
    # to re-join, at the moment the resume finds that the chat has moved on.
    signin_app.require_a_token("nothing")
    gate = signin_app.hold_the_tool_call()
    peer = threading.Thread(
        target=stub_inbound, args=(base, signin_app.connector_id, "still there?")
    )
    peer.start()
    try:
        assert gate.arrived.wait(15), "the peer's turn never reached its tool call"
        _sign_in(signin_app, page)
        expect(page.locator(SIGN_IN)).to_have_count(0, timeout=15000)  # signed in
    finally:
        signin_app.require_a_token("nothing")
        gate.release.set()
        peer.join(30)

    line = page.locator('[data-testid="chat-wait-ended"]')
    expect(line).to_be_visible(timeout=15000)
    # The held message goes out under the line, after the log was redrawn with the peer's.
    expect(page.locator(CHIP)).to_have_count(0, timeout=15000)
    expect(page.locator(USER_MSG).filter(has_text="and then")).to_have_count(1)
    expect(page.locator(USER_MSG).filter(has_text="still there?")).to_have_count(1)
    expect(page.locator(STOP)).to_be_hidden(timeout=15000)
    expect(line).to_be_visible()
    expect(page.locator(SIGN_IN)).to_have_count(0)
