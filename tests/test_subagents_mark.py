"""Sortie 37 (DD4): the sub-agent manager's off mark follows the stored switch, through every
write that can change the switch or move a name. Orderings are forced with events and database
round trips, never sleeps."""

from __future__ import annotations

import asyncio

import pytest
from _subagent_env import close_world, make_world

from tests.test_gleepglorp_proposals_api import propose, world  # noqa: F401
from tests.test_subagents_wiring import start_blocked
from the_one.db import _subagent_runs as store
from the_one.db import connection
from the_one.db.repositories import SQLiteAgentStore
from the_one.gleepglorp.proposals import apply as proposal_apply
from the_one.interfaces.web import _subagents_wiring as wiring
from the_one.subagents.manager import get_manager


def off(name: str) -> bool:
    return get_manager().is_agent_off(name)


@pytest.fixture
def stops(monkeypatch):
    """The names ``stop_background_nowait`` was asked to stop, in order."""
    seen: list[str] = []
    monkeypatch.setattr(get_manager(), "stop_background_nowait", seen.append)
    return seen


async def switch(world, name: str, enabled: bool) -> None:  # noqa: F811
    resp = await world.client.put(f"/api/agents/{name}/subagents", json={"enabled": enabled})
    assert resp.status_code == 200, resp.text


async def create(world, name: str, **body) -> None:  # noqa: F811
    resp = await world.client.post("/api/agents", json={"name": name, **body})
    assert resp.status_code == 201, resp.text


# ── the operator's routes ────────────────────────────────────────────────


async def test_the_setter_route_marks_and_clears(world, stops) -> None:  # noqa: F811
    await switch(world, "plain", False)
    assert off("plain") and stops == ["plain"]
    resp = await world.client.put("/api/agents/plain/subagents", json={"limit": 3})
    assert resp.status_code == 200 and off("plain")  # the limit alone keeps it off
    await switch(world, "plain", True)
    assert not off("plain")


async def test_two_crossing_writes_leave_the_mark_as_the_row(world) -> None:  # noqa: F811
    for first, second in ((True, False), (False, True)):
        await asyncio.gather(switch(world, "plain", first), switch(world, "plain", second))
        cfg = await SQLiteAgentStore(world.conn, world.enc).load("plain")
        assert off("plain") is (not cfg.subagents_enabled)


async def test_a_create_marks_what_it_stored_over_a_reused_name(world) -> None:  # noqa: F811
    get_manager().set_agent_off("again", True)  # a mark an earlier agent of the name left
    await create(world, "again")
    assert not off("again")
    await create(world, "quiet", subagents_enabled=False)
    assert off("quiet")


async def test_a_rename_syncs_the_new_name_only(world) -> None:  # noqa: F811
    get_manager().set_agent_off("target", True)
    await switch(world, "plain", True)
    resp = await world.client.post("/api/agents/plain/rename", json={"new_name": "target"})
    assert resp.status_code == 200, resp.text
    assert not off("target")
    await switch(world, "target", False)
    resp = await world.client.post("/api/agents/target/rename", json={"new_name": "moved"})
    assert resp.status_code == 200, resp.text
    # The old name keeps its mark: a running turn's sub-agents still carry it.
    assert off("moved") and off("target")


async def test_a_delete_clears_the_mark(world) -> None:  # noqa: F811
    await create(world, "gone", subagents_enabled=False)
    assert (await world.client.delete("/api/agents/gone")).status_code == 200
    assert not off("gone")


async def test_a_recreate_as_off_before_the_delete_finishes_stays_off(
    world,  # noqa: F811
    monkeypatch,
) -> None:
    entered, gate = asyncio.Event(), asyncio.Event()

    async def held(conn) -> None:
        entered.set()
        await gate.wait()

    await create(world, "gone", subagents_enabled=False)
    monkeypatch.setattr(connection, "checkpoint_wal", held)  # after the store's delete
    deleting = asyncio.create_task(world.client.delete("/api/agents/gone"))
    await asyncio.wait_for(entered.wait(), 5)
    await create(world, "gone", subagents_enabled=False)
    gate.set()
    assert (await deleting).status_code == 200
    assert off("gone")


# ── an approved proposal ─────────────────────────────────────────────────


async def approve(world, pid):  # noqa: F811
    return await world.client.post(f"/api/gleepglorp/proposals/{pid}/approve")


async def test_an_approved_switch_marks_and_clears(world, stops) -> None:  # noqa: F811
    await switch(world, "plain", True)
    pid = await propose(world, "agent", "change", {"subagents_enabled": False}, agent="plain")
    assert not off("plain")
    assert (await approve(world, pid)).status_code == 200
    assert off("plain") and stops == ["plain"]
    get_manager().set_agent_off("Fresh", True)
    pid = await propose(world, "agent", "create", {"name": "Fresh"}, session="s2")
    assert (await approve(world, pid)).status_code == 200
    assert not off("Fresh")


async def test_a_frame_that_raises_after_an_approval_still_marks(
    world,  # noqa: F811
    monkeypatch,
    stops,
) -> None:
    await switch(world, "plain", True)
    pid = await propose(world, "agent", "change", {"subagents_enabled": False}, agent="plain")

    async def broken(*a) -> None:
        raise RuntimeError("frame failed")

    monkeypatch.setattr(proposal_apply, "push_proposal_changed", broken)
    with pytest.raises(RuntimeError, match="frame failed"):
        await approve(world, pid)
    assert off("plain") and stops == ["plain"]


async def test_the_helper_waits_out_an_approval_that_rolls_back(
    world,  # noqa: F811
    monkeypatch,
    stops,
) -> None:
    await switch(world, "plain", True)
    pid = await propose(world, "agent", "change", {"subagents_enabled": False}, agent="plain")
    helpers: list[asyncio.Task] = []

    async def mark_while_a_helper_runs(conn, *a, **kw) -> bool:
        # The switch is written but not committed: a helper called now must not see it.
        helpers.append(asyncio.create_task(wiring.sync_mark(conn, "plain")))
        for _ in range(5):  # round trips: an unguarded read would have finished by now
            async with conn.execute("SELECT 1") as cur:
                await cur.fetchone()
        return False  # the row is no longer open: the change rolls back

    monkeypatch.setattr(proposal_apply, "mark_op", mark_while_a_helper_runs)
    assert (await approve(world, pid)).status_code == 409
    await helpers[0]
    assert stops == [] and not off("plain")


# ── the helper itself ────────────────────────────────────────────────────


@pytest.fixture
async def runs(tmp_path, monkeypatch):
    w = await make_world(tmp_path, monkeypatch)
    yield w
    await close_world(w)


async def test_off_stops_the_background_runs_as_stopped_by_operator(runs) -> None:
    run_ = await start_blocked(runs, "c1")
    get_manager().leave_running([run_.id])
    conn = runs.env.store.conn
    await store.set_agent_settings(conn, "ag", enabled=False)
    await wiring.sync_mark(conn, "ag")
    await runs.settle()
    assert (await runs.row(run_))["state"] == store.STOPPED_BY_OPERATOR


async def test_the_helper_never_raises(runs) -> None:
    class Broken:
        async def commit(self) -> None: ...

        async def rollback(self) -> None: ...

        def execute(self, *a):
            raise RuntimeError("no database")

    get_manager().set_agent_off("ag", True)
    await wiring.sync_mark(Broken(), "ag")  # type: ignore[arg-type]
    assert off("ag")  # left as it was
