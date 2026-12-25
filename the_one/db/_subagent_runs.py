"""Sub-agent record (Mission 41 Flight 1, DD2 and DD12): the ``subagent_runs`` and
``subagent_steps`` tables, and the two ``agents`` columns' targeted writes. The switch and the
limit are written when an agent is created (on unless the creator says otherwise), by the
operator's ``PUT /api/agents/{name}/subagents``, and by an approved GleepGlorp change; an
ordinary save of an existing agent never touches them, and no agent tool can.

A run is one sub-agent a chat's agent started: its task, the model it ran on, its state, its
report and its counters. Its steps are the messages its loop yielded, one encoded message per
row (this module never imports the codec: the caller decides what an encoded step holds). Both
tables are deleted with the chat by ``ON DELETE CASCADE`` (steps by their run); the chat's row
carries nothing. ``ChatSessionRepository.purge_messages`` deletes a chat's runs itself, since
it keeps the chat row.

A write for a run that is gone returns ``None`` instead of raising (``append_step``): the
driver treats it as the signal that the run or its chat was deleted under it (DD12).

A rebuild of the chats table that drops it with foreign keys on would cascade every run, its
steps and every stored image away; a future rebuild must turn them off first
(``the_one/agents.md``).
"""

from __future__ import annotations

import secrets
from typing import Any

import aiosqlite

from the_one.db._write_lock import write_transaction
from the_one.db.models import now_iso

# ── States (DD14). Two live, nine endings. ──────────────────────────────
WAITING = "waiting"
RUNNING = "running"
DONE = "done"
STOPPED_BY_AGENT = "stopped_by_agent"
STOPPED_BY_OPERATOR = "stopped_by_operator"
STOPPED_WITH_TURN = "stopped_with_turn"
ERROR = "error"
NEEDS_SIGN_IN = "needs_sign_in"
STEP_LIMIT = "step_limit"
OUT_OF_ROOM = "out_of_room"
INTERRUPTED = "interrupted"

LIVE_STATES = (WAITING, RUNNING)
ENDING_STATES = (
    DONE,
    STOPPED_BY_AGENT,
    STOPPED_BY_OPERATOR,
    STOPPED_WITH_TURN,
    ERROR,
    NEEDS_SIGN_IN,
    STEP_LIMIT,
    OUT_OF_ROOM,
    INTERRUPTED,
)
ALL_STATES = LIVE_STATES + ENDING_STATES

# The limit's bounds (DD2).
LIMIT_MIN = 1
LIMIT_MAX = 20

_COLUMNS = (
    "id, session_id, seq, name, task, provider_name, provider_type, model, state, reason,"
    " report, tool_call_id, input_tokens, output_tokens, step_count, delivered_at, created_at,"
    " started_at, ended_at, last_activity_at"
)


async def migrate_v64(conn: aiosqlite.Connection) -> None:
    """Add the two ``agents`` columns and create both tables (idempotent)."""
    async with conn.execute("PRAGMA table_info(agents)") as cursor:
        agent_cols = {row[1] for row in await cursor.fetchall()}
    if agent_cols and "subagents_enabled" not in agent_cols:
        await conn.execute(
            "ALTER TABLE agents ADD COLUMN subagents_enabled INTEGER NOT NULL DEFAULT 0"
        )
    if agent_cols and "subagents_limit" not in agent_cols:
        await conn.execute(
            "ALTER TABLE agents ADD COLUMN subagents_limit INTEGER NOT NULL DEFAULT 5"
        )
    await conn.execute(
        "CREATE TABLE IF NOT EXISTS subagent_runs ("
        " id TEXT PRIMARY KEY,"
        " session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,"
        " seq INTEGER NOT NULL,"
        " name TEXT NOT NULL,"
        " task TEXT NOT NULL,"
        " provider_name TEXT,"
        " provider_type TEXT,"
        " model TEXT,"
        " state TEXT NOT NULL,"
        " reason TEXT,"
        " report TEXT,"
        " tool_call_id TEXT,"
        " input_tokens INTEGER NOT NULL DEFAULT 0,"
        " output_tokens INTEGER NOT NULL DEFAULT 0,"
        " step_count INTEGER NOT NULL DEFAULT 0,"
        " delivered_at TEXT,"
        " created_at TEXT NOT NULL,"
        " started_at TEXT,"
        " ended_at TEXT,"
        " last_activity_at TEXT NOT NULL)"
    )
    await conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_subagent_runs_session_seq"
        " ON subagent_runs(session_id, seq)"
    )
    await conn.execute(
        "CREATE TABLE IF NOT EXISTS subagent_steps ("
        " run_id TEXT NOT NULL REFERENCES subagent_runs(id) ON DELETE CASCADE,"
        " seq INTEGER NOT NULL,"
        " message TEXT NOT NULL,"
        " created_at TEXT NOT NULL,"
        " PRIMARY KEY (run_id, seq))"
    )


def _row(row: aiosqlite.Row) -> dict[str, Any]:
    return dict(zip(row.keys(), tuple(row), strict=True))


def new_run_id() -> str:
    """A fresh run id: ``sub_`` and 16 hex characters."""
    return f"sub_{secrets.token_hex(8)}"


_LIVE_SQL = "state IN ('waiting', 'running')"
# A step that is not valid JSON reads as an empty object in the JSON queries below, never an
# error (the routes skip a step that does not decode).
_MSG = "(CASE WHEN json_valid(message) THEN message ELSE '{}' END)"


async def create_run(
    conn: aiosqlite.Connection,
    *,
    session_id: str,
    name: str,
    task: str,
    provider_name: str | None,
    provider_type: str | None,
    model: str | None,
    tool_call_id: str | None,
    state: str = WAITING,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Insert a run and return its row. The chat's next ``seq`` is allocated inside the write
    transaction, so two creates for one chat never share one. ``run_id`` is a caller's own
    ``new_run_id()`` (so it knows the id before its first ``await``); omitted, one is made.
    ``ValueError`` for an unknown state; an ``IntegrityError`` if the chat does not exist."""
    if state not in ALL_STATES:
        raise ValueError(f"Unknown sub-agent state: {state}")
    run_id = run_id or new_run_id()
    stamp = now_iso()
    async with write_transaction(conn):
        async with conn.execute(
            "SELECT COALESCE(MAX(seq), 0) + 1 FROM subagent_runs WHERE session_id = ?",
            (session_id,),
        ) as cur:
            seq = (await cur.fetchone())[0]
        await conn.execute(
            "INSERT INTO subagent_runs (id, session_id, seq, name, task, provider_name,"
            " provider_type, model, state, tool_call_id, created_at, last_activity_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run_id,
                session_id,
                seq,
                name,
                task,
                provider_name,
                provider_type,
                model,
                state,
                tool_call_id,
                stamp,
                stamp,
            ),
        )
        async with conn.execute(
            f"SELECT {_COLUMNS} FROM subagent_runs WHERE id = ?", (run_id,)
        ) as cur:
            return _row(await cur.fetchone())


async def append_step(
    conn: aiosqlite.Connection,
    run_id: str,
    encoded: str,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> int | None:
    """Append one already-encoded message to a run's steps; returns the step's ``seq`` (1, 2,
    ...), bumping the run's ``step_count`` and ``last_activity_at`` and adding the two token
    counts to the row's totals in the same write (so a running row shows its tokens so far;
    ``end_run`` overwrites them with the ending's own). ``None``, with nothing written and
    nothing raised, when the run no longer exists or has already ended (an ended run takes no
    more steps)."""
    stamp = now_iso()
    async with write_transaction(conn):
        async with conn.execute(
            "UPDATE subagent_runs SET step_count = step_count + 1, last_activity_at = ?,"
            " input_tokens = input_tokens + ?, output_tokens = output_tokens + ?"
            f" WHERE id = ? AND {_LIVE_SQL}",
            (stamp, max(0, int(input_tokens)), max(0, int(output_tokens)), run_id),
        ) as cur:
            if cur.rowcount <= 0:
                return None
        async with conn.execute(
            "SELECT step_count FROM subagent_runs WHERE id = ?", (run_id,)
        ) as cur:
            seq = (await cur.fetchone())[0]
        await conn.execute(
            "INSERT INTO subagent_steps (run_id, seq, message, created_at) VALUES (?, ?, ?, ?)",
            (run_id, seq, encoded, stamp),
        )
        return int(seq)


async def list_for_chat(conn: aiosqlite.Connection, session_id: str) -> list[dict[str, Any]]:
    """A chat's runs in ``seq`` order."""
    async with conn.execute(
        f"SELECT {_COLUMNS} FROM subagent_runs WHERE session_id = ? ORDER BY seq", (session_id,)
    ) as cur:
        return [_row(r) for r in await cur.fetchall()]


async def get(conn: aiosqlite.Connection, session_id: str, run_id: str) -> dict[str, Any] | None:
    """One run of this chat, or ``None`` (another chat's run is never found)."""
    async with conn.execute(
        f"SELECT {_COLUMNS} FROM subagent_runs WHERE id = ? AND session_id = ?",
        (run_id, session_id),
    ) as cur:
        row = await cur.fetchone()
    return None if row is None else _row(row)


async def steps(conn: aiosqlite.Connection, run_id: str) -> list[tuple[int, str]]:
    """A run's ``(seq, encoded message)`` pairs in ``seq`` order."""
    async with conn.execute(
        "SELECT seq, message FROM subagent_steps WHERE run_id = ? ORDER BY seq", (run_id,)
    ) as cur:
        return [(int(r[0]), str(r[1])) for r in await cur.fetchall()]


async def recent_steps(
    conn: aiosqlite.Connection, run_id: str, limit: int = 6
) -> list[tuple[int, str]]:
    """A run's last ``limit`` ``(seq, encoded message)`` pairs, newest first (M41 F1 L5: the
    wait tool names a live run's last tool call without reading its whole history)."""
    async with conn.execute(
        "SELECT seq, message FROM subagent_steps WHERE run_id = ? ORDER BY seq DESC LIMIT ?",
        (run_id, limit),
    ) as cur:
        return [(int(r[0]), str(r[1])) for r in await cur.fetchall()]


async def get_many(
    conn: aiosqlite.Connection, session_id: str, run_ids: list[str]
) -> list[dict[str, Any]]:
    """The listed runs of this chat in ``seq`` order; an id with no row is skipped."""
    if not run_ids:
        return []
    marks = ", ".join("?" for _ in run_ids)
    async with conn.execute(
        f"SELECT {_COLUMNS} FROM subagent_runs WHERE session_id = ? AND id IN ({marks})"
        " ORDER BY seq",
        (session_id, *run_ids),
    ) as cur:
        return [_row(r) for r in await cur.fetchall()]


async def tool_call_counts(conn: aiosqlite.Connection, run_ids: list[str]) -> dict[str, int]:
    """Tool calls across each run's stored assistant steps: one aggregate over the listed runs
    (a step with no ``tool_calls`` key counts 0). A run with no step is absent."""
    if not run_ids:
        return {}
    marks = ", ".join("?" for _ in run_ids)
    async with conn.execute(
        f"SELECT run_id, SUM(COALESCE(json_array_length(json_extract({_MSG}, '$.tool_calls')), 0))"
        f" FROM subagent_steps WHERE run_id IN ({marks})"
        f" AND json_extract({_MSG}, '$.role') = 'assistant' GROUP BY run_id",
        tuple(run_ids),
    ) as cur:
        return {str(r[0]): int(r[1] or 0) for r in await cur.fetchall()}


async def last_tool_step(
    conn: aiosqlite.Connection, run_id: str, at_or_before: int | None = None
) -> tuple[int, str] | None:
    """The last step (at or before ``at_or_before``, when given) that holds tool calls, as
    ``(seq, encoded message)``; ``None`` when there is none."""
    sql = (
        "SELECT seq, message FROM subagent_steps WHERE run_id = ?"
        f" AND json_array_length(json_extract({_MSG}, '$.tool_calls')) > 0"
    )
    params: list[Any] = [run_id]
    if at_or_before is not None:
        sql += " AND seq <= ?"
        params.append(at_or_before)
    async with conn.execute(sql + " ORDER BY seq DESC LIMIT 1", tuple(params)) as cur:
        row = await cur.fetchone()
    return None if row is None else (int(row[0]), str(row[1]))


async def answered_tool_call_ids(
    conn: aiosqlite.Connection, run_id: str, after_seq: int
) -> list[str]:
    """The ``tool_call_id`` of every tool result stored after ``after_seq``."""
    async with conn.execute(
        f"SELECT json_extract({_MSG}, '$.tool_result.tool_call_id') FROM subagent_steps"
        f" WHERE run_id = ? AND seq > ? AND json_extract({_MSG}, '$.role') = 'tool'",
        (run_id, after_seq),
    ) as cur:
        return [str(r[0]) for r in await cur.fetchall() if r[0] is not None]


async def steps_after(
    conn: aiosqlite.Connection, run_id: str, after_seq: int
) -> list[tuple[int, str]]:
    """A run's ``(seq, encoded message)`` pairs with ``seq`` above ``after_seq``, in order."""
    async with conn.execute(
        "SELECT seq, message FROM subagent_steps WHERE run_id = ? AND seq > ? ORDER BY seq",
        (run_id, after_seq),
    ) as cur:
        return [(int(r[0]), str(r[1])) for r in await cur.fetchall()]


async def last_seq(conn: aiosqlite.Connection, run_id: str) -> int:
    """The highest stored step ``seq`` of a run (0 with none)."""
    async with conn.execute(
        "SELECT COALESCE(MAX(seq), 0) FROM subagent_steps WHERE run_id = ?", (run_id,)
    ) as cur:
        return int((await cur.fetchone())[0])


async def delete_for_chat(conn: aiosqlite.Connection, session_id: str) -> None:
    """Delete a chat's runs (their steps go by cascade). A plain statement, for use inside
    the caller's own ``write_transaction``."""
    await conn.execute("DELETE FROM subagent_runs WHERE session_id = ?", (session_id,))


async def set_agent_settings(
    conn: aiosqlite.Connection,
    name: str,
    *,
    enabled: bool | None = None,
    limit: int | None = None,
) -> None:
    """Targeted UPDATE of the operator-owned sub-agent switch and limit (DD2), in its own
    transaction. Sets only the fields given; a no-op with neither. ``KeyError`` if no agent
    exists at ``name``."""
    async with conn.execute("SELECT 1 FROM agents WHERE name = ?", (name,)) as cur:
        if await cur.fetchone() is None:
            raise KeyError(f"Agent config not found: {name}")
    if enabled is None and limit is None:
        return
    async with write_transaction(conn):
        await update_agent_settings(conn, name, enabled=enabled, limit=limit)


async def update_agent_settings(
    conn: aiosqlite.Connection,
    name: str,
    *,
    enabled: bool | None = None,
    limit: int | None = None,
) -> None:
    """The same UPDATE as a plain statement, for use inside the caller's own
    ``write_transaction`` (an approved GleepGlorp change writes it with the agent's save and
    the proposal's status mark). A no-op with neither field."""
    sets: list[str] = []
    params: list[Any] = []
    if enabled is not None:
        sets.append("subagents_enabled = ?")
        params.append(int(enabled))
    if limit is not None:
        sets.append("subagents_limit = ?")
        params.append(int(limit))
    if not sets:
        return
    await conn.execute(
        f"UPDATE agents SET {', '.join(sets)}, updated_at = ? WHERE name = ?",
        (*params, now_iso(), name),
    )


# ── Transitions (M41 F1 L4; DD12, DD13, DD14) ────────────────────────────
# Each is one ``write_transaction`` (not re-entrant: never call one inside another).


async def mark_running(conn: aiosqlite.Connection, run_id: str) -> bool:
    """``waiting`` -> ``running`` (sets ``started_at``). True only if this call wrote: the row
    must still be ``waiting``."""
    stamp = now_iso()
    async with write_transaction(conn):
        async with conn.execute(
            "UPDATE subagent_runs SET state = ?, started_at = ?, last_activity_at = ?"
            " WHERE id = ? AND state = ?",
            (RUNNING, stamp, stamp, run_id, WAITING),
        ) as cur:
            return cur.rowcount > 0


async def end_run(
    conn: aiosqlite.Connection,
    run_id: str,
    *,
    state: str,
    reason: str | None = None,
    report: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> bool:
    """Write a run's ending, only if the row is still ``waiting`` or ``running``. Returns
    whether it wrote; an ended run is never changed (the first ending wins). ``ValueError``
    for a state that is not an ending."""
    if state not in ENDING_STATES:
        raise ValueError(f"Not a sub-agent ending: {state}")
    stamp = now_iso()
    async with write_transaction(conn):
        async with conn.execute(
            "UPDATE subagent_runs SET state = ?, reason = ?, report = ?, input_tokens = ?,"
            " output_tokens = ?, ended_at = ?, last_activity_at = ?"
            f" WHERE id = ? AND {_LIVE_SQL}",
            (state, reason, report, input_tokens, output_tokens, stamp, stamp, run_id),
        ) as cur:
            return cur.rowcount > 0


async def claim_delivered(conn: aiosqlite.Connection, run_ids: list[str]) -> list[str]:
    """Claim these runs' reports: stamp ``delivered_at`` on those not yet delivered, in one
    transaction, and return the ids this call stamped (input order). A second caller for the
    same id gets nothing for it. The caller passes only ended rows; the state is not checked."""
    if not run_ids:
        return []
    marks = ", ".join("?" for _ in run_ids)
    async with write_transaction(conn):
        async with conn.execute(
            f"SELECT id FROM subagent_runs WHERE delivered_at IS NULL AND id IN ({marks})",
            tuple(run_ids),
        ) as cur:
            free = {row[0] for row in await cur.fetchall()}
        won = [i for i in dict.fromkeys(run_ids) if i in free]
        if won:
            await conn.execute(
                "UPDATE subagent_runs SET delivered_at = ? WHERE delivered_at IS NULL"
                f" AND id IN ({', '.join('?' for _ in won)})",
                (now_iso(), *won),
            )
    return won


async def release_delivered(conn: aiosqlite.Connection, run_ids: list[str]) -> None:
    """Undo ``claim_delivered`` for exactly these runs."""
    if not run_ids:
        return
    marks = ", ".join("?" for _ in run_ids)
    async with write_transaction(conn):
        await conn.execute(
            f"UPDATE subagent_runs SET delivered_at = NULL WHERE id IN ({marks})",
            tuple(run_ids),
        )


async def interrupt_live(conn: aiosqlite.Connection, reason: str) -> int:
    """The startup sweep: every ``waiting`` or ``running`` row becomes ``interrupted`` with
    ``reason``. Returns how many rows changed."""
    stamp = now_iso()
    async with write_transaction(conn):
        async with conn.execute(
            "UPDATE subagent_runs SET state = ?, reason = ?, ended_at = ?, last_activity_at = ?"
            f" WHERE {_LIVE_SQL}",
            (INTERRUPTED, reason, stamp, stamp),
        ) as cur:
            return max(cur.rowcount, 0)


async def agent_settings(conn: aiosqlite.Connection, name: str) -> tuple[bool, int] | None:
    """``(subagents_enabled, subagents_limit)`` of the agent at ``name``, or ``None`` if there
    is no such agent. One read of the two columns."""
    async with conn.execute(
        "SELECT subagents_enabled, subagents_limit FROM agents WHERE name = ?", (name,)
    ) as cur:
        row = await cur.fetchone()
    return None if row is None else (bool(row[0]), int(row[1]))


async def chat_owner(conn: aiosqlite.Connection, session_id: str) -> tuple[str, str | None] | None:
    """``(agent_name, platform)`` of a chat, or ``None`` if it does not exist. ``platform`` is
    not ``None`` for a connector's chat. Never reads the chat's messages."""
    async with conn.execute(
        "SELECT agent_name, platform FROM chat_sessions WHERE id = ?", (session_id,)
    ) as cur:
        row = await cur.fetchone()
    return None if row is None else (str(row[0]), row[1])
