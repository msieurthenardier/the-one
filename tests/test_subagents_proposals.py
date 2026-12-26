"""Sortie 37: GleepGlorp may propose an agent's sub-agents switch and limit, and an approved
change writes them with the agent's save and the proposal's status mark (DD3, DD5)."""

from __future__ import annotations

import pytest

from tests.test_gleepglorp_proposals_apply import NOW, make, run, status_of, world  # noqa: F401
from the_one.db._subagent_runs import set_agent_settings
from the_one.gleepglorp.proposals import apply as proposal_apply
from the_one.gleepglorp.proposals import shape
from the_one.gleepglorp.proposals.store import proposal_view


async def stored(ns, name: str = "wide") -> tuple[bool, int]:
    cfg = await ns.deps.store.load(name)
    return cfg.subagents_enabled, cfg.subagents_limit


async def view_of(ns, pid) -> dict:
    return await proposal_view(ns.conn, await ns.repo.get(pid))


async def test_a_rolled_back_mark_leaves_the_stored_values(world, monkeypatch) -> None:  # noqa: F811
    changes = {"subagents_enabled": True, "subagents_limit": 9}
    pid = await make(world, "agent", "change", changes, agent="wide")

    async def no_longer_open(*a, **kw) -> bool:
        return False

    monkeypatch.setattr(proposal_apply, "mark_op", no_longer_open)
    assert (await run(world, pid)).outcome == "closed"
    assert await stored(world) == (False, 5)


async def test_a_moved_named_field_is_stale_and_override_applies(world) -> None:  # noqa: F811
    pid = await make(world, "agent", "change", {"subagents_limit": 8}, agent="wide")
    await set_agent_settings(world.conn, "wide", limit=13)
    res = await run(world, pid)
    assert res.outcome == "stale"
    assert res.stale == [
        {
            "field": "subagents_limit",
            "label": "Sub-agents running at once",
            "current": 13,
            "proposed": 8,
        }
    ]
    assert await stored(world) == (False, 13) and await status_of(world, pid) == "pending"
    assert (await run(world, pid, override=True)).outcome == "applied"
    assert await stored(world) == (False, 8)


@pytest.mark.parametrize(
    "changes,want",
    [({}, True), ({"subagents_enabled": False}, False), ({"subagents_enabled": True}, True)],
)
async def test_a_create_proposal_always_records_and_shows_the_switch(
    world,  # noqa: F811
    changes,
    want,
) -> None:
    pid = await make(world, "agent", "create", {"name": "Fresh", **changes})
    view = await view_of(world, pid)
    assert view["changes"]["subagents_enabled"] is want
    assert view["labels"]["subagents_enabled"] == "Sub-agents"
    assert (await run(world, pid)).outcome == "applied"
    assert await stored(world, "Fresh") == (want, 5)


async def test_a_create_proposal_stores_a_named_limit(world) -> None:  # noqa: F811
    pid = await make(world, "agent", "create", {"name": "Fresh", "subagents_limit": 3})
    assert (await run(world, pid)).outcome == "applied"
    assert await stored(world, "Fresh") == (True, 3)


async def test_a_fill_gets_no_switch_added_and_a_change_no_extra_field(world) -> None:  # noqa: F811
    async def normalize(action, changes, mode, **target):
        return await shape.normalize(
            "agent",
            action,
            target,
            changes,
            conn=world.conn,
            now=NOW,
            zone=NOW.tzinfo,
            enc=world.enc,
            mode=mode,
        )

    filled = await normalize("create", {"name": "Fresh"}, "fill")
    assert "subagents_enabled" not in filled.changes
    both = await normalize("create", {"name": "Fresh", "subagents_limit": 4}, "fill")
    assert both.changes == {"name": "Fresh", "subagents_limit": 4}
    change = await normalize("change", {"description": "d"}, "propose", agent="wide")
    assert change.changes == {"description": "d"}


@pytest.mark.parametrize(
    "key,value",
    [
        ("subagents_enabled", "yes"),
        ("subagents_enabled", None),
        ("subagents_limit", 0),
        ("subagents_limit", 21),
        ("subagents_limit", True),
    ],
)
async def test_a_bad_proposed_value_is_refused(world, key, value) -> None:  # noqa: F811
    with pytest.raises(shape.ShapeError):
        await make(world, "agent", "change", {key: value}, agent="wide")
