"""Connector entry repository (Sortie 23, schema v58).

A connector keeps two lists of entries, paired **peers** (``connector_peers``) and
**channels** (``connector_channels``). Each entry is switched on for at most one agent
(``agent_name``; ``NULL`` means nobody answers it). Display names come from
``connector_directory``. Every write runs inside one ``write_transaction`` so its checks and
writes are atomic against every other writer (DD11); no network call ever runs inside it.

Foreign keys do the delete/rename bookkeeping: deleting an agent clears ``agent_name``
(``ON DELETE SET NULL``), renaming it carries the rows (``ON UPDATE CASCADE``), deleting a
connector deletes its rows (``ON DELETE CASCADE``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import aiosqlite

from the_one.db._write_lock import write_transaction
from the_one.db.models import now_iso
from the_one.naming import is_reserved_agent_name

if TYPE_CHECKING:
    from the_one.connectors.base import ChannelOption

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PeerEntry:
    peer_id: str
    agent_name: str | None
    is_bot: bool = False


@dataclass(frozen=True)
class ChannelEntry:
    channel_id: str
    agent_name: str | None
    always_listen: bool


class PairOutcome:
    """What :meth:`ConnectorEntryRepository.pair_peer` did."""

    PAIRED = "paired"  # a new row, owned by the code's agent or by nobody
    CLAIMED = "claimed"  # an existing unowned row gained an owner
    UNCHANGED = "unchanged"  # an existing row kept its owner


class EntryChangeError(Exception):
    """A refused entry write: ``status`` (404/409/422), ``loc`` and a message."""

    def __init__(self, status: int, loc: list[str], msg: str) -> None:
        super().__init__(msg)
        self.status = status
        self.loc = loc
        self.msg = msg


@dataclass
class AgentChangeResult:
    """What an agent connectors write did; ``skipped`` are switch-offs that were no-ops."""

    skipped: list[dict] = field(default_factory=list)


async def agent_names_in_use(conn: aiosqlite.Connection) -> set[str]:
    """Every agent name that owns at least one peer or channel row (DD9)."""
    async with conn.execute(
        "SELECT agent_name FROM connector_peers WHERE agent_name IS NOT NULL "
        "UNION SELECT agent_name FROM connector_channels WHERE agent_name IS NOT NULL"
    ) as cur:
        return {row[0] for row in await cur.fetchall()}


async def _agent_exists(conn: aiosqlite.Connection, name: str) -> bool:
    if is_reserved_agent_name(name):
        return False
    async with conn.execute("SELECT 1 FROM agents WHERE name = ?", (name,)) as cur:
        return await cur.fetchone() is not None


class ConnectorEntryRepository:
    """Reads and writes ``connector_peers`` and ``connector_channels``."""

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self.conn = conn

    # -- reads ------------------------------------------------------------------------

    async def peer(self, connector_id: str, peer_id: str) -> PeerEntry | None:
        async with self.conn.execute(
            "SELECT peer_id, agent_name, is_bot FROM connector_peers "
            "WHERE connector_id = ? AND peer_id = ?",
            (connector_id, peer_id),
        ) as cur:
            row = await cur.fetchone()
        return PeerEntry(row[0], row[1], bool(row[2])) if row else None

    async def mark_bot(self, connector_id: str, peer_id: str) -> bool:
        """Sortie 24 DD2: a row that turns out to be a bot (a v58 carry-over) is marked.
        Idempotent (``AND is_bot = 0``); True when a row changed."""
        async with write_transaction(self.conn):
            cur = await self.conn.execute(
                "UPDATE connector_peers SET is_bot = 1 "
                "WHERE connector_id = ? AND peer_id = ? AND is_bot = 0",
                (connector_id, peer_id),
            )
        return bool(cur.rowcount)

    async def peer_owner(self, connector_id: str, peer_id: str) -> str | None:
        entry = await self.peer(connector_id, peer_id)
        return entry.agent_name if entry else None

    async def _channel_row(self, connector_id: str, channel_id: str) -> ChannelEntry | None:
        async with self.conn.execute(
            "SELECT channel_id, agent_name, always_listen FROM connector_channels "
            "WHERE connector_id = ? AND channel_id = ?",
            (connector_id, channel_id),
        ) as cur:
            row = await cur.fetchone()
        return ChannelEntry(row[0], row[1], bool(row[2])) if row else None

    async def channel(self, connector_id: str, channel_id: str) -> ChannelEntry | None:
        """The row for ``channel_id``; a thread (no row of its own) resolves to its parent
        channel's row through the directory's ``parent_id`` (DD3)."""
        entry = await self._channel_row(connector_id, channel_id)
        if entry is not None:
            return entry
        async with self.conn.execute(
            "SELECT parent_id FROM connector_directory "
            "WHERE connector_id = ? AND kind = 'channel' AND platform_id = ?",
            (connector_id, channel_id),
        ) as cur:
            row = await cur.fetchone()
        if row is None or not row[0]:
            return None
        return await self._channel_row(connector_id, row[0])

    async def thread_parent(self, connector_id: str, thread_id: str) -> str | None:
        """The directory's ``parent_id`` for ``thread_id`` (``None`` for an unknown id or an
        id that is a channel itself)."""
        async with self.conn.execute(
            "SELECT parent_id FROM connector_directory "
            "WHERE connector_id = ? AND kind = 'channel' AND platform_id = ?",
            (connector_id, thread_id),
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row and row[0] else None

    async def unknown_channels(self, pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """The ``(connector_id, channel_id)`` pairs whose connector exists and whose channel has
        no row of its own. A lock-free, best-effort read for the pre-lookup pass of an agent
        save; the write transaction re-checks."""
        out: list[tuple[str, str]] = []
        for cid, chid in pairs:
            async with self.conn.execute("SELECT 1 FROM connectors WHERE id = ?", (cid,)) as cur:
                if await cur.fetchone() is None:
                    continue
            if await self._channel_row(cid, chid) is None:
                out.append((cid, chid))
        return out

    async def observed_channels(self, connector_id: str) -> list[dict]:
        """Channels the directory has seen on this connector (never threads: ``parent_id`` set),
        each with its current owner (``agent``) or ``None``."""
        async with self.conn.execute(
            "SELECT d.platform_id, d.display_name, d.group_name, c.agent_name "
            "FROM connector_directory d LEFT JOIN connector_channels c "
            "ON c.connector_id = d.connector_id AND c.channel_id = d.platform_id "
            "WHERE d.connector_id = ? AND d.kind = 'channel' AND d.parent_id IS NULL "
            "ORDER BY d.group_name IS NULL, d.group_name, d.display_name, d.platform_id",
            (connector_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [{"channel_id": r[0], "name": r[1], "group": r[2], "agent": r[3]} for r in rows]

    async def channel_owner(self, connector_id: str, channel_id: str) -> str | None:
        entry = await self.channel(connector_id, channel_id)
        return entry.agent_name if entry else None

    async def list_peers(self, connector_id: str) -> list[dict]:
        async with self.conn.execute(
            "SELECT p.peer_id, d.display_name, d.username, p.agent_name, p.paired_at, "
            "p.is_bot FROM connector_peers p LEFT JOIN connector_directory d "
            "ON d.connector_id = p.connector_id AND d.kind = 'peer' AND d.platform_id = p.peer_id "
            "WHERE p.connector_id = ? ORDER BY p.paired_at, p.peer_id",
            (connector_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [
            {
                "peer_id": r[0],
                "name": r[1],
                "username": r[2],
                "agent": r[3],
                "paired_at": r[4],
                "is_bot": bool(r[5]),
            }
            for r in rows
        ]

    async def list_channels(self, connector_id: str) -> list[dict]:
        async with self.conn.execute(
            "SELECT c.channel_id, d.display_name, d.group_name, c.agent_name, c.always_listen "
            "FROM connector_channels c LEFT JOIN connector_directory d "
            "ON d.connector_id = c.connector_id AND d.kind = 'channel' "
            "AND d.platform_id = c.channel_id "
            "WHERE c.connector_id = ? ORDER BY c.added_at, c.channel_id",
            (connector_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [
            {
                "channel_id": r[0],
                "name": r[1],
                "group": r[2],
                "agent": r[3],
                "always_listen": bool(r[4]),
            }
            for r in rows
        ]

    # -- writes -----------------------------------------------------------------------

    async def pair_peer(
        self,
        connector_id: str,
        peer_id: str,
        agent_name: str | None,
        *,
        name: str | None = None,
        username: str | None = None,
    ) -> str:
        """Pairing consumption (DD6), one transaction. The code's agent is applied only while
        it still exists (else ``NULL``); an existing row keeps its owner unless it has none.
        The peer's directory row is upserted with the sender's name in the same transaction."""
        async with write_transaction(self.conn):
            owner = (
                agent_name if agent_name and await _agent_exists(self.conn, agent_name) else None
            )
            existing = await self.peer(connector_id, peer_id)
            if existing is None:
                await self.conn.execute(
                    "INSERT INTO connector_peers (connector_id, peer_id, agent_name, paired_at) "
                    "VALUES (?, ?, ?, ?)",
                    (connector_id, peer_id, owner, now_iso()),
                )
                outcome = PairOutcome.PAIRED
            elif existing.agent_name is None and owner is not None:
                # Sortie 24 DD2: a bot row is never claimed by a pairing code.
                cur = await self.conn.execute(
                    "UPDATE connector_peers SET agent_name = ? "
                    "WHERE connector_id = ? AND peer_id = ? AND agent_name IS NULL "
                    "AND is_bot = 0",
                    (owner, connector_id, peer_id),
                )
                outcome = PairOutcome.CLAIMED if cur.rowcount else PairOutcome.UNCHANGED
            else:
                outcome = PairOutcome.UNCHANGED
            # A pairing that touched no row (a bot row) writes no directory row either.
            if name and not (existing is not None and existing.is_bot):
                await self._upsert_directory(connector_id, "peer", peer_id, name, username)
        return outcome

    async def add_bot(
        self,
        connector_id: str,
        peer_id: str,
        agent_name: str | None,
        *,
        name: str | None = None,
        username: str | None = None,
    ) -> bool:
        """Sortie 24 DD6: add a bot by id, one transaction. False (nothing written) when a row
        exists, person or bot. The owner is applied only while the agent still exists (else
        ``NULL``); the directory row is upserted when a name is known, as ``pair_peer`` does."""
        async with write_transaction(self.conn):
            if await self.peer(connector_id, peer_id) is not None:
                return False
            owner = (
                agent_name if agent_name and await _agent_exists(self.conn, agent_name) else None
            )
            await self.conn.execute(
                "INSERT INTO connector_peers "
                "(connector_id, peer_id, agent_name, paired_at, is_bot) VALUES (?, ?, ?, ?, 1)",
                (connector_id, peer_id, owner, now_iso()),
            )
            if name:
                await self._upsert_directory(connector_id, "peer", peer_id, name, username)
        return True

    async def _upsert_directory(
        self,
        connector_id: str,
        kind: str,
        platform_id: str,
        name: str,
        username: str | None = None,
        group_name: str | None = None,
    ) -> None:
        await self.conn.execute(
            "INSERT INTO connector_directory "
            "(connector_id, kind, platform_id, thread_id, display_name, username, last_seen, "
            "group_name) VALUES (?, ?, ?, NULL, ?, ?, ?, ?) "
            "ON CONFLICT(connector_id, kind, platform_id) DO UPDATE SET "
            "display_name = excluded.display_name, username = excluded.username, "
            "last_seen = excluded.last_seen, "
            "group_name = COALESCE(excluded.group_name, group_name)",
            (connector_id, kind, platform_id, name, username, now_iso(), group_name),
        )

    async def delete_peer(self, connector_id: str, peer_id: str) -> bool:
        async with write_transaction(self.conn):
            cur = await self.conn.execute(
                "DELETE FROM connector_peers WHERE connector_id = ? AND peer_id = ?",
                (connector_id, peer_id),
            )
            return cur.rowcount > 0

    async def delete_channel(self, connector_id: str, channel_id: str) -> bool:
        async with write_transaction(self.conn):
            cur = await self.conn.execute(
                "DELETE FROM connector_channels WHERE connector_id = ? AND channel_id = ?",
                (connector_id, channel_id),
            )
            return cur.rowcount > 0

    async def add_channel(
        self,
        connector_id: str,
        channel_id: str,
        agent_name: str | None = None,
        *,
        always_listen: bool = True,
        name: str | None = None,
        group_name: str | None = None,
    ) -> bool:
        """Create a channel row (Library add). ``False`` when the row already exists.
        ``name`` (a best-effort ``describe_channel`` result, fetched before the transaction)
        is recorded in the directory."""
        async with write_transaction(self.conn):
            if await self._channel_row(connector_id, channel_id) is not None:
                return False
            if agent_name is not None and not await _agent_exists(self.conn, agent_name):
                agent_name = None
            await self.conn.execute(
                "INSERT INTO connector_channels "
                "(connector_id, channel_id, agent_name, always_listen, added_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (connector_id, channel_id, agent_name, 1 if always_listen else 0, now_iso()),
            )
            if name:
                await self._upsert_directory(
                    connector_id, "channel", channel_id, name, None, group_name
                )
        return True

    async def apply_agent_changes(
        self,
        agent_name: str,
        body: dict[str, dict],
        learned: "dict[tuple[str, str], ChannelOption] | None" = None,
    ) -> AgentChangeResult:
        """The agent page's Save (DD12): all-or-nothing across connectors.

        ``body`` is ``{connector_id: {"peers": {id: bool},
        "channels": {id: {"on", "always_listen"}},
        "take_over": {"peers": {id: owner}, "channels": {id: owner}}}}``
        (shape already validated by the route). Every check runs before any write,
        inside one transaction; a refusal raises :class:`EntryChangeError` and writes nothing.
        ``learned`` maps ``(connector_id, channel_id)`` to a name the route looked up before
        the lock; it is recorded in the directory only for a row this call creates.
        """
        result = AgentChangeResult()
        learned = learned or {}
        names: list[tuple[str, str, str, str | None]] = []
        async with write_transaction(self.conn):
            if not await _agent_exists(self.conn, agent_name):
                raise EntryChangeError(404, ["path", "name"], f"Agent '{agent_name}' not found")
            writes: list[tuple[str, tuple]] = []
            for cid, spec in body.items():
                async with self.conn.execute(
                    "SELECT 1 FROM connectors WHERE id = ?", (cid,)
                ) as cur:
                    if await cur.fetchone() is None:
                        raise EntryChangeError(404, ["body", cid], f"Connector '{cid}' not found")
                take = spec.get("take_over") or {}
                take_peers = take.get("peers") or {}
                take_channels = take.get("channels") or {}
                peers = dict(spec.get("peers") or {})
                for pid in take_peers:
                    peers.setdefault(pid, True)
                for pid, on in peers.items():
                    loc = [cid, "peers", pid]
                    row = await self.peer(cid, pid)
                    if row is None:
                        raise EntryChangeError(
                            422, loc, "This person is not paired. Pair them in Library first."
                        )
                    if not on:
                        if row.agent_name == agent_name:
                            writes.append(
                                (
                                    "UPDATE connector_peers SET agent_name = NULL "
                                    "WHERE connector_id = ? AND peer_id = ? AND agent_name = ?",
                                    (cid, pid, agent_name),
                                )
                            )
                        else:
                            result.skipped.append({"connector_id": cid, "kind": "peer", "id": pid})
                        continue
                    self._check_switch_on(loc, row.agent_name, agent_name, take_peers.get(pid))
                    if row.agent_name != agent_name:
                        writes.append(
                            (
                                "UPDATE connector_peers SET agent_name = ? "
                                "WHERE connector_id = ? AND peer_id = ?",
                                (agent_name, cid, pid),
                            )
                        )
                channels: dict[str, dict] = {
                    k: dict(v) for k, v in (spec.get("channels") or {}).items()
                }
                for chid in take_channels:
                    channels.setdefault(chid, {"on": True})
                for chid, state in channels.items():
                    loc = [cid, "channels", chid]
                    on = bool(state.get("on"))
                    listen = 1 if state.get("always_listen", True) else 0
                    row = await self._channel_row(cid, chid)
                    if not on:
                        if row is not None and row.agent_name == agent_name:
                            writes.append(
                                (
                                    "UPDATE connector_channels SET agent_name = NULL "
                                    "WHERE connector_id = ? AND channel_id = ? AND agent_name = ?",
                                    (cid, chid, agent_name),
                                )
                            )
                        else:
                            result.skipped.append(
                                {"connector_id": cid, "kind": "channel", "id": chid}
                            )
                        continue
                    if row is None:
                        writes.append(
                            (
                                "INSERT INTO connector_channels "
                                "(connector_id, channel_id, agent_name, always_listen, added_at) "
                                "VALUES (?, ?, ?, ?, ?)",
                                (cid, chid, agent_name, listen, now_iso()),
                            )
                        )
                        option = learned.get((cid, chid))
                        if option is not None and option.name:
                            names.append((cid, chid, option.name, option.group))
                        continue
                    self._check_switch_on(loc, row.agent_name, agent_name, take_channels.get(chid))
                    if row.agent_name == agent_name:
                        if "always_listen" in state and bool(listen) != row.always_listen:
                            writes.append(
                                (
                                    "UPDATE connector_channels SET always_listen = ? "
                                    "WHERE connector_id = ? AND channel_id = ?",
                                    (listen, cid, chid),
                                )
                            )
                    else:
                        writes.append(
                            (
                                "UPDATE connector_channels SET agent_name = ?, always_listen = ? "
                                "WHERE connector_id = ? AND channel_id = ?",
                                (agent_name, listen, cid, chid),
                            )
                        )
            for sql, params in writes:
                await self.conn.execute(sql, params)
            for cid, chid, name, group in names:
                await self._upsert_directory(cid, "channel", chid, name, None, group)
        return result

    @staticmethod
    def _check_switch_on(
        loc: list[str], owner: str | None, agent_name: str, expected: str | None
    ) -> None:
        """409 unless the row is free, ours, or explicitly taken over from its exact owner."""
        if owner is None or owner == agent_name:
            if expected is not None and expected != owner:
                raise EntryChangeError(409, loc, "This entry changed owner. Reload and try again.")
            return
        if expected is None:
            raise EntryChangeError(
                409, loc, f"Already switched on for {owner}. Take it over first."
            )
        if expected != owner:
            raise EntryChangeError(
                409, loc, f"This entry now belongs to {owner}. Reload and try again."
            )
