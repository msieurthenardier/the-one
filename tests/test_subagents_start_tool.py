"""M41 F1 L5 (DD4): ``start_subagent``: what it returns, what it refuses, and the owner rule.

A scripted stand-in for the factory builds the sub-agents; the real manager runs them. A test
plays the web layer: it sets the turn with ``in_turn`` and calls ``end_turn`` itself.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable
from typing import Any

import pytest
from _subagent_env import ScriptLLM, asst, close_world
from _subagent_tools_env import (
    OTHER_PROVIDER_ID,
    OWN_PROVIDER_ID,
    PROVIDER_KEY,
    PROVIDER_URL,
    ToolWorld,
    in_turn,
    make_tool_world,
)

from the_one.agent._context import TurnPeer, current_tool_call_id
from the_one.db import _subagent_runs as store
from the_one.db.models import LLMProviderConfig
from the_one.db.repositories import LLMProviderRepository
from the_one.subagents import tools as tools_mod
from the_one.subagents.manager import get_manager

START = "start_subagent"


@pytest.fixture
async def tw(tmp_path, monkeypatch):
    t = await make_tool_world(tmp_path, monkeypatch)
    yield t
    await close_world(t.world)


async def start(tw: ToolWorld, **kw: Any) -> str:
    kw.setdefault("name", "job")
    kw.setdefault("task", "do it")
    return await tw.tools[START].execute(**kw)


async def live_rows(tw: ToolWorld) -> int:
    async with tw.conn.execute(
        "SELECT COUNT(*) FROM subagent_runs WHERE state IN (?, ?)",
        (
            store.WAITING,
            store.RUNNING,
        ),
    ) as cur:
        return (await cur.fetchone())[0]


# ── what a start returns ─────────────────────────────────────────────────


async def test_a_start_returns_one_line_at_once_and_records_the_run(tw) -> None:
    hold = asyncio.Event()
    tw.factory.llm_factory = lambda: ScriptLLM([asst("the report")], hold=hold)
    token = current_tool_call_id.set("call-9")
    try:
        with in_turn() as turn:
            line = await start(tw, name="  Fetch prices ", task="go fetch")
    finally:
        current_tool_call_id.reset(token)
    assert line == 'Started s1 "Fetch prices" on Local box / big-model: running.'
    (row,) = await tw.rows()
    assert turn.subagent_runs == [row["id"]]
    assert (row["tool_call_id"], row["provider_name"], row["provider_type"], row["model"]) == (
        "call-9",
        "Local box",
        "mock",
        "big-model",
    )
    assert row["state"] in (store.WAITING, store.RUNNING)  # the model call is still held
    hold.set()
    await tw.world.ended(_Ref(row["id"]))
    assert (await tw.rows())[0]["report"] == "the report"
    assert tw.factory.clients[0].calls[0]["messages"][1].content == "go fetch"


async def test_the_result_leads_with_handle_and_name_the_tool_line_button_reads(tw) -> None:
    """M41 F2 L4 (DD8, DD15): the browser builds a tool line's name button from the result's
    leading ``Started s{seq} "{name}"``, with the pattern of ``App.chat.subagents.parseStart``
    (the shortest name up to a quote followed by `` on `` or the end of a clipped result)."""
    pattern = re.compile(r'^Started (s\d+) "(.*?)"(?: on |$)')
    hold = asyncio.Event()
    tw.factory.llm_factory = lambda: ScriptLLM([asst("r")], hold=hold)
    with in_turn():
        plain = await start(tw, name="Fetch prices")
        awkward = await start(tw, name='say "hi" now')
    assert pattern.match(plain).groups() == ("s1", "Fetch prices")
    assert pattern.match(awkward).groups() == ("s2", 'say "hi" now')
    # A result clipped for the event keeps its start, so the handle and name survive.
    clipped = awkward.split(" on ")[0]
    assert clipped == 'Started s2 "say "hi" now"'
    assert pattern.match(clipped).groups() == ("s2", 'say "hi" now')
    hold.set()
    for row in await tw.rows():
        await tw.world.ended(_Ref(row["id"]))


class _Ref:
    """Just enough of a ``Launched`` for ``World.ended``."""

    def __init__(self, run_id: str) -> None:
        self.id = run_id


async def test_a_second_start_waits_for_a_free_slot_under_the_limit(tmp_path, monkeypatch) -> None:
    t = await make_tool_world(tmp_path, monkeypatch, limit=1)
    try:
        hold = asyncio.Event()
        t.factory.llm_factory = lambda: ScriptLLM([asst("r")], hold=hold)
        with in_turn():
            first = await start(t)
            second = await start(t, name="two")
        assert first.endswith(": running.")
        assert second == 'Started s2 "two" on Local box / big-model: waiting for a free slot.'
        assert get_manager().counts("c1") == (1, 1)
    finally:
        await close_world(t.world)


@pytest.mark.parametrize(
    ("kw", "expect"),
    [
        ({}, ("Local box", "big-model", OWN_PROVIDER_ID)),
        ({"model": "small"}, ("Local box", "small", OWN_PROVIDER_ID)),
        ({"provider": "  cLOUD ", "model": "m2"}, ("Cloud", "m2", OTHER_PROVIDER_ID)),
        ({"provider": "Local box", "model": "x"}, ("Local box", "x", OWN_PROVIDER_ID)),
    ],
    ids=["parents", "model-alone", "provider-and-model", "own-provider-named"],
)
async def test_the_provider_and_model_a_sub_agent_runs_on(tw, kw, expect) -> None:
    with in_turn():
        await start(tw, **kw)
    (row,) = await tw.rows()
    assert (row["provider_name"], row["model"]) == expect[:2]
    assert tw.factory.configs[0].provider_config_id == expect[2]
    assert tw.factory.configs[0].llm_model == expect[1]


# ── refusals: one plain sentence, no row, the id removed ─────────────────


async def _off(tw: ToolWorld) -> None:
    await store.set_agent_settings(tw.conn, "ag", enabled=False)


async def _connector_chat(tw: ToolWorld) -> None:
    await tw.conn.execute("UPDATE chat_sessions SET platform = 'discord' WHERE id = 'c2'")
    await tw.conn.commit()


async def _twin_provider(tw: ToolWorld) -> None:
    await LLMProviderRepository(tw.conn, tw.world.env.enc).create(
        LLMProviderConfig(id="p-twin", name="CLOUD", type="mock", base_url="http://x")
    )


async def _fails(tw: ToolWorld) -> None:
    async def boom() -> None:
        raise RuntimeError(f"raw {PROVIDER_KEY} at {PROVIDER_URL}")

    tw.factory.before_build = boom


async def _slow(tw: ToolWorld) -> None:
    async def forever() -> None:
        await asyncio.Event().wait()

    tw.factory.before_build = forever
    tw.monkeypatch.setattr(tools_mod, "BUILD_TIMEOUT_SECONDS", 0.2)


async def _no_tools(tw: ToolWorld) -> None:
    class NoTools(ScriptLLM):
        async def supports_tools(self) -> bool:
            return False

    tw.factory.llm_factory = lambda: NoTools([])


async def _store_less(tw: ToolWorld) -> None:
    tw.factory.store = None


async def _noop(tw: ToolWorld) -> None:
    return None


CAP_TEXT = tools_mod.CAP
PROVIDERS = "The providers are: Cloud, Local box."
# id -> (arrange, call kwargs, turn kwargs, expected sentence)
REFUSALS: dict[str, tuple[Callable, dict, dict, str]] = {
    "no-chat-id": (_noop, {}, {"session_id": None}, tools_mod.NO_CHAT),
    "connector-peer": (
        _noop,
        {},
        {"peer": TurnPeer("discord", None, "p1", None)},
        tools_mod.PEER,
    ),
    "no-store": (_store_less, {}, {}, tools_mod.NO_STORE),
    "empty-name": (_noop, {"name": "  "}, {}, tools_mod.BAD_NAME),
    "long-name": (_noop, {"name": "x" * 61}, {}, tools_mod.BAD_NAME),
    "control-name": (_noop, {"name": "a\nb"}, {}, tools_mod.BAD_NAME),
    "empty-task": (_noop, {"task": " "}, {}, tools_mod.NO_TASK),
    "cap": (_noop, {}, {"subagent_runs": [f"sub_{i:016x}" for i in range(20)]}, CAP_TEXT),
    "switch-off": (_off, {}, {}, tools_mod.OFF),
    "chat-gone": (_noop, {}, {"session_id": "nope"}, tools_mod.CHAT_GONE),
    "connector-chat": (_connector_chat, {}, {"session_id": "c2"}, tools_mod.CONNECTOR_CHAT),
    "other-agents-chat": (_noop, {}, {"session_id": "c3"}, tools_mod.OTHER_AGENT),
    "unknown-provider": (_noop, {"provider": "zzz", "model": "m"}, {}, PROVIDERS),
    "shared-provider-name": (_twin_provider, {"provider": "cloud", "model": "m"}, {}, "More than"),
    "provider-without-model": (_noop, {"provider": "Cloud"}, {}, tools_mod.NEED_MODEL),
    "own-provider-without-model": (_noop, {"provider": "local box"}, {}, tools_mod.NEED_MODEL),
    "build-fails": (_fails, {}, {}, tools_mod.BUILD_FAILED),
    "build-too-slow": (_slow, {}, {}, tools_mod.BUILD_SLOW),
    "model-without-tools": (_no_tools, {}, {}, tools_mod.NO_TOOLS),
}


@pytest.mark.parametrize("case", list(REFUSALS))
async def test_a_refused_start_is_one_plain_sentence_with_no_row_and_no_id(
    tw, monkeypatch, case, caplog
) -> None:
    arrange, kw, turn_kw, expected = REFUSALS[case]
    tw.monkeypatch = monkeypatch
    await arrange(tw)
    caplog.set_level(logging.DEBUG)
    with in_turn(**{"session_id": "c1", **turn_kw}) as turn:
        before = list(turn.subagent_runs)
        with pytest.raises(ValueError) as err:
            await start(tw, **kw)
    assert expected in str(err.value)
    for secret in (PROVIDER_KEY, PROVIDER_URL, "raw "):
        assert secret not in str(err.value) and secret not in caplog.text
    assert turn.subagent_runs == before  # a refused start does not count against the 20
    assert await tw.rows("c1") == [] and await tw.rows("c2") == [] and await live_rows(tw) == 0
    assert get_manager().live_ids() == []
    assert all(c.closed == 1 for c in tw.factory.clients)  # a built client is closed


async def test_no_turn_context_refuses_and_a_gone_agent_refuses(tw) -> None:
    with pytest.raises(ValueError, match="only in a chat turn"):
        await start(tw)  # the CLI: no turn context at all
    ghost = type(tw.tools[START])("ghost", tw.factory)
    with in_turn():
        with pytest.raises(ValueError, match="no longer exists"):
            await ghost.execute(name="a", task="b")


async def test_a_probe_that_raises_counts_as_tool_capable(tw) -> None:
    class Odd(ScriptLLM):
        async def supports_tools(self) -> bool:
            raise RuntimeError("probe down")

    tw.factory.llm_factory = lambda: Odd([asst("r")])
    with in_turn():
        assert (await start(tw)).startswith("Started s1")


async def test_the_cap_counts_starts_made_not_refused(tw) -> None:
    await store.set_agent_settings(tw.conn, "ag", limit=20)
    hold = asyncio.Event()
    tw.factory.llm_factory = lambda: ScriptLLM([asst("r")], hold=hold)
    with in_turn() as turn:
        for i in range(19):
            await start(tw, name=f"j{i}")
        with pytest.raises(ValueError):
            await start(tw, provider="zzz", model="m")  # refused: not counted
        assert len(turn.subagent_runs) == 19
        await start(tw, name="last")
        assert len(turn.subagent_runs) == 20
        with pytest.raises(ValueError, match="already started 20"):
            await start(tw)
    assert len(await tw.rows()) == 20
    await get_manager().end_turn(turn.subagent_runs)
    assert await live_rows(tw) == 0


# ── the owner rule: a cancel or a timeout at each await ──────────────────


class Block:
    """A stand-in that records it was entered and then never returns."""

    def __init__(self) -> None:
        self.entered = asyncio.Event()

    async def hang(self) -> None:
        self.entered.set()
        await asyncio.Event().wait()


async def _arrange_point(tw: ToolWorld, point: str, monkeypatch) -> Block:
    block = Block()
    mod = "the_one.db._subagent_runs"
    if point == "agent_settings":

        async def blocked(*a, **k):
            await block.hang()

        monkeypatch.setattr(f"{mod}.agent_settings", blocked)
    elif point == "chat_owner":

        async def blocked(*a, **k):
            await block.hang()

        monkeypatch.setattr(f"{mod}.chat_owner", blocked)
    elif point == "providers":

        async def blocked(*a, **k):
            await block.hang()

        monkeypatch.setattr(f"{tools_mod.__name__}.provider_rows", blocked)
    elif point == "load_config":

        async def blocked(*a, **k):
            await block.hang()

        tw.factory._load_config = blocked  # type: ignore[method-assign]
    elif point == "subagent_config":

        async def blocked(*a, **k):
            await block.hang()

        monkeypatch.setattr("the_one.subagents.config.subagent_config", blocked)
    elif point == "build":
        tw.factory.before_build = block.hang
    elif point == "supports_tools":

        class Hangs(ScriptLLM):
            async def supports_tools(self) -> bool:
                await block.hang()
                return True

        tw.factory.llm_factory = lambda: Hangs([])
    elif point in ("insert-not-done", "insert-done"):
        real = store.create_run

        async def blocked(conn, **kw):
            if point == "insert-done":
                await real(conn, **kw)  # the row is in; the call has not returned
            await block.hang()

        monkeypatch.setattr(f"{mod}.create_run", blocked)
    return block


POINTS = [
    "agent_settings",
    "chat_owner",
    "providers",
    "load_config",
    "subagent_config",
    "build",
    "supports_tools",
    "insert-not-done",
    "insert-done",
]


@pytest.mark.parametrize(
    ("point", "how"),
    [(p, "cancel") for p in POINTS] + [("build", "timeout"), ("insert-done", "timeout")],
)
async def test_a_cancel_or_timeout_at_each_await_leaves_no_unowned_run(
    tw, monkeypatch, point, how
) -> None:
    block = await _arrange_point(tw, point, monkeypatch)
    with in_turn() as turn:
        if how == "cancel":
            task = asyncio.create_task(start(tw))
            await asyncio.wait_for(block.entered.wait(), 5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(start(tw), 0.4)
    assert len(turn.subagent_runs) == 1  # the id was on the turn before the first await
    rows = await tw.rows()
    if point == "insert-done":
        assert [(r["id"], r["state"]) for r in rows] == [
            (turn.subagent_runs[0], store.STOPPED_WITH_TURN)
        ]
    else:
        assert rows == []
    assert await live_rows(tw) == 0 and get_manager().live_ids() == []
    assert all(c.closed == 1 for c in tw.factory.clients)
    await tw.settle()
    await get_manager().end_turn(turn.subagent_runs)  # the turn's end finds nothing to do
