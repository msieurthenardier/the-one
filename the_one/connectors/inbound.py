"""Inbound pipeline: per-entry admission and agent resolution (Sortie 23) → pairing →
``/new`` → reply policy →
session resolution → per-session-locked agent dispatch → auto-reply
mechanical fallback (DD-1, DD-3, DD-5, DD-6, DD-10). Platform gateway
listeners (spawned inside ``plugin.connect``) call :func:`dispatch_inbound`
for every message they receive; the manager's
:meth:`ConnectorManager._connect_once` wires this as the ``on_inbound``
callback for production connectors.

Explicitly OUT of scope (superseded by DD-2/DD-4/DD-6, unlike the
pre-reset ``_inbound.py``): no per-agent ACL, no routing engine, no
routing/audit log, no command-handler protocol beyond the single ``/new``
interception, no engagement-inference LLM gate.
"""

from __future__ import annotations

import contextlib
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from the_one.agent._context import (
    TurnContext,
    TurnPeer,
    current_chat_session_id,
    current_turn,
)
from the_one.agent.chat_prefix import adopt_history, appends
from the_one.agent.factory import (
    AgentNotFoundError,
    ProviderNotConfiguredError,
    ProviderNotFoundError,
    get_factory,
)
from the_one.agent.history_repair import repair_unanswered_tool_calls
from the_one.connectors.base import (
    ChannelTarget,
    InboundEnvelope,
    PeerTarget,
    SendTarget,
)
from the_one.connectors.bot_replies import BOT_REPLY_CAP
from the_one.connectors.delivery import (  # noqa: F401  (the line constants re-exported)
    CUT_OFF_LINE,
    STEP_LIMIT_LINE,
    deliver_final_reply,
    send_cut_off_line,
    send_step_limit_line,
)
from the_one.db.codec import decode_messages, encode_messages_with_images
from the_one.db.connector_entries import ConnectorEntryRepository
from the_one.db.models import ChatSession, Connector, now_iso
from the_one.llm._stop_reason import mark_step_limit, turn_cut_off
from the_one.llm.base import Message, Role, tag_post_step_visibility
from the_one.sessions import broadcast_to_session, track_turn

if TYPE_CHECKING:
    from the_one.connectors.manager import ConnectorManager

logger = logging.getLogger(__name__)

_DEFAULT_CONTINUATION_SECONDS = 86400  # 24 hours
_CONTINUATION_ENV_VAR = "THE_ONE_SESSION_CONTINUATION_SECONDS"

# DD-10 (Mission 23 Flight 3, mid-flight amendment): the auto-reply skip
# rule needs the same two literals ``llm/base.py``'s
# ``tag_post_step_visibility`` hardcodes — the tool name and the
# platform-send success prefix, canonically owned by
# ``the_one/tools/connector_send.py``. Inlined here rather than imported:
# ``the_one/tools/`` depends on ``the_one/connectors/`` (``connector_send.py``
# imports ``ChannelTarget``/``ConnectorClientError``/``PeerTarget`` from
# ``connectors/base.py``), so ``connectors/`` importing back from ``tools/``
# would form a cycle — the same "assert, not import" layering call
# ``llm/base.py`` documents at its own inline-literal site. Agreement
# between all three copies (this module, ``llm/base.py``,
# ``tools/connector_send.py``) is pinned by
# ``tests/test_connector_send_tool.py::test_shared_constants_pin_inbound_literals``.
_SEND_TO_PLATFORM_CHANNEL_TOOL_NAME = "send_to_platform_channel"
_PLATFORM_SEND_OK_PREFIX = "[platform-send-ok]"


def _resolve_continuation_seconds(override: int | None = None) -> int:
    """Explicit ``override`` (per-connector) → env var (read at call time) → default."""
    if override is not None:
        return override
    raw = os.environ.get(_CONTINUATION_ENV_VAR)
    if raw is None:
        return _DEFAULT_CONTINUATION_SECONDS
    try:
        return int(raw)
    except ValueError:
        logger.warning(
            "%s=%r is not an int; falling back to %d",
            _CONTINUATION_ENV_VAR,
            raw,
            _DEFAULT_CONTINUATION_SECONDS,
        )
        return _DEFAULT_CONTINUATION_SECONDS


def is_continuable(row: ChatSession, continuation_seconds: int, now: datetime) -> bool:
    """True when ``row`` may take another message: no ``/new`` ``ended_at`` sentinel,
    a parseable ``last_inbound_at`` (naive reads as UTC) younger than the window."""
    metadata = row.session_metadata or {}
    if "ended_at" in metadata or row.last_inbound_at is None:
        return False
    try:
        last = datetime.fromisoformat(row.last_inbound_at)
    except ValueError:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return (now - last).total_seconds() < continuation_seconds


def should_reply(envelope: InboundEnvelope, always_listen: bool) -> bool:
    """DD6/DD4: reply iff DM, mention, or the channel row's ``always_listen``. No engine."""
    if envelope.is_dm:
        return True
    return envelope.mentions_bot or always_listen


async def _handle_new(
    connector: Connector, envelope: InboundEnvelope, chat_repo, agent_name: str
) -> None:
    """``/new``: write the ``ended_at`` sentinel on the routed agent's matching session."""
    existing = await chat_repo.find_most_recent_by_external_key(
        platform=envelope.platform,
        connector_id=connector.id,
        channel_id=envelope.channel_id,
        thread_id=envelope.thread_id,
        agent_name=agent_name,
    )
    if existing is not None:
        await chat_repo.set_session_metadata_key(existing.id, "ended_at", now_iso())


async def _session_title(envelope: InboundEnvelope, connector: Connector, dir_repo=None) -> str:
    """DD-7 (Mission 23 Flight 4): a channel session titles from the
    directory's ``display_name`` when an entry exists at CREATION time
    (a later directory update does NOT retro-rename an existing session —
    stated trade-off); else the raw channel id, as before. DM sessions are
    unchanged — the peer name was always known directly from the
    envelope, no directory lookup needed. ``dir_repo=None`` (test/back-
    compat callers that don't pass one) falls back to the pre-DD-7
    behavior unconditionally.
    """
    if envelope.is_dm:
        return f"DM: {envelope.peer_name}"
    if dir_repo is not None:
        entry = await dir_repo.get(connector.id, "channel", envelope.channel_id)
        if entry is not None:
            return entry.display_name
    return envelope.channel_id


async def resolve_session(
    envelope: InboundEnvelope,
    connector: Connector,
    chat_repo,
    dir_repo=None,
    *,
    agent_name: str,
) -> ChatSession:
    """Map an inbound envelope to its ``chat_sessions`` row (DD-5).

    Keyed on ``(platform, connector_id, channel_id, thread_id)``;
    ``peer_id`` is stored but not part of the lookup. Reuses the most
    recent matching row when within the continuation window AND it
    carries no ``/new``-written ``ended_at`` sentinel; otherwise creates
    a fresh row.

    ``dir_repo`` (Mission 23 Flight 4 DD-7, OPTIONAL — defaults ``None``
    for existing callers/tests that don't need directory-named titles) is
    threaded through to :func:`_session_title` for a fresh session's
    title only; it plays no role in the reuse lookup above.
    """
    continuation = _resolve_continuation_seconds(override=connector.session_continuation_seconds)
    existing = await chat_repo.find_most_recent_by_external_key(
        platform=envelope.platform,
        connector_id=connector.id,
        channel_id=envelope.channel_id,
        thread_id=envelope.thread_id,
        agent_name=agent_name,
    )
    if existing is not None and is_continuable(existing, continuation, datetime.now(timezone.utc)):
        return existing

    current_iso = now_iso()
    title = await _session_title(envelope, connector, dir_repo)
    new_session = ChatSession(
        id=uuid.uuid4().hex,
        agent_name=agent_name,
        title=title,
        messages="[]",
        created_at=current_iso,
        updated_at=current_iso,
        platform=envelope.platform,
        connector_id=connector.id,
        channel_id=envelope.channel_id,
        thread_id=envelope.thread_id,
        peer_id=envelope.peer_id,
        session_metadata=None,
        last_inbound_at=current_iso,
    )
    await chat_repo.create(new_session)
    return new_session


def _bind_peer_name(messages: list[Message], pre_step_len: int, peer_name: str) -> None:
    """Bind ``peer_name`` onto the USER message ``agent.step`` appended.

    Mirrors the pre-reset ``connectors/post_step_metadata.py::bind_peer_name``
    (removed whole-cloth in the Mission 23 Flight 1 backend-removal, along
    with the rest of that package) — the flight's own constraint forbids
    modifying ``agent/core.py`` to accept ``peer_name`` at message-append
    time, so the dispatcher binds it onto the just-appended message
    afterward, inside the same per-session lock ``dispatch_inbound`` already
    holds for the call. Without this, ``Message.user(envelope.text)`` (built
    internally by ``Agent.step``) always carries ``peer_name=None``, and the
    Chat UI has no attribution to render — the peer's inbound text becomes
    visually indistinguishable from the operator's own words.

    **Touches**: ``Role.USER`` only — the single message at
    ``messages[pre_step_len]``. **Skips**: every other role — this is the
    composition complement of :func:`the_one.llm.base.tag_post_step_visibility`,
    which skips ``Role.USER`` and touches every other role; the two mutators
    address disjoint slices of ``messages[pre_step_len:]`` and cannot
    conflict by construction.

    Asserts ``messages[pre_step_len].role == Role.USER`` so a future
    ``agent.step`` regression that fails to append a USER message surfaces
    here, not at the next consumer.
    """
    assert messages[pre_step_len].role == Role.USER, (
        "agent.step must append a Role.USER message at pre_step_len"
    )
    messages[pre_step_len].peer_name = peer_name


def _reply_target(envelope: InboundEnvelope, connector_id: str) -> SendTarget:
    """The originating target: a ``PeerTarget`` for a DM, else a ``ChannelTarget``."""
    if envelope.is_dm:
        return PeerTarget(connector_id, envelope.peer_id)
    return ChannelTarget(connector_id, envelope.channel_id, envelope.thread_id)


async def _send_step_limit_line(
    envelope: InboundEnvelope, connector_id: str, manager: "ConnectorManager"
) -> None:
    """M31 F6 leg 06 (DD8): tell the peer the agent stopped at its step limit.

    A neutral plain line to the same target and client as auto-delivery. NEVER
    raises (it runs after the persist, and a failure here must not cost the
    stored turn); with no client or on a send failure it is logged and dropped.
    Not stored: ``encode_messages`` has already run.
    """
    await send_step_limit_line(_reply_target(envelope, connector_id), connector_id, manager)


async def _auto_deliver_reply(
    messages: list[Message],
    pre_step_len: int,
    envelope: InboundEnvelope,
    connector_id: str,
    manager: "ConnectorManager",
) -> None:
    """DD-10: mechanically deliver the turn's final assistant text to the
    ORIGINATING target, so a reply reaches the peer independent of the
    model's tool-calling reliability.

    Called AFTER :func:`_bind_peer_name` and
    :func:`the_one.llm.base.tag_post_step_visibility` have run for this
    turn — every new message is already tagged ``OPERATOR_VISIBILITY``
    except a successful platform-send tool result, which
    ``tag_post_step_visibility`` already left peer-visible.

    Skip rule (no double-send): if any message at or after
    ``pre_step_len`` is a ``Role.TOOL`` result whose parent tool call is
    ``send_to_platform_channel`` and whose content starts with the
    platform-send success prefix, the agent already spoke to the platform
    deliberately this turn — no auto-delivery, full stop (even if that
    tool-send targeted a DIFFERENT channel; DD-10's recorded trade-off).

    Otherwise, the turn's FINAL ``Role.ASSISTANT`` message is the
    candidate. Non-empty text content is delivered via
    ``manager.client_for(connector_id).send()`` to
    ``PeerTarget(connector_id, peer_id)`` (DM) or
    ``ChannelTarget(connector_id, channel_id, thread_id)`` (channel). On
    success the message's ``visibility`` is flipped to ``None``
    (peer-visible) IN PLACE — the caller persists ``messages`` right
    after this returns, so the stored history reflects the delivery. On
    any failure (no live client, ``ConnectorClientError``, or any other
    exception from ``send()``) the failure is logged and
    ``visibility`` is left as ``tag_post_step_visibility`` set it
    (operator-only) — no retry, no raise; the caller's persist still
    happens.
    """
    await deliver_final_reply(
        messages, pre_step_len, _reply_target(envelope, connector_id), connector_id, manager
    )


def _log_outcome(connector_id: str, envelope: InboundEnvelope, outcome: str) -> None:
    """Squawk 0459: one INFO line per inbound envelope, so "why didn't my agent answer?"
    has a record. Metadata only: never the text, the sender's name or username, or a
    pairing code (``outcome`` is built from fixed words and an agent name)."""
    logger.info(
        "connector inbound: connector=%s kind=%s channel=%s peer=%s outcome=%s",
        connector_id,
        "dm" if envelope.is_dm else "channel",
        envelope.channel_id,
        envelope.peer_id,
        outcome,
    )


def _bot_marked(outcome: str, is_bot: bool) -> str:
    """Sortie 24 DD3: log outcomes for a bot's message end in `` (bot)``."""
    return f"{outcome} (bot)" if is_bot else outcome


async def dispatch_inbound(
    connector_id: str,
    envelope: InboundEnvelope,
    *,
    manager: "ConnectorManager",
) -> None:
    """Run one inbound envelope through the full pipeline.

    Errors at the connector-load stage are logged and swallowed — a
    connector-layer failure does not take the agent runtime down.
    ``factory.create`` / ``agent.step`` errors are also caught and logged
    here (the manager's ``on_inbound`` wrapper provides a second layer of
    the same defense; both are kept since this function has direct unit
    test coverage that does not go through the manager).
    """
    from the_one.config import settings
    from the_one.db.connection import get_connection
    from the_one.db.repositories import (
        ChatSessionRepository,
        ConnectorDirectoryRepository,
        ConnectorRepository,
    )
    from the_one.encryption import get_encryptor

    conn = await get_connection()
    encryptor = get_encryptor(settings.data_dir)
    conn_repo = ConnectorRepository(conn, encryptor)
    chat_repo = ChatSessionRepository(conn)
    dir_repo = ConnectorDirectoryRepository(conn)

    try:
        connector = await conn_repo.get(connector_id)
    except KeyError:
        logger.warning("dispatch_inbound: connector %s not found", connector_id)
        return

    # DD4: admission and agent resolution come first, one rule per surface. A DM routes to
    # the owner of the sender's peer row; a channel message to the owner of the channel's row
    # (a thread arrives as its parent). Nothing owned means dropped.
    entries = ConnectorEntryRepository(conn)
    peer_row = await entries.peer(connector_id, envelope.peer_id)
    is_bot = envelope.is_bot
    # Sortie 24 DD2/DD3: the bot-row rule, before any branch. A bot message from a person row
    # heals it (a v58 carry-over); a person's DM from a bot row is dropped (no pairing, the
    # row is not touched); a bot with no row is never admitted and never pairs.
    row_is_bot = peer_row is not None and peer_row.is_bot
    if is_bot and peer_row is not None and not row_is_bot:
        await entries.mark_bot(connector_id, envelope.peer_id)
        row_is_bot = True
    if not is_bot and row_is_bot and envelope.is_dm:
        _log_outcome(connector_id, envelope, "dropped: not a bot")
        return
    if is_bot and peer_row is None:
        _log_outcome(connector_id, envelope, "dropped: unknown bot")
        return
    # DD-4 (Mission 23 Flight 4), narrowed by Sortie 23: record the peer into the directory
    # only when it has a row (owned or not), never for a stranger, so the only thing an
    # unadmitted sender can cause is a pairing. Sortie 24 DD2: only when the envelope and the
    # row agree (a person on a mistaken bot row records nothing). Fallback chain: peer_name,
    # else the platform-supplied username, else the raw peer id — never an empty-string name.
    if peer_row is not None and row_is_bot == is_bot:
        await dir_repo.upsert(
            connector_id=connector_id,
            kind="peer",
            platform_id=envelope.peer_id,
            thread_id=None,
            display_name=envelope.peer_name or envelope.peer_username or envelope.peer_id,
            username=envelope.peer_username,
        )

    always_listen = False
    if envelope.is_dm:
        agent_name = peer_row.agent_name if peer_row is not None else None
        if not agent_name and is_bot:
            # DD2: a bot never pairs, so the live code is not consumed.
            _log_outcome(connector_id, envelope, "dropped: no owner")
            return
        if not agent_name:
            # A stranger or an unowned peer: silence, EXCEPT a correct live pairing code.
            match = manager.consume_pairing_code(connector_id, envelope.text.strip())
            if match is not None:
                await entries.pair_peer(
                    connector_id,
                    envelope.peer_id,
                    match.agent_name,
                    name=envelope.peer_name or envelope.peer_username or envelope.peer_id,
                    username=envelope.peer_username,
                )
                _log_outcome(
                    connector_id, envelope, f"paired to {match.agent_name or '(no agent)'}"
                )
            else:
                _log_outcome(connector_id, envelope, "dropped: no owner")
            return
    else:
        channel_row = await entries.channel(connector_id, envelope.channel_id)
        agent_name = channel_row.agent_name if channel_row is not None else None
        if not agent_name:
            _log_outcome(connector_id, envelope, "dropped: no owner")
            return
        if is_bot and peer_row.agent_name != agent_name:
            # DD3: a bot is answered in a channel only by the agent it is switched on for,
            # and that agent must own the channel too.
            _log_outcome(connector_id, envelope, "dropped: bot not on for this channel's agent")
            return
        always_listen = channel_row.always_listen

    cap_key = (connector_id, envelope.channel_id, envelope.thread_id)
    if not is_bot:
        manager.bot_replies.note_person(cap_key)  # DD5: a person resets the chat's count

    if not is_bot and envelope.text.strip() == "/new":
        await _handle_new(connector, envelope, chat_repo, agent_name)
        _log_outcome(connector_id, envelope, "/new")
        return

    if not should_reply(envelope, always_listen):
        _log_outcome(connector_id, envelope, _bot_marked("not mentioned (no reply)", is_bot))
        return

    if is_bot and not manager.bot_replies.try_count(cap_key):
        _log_outcome(connector_id, envelope, f"dropped: bot reply cap ({BOT_REPLY_CAP})")
        return

    _log_outcome(connector_id, envelope, _bot_marked(f"routed to {agent_name}", is_bot))

    factory = get_factory()
    if factory is None:
        logger.warning("dispatch_inbound: no application factory installed; dropping inbound")
        return

    session_row = await resolve_session(
        envelope, connector, chat_repo, dir_repo, agent_name=agent_name
    )

    try:
        async with track_turn(session_row.id, record_reply=False) as turn:
            await chat_repo.update_last_inbound(session_row.id, now_iso())
            try:
                agent = await factory.create(agent_name)
            except (AgentNotFoundError, ProviderNotFoundError, ProviderNotConfiguredError):
                logger.exception("dispatch_inbound: failed to build agent %r", agent_name)
                return
            except Exception:
                # Any other build failure (sortie 07 DD7): logged with the agent name;
                # there is no reply to the peer.
                logger.exception("dispatch_inbound: failed to build agent %r", agent_name)
                return

            db_session = await chat_repo.get(session_row.id)
            stored = decode_messages(db_session.messages)
            if stored:
                adopt_history(agent, stored)
                # Squawk 0353: a chat stored with an unanswered tool call heals.
                repair_unanswered_tool_calls(agent.messages)

            turn.ran = True
            pre_step_len = len(agent.messages)
            hit_step_limit = False
            cut_off = False
            token = current_chat_session_id.set(session_row.id)
            # M27 F2 DD5: the peer whose message starts this turn (notes taint/origin).
            turn_token = current_turn.set(
                TurnContext(
                    peer=TurnPeer(
                        platform=envelope.platform,
                        connector_id=connector_id,
                        peer_id=envelope.peer_id,
                        peer_name=envelope.peer_name,
                    ),
                    session_id=session_row.id,
                )
            )
            try:
                # Sortie 38: where the chat keeps a record, the name must be on the
                # message from its first request, not added after the turn.
                named = {"peer_name": envelope.peer_name} if appends(agent) else {}
                async for _ in agent.step(envelope.text, **named):
                    pass
                # DD8 F2: capture once, right after the turn's own loop.
                hit_step_limit = bool(agent.stopped_at_step_limit)
                cut_off = turn_cut_off(agent.messages, pre_step_len) is not None
                _bind_peer_name(agent.messages, pre_step_len, envelope.peer_name)
                tag_post_step_visibility(agent.messages, pre_step_len)
                await _auto_deliver_reply(
                    agent.messages, pre_step_len, envelope, connector_id, manager
                )
                # Sortie 39 DD2: the web app draws the notice from this record.
                if hit_step_limit:
                    mark_step_limit(agent.messages, agent.max_iterations)
                encoded, images = encode_messages_with_images(agent.messages)
                updated = db_session.model_copy(update={"messages": encoded})
                await chat_repo.update(updated, images)
            except Exception:
                logger.exception(
                    "dispatch_inbound: agent.step failed for session %s", session_row.id
                )
            else:
                # After the persist, so a send failure can never cost the turn.
                if hit_step_limit:
                    await _send_step_limit_line(envelope, connector_id, manager)
                if cut_off:
                    await send_cut_off_line(
                        _reply_target(envelope, connector_id), connector_id, manager
                    )
            finally:
                current_turn.reset(turn_token)
                current_chat_session_id.reset(token)
    finally:
        # DD5: tell the chat's subscribers the stored history may have changed,
        # after the lock is released (every exit path once a session is resolved).
        with contextlib.suppress(Exception):
            await broadcast_to_session(
                session_row.id, {"type": "session_updated", "session_id": session_row.id}
            )
