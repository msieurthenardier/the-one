"""TokenStorage Protocol implementation backed by MCPSourceRepository.

Persists OAuth tokens and DCR client_info into the managed keys of an
``MCPSource.secrets`` dict (``OAUTH_MANAGED_SECRET_KEYS``):

  - ``access_token``, ``token_type``, ``refresh_token``, ``scope``
  - ``token_expires_at``: float (Unix epoch seconds at issuance + expires_in)
  - ``bound_issuer``, ``bound_client_id``: who issued the tokens, and to which client.
    mcp 2.4 renews a sign-in only when both are stored (sortie 36).
  - ``dcr_credentials``: dict (full ``OAuthClientInformationFull`` JSON)

The SDK's ``OAuthToken.expires_in`` is a relative duration (seconds at
issuance, NOT a Unix epoch). The storage layer translates between the
SDK's relative form and our persisted absolute form via ``time.time()``
on read/write.

Race contract: parallel ``set_tokens`` calls for the same sign-in are last-writer-wins.
A write for a sign-in that is no longer the server's is **refused** (sortie 36, DD7): the
storage belongs to the type and URL it was built for and to one sign-in number
(``sign_ins``). When the row was moved to another address or signed out since, it reads
nothing, and a write raises :class:`SignInSuperseded` and leaves the row as it is. The
comparison and the write share one transaction, so a save cannot be undone either.
"""

from __future__ import annotations

import time
from typing import Any

from mcp.client.auth import TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from the_one.db.models import MCPSource
from the_one.db.repositories import MCPSourceRepository
from the_one.mcp.oauth.errors import SignInSuperseded
from the_one.mcp.oauth.sign_ins import address_of, sign_in_number

# The keys one ``set_tokens`` call owns: it replaces them all.
_TOKEN_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "refresh_token",
        "token_expires_at",
        "token_type",
        "scope",
        "bound_issuer",
        "bound_client_id",
    }
)

# F6.5 L4 (HAT fix): canonical set of secret keys managed exclusively by
# MCPSourceTokenStorage. Used by:
#   - api.py to strip-and-preserve these on PUT (operator-facing API
#     never sees / cannot overwrite token state)
#   - transports/streamable_http.py to FILTER these out of the merged
#     HTTP-headers dict (they're not headers — token_expires_at is a
#     float, dcr_credentials is a dict, etc., and httpx rejects non-
#     string header values with TypeError)
#   - editor UI to avoid showing OAuth-managed values as operator-
#     editable Custom Headers rows
#   - mcp/service.py to drop the sign-in when the server's address changes
# Keep this constant in sync with every key this module's set_tokens /
# set_client_info methods write to secrets.
OAUTH_MANAGED_SECRET_KEYS: frozenset[str] = _TOKEN_KEYS | {"dcr_credentials"}


def without_sign_in(secrets: dict[str, Any]) -> dict[str, Any]:
    """``secrets`` without the sign-in: only what the operator entered."""
    return {k: v for k, v in secrets.items() if k not in OAUTH_MANAGED_SECRET_KEYS}


class MCPSourceTokenStorage(TokenStorage):
    """TokenStorage Protocol impl backed by MCPSourceRepository.

    Reads and writes the managed secrets keys of the row ``source`` was read from, for as
    long as that row keeps ``source``'s address and sign-in number (module docstring).
    Construction does no I/O.

    ``sign_in_number`` is the number the caller took before it read ``source``; without it
    the current number is used.

    The managed keys are protected from operator overwrite by the strip+preserve logic in
    ``the_one/mcp/service.py`` — only this storage layer (and direct DB writes, which are
    unsupported) writes them.
    """

    def __init__(
        self, repo: MCPSourceRepository, source: MCPSource, *, number: int | None = None
    ) -> None:
        self._repo = repo
        self._source_id = source.id
        self._address = address_of(source)
        self._number = sign_in_number(source.id) if number is None else number
        # Sortie 22: True once a ``set_tokens`` write has completed on THIS instance
        # (set after the write returns, so a failed write does not count). The chat
        # sign-in flow reads it to tell "tokens saved" from "request ended".
        self.tokens_saved = False
        # The access token this instance last read or stored: what its connection used.
        self.last_access_token: str | None = None

    def _is_mine(self, row: MCPSource) -> bool:
        return address_of(row) == self._address and sign_in_number(self._source_id) == self._number

    async def _write(self, change: Any) -> None:
        """Apply ``change(secrets)`` to the stored secrets, or refuse."""

        def mutate(row: MCPSource) -> MCPSource:
            if not self._is_mine(row):
                raise SignInSuperseded()
            return row.model_copy(update={"secrets": change(dict(row.secrets))})

        try:
            await self._repo.update_in_txn(self._source_id, mutate)
        except KeyError:  # deleted meanwhile
            raise SignInSuperseded() from None

    async def get_tokens(self) -> OAuthToken | None:
        """Load the persisted token, translating ``expires_at`` → ``expires_in``.

        Returns None if no ``access_token`` is stored, or the row is no longer this
        storage's. Partial state (e.g. ``access_token`` without ``refresh_token``)
        returns a valid ``OAuthToken`` with ``refresh_token=None``. Malformed
        ``token_expires_at`` (string, etc.) is treated as "no expiry
        info" — ``expires_in=None`` — rather than crashing.
        """
        source = await self._repo.get(self._source_id)
        access = source.secrets.get("access_token")
        if not access or not self._is_mine(source):
            return None
        self.last_access_token = access
        expires_at = source.secrets.get("token_expires_at")
        expires_in: int | None = None
        if isinstance(expires_at, (int, float)):
            expires_in = max(0, int(expires_at - time.time()))
        return OAuthToken(
            access_token=access,
            token_type=source.secrets.get("token_type", "Bearer"),
            expires_in=expires_in,
            refresh_token=source.secrets.get("refresh_token"),
            scope=source.secrets.get("scope"),
            bound_issuer=source.secrets.get("bound_issuer"),
            bound_client_id=source.secrets.get("bound_client_id"),
        )

    async def set_tokens(self, tokens: OAuthToken) -> None:
        """Replace the whole stored token set with ``tokens``.

        A field ``tokens`` lacks is removed, the refresh token included: the SDK carries
        an unchanged refresh token forward itself, and keeping ours would pair an old
        token with a new issuer. ``expires_in`` (relative seconds at issuance) is stored
        as ``token_expires_at`` (absolute Unix epoch).

        Raises :class:`SignInSuperseded` when the row is no longer this storage's.
        """
        new: dict[str, Any] = {
            "access_token": tokens.access_token,
            "token_type": tokens.token_type,
            "refresh_token": tokens.refresh_token,
            "scope": tokens.scope,
            "bound_issuer": tokens.bound_issuer,
            "bound_client_id": tokens.bound_client_id,
        }
        if tokens.expires_in is not None:
            new["token_expires_at"] = time.time() + tokens.expires_in

        def change(secrets: dict[str, Any]) -> dict[str, Any]:
            kept = {k: v for k, v in secrets.items() if k not in _TOKEN_KEYS}
            return {**kept, **{k: v for k, v in new.items() if v is not None}}

        await self._write(change)
        self.last_access_token = tokens.access_token
        self.tokens_saved = True

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        """Load the persisted DCR client_info, if any (and the row is still ours).

        Stored under ``secrets["dcr_credentials"]`` as a JSON dict
        (the OAuthClientInformationFull payload).
        """
        source = await self._repo.get(self._source_id)
        creds = source.secrets.get("dcr_credentials")
        if not isinstance(creds, dict) or not creds or not self._is_mine(source):
            return None
        try:
            return OAuthClientInformationFull.model_validate(dict(creds))
        except Exception:
            # Corrupt persisted credentials — return None so the next
            # auth flow re-registers from scratch. Logging is the L4
            # connect path's responsibility (it knows the source_id).
            return None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        """Persist DCR client_info under ``secrets["dcr_credentials"]``.

        Raises :class:`SignInSuperseded` when the row is no longer this storage's.
        """
        payload = client_info.model_dump(mode="json", exclude_none=False)
        await self._write(lambda secrets: {**secrets, "dcr_credentials": payload})
