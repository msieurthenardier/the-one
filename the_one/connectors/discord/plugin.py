"""``DiscordPlugin`` — ``ConnectorPlugin``/``ConnectorClient`` Protocol
implementation, envelope translation, and per-account gateway state
(DD-1..DD-4). Type-keyed singleton, the ``StubPlugin._live`` shape:
``_state`` is an account-id-keyed dict, not per-instance.

DD-4 amendments: self/webhook messages drop unconditionally here. Since Sortie 24 (DD1) a
message from any OTHER bot author is translated with ``is_bot=True`` instead of dropped;
``dispatch_inbound`` admits it only when the operator added that bot's id as a peer row
(``connector_peers.is_bot``) and routes it by the bot rules (DD2/DD3). The database is read
per message, so an add or remove takes effect at once and no peer snapshot is kept here.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from the_one.connectors.base import (
    ChannelOption,
    ConnectorClientError,
    DoctorReport,
    HistoryMessage,
    InboundCallback,
    InboundEnvelope,
    OutboundImage,
    PeerOption,
    PeerTarget,
    PermanentConnectorFailure,
    SendResult,
    SendTarget,
    VisualUploadError,
)
from the_one.connectors.discord._gateway import GatewayConnection
from the_one.connectors.discord._rest import DEFAULT_BASE_URL, DiscordRestError, RestClient
from the_one.connectors.text_split import split_message
from the_one.db.models import Connector
from the_one.encryption import Encryptor

logger = logging.getLogger(__name__)

_DESCRIPTION_MAX = 1024  # Discord's cap on an attachment description
_MAX_CONTENT = 2000  # Discord's cap on a message's content (squawk 0463)

# Discord channel types (only the ones DM/thread detection needs).
_CHANNEL_TYPE_DM = 1
_CHANNEL_TYPE_GROUP_DM = 3
_CHANNEL_TYPE_ANNOUNCEMENT_THREAD = 10
_CHANNEL_TYPE_PUBLIC_THREAD = 11
_CHANNEL_TYPE_PRIVATE_THREAD = 12
_DM_TYPES = frozenset({_CHANNEL_TYPE_DM, _CHANNEL_TYPE_GROUP_DM})
# ``list_channels`` offers text (0) and announcement (5) channels only.
_LISTED_TYPES = frozenset({0, 5})
_THREAD_TYPES = frozenset(
    {_CHANNEL_TYPE_ANNOUNCEMENT_THREAD, _CHANNEL_TYPE_PUBLIC_THREAD, _CHANNEL_TYPE_PRIVATE_THREAD}
)


@dataclass
class _AccountState:
    """One entry per connected Discord account (the ``StubPlugin._live``
    shape). Survives across reconnects within the process — a fresh
    ``GatewayConnection`` is built per attempt, but reads/writes this same
    object, so ``last_seq``/``session_id``/``resume_gateway_url`` persist."""

    session_id: str | None = None
    resume_gateway_url: str | None = None
    last_seq: int | None = None
    bot_user_id: str | None = None
    # Channel-type cache, unbounded growth acceptable at personal-bot
    # scale (edge case, noted deliberately — no LRU).
    channel_type_cache: dict[str, int] = field(default_factory=dict)
    failure: str | None = None
    client: "DiscordClient | None" = None
    # Sortie 23 DD3: a thread's parent channel id, cached beside ``channel_type_cache`` from
    # the same ``get_channel`` response (absent for a non-thread or an unknown parent).
    channel_parent_cache: dict[str, str] = field(default_factory=dict)
    # Sortie 23 DD13: guild id -> server name, filled by ``list_channels`` and read by
    # ``describe_channel``. May be stale or missing (the group is then ``None``).
    guild_names: dict[str, str] = field(default_factory=dict)


async def _resolve_channel_type(
    state: _AccountState, rest: RestClient, channel_id: str, connector_id: str
) -> int:
    """Fetches (and caches) a channel's type — and, on the cache-miss fetch
    only, opportunistically captures its name into the directory (DD-1d,
    DD-4). The cache-miss gate is load-bearing for AC-5's honesty
    contract, not incidental: since ``channel_type_cache`` lives on
    ``_AccountState`` and survives reconnects for the life of the process
    (its own documented contract — see the field above), a channel's name
    is captured AT MOST ONCE PER PROCESS LIFETIME. A rename is observed
    only after a process restart clears the cache — a deliberate,
    honestly-stated trade-off (live rename-tracking would need a fetch
    cadence this leg does not add), not a bug.

    This function is only reached from ``_translate_message_create``
    AFTER its self/webhook drop checks — so a channel whose only traffic
    so far was self or webhook messages has never hit this path, and its
    directory entry (like its ``channel_type_cache`` entry) is captured on
    the first QUALIFYING message, not the channel's first message ever.
    Since Sortie 24 a foreign bot's message qualifies (bot admission moved
    into ``dispatch_inbound``), so a channel seen only through bot traffic
    costs one ``GET /channels/{id}`` on a cache miss; channel entries are
    deliberately not admission-gated (DD-4), so that is not a hole.
    """
    cached = state.channel_type_cache.get(channel_id)
    if cached is not None:
        return cached
    channel = await rest.get_channel(channel_id)
    ctype = channel.get("type", 0)
    state.channel_type_cache[channel_id] = ctype
    parent_id = channel.get("parent_id")
    if ctype in _THREAD_TYPES:
        if parent_id:
            state.channel_parent_cache[channel_id] = str(parent_id)
        else:
            logger.debug(
                "discord plugin: thread %s has no known parent; routed as itself", channel_id
            )
    await _upsert_channel_directory(connector_id, channel_id, channel, ctype)
    return ctype


async def _upsert_channel_directory(
    connector_id: str,
    channel_id: str,
    channel: dict[str, Any],
    ctype: int,
    group_name: str | None = None,
) -> None:
    """DD-4 (cycle-2 decision, made at flight level not deferred): channel
    entries are DELIBERATELY NOT admission-gated — plugin-side channel
    observation records any channel the bot can see, switched on or not.
    A stated asymmetry with the peer path: channel names are
    operator-domain metadata (the operator invited the bot into the
    guild; rooms are not people, so no third-party-silence concern), and
    a name in the directory grants no reach (lookup, send and history are
    scoped to the entries an agent owns, Sortie 23 DD7).

    A DM/group-DM ``Get Channel`` response carries no ``"name"`` (DMs
    aren't named) — skipping the upsert when absent both keeps DMs out of
    the (channel-only) directory kind and honors the "never an
    empty-string name in the directory" invariant; a real guild channel
    or thread always carries one. Threads store the DD-4 thread shape:
    ``platform_id`` = the thread's own send-addressable channel id (as
    ``channel_id`` already is for a thread, per ``_translate_message_
    create``'s ``thread_id`` assignment), ``thread_id`` alongside it.

    Best-effort: any failure here (e.g. schema/connection issues in an
    environment that never touched the DB before) is logged and
    swallowed — a directory-observation hiccup must never break message
    translation, mirroring this module's self/webhook/foreign-bot drop
    philosophy of never taking the inbound pipeline down over a
    connector-layer concern.
    """
    # Squawk 0040: a group DM (type=3) differs in shape from a 1:1 DM
    # (type=1) -- Discord's schema carries a "name" key that is nullable
    # rather than simply absent when the group has no custom name set.
    # ``.get("name")`` yields ``None`` for both shapes, so both hit this
    # same falsy-name skip -- pinned deliberately, not an oversight.
    name = channel.get("name")
    if not name:
        return
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    thread_id = channel_id if ctype in _THREAD_TYPES else None
    parent = channel.get("parent_id") if ctype in _THREAD_TYPES else None
    try:
        conn = await get_connection()
        await ConnectorDirectoryRepository(conn).upsert(
            connector_id=connector_id,
            kind="channel",
            platform_id=channel_id,
            thread_id=thread_id,
            display_name=name,
            username=None,
            parent_id=str(parent) if parent else None,
            group_name=group_name,
        )
    except Exception:
        logger.exception(
            "discord plugin: channel-directory upsert failed for connector %s channel %s",
            connector_id,
            channel_id,
        )


def _mentions_bot(d: dict[str, Any], mentions: list[Any], state: _AccountState) -> bool:
    """An @-mention of our bot, or (Sortie 24 DD4) a reply to one of its messages: a bot
    replying through the API does not ping the author, so ``mentions`` alone misses it."""
    if any(m.get("id") == state.bot_user_id for m in mentions):
        return True
    referenced = d.get("referenced_message") or {}
    ref_author = referenced.get("author") or {}
    return bool(ref_author.get("id")) and ref_author.get("id") == state.bot_user_id


async def _translate_message_create(
    state: _AccountState, rest: RestClient, d: dict[str, Any], connector_id: str
) -> Any | None:
    """MESSAGE_CREATE -> ``InboundEnvelope`` (DD-4), or ``None`` to drop."""
    if state.bot_user_id is None:
        # MESSAGE_CREATE arriving before READY has finished processing —
        # drop cleanly rather than dispatch with an unknown bot id (edge
        # case: mentions_bot would be wrong).
        return None
    author = d.get("author") or {}
    author_id = author.get("id")
    if author_id == state.bot_user_id or d.get("webhook_id"):
        return None  # self/webhook authored — loop-prevention drop, unconditional (DD-4).
    # Sortie 24 DD1: a foreign bot is translated (``is_bot=True``), not dropped here;
    # ``dispatch_inbound`` admits it only when the operator added its id.
    channel_id = d.get("channel_id", "")
    ctype = await _resolve_channel_type(state, rest, channel_id, connector_id)
    mentions = d.get("mentions") or []
    peer_name = author.get("global_name") or author.get("username") or "unknown"
    # DD3: a thread routes as its parent channel; the thread id stays in ``thread_id``.
    is_thread = ctype in _THREAD_TYPES
    parent_channel = state.channel_parent_cache.get(channel_id) if is_thread else None
    return InboundEnvelope(
        platform="discord",
        connector_id=connector_id,
        channel_id=parent_channel or channel_id,
        thread_id=channel_id if is_thread else None,
        peer_id=author.get("id", ""),
        peer_name=peer_name,
        text=d.get("content", ""),
        is_dm=ctype in _DM_TYPES,
        mentions_bot=_mentions_bot(d, mentions, state),
        is_bot=bool(author.get("bot")),
        # DD-1f/DD-4 (Mission 23 Flight 4): the directory disambiguation
        # field — Discord's own handle, distinct from the display-name
        # ``peer_name`` above (which prefers ``global_name``).
        peer_username=author.get("username"),
        raw=d,
    )


class DiscordClient:
    """Live per-account connection — structurally satisfies ``ConnectorClient``."""

    def __init__(
        self,
        gw: GatewayConnection,
        rest: RestClient,
        task: asyncio.Task,
        account_id: str,
        state: _AccountState | None = None,
    ) -> None:
        self._gw = gw
        self._rest = rest
        self._task = task
        self.account_id = account_id
        self._state = state if state is not None else _AccountState()

    async def list_channels(self) -> list[ChannelOption]:
        """Every text (0) and announcement (5) channel in every server the bot is in, grouped by
        server name (Sortie 23 DD13); each is upserted into the directory. Guilds are walked one
        at a time under the REST client's rate limiter. A guild whose channels cannot be read
        (403, say) is skipped and logged once; a failure of the guild list itself raises."""
        guilds = await self._rest.list_guilds()
        out: list[ChannelOption] = []
        skipped = 0
        for guild in guilds:
            guild_id = str(guild.get("id", ""))
            guild_name = guild.get("name")
            if guild_id and guild_name:
                self._state.guild_names[guild_id] = guild_name
            try:
                channels = await self._rest.get_guild_channels(guild_id)
            except DiscordRestError as exc:
                if exc.status not in (403, 404):
                    raise  # 401 / 429 / 5xx: the whole listing is unreliable, fall back
                skipped += 1
                continue
            for ch in channels:
                ctype = ch.get("type")
                if ctype not in _LISTED_TYPES or not ch.get("id") or not ch.get("name"):
                    continue
                cid = str(ch["id"])
                out.append(ChannelOption(cid, ch["name"], guild_name, "channel", None))
                await _upsert_channel_directory(self.account_id, cid, ch, ctype, guild_name)
        if skipped:
            logger.warning(
                "discord connector %s: %d server(s) skipped, channels not readable",
                self.account_id,
                skipped,
            )
        return out

    async def describe_channel(self, channel_id: str) -> ChannelOption | None:
        """One channel by id (``get_channel``): a text or announcement channel, a thread with its
        parent, or a direct message. Fills the type and parent caches (so a pasted thread routes
        inbound) and the directory. The server name comes from the guild-name cache."""
        channel = await self._rest.get_channel(channel_id)
        ctype = channel.get("type", 0)
        state = self._state
        state.channel_type_cache[channel_id] = ctype
        raw_parent = channel.get("parent_id")
        parent_id = str(raw_parent) if raw_parent and ctype in _THREAD_TYPES else None
        if parent_id:
            state.channel_parent_cache[channel_id] = parent_id
        name = channel.get("name") or None
        if ctype in _DM_TYPES:
            return ChannelOption(channel_id, None, None, "dm", None)
        group = state.guild_names.get(str(channel.get("guild_id", "")))
        await _upsert_channel_directory(self.account_id, channel_id, channel, ctype, group)
        kind = "thread" if ctype in _THREAD_TYPES else "channel"
        return ChannelOption(channel_id, name, group, kind, parent_id)

    @property
    def own_user_id(self) -> str | None:
        """The connector's own bot id (the gateway's READY), ``None`` before it is known."""
        return self._state.bot_user_id

    async def describe_user(self, user_id: str) -> PeerOption | None:
        """One user by id (``GET /users/{id}``); ``None`` on a 404, any other failure raises."""
        try:
            user = await self._rest.get_user(user_id)
        except DiscordRestError as exc:
            if exc.status == 404:
                return None
            raise
        username = user.get("username") or None
        return PeerOption(
            name=user.get("global_name") or username,
            username=username,
            is_bot=bool(user.get("bot")),
        )

    def is_alive(self) -> bool:
        return self._gw.is_alive() and not self._task.done()

    def sever_for_test(self) -> None:
        """OPTIONAL hook (DD-7, AC-1) — discovered via ``getattr(client,
        "sever_for_test", None)`` from the dual-gated sever route, the same
        optional-hook pattern ``history`` uses. Lives ONLY on the Discord
        client (not the Protocol, not the stub); a one-line delegate to
        ``GatewayConnection.sever_for_test`` — see its docstring for the
        abrupt-abort mechanics."""
        self._gw.sever_for_test()

    async def _resolve_channel_id(self, target: SendTarget) -> str:
        if isinstance(target, PeerTarget):
            channel = await self._rest.create_dm(target.peer_id)
            return channel["id"]
        # DD3: a thread is its own Discord channel; post and read there.
        return target.thread_id or target.channel_id

    async def send(self, target: SendTarget, content: str) -> SendResult:
        """Post ``content``; over 2,000 characters it goes as ordered parts (squawk 0463).

        ``platform_message_id`` is the first part's id. A failing part raises as it always
        did: no retry, and the parts already posted are not resent."""
        channel_id = await self._resolve_channel_id(target)
        first_id = ""
        for i, part in enumerate(split_message(content, _MAX_CONTENT)):
            message = await self._rest.create_message(channel_id, part)
            if i == 0:
                first_id = str(message.get("id", ""))
        return SendResult(platform_message_id=first_id, details={})

    async def send_visual(
        self, target: SendTarget, content: str, images: Sequence[OutboundImage]
    ) -> SendResult:
        """One multipart message: the text plus every image attached (M35 F3 DD6/DD11).

        A 4xx raises ``VisualUploadError`` (nothing was posted, the caller resends the text);
        a 5xx raises ``DiscordRestError`` and a transport failure ``DiscordTransportError``
        (the message may have gone, so neither is resent). A ``create_dm`` failure propagates.
        """
        if not images:
            raise ValueError("send_visual needs at least one image")
        channel_id = await self._resolve_channel_id(target)
        attachments = [
            {"id": i, "filename": img.filename, "description": img.title[:_DESCRIPTION_MAX]}
            for i, img in enumerate(images)
        ]
        # Over the 2,000 cap the images ride the FIRST part, so a 4xx refusal comes before any
        # text is posted and the caller's whole-text resend cannot double-post (squawk 0463).
        first, *rest = split_message(content, _MAX_CONTENT)
        try:
            message = await self._rest.create_message_with_files(
                channel_id, first, attachments, [(img.filename, img.data) for img in images]
            )
        except DiscordRestError as exc:
            status = exc.status
            if status is None or not 400 <= status < 500:
                raise
            # DEBUG: the shared helper in delivery.py logs the one fallback warning.
            logger.debug(
                "discord visual upload refused: images %s, status %s, channel %s",
                list(range(len(images))),
                status,
                channel_id,
            )
            # Status only: str(exc) carries up to 200 characters of the response body.
            reason = "429 (rate limited)" if status == 429 else str(status)
            err = VisualUploadError(f"discord upload -> {reason}")
            err.status = status  # type: ignore[attr-defined]
            raise err from None
        for part in rest:
            await self._rest.create_message(channel_id, part)
        return SendResult(
            platform_message_id=str(message.get("id", "")),
            details={"images_sent": len(images), "images_failed": 0},
        )

    async def send_visual_fallback(self, target: SendTarget, content: str) -> SendResult:
        """The text resend after a ``VisualUploadError``: one 429 retry, at most 10 s."""
        channel_id = await self._resolve_channel_id(target)
        first_id = ""
        for i, part in enumerate(split_message(content, _MAX_CONTENT)):
            message = await self._rest.create_message(channel_id, part, clamped=True)
            if i == 0:
                first_id = str(message.get("id", ""))
        return SendResult(platform_message_id=first_id, details={})

    async def history(self, target: SendTarget, limit: int) -> list[HistoryMessage]:
        channel_id = await self._resolve_channel_id(target)
        raw = await self._rest.get_channel_messages(channel_id, limit=limit)
        out = []
        for m in raw:
            author = m.get("author") or {}
            out.append(
                HistoryMessage(
                    peer_id=author.get("id", ""),
                    peer_name=author.get("global_name") or author.get("username") or "unknown",
                    content=m.get("content", ""),
                    ts=m.get("timestamp", ""),
                )
            )
        return out


class DiscordPlugin:
    """Type-keyed singleton — production ``ConnectorPlugin`` for Discord."""

    def __init__(
        self,
        *,
        gateway_url: str | None = None,
        rest_base_url: str = DEFAULT_BASE_URL,
        reidentify_delay: Any = None,
        rest_transport: Any = None,
    ) -> None:
        # Test seams (DD-8): a real Discord instance never sets these —
        # the gateway URL comes from Get Gateway Bot, the delay is
        # Discord's recommended 1-5s random jitter, and ``rest_transport``
        # (an ``httpx`` transport) is how a test mocks REST without a live
        # call — forwarded verbatim to every ``RestClient`` this plugin
        # builds.
        self._gateway_url_override = gateway_url
        self._rest_base_url = rest_base_url
        self._reidentify_delay = reidentify_delay
        self._rest_transport = rest_transport
        self._state: dict[str, _AccountState] = {}

    def _state_for(self, account_id: str) -> _AccountState:
        return self._state.setdefault(account_id, _AccountState())

    def _new_rest_client(self, token: str) -> RestClient:
        kwargs: dict[str, Any] = {}
        if self._rest_transport is not None:
            kwargs["transport"] = self._rest_transport
        return RestClient(token, base_url=self._rest_base_url, **kwargs)

    async def connect(
        self,
        account: Connector,
        encryptor: Encryptor,
        on_inbound: InboundCallback,
    ) -> DiscordClient:
        """See ``GatewayConnection``'s docstring for the close-code-policy
        timing rule this implements (AC-4's accepted one-cycle latency for
        a mid-session permanent close)."""
        state = self._state_for(account.id)
        state.failure = None  # lifecycle rule: cleared unconditionally at the top.
        token = account.secrets["token"]
        rest = self._new_rest_client(token)

        async def _default_url() -> str:
            return self._gateway_url_override or await rest.get_gateway_url()

        gw = GatewayConnection(
            token=token,
            state=state,
            default_url_provider=_default_url,
            reidentify_delay=self._reidentify_delay,
        )

        async def _on_dispatch(t: str, d: dict[str, Any]) -> None:
            if t != "MESSAGE_CREATE":
                return
            envelope = await _translate_message_create(state, rest, d, account.id)
            if envelope is not None:
                await on_inbound(envelope)

        ready_future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        # `bot_user_id`/`channel_type_cache` are captured directly inside
        # `GatewayConnection.run()`'s READY handling (synchronously, before
        # `ready_future` resolves) — NOT read back out of `ready_info`
        # here, which would race a MESSAGE_CREATE dispatched immediately
        # after READY (edge case). `ready_info` still carries the raw
        # payload for any future informational use.
        ready_info: dict[str, Any] = {}
        task = asyncio.create_task(gw.run(_on_dispatch, ready_future, ready_info))
        try:
            await ready_future
        except PermanentConnectorFailure as exc:
            state.failure = str(exc)
            with contextlib.suppress(Exception):
                await task
            await rest.aclose()
            raise
        except Exception:
            with contextlib.suppress(Exception):
                await task
            await rest.aclose()
            raise

        client = DiscordClient(gw, rest, task, account.id, state)
        state.client = client
        return client

    async def disconnect(self, client: "DiscordClient") -> None:
        """Idempotent — safe to call on an already-disconnected client."""
        await client._gw.close()
        if not client._task.done():
            client._task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await client._task
        with contextlib.suppress(Exception):
            await client._rest.aclose()
        state = self._state.get(client.account_id)
        if state is not None and state.client is client:
            state.client = None

    async def doctor(self, account: Connector, encryptor: Encryptor) -> DoctorReport:
        state = self._state_for(account.id)
        if state.failure is not None:
            return DoctorReport(
                status="failed", message=f"permanently failed: {state.failure}", details={}
            )
        token = account.secrets.get("token")
        if not token:
            return DoctorReport(status="failed", message="no bot token configured", details={})
        rest = self._new_rest_client(token)
        try:
            me = await rest.get_current_user()
        except ConnectorClientError as exc:
            return DoctorReport(status="failed", message=f"REST check failed: {exc}", details={})
        finally:
            await rest.aclose()
        gateway_alive = state.client is not None and state.client.is_alive()
        status = "ok" if gateway_alive else "degraded"
        message = "gateway connected" if gateway_alive else "REST reachable; gateway not connected"
        return DoctorReport(
            status=status,
            message=message,
            details={"bot_user": me.get("username"), "gateway_connected": gateway_alive},
        )
