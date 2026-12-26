"""M41 F2 L1: the sub-agent routes' new halves: ``?current=1`` (the latest turn's runs with
activity, tool calls and the limit), ``?after=`` reading only new steps, and the two operator
stop routes (DD3, DD4, DD7)."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import pytest
from _subagent_env import ScriptLLM, asst, close_world, make_world
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from the_one.db import _subagent_runs as store
from the_one.db import codec
from the_one.llm.base import Message, ToolCall, ToolResult


@pytest.fixture
async def api(tmp_path, monkeypatch):
    world = await make_world(tmp_path, monkeypatch)
    with patch("the_one.interfaces.web.api.get_connection", return_value=world.conn):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app()),
            base_url="http://test",
            headers=auth_headers(),
        ) as client:
            client.world = world  # type: ignore[attr-defined]
            yield client
    await close_world(world)


def enc(msg: Message) -> str:
    return json.dumps(codec.message_to_dict(msg))


async def seed(api, *, state: str = store.RUNNING, chat: str = "c1", record: bool = True):
    conn = api.world.conn
    row = await store.create_run(
        conn,
        session_id=chat,
        name="n",
        task="t",
        provider_name="p",
        provider_type="mock",
        model="m",
        tool_call_id=None,
    )
    if state != store.WAITING:
        await store.mark_running(conn, row["id"])
    if state in store.ENDING_STATES:
        await store.end_run(conn, row["id"], state=state)
    if record:
        turn = api.world.mgr._turn_runs.get(chat)
        key = turn[0] if turn else object()
        api.world.mgr._turn_runs[chat] = (key, [*(turn[1] if turn else []), row["id"]])
    return row


async def add(api, run, *messages: Message) -> None:
    for m in messages:
        assert await store.append_step(api.world.conn, run["id"], enc(m)) is not None


def calls(*names: str) -> list[ToolCall]:
    return [ToolCall(id=f"id-{n}", name=n, arguments={}) for n in names]


def result(name: str) -> Message:
    return Message.tool(ToolResult(tool_call_id=f"id-{name}", content=f"{name} done"))


URL = "/api/chat/sessions/c1/subagents"


# ── ?current=1 ───────────────────────────────────────────────────────────


async def test_current_lists_only_the_turns_runs_with_the_limit(api) -> None:
    old = await seed(api, record=False)
    mine = await seed(api)
    got = (await api.get(URL, params={"current": "1"})).json()
    assert [r["id"] for r in got["subagents"]] == [mine["id"]]
    assert got["limit"] == 5
    assert old["id"] in [r["id"] for r in (await api.get(URL)).json()["subagents"]]
    assert "limit" not in (await api.get(URL)).json()  # only the current read carries it
    api.world.mgr._limits["c1"] = 3
    assert (await api.get(URL, params={"current": "1"})).json()["limit"] == 3


async def test_current_is_empty_with_no_record_and_skips_a_missing_row(api) -> None:
    assert (await api.get(URL, params={"current": "1"})).json() == {
        "subagents": [],
        "limit": 5,
        "wakes_paused": False,
    }
    api.world.mgr._turn_runs["c1"] = (object(), ["sub_" + "0" * 16])
    assert (await api.get(URL, params={"current": "1"})).json()["subagents"] == []


@pytest.mark.parametrize("value", ["0", "2", "", "true", "1 ", "١"])
async def test_a_bad_current_is_a_fixed_422_without_an_echo(api, value) -> None:
    resp = await api.get(URL, params={"current": value})
    assert resp.status_code == 422 and resp.json() == {"detail": "current must be 1."}


async def test_activity_covers_each_case_and_only_running_rows(api) -> None:
    fresh = await seed(api)
    single = await seed(api)
    await add(api, single, Message.user("t"), Message.assistant("", tool_calls=calls("grep")))
    parallel = await seed(api)
    await add(
        api,
        parallel,
        Message.assistant("", tool_calls=calls("a", "b", "c")),
        result("a"),
    )
    answered = await seed(api)
    await add(
        api,
        answered,
        Message.assistant("", tool_calls=calls("x")),
        result("x"),
    )
    # an earlier call batch, answered, then a later batch with a call still open
    later = await seed(api)
    await add(
        api,
        later,
        Message.assistant("", tool_calls=calls("old")),
        result("old"),
        Message.assistant("thinking aloud", tool_calls=calls("new")),
    )
    waiting = await seed(api, state=store.WAITING)
    ended = await seed(api, state=store.DONE)
    rows = {r["id"]: r for r in (await api.get(URL, params={"current": "1"})).json()["subagents"]}
    assert rows[fresh["id"]]["activity"] == {"kind": "waiting_for_model"}
    assert rows[single["id"]]["activity"] == {"kind": "tool", "name": "grep", "count": 1}
    assert rows[parallel["id"]]["activity"] == {"kind": "tool", "name": "b", "count": 2}
    assert rows[answered["id"]]["activity"] == {"kind": "thinking"}
    assert rows[later["id"]]["activity"] == {"kind": "tool", "name": "new", "count": 1}
    assert "activity" not in rows[waiting["id"]] and "activity" not in rows[ended["id"]]


async def test_tool_calls_count_assistant_steps_only_and_default_to_zero(api) -> None:
    none = await seed(api)
    some = await seed(api)
    await add(
        api,
        some,
        Message.assistant("plain"),  # no tool_calls key at all: must not drop or null the sum
        Message.assistant("", tool_calls=calls("a", "b")),
        result("a"),
        result("b"),
        Message.assistant("", tool_calls=calls("c")),
    )
    rows = {r["id"]: r for r in (await api.get(URL, params={"current": "1"})).json()["subagents"]}
    assert rows[none["id"]]["tool_calls"] == 0 and rows[some["id"]]["tool_calls"] == 3
    assert "tool_calls" not in (await api.get(URL)).json()["subagents"][0]


# ── ?after= equals the full read's tail ──────────────────────────────────


def _strip(events: list[dict]) -> list[dict]:
    return [{k: v for k, v in e.items() if k != "ts"} for e in events]


async def _steps_with_gap(api, *, corrupt: bool):
    run = await seed(api, record=False)
    await add(api, run, Message.user("do it"))
    await add(api, run, Message.assistant("first", tool_calls=calls("a", "b")))
    if corrupt:
        await store.append_step(api.world.conn, run["id"], "{not json")
    await add(api, run, result("a"))
    await add(api, run, result("b"))
    await add(api, run, Message.assistant("second", tool_calls=calls("c")))
    if corrupt:
        await store.append_step(api.world.conn, run["id"], json.dumps({"role": "tool"}))
    await add(api, run, result("c"))
    await add(api, run, Message.assistant("all done"))
    return run


@pytest.mark.parametrize("corrupt", [False, True], ids=["clean", "with-undecodable-steps"])
async def test_after_equals_the_tail_of_the_full_read_for_every_n(api, corrupt) -> None:
    run = await _steps_with_gap(api, corrupt=corrupt)
    url = f"{URL}/{run['id']}"
    full = (await api.get(url)).json()
    steps = await store.steps(api.world.conn, run["id"])
    assert full["last_seq"] == steps[-1][0]
    # which events belong to which step: render the full read one prefix at a time
    decodable = {}
    for seq, text in steps:
        try:
            decodable[seq] = codec.message_from_dict(json.loads(text))
        except Exception:
            continue
    for n in range(0, len(steps) + 2):
        got = (await api.get(url, params={"after": n})).json()
        before = [(s, m) for s, m in decodable.items() if s <= n]
        cut = len(
            codec.messages_to_ui_events(
                [m for _, m in before], message_indices=[s - 1 for s, _ in before]
            )
        )
        assert _strip(got["events"]) == _strip(full["events"][cut:]), n
        assert got["last_seq"] == full["last_seq"], n


async def test_the_full_read_numbers_steps_by_seq_and_is_unchanged_without_a_bad_step(api) -> None:
    run = await _steps_with_gap(api, corrupt=False)
    full = (await api.get(f"{URL}/{run['id']}")).json()["events"]
    steps = [m for _, m in await _decoded(api, run)]
    assert _strip(full) == _strip(codec.messages_to_ui_events(steps))  # as before the change
    corrupt = await _steps_with_gap(api, corrupt=True)
    events = (await api.get(f"{URL}/{corrupt['id']}")).json()["events"]
    second = next(e for e in events if e["type"] == "tool_call" and e["name"] == "c")
    assert second["parent_message_id"] == "replay-msg-5"  # seq 6 (after the bad step 3)


async def _decoded(api, run):
    return [
        (s, codec.message_from_dict(json.loads(t)))
        for s, t in await store.steps(api.world.conn, run["id"])
    ]


async def test_after_decodes_only_the_new_steps_and_one_context_step(api, monkeypatch) -> None:
    run = await _steps_with_gap(api, corrupt=False)
    seen: list[int] = []
    real = codec.message_from_dict

    def spy(d):
        seen.append(1)
        return real(d)

    monkeypatch.setattr(codec, "message_from_dict", spy)
    await api.get(f"{URL}/{run['id']}", params={"after": 5})
    assert len(seen) == 3  # steps 6 and 7 are new, and step 5 is the context step


# ── stop routes ──────────────────────────────────────────────────────────


async def live_run(api, hold: asyncio.Event, chat: str = "c1"):
    run = await api.world.launch(ScriptLLM([asst("report")], hold=hold), chat=chat)
    await asyncio.wait_for(run.llm.entered.wait(), 3)
    return run


async def test_stop_one_ends_it_as_stopped_by_the_operator(api) -> None:
    hold = asyncio.Event()
    run = await live_run(api, hold)
    other = await live_run(api, hold)
    resp = await api.post(f"{URL}/{run.id}/stop")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == run.id and body["state"] == "stopped_by_operator"
    assert "events" not in body and "session_id" not in body
    assert (await api.world.row(other))["state"] == "running"  # only that one
    assert api.world.mgr.live_ids() == [other.id]


async def test_stop_one_misses_and_conflicts(api) -> None:
    hold = asyncio.Event()
    run = await live_run(api, hold, "c1")
    foreign = await live_run(api, hold, "c2")
    resp = await api.post(f"{URL}/{foreign.id}/stop")  # another chat's run
    assert (resp.status_code, resp.json()["detail"]) == (404, "Sub-agent not found.")
    assert (await api.world.row(foreign))["state"] == "running"
    for path in (f"{URL}/sub_{'0' * 16}/stop", f"{URL}/not-an-id/stop"):
        resp = await api.post(path)
        assert (resp.status_code, resp.json()["detail"]) == (404, "Sub-agent not found.")
    assert (await api.post("/api/chat/sessions/nochat/subagents/stop")).status_code == 404
    assert (await api.post(f"/api/chat/sessions/nochat/subagents/{run.id}/stop")).status_code == 404
    assert (await api.post(f"{URL}/{run.id}/stop")).status_code == 200
    again = await api.post(f"{URL}/{run.id}/stop")  # already ended
    assert (again.status_code, again.json()["detail"]) == (409, "This sub-agent has already ended.")


async def test_stop_one_returns_the_ending_that_won_the_race(api) -> None:
    hold = asyncio.Event()
    run = await live_run(api, hold)
    live = api.world.mgr._runs[run.id]
    real = api.world.mgr.stop_run

    async def late(session_id, run_id, state):
        # the run starts finishing after the route read its row, before the stop begins
        api.world.mgr.finish_task(live, store.STEP_LIMIT, "its limit")
        return await real(session_id, run_id, state)

    api.world.mgr.stop_run = late  # type: ignore[method-assign]
    resp = await api.post(f"{URL}/{run.id}/stop")
    assert (resp.status_code, resp.json()["state"]) == (200, "step_limit")


async def test_stop_all_stops_the_chats_sub_agents_and_keeps_the_record(api) -> None:
    hold = asyncio.Event()
    mine = [await live_run(api, hold) for _ in range(2)]
    other = await live_run(api, hold, "c2")
    api.world.mgr._turn_runs["c1"] = (object(), [r.id for r in mine])
    resp = await api.post(f"{URL}/stop")
    assert (resp.status_code, resp.json()) == (200, {"stopped": 2})
    for run in mine:
        assert (await api.world.row(run))["state"] == "stopped_by_operator"
    assert (await api.world.row(other))["state"] == "running"
    listed = (await api.get(URL, params={"current": "1"})).json()["subagents"]
    assert [r["state"] for r in listed] == ["stopped_by_operator"] * 2  # still listed
    assert (await api.post(f"{URL}/stop")).json() == {"stopped": 0}


async def test_stop_all_counts_only_what_it_stopped(api, monkeypatch) -> None:
    gate = asyncio.Event()
    real = store.end_run

    async def slow_end(conn, run_id, **kw):  # one run is mid-ending when Stop all comes
        if kw.get("state") == store.DONE:
            await gate.wait()
        return await real(conn, run_id, **kw)

    monkeypatch.setattr(store, "end_run", slow_end)
    finishing = await api.world.launch(ScriptLLM([asst("r")]))
    running = await live_run(api, asyncio.Event())
    while api.world.mgr._runs[finishing.id].finishing is None:
        await asyncio.sleep(0.01)
    asyncio.get_running_loop().call_later(0.1, gate.set)
    resp = await api.post(f"{URL}/stop")
    assert (resp.status_code, resp.json()) == (200, {"stopped": 1})
    assert (await api.world.row(finishing))["state"] == "done"  # keeps its own ending
    assert (await api.world.row(running))["state"] == "stopped_by_operator"


async def test_current_lists_a_live_run_of_an_earlier_turn_with_its_background_flag(api) -> None:
    hold = asyncio.Event()
    left = await live_run(api, hold)
    api.world.mgr.leave_running([left.id])
    ended = await seed(api, state=store.DONE)  # in the turn's record, long ended
    fresh = await live_run(api, hold)  # live, not left running
    api.world.mgr._turn_runs["c1"] = (object(), [ended["id"], fresh.id])  # the latest turn
    got = (await api.get(URL, params={"current": "1"})).json()["subagents"]
    assert {r["id"]: r["background"] for r in got} == {
        left.id: True,
        ended["id"]: False,
        fresh.id: False,
    }
    assert [r["handle"] for r in got] == ["s1", "s2", "s3"]  # seq order
    plain = (await api.get(URL)).json()["subagents"]
    assert all("background" not in r for r in plain)  # the plain list is unchanged


async def test_the_switch_off_stops_background_runs_and_the_switch_on_clears_the_mark(api) -> None:
    hold = asyncio.Event()
    # Runs exist only for an agent whose switch is on; the setter route reads the stored one.
    assert (await api.put("/api/agents/ag/subagents", json={"enabled": True})).status_code == 200
    bg = await live_run(api, hold)
    turn_run = await live_run(api, hold)
    api.world.mgr.leave_running([bg.id])
    resp = await api.put("/api/agents/ag/subagents", json={"limit": 3})
    assert resp.status_code == 200  # a limit-only body changes nothing here
    assert api.world.mgr.background_ids("c1") == [bg.id]
    assert api.world.mgr._agents_off == set()
    resp = await api.put("/api/agents/ag/subagents", json={"enabled": False})
    assert resp.status_code == 200
    await api.world.ended(bg)
    assert (await api.world.row(bg))["state"] == "stopped_by_operator"
    assert (await api.world.row(turn_run))["state"] == "running"  # the turn's own run stays
    assert api.world.mgr._agents_off == {"ag"}
    resp = await api.put("/api/agents/ag/subagents", json={"enabled": True, "limit": 4})
    assert resp.status_code == 200 and api.world.mgr._agents_off == set()
    api.world.mgr.leave_running([turn_run.id])  # background again with the mark clear
    assert api.world.mgr.background_ids("c1") == [turn_run.id]


async def test_a_queued_run_stops_as_the_operator_too(api) -> None:
    hold = asyncio.Event()
    first = await api.world.launch(ScriptLLM([asst("r")], hold=hold), limit=1)
    queued = await api.world.launch(ScriptLLM([asst("r")]), limit=1)
    assert not queued.started
    resp = await api.post(f"{URL}/{queued.id}/stop")
    assert resp.json()["state"] == "stopped_by_operator"
    assert (await api.world.row(first))["state"] in ("waiting", "running")


@pytest.mark.parametrize(
    "path", ["/subagents/stop", f"/subagents/sub_{'0' * 16}/stop"], ids=["all", "one"]
)
async def test_both_stop_routes_need_the_credential(tmp_path, monkeypatch, path) -> None:
    from the_one import api_credential
    from the_one.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(api_credential, "_cache", {})
    monkeypatch.setattr(api_credential, "_sources", [api_credential.FileCredentialSource()])
    from the_one.interfaces.web.app import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        r = await c.post("/api/chat/sessions/chat1" + path)
    assert r.status_code == 401
