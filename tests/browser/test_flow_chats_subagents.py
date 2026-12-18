"""An agent starts sub-agents on another provider, waits, replies and is stopped (M41 F1 L6).

Two parent agents, each on its own mock provider with its own script, and two sub-agent mock
providers (one fast, one slow). The first parent starts two sub-agents on the fast provider,
waits for them and replies; the second starts two on the slow provider and waits, and the
operator presses Stop. Falls in the ``chats`` lane via the ``test_flow_chats_*`` glob.
"""

from __future__ import annotations

import httpx
import pytest
from browser import _chats, _nav
from browser._credential_registry import auth_headers_for
from browser.seeders import seed_mock_agent, seed_mock_provider
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

FAST, SLOW = "fast-sub", "slow-sub"
STOP = '[data-testid="chat-stop-btn"]'
STOPPED = '[data-testid="chat-stopped"]'
FINAL = "Both sub-agents reported."


def _start(call_id: str, label: str, provider: str) -> dict:
    return {
        "content": "",
        "tool_calls": [
            {
                "id": call_id,
                "name": "start_subagent",
                "arguments": {
                    "name": label,
                    "task": f"Do the {label} task.",
                    "provider": provider,
                    "model": "mock-default",
                },
            }
        ],
    }


def _wait() -> dict:
    return {
        "content": "",
        "tool_calls": [{"id": "w1", "name": "wait_for_subagents", "arguments": {}}],
    }


def _parent(base: str, name: str, provider: str, script: list[dict]) -> str:
    """A parent agent on its own mock provider, with the sub-agents switch on."""
    provider_id = seed_mock_provider(base, name=f"{name}-llm", config={"responses": script})
    agent = seed_mock_agent(base, provider_id, name=name)
    resp = httpx.put(
        f"{base}/api/agents/{agent}/subagents",
        json={"enabled": True},
        headers=auth_headers_for(base),
        timeout=5,
    )
    assert resp.status_code == 200, resp.text
    return agent


def _runs(base: str, sid: str) -> list[dict]:
    resp = httpx.get(
        f"{base}/api/chat/sessions/{sid}/subagents", headers=auth_headers_for(base), timeout=5
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["subagents"]


def _no_errors(page: Page) -> None:
    expect(page.locator('[data-testid="chat-error"], [role="alert"]:visible')).to_have_count(0)


def test_an_agent_starts_sub_agents_waits_and_replies_and_another_is_stopped(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    seed_mock_provider(base, name=FAST, config={"response": {"content": "The fast report."}})
    seed_mock_provider(base, name=SLOW, config={"stream_chunks": ["slow "] * 40, "delay_ms": 700})
    quick = _parent(
        base,
        "quick-parent",
        FAST,
        [_start("a", "one", FAST), _start("b", "two", FAST), _wait(), {"content": FINAL}],
    )
    patient = _parent(
        base,
        "patient-parent",
        SLOW,
        [_start("c", "one", SLOW), _start("d", "two", SLOW), _wait(), {"content": "unreached"}],
    )
    page.set_viewport_size({"width": 1440, "height": 900})

    # [idle] -> [running] -> [replied]: two sub-agents on the fast provider.
    _nav.goto(page, base, "chats")
    _chats.start_chat(page, quick)
    sid = _chats.send_first(page, "do two things at once")
    expect(_chats.replies(page)).to_have_text(FINAL, timeout=30000)
    expect(page.locator(STOP)).to_be_hidden()
    group = _chats.turn_group(page)
    _chats.open_turn(group)
    tools = _chats.turn_texts(group, "tool")
    assert sum("start_subagent" in t for t in tools) >= 2, tools
    assert any("wait_for_subagents" in t for t in tools), tools
    assert any("The fast report." in t for t in tools), tools  # the wait result holds the reports
    runs = _runs(base, sid)
    assert [r["state"] for r in runs] == ["done", "done"]
    assert [r["provider_name"] for r in runs] == [FAST, FAST]
    assert all(r["report"] == "The fast report." and r["delivered_at"] for r in runs), runs
    expect(page.locator('[data-testid="chat-input"]')).to_be_enabled()
    _no_errors(page)

    # [idle] -> [running] -> [stopped]: two slow sub-agents, then Stop.
    _nav.goto(page, base, "chats")
    _chats.start_chat(page, patient)
    sid = _chats.send_first(page, "take your time")
    group = _chats.turn_group(page)
    page.wait_for_function(
        """(sid) => fetch('/api/chat/sessions/' + sid + '/subagents')
            .then(r => r.json()).then(j => j.subagents.length === 2)""",
        arg=sid,
        timeout=30000,
    )
    _chats.open_turn(group)
    expect(group.locator('[data-kind="tool"]', has_text="wait_for_subagents").first).to_be_visible(
        timeout=30000
    )
    page.locator(STOP).click()
    expect(page.locator(STOPPED)).to_be_visible(timeout=10000)
    page.wait_for_function(
        """(sid) => fetch('/api/chat/sessions/' + sid + '/subagents')
            .then(r => r.json()).then(j => j.subagents.length === 2
              && j.subagents.every(s => s.state === 'stopped_with_turn'))""",
        arg=sid,
        timeout=15000,
    )
    assert [r["state"] for r in _runs(base, sid)] == ["stopped_with_turn"] * 2
    expect(page.locator('[data-testid="chat-input"]')).to_be_enabled()
    expect(page.locator(STOP)).to_be_hidden()
    _no_errors(page)
