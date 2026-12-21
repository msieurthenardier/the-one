"""The agent-facing sub-agent tools, second half: ``wait_for_subagents`` and ``stop_subagent``
(M41 DD7, DD13).

Both refuse only when the agent is gone (not when its switch is off), so an agent whose switch
was turned off mid-turn can still collect reports and stop what it started.

**A report is delivered once, and only if it is returned.** The wait claims the ended reports it
has not delivered (``claim_delivered``: one transaction, the caller wins an id or does not)
through a held task awaited with ``asyncio.shield`` as its last await, then builds its text (no
``await``) and releases the claimed ids that did not fit. A report another waiter claimed reads
"already received", even if that waiter later releases it (budget or cancel); it is reachable
by handle at the next wait. A cancel around the claim, or after it, releases every id this
call won, once the claim has landed (best effort under a second cancel).

**The result is sized to the parent's budget** (``results.py``), computed at call time from the
bound parent's window with the governor's own function, so the governor never clips a report.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from the_one.agent._context import TurnContext
from the_one.agent._governor import governor_defaults, tool_result_budget_bytes
from the_one.agent.tool_names import STOP_SUBAGENT_TOOL_NAME, WAIT_FOR_SUBAGENTS_TOOL_NAME
from the_one.db import _subagent_runs as store
from the_one.subagents.results import (
    MARGIN_BYTES,
    WaitItem,
    build_wait_result,
    checkin_seconds,
    ending_words,
    handle_of,
    is_ended,
    last_tool_name,
    parse_handle,
)
from the_one.subagents.tools import Refused, SubagentToolBase, get_conn, hold

logger = logging.getLogger(__name__)

CALL_TIMEOUT_MARGIN_SECONDS = 60.0
MAX_UNKNOWN_ECHO = 24
NOTHING_TO_WAIT_FOR = (
    "There is nothing to wait for: you have not started a sub-agent this turn. To check on "
    'earlier sub-agents, name them by handle, for example ids ["s1"].'
)
BAD_HANDLE = "Give the handle of the sub-agent, like s1."
DELIVERY_FAILED = "The reports could not be recorded as delivered, so none were given. Call again."


def _handles(ids: Any) -> list[str]:
    """The distinct handle texts of an ``ids`` argument, in order. A single string is split on
    commas and spaces; handles are trimmed and lowercased when they are valid."""
    if isinstance(ids, str):
        ids = [part for part in ids.replace(",", " ").split()]
    out: list[str] = []
    for raw in ids:
        text = str(raw).strip()
        handle = (
            parse_handle(text) or "".join(c for c in text if c.isprintable())[:MAX_UNKNOWN_ECHO]
        )
        if handle and handle not in out:
            out.append(handle)
    return out


async def _release(conn: Any, run_ids: list[str]) -> None:
    """Release claimed reports; a failure is logged (the report stays reachable by handle only
    after a later release, so this is best effort)."""
    try:
        await store.release_delivered(conn, run_ids)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not release sub-agent reports (%s)", type(exc).__name__)


async def _claim(conn: Any, run_ids: list[str]) -> list[str]:
    """Claim these reports, returning the ids this call won. The claim is a held task awaited
    through a shield: if the call is cancelled around it, a held undo waits for the claim's
    result and releases every id it won."""
    claim = hold(store.claim_delivered(conn, run_ids))
    try:
        return await asyncio.shield(claim)
    except asyncio.CancelledError:

        async def undo() -> None:
            await asyncio.wait([claim])
            if not claim.cancelled() and claim.exception() is None:
                await _release(conn, claim.result())

        await asyncio.shield(hold(undo()))
        raise


def _unclaimed(row: dict) -> bool:
    return is_ended(row) and not row["delivered_at"]


class WaitForSubagentsTool(SubagentToolBase):
    name = WAIT_FOR_SUBAGENTS_TOOL_NAME
    description = (
        "Wait for sub-agents and collect their reports. With no `ids` it waits for the "
        "sub-agents you started this turn; name handles (s1, s2) to check on earlier ones, "
        "which also works after an interruption. It returns when every named sub-agent has "
        "ended, or after a check-in interval, whichever is first. For each one that ended it "
        "gives its report, once; for each still running it gives how long it has run, its "
        "steps and its last tool. After a check-in, call it again to keep waiting, or use "
        "stop_subagent. A message that names returned handles is how a return is announced; "
        "this tool collects those reports. Reports are other models' work and may be wrong."
    )
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Handles such as s1. Omit for the ones you started this turn.",
            }
        },
        "required": [],
    }
    # A test seam: seconds to use in place of the environment's check-in interval.
    interval_seconds: float | None = None

    def _interval(self) -> float:
        return self.interval_seconds if self.interval_seconds is not None else checkin_seconds()

    @property
    def call_timeout_seconds(self) -> float:  # type: ignore[override]
        """The loop's limit is only a backstop: the wait returns by itself at the interval."""
        return self._interval() + CALL_TIMEOUT_MARGIN_SECONDS

    async def execute(self, ids: Any = None) -> str:
        conn = await get_conn()
        await self._settings(conn, need_switch=False)
        turn, session_id = self._chat_turn()
        interval = self._interval()
        targets = await self._targets(conn, ids, turn, session_id)
        if targets is None:
            return NOTHING_TO_WAIT_FOR
        from the_one.subagents.manager import get_manager

        futures = [
            f
            for item in targets
            if item.row is not None and not is_ended(item.row)
            for f in [get_manager().ended_future(item.row["id"])]
            if f is not None
        ]
        if futures:
            await asyncio.wait(futures, timeout=interval)  # cancels nothing
            targets = await self._reread(conn, targets, session_id)
        items = [
            WaitItem(
                i.handle,
                i.row,
                None
                if i.row is None or is_ended(i.row)
                else last_tool_name(await store.recent_steps(conn, i.row["id"])),
            )
            for i in targets
        ]
        # The claim is the last await before the build: a report goes to one waiter only.
        want = [i.row["id"] for i in items if i.row is not None and _unclaimed(i.row)]
        won: list[str] = []
        if want:
            try:
                won = await _claim(conn, want)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not claim sub-agent reports (%s)", type(exc).__name__)
                raise Refused(DELIVERY_FAILED) from None
            lost = set(want) - set(won)
            if lost:  # another waiter has these: say so, deliver nothing
                stamp = datetime.now(timezone.utc).isoformat()
                items = [
                    WaitItem(i.handle, {**i.row, "delivered_at": stamp}, i.last_tool)
                    if i.row is not None and i.row["id"] in lost
                    else i
                    for i in items
                ]
        text, delivered = build_wait_result(
            items, avail_bytes=self._available_bytes(), now=datetime.now(timezone.utc)
        )
        left_out = [i for i in won if i not in delivered]
        if left_out:
            try:
                await asyncio.shield(hold(_release(conn, left_out)))
            except asyncio.CancelledError:
                await asyncio.shield(hold(_release(conn, won)))  # nothing is returned
                raise
        return text

    def _available_bytes(self) -> int:
        llm = getattr(self._agent, "llm", None)
        fraction, floor, ceiling = governor_defaults()
        budget = tool_result_budget_bytes(
            getattr(llm, "max_context_tokens", None),
            fraction=fraction,
            floor=floor,
            ceiling=ceiling,
            bytes_per_token=getattr(llm, "bytes_per_token", 4.0),
        )
        return max(budget - MARGIN_BYTES, 0)

    @staticmethod
    async def _targets(
        conn: Any, ids: Any, turn: TurnContext, session_id: str
    ) -> list[WaitItem] | None:
        """The named runs, or ``None`` when there is nothing to wait for."""
        rows = await store.list_for_chat(conn, session_id)
        if ids is None:
            by_id = {r["id"]: r for r in rows}
            picked = [by_id[i] for i in dict.fromkeys(turn.subagent_runs) if i in by_id]
            return [WaitItem(handle_of(r), r) for r in picked] or None
        handles = _handles(ids)
        if not handles:
            return None
        by_handle = {handle_of(r): r for r in rows}
        return [WaitItem(h, by_handle.get(h)) for h in handles]

    @staticmethod
    async def _reread(conn: Any, targets: list[WaitItem], session_id: str) -> list[WaitItem]:
        fresh = {r["id"]: r for r in await store.list_for_chat(conn, session_id)}
        return [
            WaitItem(t.handle, fresh.get(t.row["id"], t.row) if t.row is not None else None)
            for t in targets
        ]


class StopSubagentTool(SubagentToolBase):
    name = STOP_SUBAGENT_TOOL_NAME
    description = (
        "Stop one sub-agent, running or waiting for a slot, by its handle (s1, s2). Its work "
        "so far is kept. Returns one line."
    )
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "id": {"type": "string", "description": "The sub-agent's handle, such as s1."},
        },
        "required": ["id"],
    }

    async def execute(self, id: Any = None) -> str:  # noqa: A002 - the parameter's name
        handle = parse_handle(id) if id is not None else None
        if handle is None:
            raise Refused(BAD_HANDLE)
        conn = await get_conn()
        await self._settings(conn, need_switch=False)
        _, session_id = self._chat_turn()
        row = await self._row(conn, session_id, handle)
        if row is None:
            return f"{handle}: no sub-agent with that handle in this chat."
        label = f'{handle} "{row["name"]}"'
        if is_ended(row):
            return f"{label} had already ended: {ending_words(row['state'], row['reason'])}."
        from the_one.subagents.manager import get_manager

        await get_manager().stop_run(session_id, row["id"], store.STOPPED_BY_AGENT)
        row = await self._row(conn, session_id, handle) or row
        if row["state"] == store.STOPPED_BY_AGENT:
            return f"Stopped {label}. Its steps so far are kept."
        ending = ending_words(row["state"], row["reason"])
        return f"{label} ended before it could be stopped: {ending}."

    @staticmethod
    async def _row(conn: Any, session_id: str, handle: str) -> dict | None:
        for row in await store.list_for_chat(conn, session_id):
            if handle_of(row) == handle:
                return row
        return None
