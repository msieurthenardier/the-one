"""One sub-agent's run: its coroutine, how its steps are stored and how its ending is decided
(M41 DD10, DD12, DD14).

``drive`` is the task body the manager creates for each started run. It imports nothing from
``manager``: the manager hands it a ``finish`` callable, the one place a run ends.

Steps are stored from ``agent.messages``, not from what ``Agent.step`` yields: ``step`` never
yields the task message and does not yield a ``continue`` result, and a degraded closing reply
replaces a message already yielded. The driver notes where the task message sits, skips it (it
is on the run row) and, after each yielded message and once after the loop ends, stores every
message not yet stored, in order.

A stored step is ``message_to_dict`` with the tool result's images and metadata removed (a
metadata value can carry a consent URL), an image placeholder line replaced by a plain note
and a paused call's result replaced by a plain sentence. Logs carry run ids, states and counts,
never a task, a report or a step's text.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from the_one.agent._context import TurnContext, current_chat_session_id, current_turn
from the_one.agent.core import Agent
from the_one.db import _subagent_runs as store
from the_one.db.codec import message_to_dict
from the_one.llm._stop_reason import turn_cut_off
from the_one.llm.base import Message, Role, ToolResult
from the_one.subagents.notify import notify_changed

logger = logging.getLogger(__name__)

IMAGE_NOT_KEPT = "[image not kept in this record]"
SIGN_IN_SENTENCE = "This tool needs a sign-in, and a sub-agent cannot sign in."
NOT_RUN = "Not run."
REASON_LIMIT = 500

# A placeholder line (``tool_images.placeholder_line``): ``[image img_<16 hex>, ...]``.
_IMAGE_LINE = re.compile(r"\[image img_[0-9a-f]{16}[^\]\n]*\]")
_BARE_IMAGE_ID = re.compile(r"img_[0-9a-f]{16}")


@dataclass(eq=False)
class LiveRun:
    """One run the manager holds: queued (no ``runner``) or started."""

    id: str
    session_id: str
    agent_name: str
    agent: Agent
    task: str
    ended: asyncio.Future  # resolved, with None, when the run has ended and its slot is free
    base: int  # index in ``agent.messages`` where the task message will sit
    stored: int = 0  # messages stored so far, as an index into ``agent.messages``
    last_stored: Message | None = None
    runner: asyncio.Task | None = None  # the driver task; None while queued
    stop_state: str | None = None  # set by the first stopper, before it cancels the runner
    finishing: asyncio.Task | None = None  # the one finish task
    holds_slot: bool = False
    abandoned: bool = False  # the manager was reset: nothing more is written for this run
    background: bool = False  # left running when its turn ended (always a started run)
    stop_reason: str | None = None  # the reason the first stopper gave, written with the ending

    def __post_init__(self) -> None:
        self.stored = self.base + 1  # skip the task message


# The manager's ``finish_task``: returns the one finish task, or None for an abandoned run.
Finisher = Callable[["LiveRun", str | None, str | None], "asyncio.Task | None"]


def clip(text: str, limit: int = REASON_LIMIT) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def encode_step(msg: Message) -> str:
    """The stored form of one message (see the module docstring)."""
    d = message_to_dict(msg)
    result = d.get("tool_result")
    if result is not None:
        meta = result.pop("metadata", None)
        result.pop("images", None)
        if isinstance(meta, dict) and meta.get("is_auth_required"):
            text = SIGN_IN_SENTENCE
        else:
            text = _IMAGE_LINE.sub(IMAGE_NOT_KEPT, str(result.get("content", "")))
            text = _BARE_IMAGE_ID.sub("an image", text)
        result["content"] = text
        if isinstance(d.get("content"), str):  # a tool message repeats the text at its top
            d["content"] = text
    return json.dumps(d)


def summarize(messages: Sequence[Message], base: int) -> tuple[str | None, int, int]:
    """``(report, input_tokens, output_tokens)`` over the run's messages: the report is the
    last non-empty assistant text (or ``None``); tokens are summed over assistant messages."""
    report: str | None = None
    tokens_in = tokens_out = 0
    for msg in messages[base:]:
        if msg.role != Role.ASSISTANT:
            continue
        if isinstance(msg.content, str) and msg.content.strip():
            report = msg.content
        if msg.usage is not None:
            tokens_in += msg.usage.input_tokens
            tokens_out += msg.usage.output_tokens
    return report, tokens_in, tokens_out


async def _store_new(conn, run: LiveRun) -> bool:
    """Store every message not yet stored. False when a write returned ``None``: the run was
    ended, or it or its chat was deleted. One change frame follows when at least one step was
    stored (a replacement included), after the last write and outside any transaction."""
    wrote = False
    try:
        messages = run.agent.messages
        if run.stored > run.base + 1 and messages[run.stored - 1] is not run.last_stored:
            # The loop replaced the last stored message (a degraded closing reply): the store
            # is append-only, so the replacement follows the message it replaced. It passes no
            # tokens: the message it replaces was already counted.
            run.last_stored = messages[run.stored - 1]
            if await store.append_step(conn, run.id, encode_step(run.last_stored)) is None:
                return False
            wrote = True
        while run.stored < len(messages):
            msg = messages[run.stored]
            usage = msg.usage if msg.role == Role.ASSISTANT else None
            if (
                await store.append_step(
                    conn,
                    run.id,
                    encode_step(msg),
                    input_tokens=usage.input_tokens if usage is not None else 0,
                    output_tokens=usage.output_tokens if usage is not None else 0,
                )
                is None
            ):
                return False
            wrote = True
            run.last_stored = msg
            run.stored += 1
        return True
    finally:
        if wrote:
            notify_changed(run.session_id)


def _paused_server(run: LiveRun) -> str:
    for msg in reversed(run.agent.messages[run.base :]):
        meta = msg.tool_result.metadata if msg.tool_result is not None else None
        if meta and meta.get("is_auth_required"):
            name = re.sub(r"[\x00-\x1f\x7f]", "", str(meta.get("source_name") or "")).strip()
            return clip(name, 60) or "an MCP server"
    return "an MCP server"


async def _decide(conn, run: LiveRun) -> tuple[str, str | None] | None:
    """The ending after ``step`` returned, in this order: a sign-in, the step limit, a cut-off
    reply, done. ``None`` when a write found the run gone. A sign-in also stores the answers
    for the deferred calls that never ran."""
    agent = run.agent
    deferred = agent._deferred_tool_calls
    if deferred is not None:
        for call in deferred[1:]:  # the first is the paused call, already answered
            step = encode_step(Message.tool(ToolResult(tool_call_id=call.id, content=NOT_RUN)))
            if await store.append_step(conn, run.id, step) is None:
                return None
        if len(deferred) > 1:
            notify_changed(run.session_id)
        return store.NEEDS_SIGN_IN, f"It needs a sign-in to {_paused_server(run)}."
    if agent.stopped_at_step_limit:
        return store.STEP_LIMIT, f"It reached its limit of {agent.max_iterations} steps."
    if turn_cut_off(agent.messages, run.base) is not None:
        return store.OUT_OF_ROOM, "A reply was cut off before it finished."
    return store.DONE, None


async def drive(run: LiveRun, finish: Finisher) -> None:
    """The task body of one started run.

    Sets its own turn context and chat id first (a queued run is started from whichever task
    freed the slot, so it relies on nothing inherited), and resets both on exit. Ends in
    ``finish``, awaited through ``asyncio.shield`` so a second cancel cannot interrupt it.
    A stopper sets ``run.stop_state`` before it cancels; the stop state, not the exception,
    says why.
    """
    turn_token = current_turn.set(TurnContext(session_id=run.session_id))
    chat_token = current_chat_session_id.set(run.session_id)
    state: str | None = None
    reason: str | None = None
    try:
        from the_one.db.connection import get_connection

        conn = await get_connection()
        if not await store.mark_running(conn, run.id):
            return  # ended, or gone, before it began: no model call
        notify_changed(run.session_id)
        async with contextlib.aclosing(run.agent.step(run.task)) as steps:
            async for _ in steps:
                if not await _store_new(conn, run) or run.stop_state is not None:
                    return  # ended or deleted, or stopped: quietly
        if not await _store_new(conn, run):
            return
        decided = await _decide(conn, run)
        if decided is not None:
            state, reason = decided
    except Exception as exc:  # noqa: BLE001 - the run's own error is its ending
        state = store.ERROR
        reason = clip(str(exc).strip() or type(exc).__name__)
        logger.warning("Sub-agent %s ended with an error (%s)", run.id, type(exc).__name__)
    finally:
        current_chat_session_id.reset(chat_token)
        current_turn.reset(turn_token)
        finishing = finish(run, state, reason)
        if finishing is not None:
            await asyncio.shield(finishing)
