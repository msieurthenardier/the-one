"""What the eval harness does for a scenario with ``[agent] subagents_enabled = true`` (M41 F1 L7).

Kept out of ``harness.py`` so that frozen module's diff stays small. Nothing here changes a
scenario without the switch: the harness calls these only when ``Scenario.subagents_enabled`` is
set.

* **The chat row.** ``StartSubagentTool`` reads the chat's owner through ``chat_sessions`` and a
  run row references the chat, so a switch-on conversation gets a real row (``create_chat``)
  before its first turn and loses it (``delete_chat``) once its runs have been collected.
* **The turn's end.** The app ends a turn's sub-agents when the reply ends; the harness does the
  same in every turn's ``finally`` (``end_turn``), outside the turn's own time limit, so a turn
  that timed out or failed leaves none running. After the attempt ``check_nothing_live`` proves
  it; a run left over is a harness failure, never a model failure, and the manager is reset.
* **Attribution.** ``attributed_builds`` wraps ``AgentFactory.build_subagent`` and sets
  ``ORIGIN`` for the length of the build. The provider patch reads it where a provider is made,
  so a sub-agent's calls are recorded under its own label and never reach the parent's
  ``systems`` or ``starting_schemas``. Attribution is set where the sub-agent is built, not
  inferred from the order of calls.
* **The trace.** ``collect_runs`` reads the chat's ``subagent_runs`` rows and each run's stored
  steps, for the checks and the transcript.
* **The check-in.** ``checkin_setting`` sets ``THE_ONE_SUBAGENT_CHECKIN_SECONDS`` for the length
  of an attempt (the harness's own turn limit equals the app's default interval, so a turn would
  time out before a check-in arrived). It is not a pinned variable and is not fingerprinted.
* **The text digest.** ``text_digest`` is one sha256 over the four tools' descriptions and
  parameter schemas, ``SUBAGENT_PROMPT``, the wake and check-in sentences and a rendered
  ``wake_text``. The prompt fingerprint leaves extra configurations
  out, so it cannot see an edit to this text; record the digest beside every run.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import hashlib
import json
import os
from typing import Any

CHECKIN_ENV = "THE_ONE_SUBAGENT_CHECKIN_SECONDS"
EVAL_CHECKIN_SECONDS = "120"
PARENT = "parent"

# The label of the sub-agent being built, or None outside a sub-agent build. A ContextVar, so a
# build is attributed to the task that runs it.
ORIGIN: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "evals_subagent_origin", default=None
)


class HarnessFailure(Exception):  # noqa: N818 - a harness fault, not a model failure
    """The harness itself left something behind (a live sub-agent after an attempt)."""


@contextlib.contextmanager
def checkin_setting(value: str = EVAL_CHECKIN_SECONDS):
    """Set the check-in interval for the length of the block and restore the old value."""
    old = os.environ.get(CHECKIN_ENV)
    os.environ[CHECKIN_ENV] = value
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(CHECKIN_ENV, None)
        else:
            os.environ[CHECKIN_ENV] = old


@contextlib.contextmanager
def attributed_builds(recorder: Any):
    """Wrap ``AgentFactory.build_subagent``: for the length of each build ``ORIGIN`` names the
    sub-agent (``subagent:1``, ``subagent:2``, ... in build order for this recorder)."""
    from the_one.agent.factory import AgentFactory

    original = AgentFactory.build_subagent

    async def build_subagent(self: Any, config: Any) -> Any:
        recorder.subagent_builds += 1
        token = ORIGIN.set(f"subagent:{recorder.subagent_builds}")
        try:
            return await original(self, config)
        finally:
            ORIGIN.reset(token)

    AgentFactory.build_subagent = build_subagent  # type: ignore[method-assign]
    try:
        yield
    finally:
        AgentFactory.build_subagent = original  # type: ignore[method-assign]


async def apply_switch(conn: Any, agent_name: str, *, limit: int | None) -> None:
    """Turn the agent's switch on (and set its limit) through the targeted setter: the agent's
    own ``save`` never writes the operator-owned columns."""
    from the_one.db import _subagent_runs as store

    await store.set_agent_settings(conn, agent_name, enabled=True, limit=limit)


async def create_chat(conn: Any, session_id: str, agent_name: str) -> None:
    """The conversation's real chat row (no platform: a web chat)."""
    from the_one.db.models import ChatSession
    from the_one.db.repositories import ChatSessionRepository

    await ChatSessionRepository(conn).create(
        ChatSession(id=session_id, agent_name=agent_name, title="eval")
    )


async def delete_chat(conn: Any, session_id: str) -> None:
    """Delete the chat row (its runs and their steps go by cascade). Safe when it is gone."""
    from the_one.db.repositories import ChatSessionRepository

    with contextlib.suppress(KeyError):  # gone already: nothing to delete
        await ChatSessionRepository(conn).delete(session_id)


async def end_turn(run_ids: list[str]) -> None:
    """Stop a turn's sub-agents, as the app does when the reply ends."""
    from the_one.subagents.manager import get_manager

    await get_manager().end_turn(run_ids)


def leave_running(run_ids: list[str], session_id: str) -> list[str]:
    """A clean turn's end with ``leave_running``: hand the turn's runs to the manager as the app
    does, and return the chat's background run ids as they stand right after (``left_ids``)."""
    from the_one.subagents.manager import get_manager

    manager = get_manager()
    manager.leave_running(run_ids)
    return list(manager.background_ids(session_id))


async def stop_chat(session_id: str) -> None:
    """Stop every live run of the chat (``stopped_with_turn``), as deleting a chat does, before
    its rows are read: a conversation that left runs running ends with none live."""
    from the_one.subagents.manager import get_manager

    await get_manager().stop_chat(session_id)


async def await_wake(
    conn: Any, session_id: str, left_ids: list[str], timeout: float
) -> list[dict[str, Any]] | None:
    """The rows a wake would name, or ``None`` when the turn is skipped.

    Waits for each left-running id on the manager's ``ended_future`` (``None``: already ended),
    bounded by ``timeout``; on a timeout the chat's runs are stopped first and the turn is skipped.
    Reads the rows with ``store.get_many`` and keeps ``results.wake_rows``: a run that ended in
    a stop, or whose report was already collected, is not named."""
    from the_one.db import _subagent_runs as store
    from the_one.subagents import results
    from the_one.subagents.manager import get_manager

    manager = get_manager()
    futures = [f for f in (manager.ended_future(i) for i in left_ids) if f is not None]
    if futures:
        _done, pending = await asyncio.wait(futures, timeout=timeout)
        if pending:
            await manager.stop_chat(session_id)
            return None
    if not left_ids:
        return None
    return results.wake_rows(await store.get_many(conn, session_id, left_ids)) or None


async def collect_runs(conn: Any, session_id: str, conversation: int) -> list[dict[str, Any]]:
    """The chat's sub-agent rows as plain views in start order, each with its decoded steps."""
    from the_one.db import _subagent_runs as store

    out: list[dict[str, Any]] = []
    for row in await store.list_for_chat(conn, session_id):
        steps = []
        for _seq, encoded in await store.steps(conn, row["id"]):
            try:
                steps.append(json.loads(encoded))
            except ValueError:
                steps.append({"role": "unreadable", "content": str(encoded)[:200]})
        out.append(
            {
                **row,
                "handle": f"s{row['seq']}",
                "conversation": conversation,
                "steps": steps,
            }
        )
    return out


async def check_nothing_live() -> str | None:
    """None when the manager holds no live run; else a sentence naming how many, after the
    manager has been reset so nothing leaks into the next attempt."""
    from the_one.subagents.manager import get_manager

    manager = get_manager()
    live = manager.live_ids()
    if not live:
        return None
    tasks = manager.reset_for_test()
    if tasks:
        with contextlib.suppress(Exception):
            await asyncio.wait(tasks, timeout=5)
    return f"{len(live)} sub-agent run(s) were still live after the attempt"


def extra_presets(all_presets: dict[str, Any], selected: dict[str, Any]) -> dict[str, Any]:
    """The presets of ``models.toml`` that need no token and were not selected: a switch-on run
    creates their provider rows too, so a scenario can name one whichever models the run chose."""
    return {n: p for n, p in all_presets.items() if n not in selected and not p.needs_token}


def text_digest() -> str:
    """One sha256 over the four sub-agent tools' names, descriptions and parameter schemas,
    ``SUBAGENT_PROMPT``, the wake and check-in fixed sentences and a rendered ``wake_text`` of a
    fixed fake row: the platform prompt text this feature adds. (M41 F3 L5 added the last three;
    Flight 1's digest ``560360da...`` is no longer reproducible by design.)"""
    from the_one.subagents import results
    from the_one.subagents.prompt import SUBAGENT_PROMPT
    from the_one.subagents.tools import ListSubagentModelsTool, StartSubagentTool
    from the_one.subagents.wait_tools import StopSubagentTool, WaitForSubagentsTool

    tools = [
        [cls.name, cls.description, cls.parameters]
        for cls in (
            ListSubagentModelsTool,
            StartSubagentTool,
            WaitForSubagentsTool,
            StopSubagentTool,
        )
    ]
    fake = {"seq": 1, "name": "fixed name", "state": "done", "reason": None}
    blob = json.dumps(
        {
            "tools": tools,
            "prompt": SUBAGENT_PROMPT,
            "wake": results.WAKE_SENTENCE,
            "checkin": results.CHECKIN_SENTENCE,
            "wake_text": results.wake_text([fake]),
        },
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
