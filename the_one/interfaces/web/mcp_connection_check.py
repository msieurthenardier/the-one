"""One run of the MCP connection check, and what it may still write (sortie 36, DD5).

Two checks can overlap: the user saves, and saves again. An answer about old settings must
not be recorded, and must not clear a newer sign-in. A :class:`ConnectionCheck` remembers the
row it connected with; each of its writes happens only while the stored row still has the same
type, configuration (without ``_cache``), operator secrets and sign-in number. The comparison
and the write share one transaction. The sign-in itself is not compared, because a renewal
changes it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from typing import Any

from the_one.db.models import MCPSource
from the_one.db.repositories import MCPSourceRepository
from the_one.mcp._era import record_result
from the_one.mcp.oauth.sign_ins import sign_in_number
from the_one.mcp.oauth.storage import without_sign_in

logger = logging.getLogger(__name__)

#: The answer of a check whose server was saved, signed out or deleted meanwhile. The server
#: page ignores it; the sentence is for any other caller (an agent's Tools tab shows it).
SUPERSEDED: dict[str, Any] = {
    "status": "superseded",
    "error": "This server was changed while it was being checked, so this result was not kept.",
}


class SupersededError(Exception):
    """The stored row is no longer the one this check connected with."""


class SignInReplacedError(Exception):
    """The refused sign-in is not the stored one any more: a newer one took its place."""


def _settings(source: MCPSource) -> tuple[Any, ...]:
    config = {k: v for k, v in (source.config or {}).items() if k != "_cache"}
    return source.type, config, without_sign_in(source.secrets or {})


class ConnectionCheck:
    """``source`` is the stored row; ``number`` its sign-in number, taken before the read.

    ``remember_protocol`` is False for an agent's own test, which leaves no protocol memory.
    """

    def __init__(
        self,
        repo: MCPSourceRepository,
        source: MCPSource,
        number: int,
        *,
        remember_protocol: bool = True,
    ) -> None:
        self.repo = repo
        self.source = source
        self.source_id = source.id
        self.sign_in_number = number
        self.remember_protocol = remember_protocol
        self._settings = _settings(source)
        # The token storage of the saved-tokens connection, once there is one.
        self.storage: Any = None

    @classmethod
    async def start(
        cls, repo: MCPSourceRepository, source_id: str, *, remember_protocol: bool = True
    ) -> ConnectionCheck:
        """Read the row. Raises ``KeyError`` for an unknown id."""
        number = sign_in_number(source_id)
        row = await repo.get(source_id)
        return cls(repo, row, number, remember_protocol=remember_protocol)

    def matches(self, row: MCPSource) -> bool:
        return (
            sign_in_number(self.source_id) == self.sign_in_number
            and _settings(row) == self._settings
        )

    async def ensure_current(self) -> None:
        """Raise :class:`SupersededError` unless the stored row still matches."""
        try:
            row = await self.repo.get(self.source_id)
        except KeyError:
            raise SupersededError from None
        if not self.matches(row):
            raise SupersededError

    async def record(self, fields: dict[str, Any], delete: Iterable[str] = ()) -> None:
        """Merge ``fields`` into ``_cache``, or raise :class:`SupersededError`."""
        try:
            written = await self.repo.merge_cache(
                self.source_id, fields, delete, expect=self.matches
            )
        except KeyError:
            raise SupersededError from None
        if not written:
            raise SupersededError

    async def clear_refused_sign_in(self) -> None:
        """Drop the stored sign-in the server refused.

        When the row holds another access token than the one this check used, somebody
        signed in or renewed meanwhile and that sign-in stays: :class:`SignInReplacedError`.
        """
        used_token = getattr(self.storage, "last_access_token", None)
        if not isinstance(used_token, str):
            used_token = self.source.secrets.get("access_token")

        def mutate(row: MCPSource) -> MCPSource:
            if not self.matches(row):
                raise SupersededError
            if row.secrets.get("access_token") not in (None, used_token):
                raise SignInReplacedError
            return row.model_copy(update={"secrets": without_sign_in(row.secrets)})

        try:
            await self.repo.update_in_txn(self.source_id, mutate)
        except KeyError:
            raise SupersededError from None


async def save_cache(
    repo: MCPSourceRepository,
    source_id: str,
    check: ConnectionCheck,
    fields: dict[str, Any],
    delete: Iterable[str] = (),
) -> bool:
    """Best-effort ``_cache`` write: a database failure is ``False``, never an error answer.

    Guarded by ``check``; :class:`SupersededError` passes through.
    """
    try:
        await check.record(fields, delete)
    except SupersededError:
        raise
    except Exception:
        logger.debug("could not store the connection result for %s", source_id, exc_info=True)
        return False
    return True


def _protocol_fallback_of(client: Any) -> str | None:
    """``"no_answer"`` only when the client reports exactly that (sortie 19, DD4).

    Fakes with no such attribute, and mocks that return a mock, give ``None``.
    """
    value = getattr(client, "negotiation_fallback", None)
    return value if isinstance(value, str) and value == "no_answer" else None


async def list_and_store(
    client: Any,
    source_id: str,
    repo: MCPSourceRepository,
    *,
    check: ConnectionCheck,
    write: bool,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """List the tools of a connected ``client``, store what it said, return the ``ok`` answer.

    Everything is read while the client is connected (its properties raise afterwards), and
    only a successful listing is stored. ``write=False`` stores nothing. ``extra`` adds
    ``_cache`` fields. The protocol revision is remembered only when ``check`` asks for it
    (an agent's own test does not) and only after the row took the answer, so an outdated
    check leaves no memory behind.
    """
    tools = [
        {"name": t.name, "description": t.description, "input_schema": t.input_schema}
        for t in await client.list_tools()
    ]
    capabilities = client.server_capabilities
    fallback = _protocol_fallback_of(client)
    if write:
        version = client.negotiated_protocol_version
        fields: dict[str, Any] = {
            "tools": tools,
            "capabilities": capabilities,
            "server_info": client.server_info,
            "instructions": client.instructions,
            "meta": client.meta,
            "protocol_version": version,
            "last_updated": time.time(),
            **(extra or {}),
        }
        if fallback is not None:
            fields["protocol_fallback"] = fallback
        delete = () if fallback is not None else ("protocol_fallback",)
        if await save_cache(repo, source_id, check, fields, delete) and check.remember_protocol:
            record_result(source_id, version, no_answer=fallback is not None)
    return {"status": "ok", "tools": tools, "capabilities": capabilities}
