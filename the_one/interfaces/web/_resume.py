"""The sign-in resume as a turn (sortie 40).

``mcp_oauth_flow._schedule_resume`` claims the pause and spawns :func:`run_resume`, registered
like any turn. It takes the chat's lock, checks that the wait was not overtaken, and drives
``app._resume_paused_session``; a Stop, on it or on a chat that only waits, ends the wait here.
Also here, because ``app.py`` is at its size ceiling: the resume's frames
(:func:`broadcast_one`) and its settle (:func:`settle`).

``app`` names are reached through the module at call time (``app`` imports this module, and
tests patch those names).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import weakref
from collections.abc import Coroutine
from typing import Any

from the_one.interfaces.web import mcp_oauth_flow
from the_one.interfaces.web._cut_off import send_cut_off, send_step_limit
from the_one.llm._stop_reason import mark_step_limit, turn_cut_off
from the_one.llm.base import (
    OPERATOR_VISIBILITY,
    Message,
    Role,
    tag_post_step_visibility,
)
from the_one.self_configuration import pending as _self_configuration_pending
from the_one.sessions import track_turn
from the_one.sessions._locks import hold_session_lock

logger = logging.getLogger(__name__)

# Resume tasks whose ``done`` went out: a cancel from then on has nothing to answer.
_answered: weakref.WeakSet[asyncio.Task] = weakref.WeakSet()

# Per chat, the pause a pending ``_end_wait_after`` ends and the cancel tokens of its Stops.
_ending: dict[str, tuple[list, list]] = {}


def _app() -> Any:
    from the_one.interfaces.web import app as web_app

    return web_app


def wait_ended_frame(session_id: str) -> dict[str, Any]:
    """The ``done`` of an overtaken wait. It names its chat so that a window that is
    re-joining it (and drops every unnamed frame) still takes it."""
    return {"type": "done", "wait_ended": True, "session_id": session_id}


def card_is_due(session: Any) -> bool:
    """A new subscriber gets the **Sign in** card only for a pause no resume has claimed."""
    deferred = session.agent._deferred_tool_calls
    return deferred is not None and mcp_oauth_flow._resuming.get(session.id) is not deferred


def waiting_on(session: Any) -> list | None:
    """The deferred calls a cached chat waits on for a sign-in, else ``None``."""
    return getattr(getattr(session, "agent", None), "_deferred_tool_calls", None)


def keep_waiting(cached: Any, row: Any, seen: list | None) -> bool:
    """A join of a waiting chat: keep its agent, take the row's names, redraw its history.

    ``seen`` is what the chat waited on before the row was read. False when the chat does not
    wait, or another writer changed its messages since this session saved them (the wait is
    overtaken, and the join rebuilds). No ``await``: the caller's check stays true.
    """
    app = _app()
    deferred = waiting_on(cached)
    if deferred is None:
        return False
    cached.last_activity = time.monotonic()
    if deferred is not seen:
        return True  # it paused while the row was read or the agent was built: a stale row
    # As the re-sync does: the same messages under the title this session saved them with
    # mean a rename at most, which does not end the wait.
    if app._fingerprint(row.messages, cached.title) != cached.db_fingerprint:
        return False
    cached.title, cached.agent_name = row.title, row.agent_name
    cached.platform, cached.session_metadata = row.platform, row.session_metadata
    cached.db_fingerprint = app._fingerprint(row.messages, row.title)
    cached.history = app.messages_to_ui_events(_without_sign_in_results(cached.agent.messages))
    return True


def _without_sign_in_results(messages: list[Message]) -> list[Message]:
    """``messages`` without the "sign in" placeholder the resume will replace with the real
    result. Looked for after the calling message only: call ids can repeat across turns."""
    app = _app()
    start = _turn_start(messages)
    return messages[:start] + [m for m in messages[start:] if not app._is_auth_required_pause(m)]


def _turn_start(messages: list[Message]) -> int:
    """The index of the assistant message that made the deferred calls (else the end)."""
    index = _app()._find_parent_assistant_index(messages)
    return index if index >= 0 else len(messages)


def drop_wait(session: Any, claimed: list) -> None:
    """Forget the pause ``claimed`` names: no deferral, no unanswered call. In memory only.

    A no-op when the agent has moved on (a later turn owns its history then).
    """
    agent = session.agent
    if getattr(agent, "_deferred_tool_calls", None) is not claimed:
        return
    close_pause(session)


def close_pause(session: Any, start: int | None = None) -> None:
    """Drop any deferral, answer the calls left open and tag a connector chat's. In memory.

    ``start`` is where the turn being closed began; by default the last message with calls.
    """
    app = _app()
    agent = session.agent
    if start is None:
        start = _turn_start(agent.messages)
    agent._deferred_tool_calls = None
    app.repair_unanswered_tool_calls(agent.messages)
    if session.platform is not None:
        tag_post_step_visibility(agent.messages, start)


async def _resync(session: Any) -> bool:
    """Re-sync from the stored row; True when another writer had changed the messages."""
    before = getattr(session, "history", None)
    try:
        await _app()._resync_session_from_db(session, rebuild=False)
    except Exception:
        logger.warning("re-sync of session %s failed; proceeding", session.id, exc_info=True)
    return getattr(session, "history", None) is not before


async def run_resume(session: Any, claimed: list) -> None:
    """One resume turn, under the chat's lock. Stop cancels this task."""
    app = _app()
    me = asyncio.current_task()
    app._started_tasks.add(me)
    try:
        async with track_turn(session.id, record_reply=False):
            app._running_tasks.add(me)
            session.last_activity = time.monotonic()
            await _run_locked(session, claimed)
    except asyncio.CancelledError:
        # Cancelled while waiting on the lock. A running task has answered for itself.
        if me not in app._running_tasks:
            drop_wait(session, claimed)
            token = app._cancel_tokens.get(session.id)
            if not (token is not None and token["running"]):
                await _uninterrupted(app._notify_cancelled_once(session))
        raise
    finally:
        app._started_tasks.discard(me)
        app._running_tasks.discard(me)


async def _run_locked(session: Any, claimed: list) -> None:
    app = _app()
    synced = False
    start = None  # where this turn began: the resume adds later messages with calls
    try:
        if session.agent._deferred_tool_calls is claimed:
            overtaken = await _resync(session)
        else:
            overtaken = True
        synced = True
        if overtaken or session.agent._deferred_tool_calls is not claimed:
            await _wait_ended(session, claimed)
            return
        await app._send_to_session(session, {"type": "turn_resumed", "session_id": session.id})
        # ``/reset`` or a REST message may have cleared the pause while that was sent.
        start = _turn_start(session.agent.messages)
        if session.agent._deferred_tool_calls is claimed:
            await app._resume_paused_session(session)
        else:
            await app._send_to_session(session, {"type": "done"})
    except asyncio.CancelledError:
        if asyncio.current_task() not in _answered:
            await _uninterrupted(_stopped(session, synced, start))
        raise
    except Exception:
        logger.exception("Resume failed for session %s", session.id)
        await app._send_to_session(session, {"type": "done"})


async def _wait_ended(session: Any, claimed: list) -> None:
    """The wait was overtaken: the paused call is not run."""
    app = _app()
    if session.agent._deferred_tool_calls is claimed:
        session.agent._deferred_tool_calls = None
    # A newer pause shows its own card, and another turn sends its own ``done``.
    if session.agent._deferred_tool_calls is not None:
        return
    others = app._session_inflight.get(session.id, set()) - {asyncio.current_task()}
    if not others:
        await app._send_to_session(session, wait_ended_frame(session.id))


async def _uninterrupted(work: Coroutine[Any, Any, None]) -> None:
    """Run a Stop's handling to its end whatever cancels arrive meanwhile (a second Stop).

    Its own task, kept where shutdown drains it; the caller still holds what it held, and
    raises its own ``CancelledError`` afterwards.
    """
    app = _app()
    task = asyncio.create_task(work)
    app._inflight_resume_tasks.add(task)
    task.add_done_callback(app._inflight_resume_tasks.discard)
    while not task.done():
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.wait([task])  # a cancel here leaves ``task`` running
    task.result()


async def _stopped(session: Any, synced: bool, start: int | None) -> None:
    """Stop, under the lock: end the wait, keep finished work, save, say ``cancelled``."""
    app = _app()
    # Never save over messages another writer stored while the chat waited.
    if not synced:
        await _resync(session)
    with contextlib.suppress(Exception):
        close_pause(session, start)
    with contextlib.suppress(Exception):
        await app._save_session_to_db(session)
    await app._notify_cancelled_once(session)


async def stop_chat(session: Any) -> None:
    """The ``cancel`` action: cancel the chat's turns, else end a sign-in wait."""
    app = _app()
    batch = await app._cancel_session_tasks(session.id, session)
    deferred = getattr(session.agent, "_deferred_tool_calls", None)
    if deferred is None:
        return
    if batch:
        # A turn that paused is often still finishing (its save), and its cancel handler
        # keeps a live pause: end the wait once it is gone. One ender answers every Stop.
        token = app._cancel_tokens.get(session.id)
        pending = _ending.get(session.id)
        if pending is not None and pending[0] is deferred:
            pending[1].append(token)
            return
        tokens = [token]
        _ending[session.id] = (deferred, tokens)
        work = _end_wait_after(session, batch, deferred, tokens)
    else:
        close_pause(session)  # at once, so a sign-in finishing now finds nothing to resume
        # Answered now, not after the lock: a connector turn may hold it, and a message
        # sent meanwhile would otherwise get this ``cancelled`` just before its own turn.
        await app._send_to_session(session, {"type": "cancelled"})
        work = _save_stopped(session)
    task = asyncio.create_task(work)
    app._inflight_resume_tasks.add(task)
    task.add_done_callback(app._inflight_resume_tasks.discard)


async def _end_wait_after(
    session: Any, batch: list[asyncio.Task], deferred: list, tokens: list
) -> None:
    """End the wait a stopped turn left behind. ``tokens`` (one per Stop) say whether the
    turn sent ``cancelled`` itself."""
    try:
        await asyncio.wait(batch)
    finally:
        _ending.pop(session.id, None)
    if getattr(session.agent, "_deferred_tool_calls", None) is not deferred:
        return
    close_pause(session)
    if not any(token and token["sent"] for token in tokens):
        await _app()._send_to_session(session, {"type": "cancelled"})
    await _save_stopped(session)


async def _save_stopped(session: Any) -> None:
    """Store a stopped wait, off the receive loop: a connector turn may hold the lock."""
    async with hold_session_lock(session.id):
        if not await _resync(session):
            await _app()._save_session_to_db(session)


async def broadcast_one(session: Any, msg: Message) -> None:
    """Send one message a resume yielded as its WebSocket event(s).

    For the sign-in pause result, ``auth_required`` goes INSTEAD of ``tool_result``, and the
    caller sends no ``done``. A connector chat's frames carry the visibility that is stored.
    """
    app = _app()
    messages = session.agent.messages
    # Append-before-yield: an assistant message with calls is the last one; a tool result
    # belongs to the last assistant message before it.
    parent_idx = -1
    if msg.role == Role.ASSISTANT and msg.tool_calls:
        parent_idx = len(messages) - 1
    elif msg.role == Role.TOOL and msg.tool_result is not None:
        parent_idx = app._find_parent_assistant_index(messages)
    parent_id = app._parent_message_id_for(session, parent_idx) if parent_idx >= 0 else None
    # Assistant text, thinking and calls are never the peer-visible platform send.
    seen_by = {"visibility": OPERATOR_VISIBILITY} if session.platform is not None else {}

    if msg.role == Role.ASSISTANT:
        if msg.usage:
            await app._send_to_session(
                session,
                {
                    "type": "usage",
                    "input_tokens": msg.usage.input_tokens,
                    "output_tokens": msg.usage.output_tokens,
                    "context_tokens": msg.usage.input_tokens,
                    "max_context_tokens": session.agent.llm.max_context_tokens,
                },
            )
        if msg.content:
            event: dict[str, Any] = {"type": "assistant", "content": msg.content, **seen_by}
            session.add_event(event)
            await app._send_to_session(session, event)
        thinking = app.thinking_display_text(msg.thinking)
        if thinking:  # broadcast only: a re-join derives it from the stored message
            await app._send_to_session(
                session, {"type": "thinking", "content": thinking, **seen_by}
            )
        for tc in msg.tool_calls:
            call = {
                "type": "tool_call",
                "name": tc.name,
                "arguments": tc.arguments,
                "parent_message_id": parent_id,
                "tool_call_id": tc.id,
                **seen_by,
            }
            session.add_event(call)
            await app._send_to_session(session, call)

    elif msg.role == Role.TOOL and msg.tool_result is not None:
        meta = msg.tool_result.metadata
        if meta and meta.get("is_auth_required"):
            event = app._auth_required_event_from_metadata(meta)
            event["parent_message_id"] = parent_id
            await app._send_to_session(session, event)
            return
        if session.platform is not None and parent_idx >= 0:
            tag_post_step_visibility(messages, parent_idx)
        result = {
            "type": "tool_result",
            "content": app.truncate_for_event(msg.tool_result.content),
            "is_error": msg.tool_result.is_error,
            "parent_message_id": parent_id,
            "tool_call_id": msg.tool_result.tool_call_id,
        }
        if msg.visibility is not None:
            result["visibility"] = msg.visibility
        session.add_event(result)
        await app._send_to_session(session, result)


async def settle(
    session: Any,
    start: int,
    reply_from: int,
    *,
    paused: bool,
    failed: bool,
    usage: tuple[int, int, int],
) -> None:
    """End a resume in the order of an ordinary turn: tag, mark the step limit, save, usage,
    pending revision, ``step_limit``, ``cut_off``, ``done``. A re-pause stops after the usage.

    ``start`` is the assistant message that made the deferred calls (tagging starts there, so
    the first real result is covered); ``reply_from`` the first message the resume can add.
    ``usage`` is (input, output, context); context 0 means none was reported.
    """
    app = _app()
    agent = session.agent
    if session.platform is not None:
        tag_post_step_visibility(agent.messages, start)
    stopped = None
    if not paused and not failed and agent.stopped_at_step_limit:
        stopped = mark_step_limit(agent.messages, agent.max_iterations)
    try:
        await app._save_session_to_db(session)
    except Exception:
        logger.warning("Failed to save session %s after resume", session.id, exc_info=True)
    total_input, total_output, context = usage
    if context:
        await app._persist_last_usage(
            session,
            input_tokens=total_input,
            output_tokens=total_output,
            context_tokens=context,
        )
    if paused:
        return
    if not failed:
        if session.agent_name:
            try:
                await _self_configuration_pending.apply_pending_revision(session.agent_name, agent)
            except Exception:
                logger.warning("applying a pending revision failed", exc_info=True)
        await send_step_limit(app._send_to_session, session, stopped)
        await send_cut_off(app._send_to_session, session, turn_cut_off(agent.messages, reply_from))
    await app._send_to_session(session, {"type": "done"})
    _answered.add(asyncio.current_task())
