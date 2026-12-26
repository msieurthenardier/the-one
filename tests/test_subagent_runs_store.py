"""Mission 41 Flight 1 leg 2: the sub-agent record's store, the two operator-owned agent fields
and their guards on every write path.

Databases come from the schema template. The routes are in ``test_subagents_api.py``.
"""

from __future__ import annotations

import asyncio
import re

import pytest

from tests._schema_template import connect_template_db
from the_one.agent.config import AgentConfig
from the_one.db import _chat_chunks, _subagent_runs, _write_lock
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore

ENDINGS = (
    "done",
    "stopped_by_agent",
    "stopped_by_operator",
    "stopped_with_turn",
    "error",
    "needs_sign_in",
    "step_limit",
    "out_of_room",
    "interrupted",
)


@pytest.fixture
async def conn(tmp_path):
    # The shared write lock binds to the first loop that waits on it: reset it for this test.
    _write_lock.reset_for_test()
    connection = await connect_template_db(tmp_path / "subagents.db")
    yield connection
    await connection.close()
    _write_lock.reset_for_test()


async def chat(conn, sid: str = "c1", agent: str = "ag") -> ChatSessionRepository:
    repo = ChatSessionRepository(conn)
    await repo.create(ChatSession(id=sid, agent_name=agent, title="t", messages="[]"))
    return repo


async def run(conn, sid: str = "c1", **over):
    kw = dict(
        session_id=sid,
        name="n",
        task="t",
        provider_name="p",
        provider_type="mock",
        model="m",
        tool_call_id="tc",
    )
    return await _subagent_runs.create_run(conn, **{**kw, **over})


async def count(conn, table: str) -> int:
    async with conn.execute(f"SELECT COUNT(*) FROM {table}") as cur:
        return (await cur.fetchone())[0]


# ── the store ─────────────────────────────────────────────────────────────


def test_the_state_constants_and_live_tuple() -> None:
    assert (_subagent_runs.WAITING, _subagent_runs.RUNNING) == ("waiting", "running")
    assert _subagent_runs.LIVE_STATES == ("waiting", "running")
    assert _subagent_runs.ENDING_STATES == ENDINGS


async def test_foreign_keys_are_on(conn) -> None:
    async with conn.execute("PRAGMA foreign_keys") as cur:
        assert (await cur.fetchone())[0] == 1


async def test_seq_is_allocated_per_chat_and_ids_have_their_shape(conn) -> None:
    await chat(conn, "c1")
    await chat(conn, "c2")
    runs = [await run(conn, "c1"), await run(conn, "c1"), await run(conn, "c2"), await run(conn)]
    assert [r["seq"] for r in runs] == [1, 2, 1, 3]
    assert all(re.fullmatch(r"sub_[0-9a-f]{16}", r["id"]) for r in runs)
    assert runs[0]["state"] == "waiting"
    assert (runs[0]["step_count"], runs[0]["input_tokens"], runs[0]["report"]) == (0, 0, None)


async def test_concurrent_creates_never_share_a_seq(conn) -> None:
    await chat(conn)
    made = await asyncio.gather(*(run(conn) for _ in range(8)))
    assert sorted(r["seq"] for r in made) == list(range(1, 9))


async def test_an_unknown_state_is_refused_and_every_known_one_is_taken(conn) -> None:
    await chat(conn)
    with pytest.raises(ValueError):
        await run(conn, state="paused")
    assert await count(conn, "subagent_runs") == 0
    for state in (*_subagent_runs.LIVE_STATES, *ENDINGS):
        assert (await run(conn, state=state))["state"] == state


async def test_steps_come_back_in_order_and_bump_the_run(conn) -> None:
    await chat(conn)
    r = await run(conn)
    assert [await _subagent_runs.append_step(conn, r["id"], f"m{i}") for i in range(3)] == [
        1,
        2,
        3,
    ]
    assert await _subagent_runs.steps(conn, r["id"]) == [(1, "m0"), (2, "m1"), (3, "m2")]
    got = await _subagent_runs.get(conn, "c1", r["id"])
    assert got["step_count"] == 3
    assert got["last_activity_at"] >= r["last_activity_at"]


async def test_append_step_adds_its_tokens_to_the_row_and_the_ending_overwrites(conn) -> None:
    await chat(conn)
    r = await run(conn)
    await _subagent_runs.append_step(conn, r["id"], "a", input_tokens=10, output_tokens=4)
    await _subagent_runs.append_step(conn, r["id"], "b")  # none given: adds nothing
    await _subagent_runs.append_step(conn, r["id"], "c", input_tokens=7, output_tokens=1)
    got = await _subagent_runs.get(conn, "c1", r["id"])
    assert (got["input_tokens"], got["output_tokens"], got["step_count"]) == (17, 5, 3)
    await _subagent_runs.end_run(conn, r["id"], state="done", input_tokens=99, output_tokens=33)
    got = await _subagent_runs.get(conn, "c1", r["id"])
    assert (got["input_tokens"], got["output_tokens"]) == (99, 33)  # the ending's own totals


async def test_append_step_for_a_gone_or_ended_run_is_none_and_writes_nothing(conn) -> None:
    await chat(conn)
    assert await _subagent_runs.append_step(conn, "sub_" + "0" * 16, "x") is None
    r = await run(conn)
    await ChatSessionRepository(conn).delete("c1")
    assert await _subagent_runs.append_step(conn, r["id"], "x") is None
    assert await count(conn, "subagent_steps") == 0
    await chat(conn)
    ended = await run(conn)
    assert await _subagent_runs.append_step(conn, ended["id"], "before") == 1
    assert await _subagent_runs.end_run(conn, ended["id"], state="done") is True
    assert await _subagent_runs.append_step(conn, ended["id"], "after") is None
    assert await _subagent_runs.steps(conn, ended["id"]) == [(1, "before")]
    assert (await _subagent_runs.get(conn, "c1", ended["id"]))["step_count"] == 1


async def test_new_run_id_and_a_caller_supplied_id(conn) -> None:
    await chat(conn)
    made = _subagent_runs.new_run_id()
    assert re.fullmatch(r"sub_[0-9a-f]{16}", made)
    assert (await run(conn, run_id=made))["id"] == made
    assert re.fullmatch(r"sub_[0-9a-f]{16}", (await run(conn))["id"])


async def test_mark_running_writes_only_from_waiting(conn) -> None:
    await chat(conn)
    r = await run(conn)
    assert r["started_at"] is None
    assert await _subagent_runs.mark_running(conn, r["id"]) is True
    got = await _subagent_runs.get(conn, "c1", r["id"])
    assert got["state"] == "running" and got["started_at"] is not None
    assert await _subagent_runs.mark_running(conn, r["id"]) is False  # already running
    assert await _subagent_runs.end_run(conn, r["id"], state="done") is True
    assert await _subagent_runs.mark_running(conn, r["id"]) is False  # ended
    assert (await _subagent_runs.get(conn, "c1", r["id"]))["state"] == "done"
    assert await _subagent_runs.mark_running(conn, "sub_" + "0" * 16) is False  # no row


@pytest.mark.parametrize("live", ["waiting", "running"])
async def test_an_ending_is_written_once(conn, live) -> None:
    await chat(conn)
    r = await run(conn, state=live)
    first = await _subagent_runs.end_run(
        conn, r["id"], state="error", reason="boom", report="half", input_tokens=3, output_tokens=4
    )
    second = await _subagent_runs.end_run(conn, r["id"], state="done", report="other")
    got = await _subagent_runs.get(conn, "c1", r["id"])
    assert (first, second) == (True, False)
    assert (got["state"], got["reason"], got["report"]) == ("error", "boom", "half")
    assert (got["input_tokens"], got["output_tokens"]) == (3, 4)
    assert got["ended_at"] is not None


async def test_end_run_refuses_a_state_that_is_not_an_ending_and_skips_a_gone_row(conn) -> None:
    await chat(conn)
    r = await run(conn)
    for bad in ("running", "waiting", "nope"):
        with pytest.raises(ValueError):
            await _subagent_runs.end_run(conn, r["id"], state=bad)
    assert await _subagent_runs.end_run(conn, "sub_" + "0" * 16, state="done") is False


async def test_a_claim_is_won_once_and_released(conn) -> None:
    await chat(conn)
    a, b = await run(conn), await run(conn)
    assert await _subagent_runs.claim_delivered(conn, []) == []
    assert await _subagent_runs.claim_delivered(conn, [a["id"]]) == [a["id"]]
    stamp = (await _subagent_runs.get(conn, "c1", a["id"]))["delivered_at"]
    assert stamp is not None
    # a second claim wins only what is still free, in input order
    assert await _subagent_runs.claim_delivered(conn, [a["id"], b["id"]]) == [b["id"]]
    assert await _subagent_runs.claim_delivered(conn, [a["id"], b["id"]]) == []
    assert (await _subagent_runs.get(conn, "c1", a["id"]))["delivered_at"] == stamp
    await _subagent_runs.release_delivered(conn, [a["id"]])
    await _subagent_runs.release_delivered(conn, [])
    assert (await _subagent_runs.get(conn, "c1", a["id"]))["delivered_at"] is None
    assert (await _subagent_runs.get(conn, "c1", b["id"]))["delivered_at"] is not None
    assert await _subagent_runs.claim_delivered(conn, [a["id"]]) == [a["id"]]  # wins again


async def test_the_startup_sweep_interrupts_only_live_runs(conn) -> None:
    await chat(conn)
    waiting, running = await run(conn), await run(conn, state="running")
    done = await run(conn, state="done")
    assert await _subagent_runs.interrupt_live(conn, "The app stopped.") == 2
    assert await _subagent_runs.interrupt_live(conn, "again") == 0
    for r in (waiting, running):
        got = await _subagent_runs.get(conn, "c1", r["id"])
        assert (got["state"], got["reason"]) == ("interrupted", "The app stopped.")
        assert got["ended_at"] is not None
    assert (await _subagent_runs.get(conn, "c1", done["id"]))["state"] == "done"


async def test_agent_settings_and_chat_owner(conn) -> None:
    store = SQLiteAgentStore(conn)
    await store.save(AgentConfig(name="ag"))
    assert await _subagent_runs.agent_settings(conn, "ag") == (False, 5)
    await _subagent_runs.set_agent_settings(conn, "ag", enabled=True, limit=3)
    assert await _subagent_runs.agent_settings(conn, "ag") == (True, 3)
    assert await _subagent_runs.agent_settings(conn, "nope") is None
    await chat(conn, "c1", "ag")
    assert await _subagent_runs.chat_owner(conn, "c1") == ("ag", None)
    await conn.execute("UPDATE chat_sessions SET platform = 'discord' WHERE id = 'c1'")
    await conn.commit()
    assert await _subagent_runs.chat_owner(conn, "c1") == ("ag", "discord")
    assert await _subagent_runs.chat_owner(conn, "nope") is None


async def test_list_and_get_are_scoped_to_the_chat(conn) -> None:
    await chat(conn, "c1")
    await chat(conn, "c2")
    a, b = await run(conn, "c1"), await run(conn, "c2")
    assert [r["id"] for r in await _subagent_runs.list_for_chat(conn, "c1")] == [a["id"]]
    assert await _subagent_runs.list_for_chat(conn, "nope") == []
    assert (await _subagent_runs.get(conn, "c1", a["id"]))["id"] == a["id"]
    assert await _subagent_runs.get(conn, "c1", b["id"]) is None


async def test_deleting_the_chat_cascades_to_runs_and_steps(conn) -> None:
    await chat(conn, "c1")
    await chat(conn, "keep")
    r = await run(conn, "c1")
    await _subagent_runs.append_step(conn, r["id"], "x")
    other = await run(conn, "keep")
    await _subagent_runs.append_step(conn, other["id"], "y")
    await ChatSessionRepository(conn).delete("c1")
    assert [x["id"] for x in await _subagent_runs.list_for_chat(conn, "keep")] == [other["id"]]
    assert await count(conn, "subagent_runs") == 1
    assert await count(conn, "subagent_steps") == 1


async def test_the_chunked_delete_and_the_agent_delete_cascade(conn) -> None:
    store = SQLiteAgentStore(conn)
    await store.save(AgentConfig(name="ag"))
    await chat(conn, "c1")
    r = await run(conn, "c1")
    await _subagent_runs.append_step(conn, r["id"], "x")
    await _chat_chunks.delete_chats_chunked(conn, "ag", ["c1"], notify=False, checkpoint=False)
    assert (await count(conn, "subagent_runs"), await count(conn, "subagent_steps")) == (0, 0)
    await chat(conn, "c2")
    r = await run(conn, "c2")
    await _subagent_runs.append_step(conn, r["id"], "x")
    await store.delete("ag")
    assert (await count(conn, "subagent_runs"), await count(conn, "subagent_steps")) == (0, 0)


async def test_purge_messages_clears_the_runs_and_keeps_the_chat(conn) -> None:
    repo = await chat(conn, "c1")
    await chat(conn, "other")
    r = await run(conn, "c1")
    await _subagent_runs.append_step(conn, r["id"], "x")
    kept = await run(conn, "other")
    await repo.purge_messages("c1")
    assert await _subagent_runs.list_for_chat(conn, "c1") == []
    assert await _subagent_runs.steps(conn, r["id"]) == []
    assert [x["id"] for x in await _subagent_runs.list_for_chat(conn, "other")] == [kept["id"]]
    assert await repo.get("c1") is not None
    await repo.purge_messages("c1")  # a chat with no runs: the delete is a no-op


async def test_the_setter_sets_only_the_fields_given(conn) -> None:
    store = SQLiteAgentStore(conn)
    await store.save(AgentConfig(name="ag"))
    got = await store.load("ag")
    assert (got.subagents_enabled, got.subagents_limit) == (False, 5)
    await _subagent_runs.set_agent_settings(conn, "ag", limit=9)
    got = await store.load("ag")
    assert (got.subagents_enabled, got.subagents_limit) == (False, 9)
    await _subagent_runs.set_agent_settings(conn, "ag", enabled=True)
    got = await store.load("ag")
    assert (got.subagents_enabled, got.subagents_limit) == (True, 9)
    await _subagent_runs.set_agent_settings(conn, "ag")  # neither: a no-op
    with pytest.raises(KeyError):
        await _subagent_runs.set_agent_settings(conn, "nope", enabled=True)


# ── the fields and `save` ────────────────────────────────────────────────


def test_the_fields_default_and_are_validated_one_to_twenty() -> None:
    cfg = AgentConfig(name="x")
    assert (cfg.subagents_enabled, cfg.subagents_limit) == (False, 5)
    for ok in (1, 20):
        assert AgentConfig(name="x", subagents_limit=ok).subagents_limit == ok
    for bad in (0, 21):
        with pytest.raises(ValueError):
            AgentConfig(name="x", subagents_limit=bad)


def test_save_inserts_both_columns_and_never_updates_them() -> None:
    import inspect

    source = inspect.getsource(SQLiteAgentStore.save)
    start, end = source.index("INSERT INTO agents"), source.index("updated_at=excluded")
    insert, update = source[start:end].split("ON CONFLICT(name) DO UPDATE")
    assert "subagents_enabled" in insert and "subagents_limit" in insert
    assert "subagents_enabled" not in update and "subagents_limit" not in update


async def test_save_writes_the_fields_on_a_new_row_only(conn) -> None:
    store = SQLiteAgentStore(conn)
    await store.save(AgentConfig(name="plain"))
    got = await store.load("plain")
    assert (got.subagents_enabled, got.subagents_limit) == (False, 5)
    await store.save(AgentConfig(name="ag", subagents_enabled=True, subagents_limit=9))
    got = await store.load("ag")
    assert (got.subagents_enabled, got.subagents_limit) == (True, 9)
    await _subagent_runs.set_agent_settings(conn, "ag", enabled=True, limit=7)
    cfg = await store.load("ag")
    cfg.subagents_enabled, cfg.subagents_limit, cfg.description = False, 2, "changed"
    await store.save(cfg)
    got = await store.load("ag")
    assert (got.subagents_enabled, got.subagents_limit, got.description) == (True, 7, "changed")
