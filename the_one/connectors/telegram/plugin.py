"""``TelegramPlugin`` — ``ConnectorPlugin``/``ConnectorClient`` Protocol
implementation, envelope translation, per-account long-poll state (DD-1/
DD-2, Mission 23 Flight 4)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from the_one.connectors import base
from the_one.connectors.base import OutboundImage
from the_one.connectors.telegram import _api as _api_mod
from the_one.connectors.telegram._api import (
    _MAX_RETRY_AFTER_SECONDS,
    _PHOTO_RETRY_AFTER_SECONDS,
    DEFAULT_BASE_URL,
    TelegramApiClient,
    TelegramApiError,
)
from the_one.connectors.telegram._render import render_telegram_html
from the_one.connectors.text_split import split_message, utf16_len
from the_one.db.models import Connector
from the_one.encryption import Encryptor

logger = logging.getLogger(__name__)

_POLL_TIMEOUT = 50  # DD-2: getUpdates(timeout=50, allowed_updates=["message"])
_LIVENESS_GRACE_SECONDS = 10.0  # is_alive() window: 2*POLL_TIMEOUT+GRACE
# M35 F3 DD10: the photos of one reply (and their per-photo fallback texts) get 45 s, well
# under the 110 s liveness window, because the send runs inside the poll task.
_PHOTO_BUDGET_SECONDS = 45.0
_CAPTION_MAX = 1024
_MAX_TEXT = 4096  # Telegram's cap on a message's text, in UTF-16 code units (squawk 0464)


def _caption(title: str) -> str:
    """A photo caption: the title cut to 1024 code points, an ellipsis when cut."""
    if len(title) <= _CAPTION_MAX:
        return title
    return title[: _CAPTION_MAX - 1] + "…"


@dataclass
class _AccountState:
    # offset: redelivery cursor (DD-2, AC-2) -- fresh state means offset=None.
    bot_id: str | None = None
    bot_username: str | None = None
    offset: int | None = None
    last_poll_at: float | None = None
    failure: str | None = None
    client: "TelegramClient | None" = None


def _is_reply_to_bot(msg: dict[str, Any], state: _AccountState) -> bool:
    """Sortie 24 DD4: a reply to one of our bot's messages. A forum topic's creation message
    is every topic message's ``reply_to_message``; it is not a real reply."""
    reply = msg.get("reply_to_message")
    if not isinstance(reply, dict) or state.bot_id is None:
        return False
    if reply.get("forum_topic_created") is not None:
        return False
    thread = msg.get("message_thread_id")
    if thread is not None and reply.get("message_id") == thread:
        return False
    reply_from = reply.get("from") or {}
    return reply_from.get("id") is not None and str(reply_from["id"]) == state.bot_id


def _mentions_bot(msg: dict[str, Any], state: _AccountState) -> bool:
    # DD-2: "mention" entity -> @botusername (ci); "text_mention" -> bot
    # user.id. Offsets are UTF-16 CODE UNITS, sliced via UTF-16LE re-encode.
    # Sortie 24 DD4: also a reply to the bot (checked first: a plain reply has no entities)
    # and a ``/command@botusername`` entity.
    if _is_reply_to_bot(msg, state):
        return True
    entities = msg.get("entities") or []
    if not entities:
        return False
    bot_username = (state.bot_username or "").lstrip("@").lower()
    text16 = (msg.get("text") or "").encode("utf-16-le")
    for ent in entities:
        etype = ent.get("type")
        if etype == "bot_command" and bot_username:
            start = ent.get("offset", 0) * 2
            end = start + ent.get("length", 0) * 2
            command = text16[start:end].decode("utf-16-le", errors="ignore").lower()
            if command.endswith(f"@{bot_username}"):
                return True
        elif etype == "text_mention":
            uid = (ent.get("user") or {}).get("id", "")
            if state.bot_id is not None and str(uid) == state.bot_id:
                return True
        elif etype == "mention" and bot_username:
            start = ent.get("offset", 0) * 2
            end = start + ent.get("length", 0) * 2
            mention = text16[start:end].decode("utf-16-le", errors="ignore")
            if mention.lstrip("@").lower() == bot_username:
                return True
    return False


async def _upsert_channel_directory(
    connector_id: str, chat_id: str, thread_id: str | None, title: str
) -> None:
    # DD-4 (cycle-2, quoted): "Channel entries are DELIBERATELY NOT admission-
    # gated ... naming visible channels grants zero new reach."
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    try:
        conn = await get_connection()
        await ConnectorDirectoryRepository(conn).upsert(
            connector_id=connector_id,
            kind="channel",
            platform_id=chat_id,
            thread_id=thread_id,
            display_name=title,
            username=None,
        )
    except Exception:
        logger.exception(
            "telegram plugin: channel-directory upsert failed for %s/%s", connector_id, chat_id
        )


async def _translate_message(
    state: _AccountState, msg: dict[str, Any], connector_id: str
) -> base.InboundEnvelope | None:
    """One Bot API ``message`` -> ``InboundEnvelope``, or ``None`` to drop."""
    text = msg.get("text")
    if not text:
        return None  # text-less (joins/stickers/media) -- no media handling
    frm = msg.get("from") or {}
    frm_id = str(frm.get("id", "")) if frm.get("id") is not None else ""
    if state.bot_id and frm_id == state.bot_id:
        return None  # our own message: loop-prevention drop (Sortie 24 DD1)
    # A foreign bot is translated (``is_bot``), not dropped; ``dispatch_inbound`` admits it.

    chat = msg.get("chat") or {}
    chat_id = str(chat.get("id", ""))
    is_dm = chat.get("type") == "private"
    raw_thread = msg.get("message_thread_id")
    thread_id = str(raw_thread) if raw_thread is not None else None
    if not is_dm and chat.get("title"):
        await _upsert_channel_directory(connector_id, chat_id, thread_id, chat["title"])

    first, last = frm.get("first_name") or "", frm.get("last_name") or ""
    peer_name = f"{first} {last}".strip() or frm.get("username") or frm_id or "unknown"
    return base.InboundEnvelope(
        platform="telegram",
        connector_id=connector_id,
        channel_id=chat_id,
        thread_id=thread_id,
        peer_id=frm_id,
        peer_name=peer_name,
        text=text,
        is_dm=is_dm,
        mentions_bot=_mentions_bot(msg, state),
        peer_username=frm.get("username"),
        is_bot=bool(frm.get("is_bot")),
    )


@dataclass
class TelegramClient:
    """Structurally satisfies ``ConnectorClient``. NO ``history`` method
    (the Bot API has no history endpoint) -- covered free by ``fetch_
    channel_history``'s existing ``getattr(client, "history", None)``."""

    _task: asyncio.Task
    _api: TelegramApiClient
    account_id: str
    _state: _AccountState

    def is_alive(self) -> bool:  # DD-2: task alive AND last poll within window
        if self._task.done():
            return False
        last = self._state.last_poll_at
        window = 2 * _POLL_TIMEOUT + _LIVENESS_GRACE_SECONDS
        return last is None or time.monotonic() - last <= window

    async def send(self, target: base.SendTarget, content: str) -> base.SendResult:
        return await self._send_text(target, content, max_retry_after=_MAX_RETRY_AFTER_SECONDS)

    async def describe_channel(self, chat_id: str) -> base.ChannelOption | None:
        """``getChat`` for one id (Sortie 23 DD13): ``kind="dm"`` for a private chat, else a
        channel named by the chat title (no server group). A non-private chat is upserted into
        the directory. There is no ``list_channels``: the Bot API cannot list a bot's chats."""
        chat = await self._api.get_chat(chat_id)
        if (chat or {}).get("type") == "private":
            return base.ChannelOption(chat_id, None, None, "dm", None)
        title = (chat or {}).get("title") or None
        if title:
            await _upsert_channel_directory(self.account_id, chat_id, None, title)
        return base.ChannelOption(chat_id, title, None, "channel", None)

    async def send_visual_fallback(self, target: base.SendTarget, content: str) -> base.SendResult:
        """The text resend after a failed image: the ``send`` path, 429 wait clamped to 10 s."""
        return await self._send_text(target, content, max_retry_after=_PHOTO_RETRY_AFTER_SECONDS)

    @staticmethod
    def _chat_and_thread(target: base.SendTarget) -> tuple[str, str | None]:
        if isinstance(target, base.PeerTarget):
            return target.peer_id, None
        return target.channel_id, target.thread_id

    async def send_visual(
        self, target: base.SendTarget, content: str, images: Sequence[OutboundImage]
    ) -> base.SendResult:
        """The text (exactly as ``send``), then one captioned ``sendPhoto`` per image.

        The photos and their per-photo fallback texts share a 45 s budget (``_PHOTO_BUDGET_
        SECONDS``) that sits under the 110 s liveness window, because the whole send runs
        inside the poll task. A text failure propagates before any photo. After that nothing
        raises: a photo refused with a 4xx sends that image's source as text straight after
        it; a 5xx, a transport error or a budget timeout may have posted it, so it is skipped;
        images the budget never reached go out as one text. (M35 F3 DD7/DD10.)
        """
        if not images:
            raise ValueError("send_visual needs at least one image")
        text_result = await self.send(target, content)
        chat_id, thread_id = self._chat_and_thread(target)
        deadline = _api_mod.monotonic() + _PHOTO_BUDGET_SECONDS
        sent = 0
        failed = 0
        pending: list[int] = []
        budget_hit = False
        for idx, image in enumerate(images):
            if budget_hit or deadline - _api_mod.monotonic() <= 0:
                pending.append(idx)
                continue
            try:
                await self._api.send_photo(
                    chat_id=chat_id,
                    photo=image.data,
                    filename=image.filename,
                    caption=_caption(image.title),
                    message_thread_id=thread_id,
                    deadline=deadline,
                )
                sent += 1
            except TimeoutError:
                failed += 1
                budget_hit = True
                self._log_skip([idx], "budget", chat_id)
            except base.ConnectorClientError as exc:
                failed += 1
                status = getattr(exc, "status", None)
                if status is None or not 400 <= status < 500:
                    self._log_skip([idx], status if status is not None else "transport", chat_id)
                    continue
                self._log_skip([idx], status, chat_id, action="falling back to text")
                remaining = deadline - _api_mod.monotonic()
                if remaining <= 0:
                    pending.append(idx)
                    continue
                try:
                    await asyncio.wait_for(
                        self.send_visual_fallback(target, image.fallback), remaining
                    )
                except TimeoutError:
                    budget_hit = True
                    self._log_skip([idx], "budget", chat_id, action="text resend timed out")
                except base.ConnectorClientError as fb_exc:
                    self._log_skip(
                        [idx],
                        getattr(fb_exc, "status", None) or "transport",
                        chat_id,
                        action="text resend failed",
                    )
        if pending:
            failed += len(pending)
            self._log_skip(pending, "budget", chat_id, action="falling back to text")
            joined = "\n\n".join(images[i].fallback for i in pending)
            try:
                await self.send_visual_fallback(target, joined)
            except base.ConnectorClientError as exc:
                self._log_skip(
                    pending,
                    getattr(exc, "status", None) or "transport",
                    chat_id,
                    action="text resend failed",
                )
        return base.SendResult(
            platform_message_id=text_result.platform_message_id,
            details={"images_sent": sent, "images_failed": failed},
        )

    @staticmethod
    def _log_skip(
        indices: list[int], why: object, chat_id: str, *, action: str = "skipped"
    ) -> None:
        # Never the image bytes, title, caption or fallback text.
        logger.warning(
            "telegram visual: images %s %s (%s) in chat %s", indices, action, why, chat_id
        )

    async def _send_text(
        self, target: base.SendTarget, content: str, *, max_retry_after: float
    ) -> base.SendResult:
        # DD-2: PeerTarget -> chat_id=peer_id (Telegram DM chat id IS the
        # user id, no Create-DM step); ChannelTarget -> chat_id+thread.
        # HAT step 8 (Mission 23 Flight 4): formatted rendering, with a
        # structural no-raise guarantee and a mechanical plain-text
        # fallback -- see the_one/connectors/README.md's Telegram section.
        if isinstance(target, base.PeerTarget):
            chat_id, thread_id = target.peer_id, None
        else:
            chat_id, thread_id = target.channel_id, target.thread_id

        # Squawk 0464: split the SOURCE text at Telegram's cap (UTF-16 units) before
        # rendering; each part then takes the render -> HTML -> one plain retry path alone.
        # The first part's id is returned; a failing part raises, earlier parts are not resent.
        first, *rest = split_message(content, _MAX_TEXT, utf16_len)  # always at least one part
        result = await self._send_part(chat_id, thread_id, first, max_retry_after)
        for part in rest:
            await self._send_part(chat_id, thread_id, part, max_retry_after)
        return result

    async def _send_part(
        self, chat_id: str, thread_id: str | None, content: str, max_retry_after: float
    ) -> base.SendResult:
        rendered: str | None = None
        try:
            rendered = render_telegram_html(content)
        except Exception:
            # Review HIGH: converter failure must never surface as a send
            # failure -- degrade to the original text, no parse_mode, at
            # all. Code-level defense, not just a test target.
            logger.warning("telegram send: markdown->HTML conversion failed for chat %s", chat_id)

        if rendered is not None:
            try:
                result = await self._api.send_message(
                    chat_id=chat_id,
                    text=rendered,
                    message_thread_id=thread_id,
                    parse_mode="HTML",
                    max_retry_after=max_retry_after,
                )
                return base.SendResult(platform_message_id=str(result.get("message_id", "")))
            except TelegramApiError as exc:
                # Review MEDIUM: ANY TelegramApiError (4xx/5xx/ok:false) on
                # a parse_mode attempt is treated as a formatting problem
                # -- never string-match the error text -- and also heals
                # HTML-inflation past the 4096-char limit. One bounded
                # plain-text retry; if that also fails it raises normally
                # (no double-delivery: at most two attempts total, and
                # `_api`'s own one-shot-429 retry stays self-contained
                # inside each of those two attempts).
                logger.warning(
                    "telegram send: formatted send rejected for chat %s (%s); "
                    "retrying once as plain text (before=%d bytes, after=%d bytes)",
                    chat_id,
                    exc,
                    len(content.encode("utf-8")),
                    len(rendered.encode("utf-8")),
                )

        result = await self._api.send_message(
            chat_id=chat_id,
            text=content,
            message_thread_id=thread_id,
            max_retry_after=max_retry_after,
        )
        return base.SendResult(platform_message_id=str(result.get("message_id", "")))


class TelegramPlugin:
    """Type-keyed singleton -- production ``ConnectorPlugin`` for Telegram."""

    def __init__(self, *, base_url: str = DEFAULT_BASE_URL, api_transport: Any = None) -> None:
        self._base_url = base_url
        self._api_transport = api_transport  # test seam: a real instance never sets this
        self._state: dict[str, _AccountState] = {}

    def _state_for(self, account_id: str) -> _AccountState:
        return self._state.setdefault(account_id, _AccountState())

    def _new_api_client(self, token: str) -> TelegramApiClient:
        kwargs = {"transport": self._api_transport} if self._api_transport is not None else {}
        return TelegramApiClient(token, base_url=self._base_url, **kwargs)

    async def connect(
        self,
        account: Connector,
        encryptor: Encryptor,
        on_inbound: base.InboundCallback,
    ) -> TelegramClient:
        # getMe + first getUpdates in a background task, awaited via
        # ready_future: 401/404/409 raises PermanentConnectorFailure.
        state = self._state_for(account.id)
        state.failure = None  # lifecycle rule: cleared unconditionally at the top.
        state.offset = None
        api = self._new_api_client(account.secrets["token"])
        connector_id = account.id
        ready_future: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        async def _run() -> None:  # closure: avoids a 5-param helper signature
            try:
                me = await api.get_me()
                state.bot_id = str(me.get("id", ""))
                state.bot_username = me.get("username")
                while True:
                    updates = await api.get_updates(offset=state.offset, timeout=_POLL_TIMEOUT)
                    state.last_poll_at = time.monotonic()
                    if not ready_future.done():
                        ready_future.set_result(None)
                    last_update_id: int | None = None
                    for update in updates:
                        last_update_id = update["update_id"]
                        msg = update.get("message")
                        if msg is None:
                            continue  # allowed_updates=["message"] excludes the rest
                        envelope = await _translate_message(state, msg, connector_id)
                        if envelope is not None:
                            await on_inbound(envelope)
                    if last_update_id is not None:
                        state.offset = last_update_id + 1  # after dispatch only (AC-2)
            except asyncio.CancelledError:
                raise
            except BaseException as exc:  # must resolve ready_future on every exit
                if not ready_future.done():
                    ready_future.set_exception(exc)
                if isinstance(exc, base.PermanentConnectorFailure):
                    raise

        task = asyncio.create_task(_run())
        try:
            await ready_future
        except Exception as exc:
            if isinstance(exc, base.PermanentConnectorFailure):
                state.failure = str(exc)
            with contextlib.suppress(Exception):
                await task
            await api.aclose()
            raise

        client = TelegramClient(task, api, account.id, state)
        state.client = client
        return client

    async def disconnect(self, client: "TelegramClient") -> None:
        """Idempotent -- safe on an already-disconnected client."""
        if not client._task.done():
            client._task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await client._task
        with contextlib.suppress(Exception):
            await client._api.aclose()
        state = self._state.get(client.account_id)
        if state is not None and state.client is client:
            state.client = None

    async def doctor(self, account: Connector, encryptor: Encryptor) -> base.DoctorReport:
        state = self._state_for(account.id)
        if state.failure is not None:
            msg = f"permanently failed: {state.failure}"
            return base.DoctorReport(status="failed", message=msg)
        token = account.secrets.get("token")
        if not token:
            return base.DoctorReport(status="failed", message="no bot token configured")
        api = self._new_api_client(token)
        try:
            me = await api.get_me()
        except base.ConnectorClientError as exc:
            return base.DoctorReport(status="failed", message=f"API check failed: {exc}")
        finally:
            await api.aclose()
        poll_alive = state.client is not None and state.client.is_alive()
        return base.DoctorReport(
            status="ok" if poll_alive else "degraded",
            message="poll loop connected" if poll_alive else "API reachable; poll not connected",
            details={"bot_username": me.get("username"), "poll_connected": poll_alive},
        )
