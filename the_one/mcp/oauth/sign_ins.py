"""Which sign-ins may still store something (sortie 36, DD7).

Every MCP server has a **sign-in number**, held in memory. Sign out and a changed type or
address raise it. A token storage and a connection check remember the number they started
with; when it has moved on, their late writes are refused, so a sign-in or a renewal that
was still running can neither undo a save nor sign the user back in.

In memory is enough: one process owns the database, and a sign-in does not outlive it. A
number is never dropped, so an old storage can never match again.

Ordering: the number is raised inside the write transaction, after the row was written
(:func:`raise_number` from ``update_in_txn``'s ``on_commit``), and a reader takes the number
**before** it reads the row. A reader that got the old row therefore always holds the old
number.
"""

from __future__ import annotations

from typing import Any

from the_one.mcp.oauth import _state
from the_one.mcp.oauth.errors import SignInSuperseded

_NUMBERS: dict[str, int] = {}


def sign_in_number(source_id: str) -> int:
    """The server's current sign-in number (0 until the first sign-out or address change)."""
    return _NUMBERS.get(source_id, 0)


def raise_number(source_id: str) -> None:
    """Refuse every later write of the sign-ins and renewals running now."""
    _NUMBERS[source_id] = sign_in_number(source_id) + 1


def end_pending(source_id: str) -> None:
    """Fail the sign-ins still waiting for the user, so none is reported as signed in."""
    _state.fail_for_source(source_id, SignInSuperseded)


def address_of(source: Any) -> tuple[str, Any]:
    """What a sign-in is made for: the server's type and its whole URL."""
    return source.type, (source.config or {}).get("url")
