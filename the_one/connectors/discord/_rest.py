"""Discord REST v10 client — per-bucket + global rate limiting (DD-3).

One ``httpx.AsyncClient`` per client instance. No request queuing beyond
per-bucket serialization — a personal bot's volume doesn't need it.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx

from the_one.connectors.base import ConnectorClientError

DEFAULT_BASE_URL = "https://discord.com/api/v10"
_MAX_RETRIES = 3


_CLAMPED_MAX_RETRIES = 1  # per-call policy (M35 F3 DD10): one retry ...
_CLAMPED_MAX_RETRY_AFTER = 10.0  # ... and never a wait over 10 s


class DiscordRestError(ConnectorClientError):
    """Raised on a non-2xx REST response after retries are exhausted.

    ``status`` is the HTTP status of the response it was built from.
    """

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class DiscordTransportError(ConnectorClientError):
    """A request failed below HTTP (connect error, timeout, ...). The request may have
    reached Discord, so a send is never repeated. Deliberately NOT a ``DiscordRestError``."""


class _RateLimiter:
    """Per-bucket serialization (keyed by ``X-RateLimit-Bucket``, learned
    from the first response on a route) plus a global gate (429 with
    ``global: true`` blocks every bucket, not just the offending one)."""

    def __init__(self) -> None:
        self._route_bucket: dict[str, str] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._remaining: dict[str, int] = {}
        self._reset_at: dict[str, float] = {}
        self._global_reset_at: float = 0.0

    def lock_for(self, route_key: str) -> asyncio.Lock:
        bucket = self._route_bucket.get(route_key, route_key)
        return self._locks.setdefault(bucket, asyncio.Lock())

    async def wait_turn(self, route_key: str) -> None:
        now = time.monotonic()
        if now < self._global_reset_at:
            await asyncio.sleep(self._global_reset_at - now)
        bucket = self._route_bucket.get(route_key, route_key)
        if self._remaining.get(bucket) == 0:
            reset_at = self._reset_at.get(bucket)
            if reset_at is not None:
                wait = reset_at - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)

    def record(self, route_key: str, headers: httpx.Headers) -> None:
        bucket = headers.get("X-RateLimit-Bucket")
        if bucket:
            self._route_bucket[route_key] = bucket
        key = bucket or route_key
        remaining = headers.get("X-RateLimit-Remaining")
        if remaining is not None:
            self._remaining[key] = int(float(remaining))
        reset_after = headers.get("X-RateLimit-Reset-After")
        if reset_after is not None:
            self._reset_at[key] = time.monotonic() + float(reset_after)

    def record_global(self, retry_after: float) -> None:
        self._global_reset_at = time.monotonic() + retry_after


class RestClient:
    """Bot-only REST client against Discord API v10 (``base_url``
    injectable for tests — a mocked ``httpx`` transport, no live REST)."""

    def __init__(
        self, token: str, *, base_url: str = DEFAULT_BASE_URL, **client_kwargs: Any
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bot {token}"},
            timeout=15.0,
            **client_kwargs,
        )
        self._limiter = _RateLimiter()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Any = None,
        files: Any = None,
        max_retries: int = _MAX_RETRIES,
        max_retry_after: float | None = None,
    ) -> Any:
        """``files`` sends a multipart body (a list of httpx ``files`` tuples, no ``json``).
        ``max_retries`` / ``max_retry_after`` are the per-call 429 policy: the defaults are
        today's (three retries, unclamped); a visual send passes one and 10 s."""
        route_key = f"{method}:{path.split('?')[0]}"
        async with self._limiter.lock_for(route_key):
            for attempt in range(max_retries + 1):
                await self._limiter.wait_turn(route_key)
                try:
                    resp = await self._client.request(
                        method, path, json=json, params=params, files=files
                    )
                except httpx.HTTPError as exc:
                    raise DiscordTransportError(
                        f"{method} {path} failed: {type(exc).__name__}"
                    ) from None
                self._limiter.record(route_key, resp.headers)
                if resp.status_code == 429:
                    body = resp.json() if resp.content else {}
                    retry_after = float(body.get("retry_after", 1.0))
                    if body.get("global"):
                        self._limiter.record_global(retry_after)
                    if attempt >= max_retries:
                        raise DiscordRestError(
                            f"rate limited on {method} {path} after {attempt} retries",
                            status=429,
                        )
                    if max_retry_after is not None:
                        retry_after = min(retry_after, max_retry_after)
                    await asyncio.sleep(retry_after)
                    continue
                if resp.status_code >= 400:
                    raise DiscordRestError(
                        f"{method} {path} -> {resp.status_code}: {resp.text[:200]}",
                        status=resp.status_code,
                    )
                if resp.status_code == 204 or not resp.content:
                    return None
                return resp.json()
            raise DiscordRestError(f"{method} {path}: exhausted retries")  # pragma: no cover

    # ── endpoints (DD-3: ~10, a text bot needs) ─────────────────────────
    async def get_gateway_url(self) -> str:
        data = await self._request("GET", "/gateway/bot")
        return data["url"]

    async def get_current_user(self) -> dict[str, Any]:
        return await self._request("GET", "/users/@me")

    async def create_message(
        self, channel_id: str, content: str, *, clamped: bool = False
    ) -> dict[str, Any]:
        """``clamped=True`` is the visual fallback's policy: one 429 retry, at most 10 s."""
        policy: dict[str, Any] = (
            {"max_retries": _CLAMPED_MAX_RETRIES, "max_retry_after": _CLAMPED_MAX_RETRY_AFTER}
            if clamped
            else {}
        )
        return await self._request(
            "POST", f"/channels/{channel_id}/messages", json={"content": content}, **policy
        )

    async def create_message_with_files(
        self, channel_id: str, content: str, attachments: list[dict[str, Any]], files: list[Any]
    ) -> dict[str, Any]:
        """One multipart message: a ``payload_json`` part (content and the attachment
        descriptors) plus one ``files[i]`` part per ``(filename, bytes)`` in ``files``.
        One 429 retry, at most 10 s (M35 F3 DD10/DD11)."""
        payload = json.dumps({"content": content, "attachments": attachments})
        parts: list[Any] = [("payload_json", (None, payload, "application/json"))]
        for i, (filename, data) in enumerate(files):
            parts.append((f"files[{i}]", (filename, data, "image/png")))
        return await self._request(
            "POST",
            f"/channels/{channel_id}/messages",
            files=parts,
            max_retries=_CLAMPED_MAX_RETRIES,
            max_retry_after=_CLAMPED_MAX_RETRY_AFTER,
        )

    async def create_dm(self, user_id: str) -> dict[str, Any]:
        return await self._request("POST", "/users/@me/channels", json={"recipient_id": user_id})

    async def get_user(self, user_id: str) -> dict[str, Any]:
        """One user by id. No 429 retry: the caller's lookup budget is a few seconds."""
        return await self._request("GET", f"/users/{user_id}", max_retries=0)

    async def get_channel(self, channel_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/channels/{channel_id}")

    async def get_channel_messages(
        self, channel_id: str, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        return await self._request(
            "GET", f"/channels/{channel_id}/messages", params={"limit": limit}
        )

    async def trigger_typing(self, channel_id: str) -> None:
        await self._request("POST", f"/channels/{channel_id}/typing")

    async def list_guilds(self) -> list[dict[str, Any]]:
        """The servers the bot is in (a bot token needs no OAuth scope for this)."""
        return await self._request("GET", "/users/@me/guilds")

    async def get_guild_channels(self, guild_id: str) -> list[dict[str, Any]]:
        return await self._request("GET", f"/guilds/{guild_id}/channels")
