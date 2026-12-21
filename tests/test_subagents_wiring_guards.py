"""M41 F1 L6 (DD13, DD16): the structure the sub-agent wiring depends on.

- every ``agent.step(`` and ``resume_after_auth(`` call site under ``the_one/`` is known (a new
  one must say whether a sub-agent can start there and what ends it);
- the turn's ``finally`` stays synchronous: no ``await``, ``try`` or shield is added to it;
- the wiring module imports neither ``app`` nor ``api``;
- the startup sweep and the shutdown drain keep their places in the lifespan;
- the sweep and the drain behave as specified on seeded rows.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
from collections import Counter
from pathlib import Path

import pytest
from _subagent_env import Fn, ScriptLLM, World, asst, call, close_world, make_world

from tests import _source_scan
from the_one.db import _subagent_runs as store
from the_one.interfaces.web import _subagents_wiring as wiring
from the_one.interfaces.web.app import lifespan
from the_one.subagents.manager import SWEPT_REASON, get_manager

ROOT = Path(__file__).resolve().parent.parent / "the_one"

# Per file under the_one/: the calls to ``.step(`` and ``.resume_after_auth(``, and why each is
# safe. A new site must be added here with the same answer (agents.md "Sub-agents (M41)").
STEP_CALL_SITES = {
    # The chat turn and the resume (ended by the wiring's end_turn), and the two self-test turns
    # (a start is refused there: no chat id).
    "interfaces/web/app.py": 4,
    # A connector turn: a start is refused (the turn has a peer, and the chat has a platform).
    "connectors/inbound.py": 1,
    # The CLI: no turn context, and its factory has no store.
    "interfaces/cli.py": 1,
    # A sub-agent's own loop: it has no sub-agent tools.
    "subagents/driver.py": 1,
}


def _step_calls() -> Counter[str]:
    found: Counter[str] = Counter()
    for path in _source_scan.py_files(ROOT):
        tree = ast.parse(_source_scan.text(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("step", "resume_after_auth")
            ):
                found[path.relative_to(ROOT).as_posix()] += 1
    return found


def test_every_step_call_site_is_listed() -> None:
    assert dict(_step_calls()) == STEP_CALL_SITES


def _function(name: str) -> ast.AsyncFunctionDef:
    tree = ast.parse(_source_scan.text(ROOT / "interfaces/web/app.py"))
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
            return node
    raise AssertionError(name)


@pytest.mark.parametrize("name", ["_process_and_broadcast", "_resume_paused_session"])
def test_the_turns_finally_is_synchronous_and_ends_with_the_wiring_call(name: str) -> None:
    """DD13: an ``await`` there would sit before the turn's save and its ``done`` frame."""
    finals = [
        n.finalbody
        for n in ast.walk(_function(name))
        if isinstance(n, ast.Try)
        and any("current_turn.reset" in ast.unparse(s) for s in n.finalbody)
    ]
    assert len(finals) == 1
    body = finals[0]
    for stmt in body:
        for node in ast.walk(stmt):
            assert not isinstance(node, (ast.Await, ast.Try, ast.AsyncFor, ast.AsyncWith)), name
    assert "subagents_wiring.end_turn(" in ast.unparse(body[-1])


def test_the_wiring_imports_neither_app_nor_api() -> None:
    tree = ast.parse(_source_scan.text(ROOT / "interfaces/web/_subagents_wiring.py"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
            modules.update(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            modules.update(a.name for a in node.names)
    assert not {m for m in modules if m.endswith((".app", ".api"))}


def test_the_startup_sweep_runs_before_the_routine_scheduler_in_source() -> None:
    source = inspect.getsource(lifespan)
    assert source.index("subagents_wiring.startup_sweep()") < source.index(
        "_routine_runner.registry.reopen()"
    )


def test_the_shutdown_drain_follows_the_resume_tasks_and_precedes_every_other_drain() -> None:
    source = inspect.getsource(lifespan)
    drain = source.index("subagents_wiring.shutdown_drain()")
    assert source.index("_inflight_resume_tasks), return_exceptions=True") < drain
    assert drain < source.index("_viewing_reg.drain_marks()")


def test_the_wake_scheduler_closes_first_of_all_in_the_shutdown() -> None:
    """M41 F3 DD11: `uninstall` precedes the routine scheduler's stop (so nothing starts a turn
    while the rest of shutdown drains), and install follows the startup sweep."""
    source = inspect.getsource(lifespan)
    assert source.index("_subagents_wake.uninstall()") < source.index("_routine_scheduler.stop()")
    assert source.index("_subagents_wake.uninstall()") < source.index("_inflight_tasks")
    assert source.index("subagents_wiring.startup_sweep()") < source.index(
        "_subagents_wake.install("
    )
    assert source.count("_subagents_wake.install(") == 1
    assert source.count("_subagents_wake.uninstall()") == 1


# ── the sweep and the drain, on seeded rows ──────────────────────────────


@pytest.fixture
async def world(tmp_path, monkeypatch):
    w = await make_world(tmp_path, monkeypatch)
    yield w
    await close_world(w)


async def seeded(world: World, state: str) -> dict:
    return await store.create_run(
        world.conn,
        session_id="c1",
        name="n",
        task="t",
        provider_name="p",
        provider_type="mock",
        model="m",
        tool_call_id=None,
        state=state,
    )


async def test_the_startup_sweep_interrupts_live_rows_only(world) -> None:
    waiting = await seeded(world, store.WAITING)
    running = await seeded(world, store.RUNNING)
    done = await seeded(world, store.RUNNING)
    await store.end_run(world.conn, done["id"], state=store.DONE, report="r")
    await wiring.startup_sweep()
    got = {r["id"]: r for r in await store.list_for_chat(world.conn, "c1")}
    for row in (waiting, running):
        assert got[row["id"]]["state"] == store.INTERRUPTED
        assert got[row["id"]]["reason"] == SWEPT_REASON
    assert got[done["id"]]["state"] == store.DONE


async def test_a_failing_sweep_or_drain_is_logged_and_never_raised(world, monkeypatch, caplog):
    async def boom(*a, **kw):
        raise RuntimeError("no database")

    monkeypatch.setattr(get_manager(), "sweep_startup", boom)
    monkeypatch.setattr(get_manager(), "drain", boom)
    await wiring.startup_sweep()
    await wiring.shutdown_drain()
    assert caplog.text.count("failed") == 2


async def test_the_shutdown_drain_writes_every_ending(world) -> None:
    gate = asyncio.Event()

    async def body() -> str:
        await gate.wait()
        return "never"

    runs = [
        await world.launch(ScriptLLM([asst("", call("t", "work")), asst("r")]), Fn("work", body))
        for _ in range(2)
    ]
    await asyncio.sleep(0.05)
    await wiring.shutdown_drain()
    assert [(await world.row(r))["state"] for r in runs] == [store.STOPPED_WITH_TURN] * 2
    assert world.mgr.live_ids() == []
