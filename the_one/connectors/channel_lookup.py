"""Best-effort channel and user lookups for the routes that offer or create entries (Sortie 23
DD13; user lookups Sortie 24 DD6).

A connector's live client MAY have the optional ``list_channels`` / ``describe_channel`` /
``describe_user`` hooks (``base.py``). ``describe_user`` answers a ``UserLookup`` (``found``,
``not_found`` or ``unknown``); ``own_user_id`` reads the live client's own bot id. These helpers
call them under one timeout, ``CHANNEL_LOOKUP_TIMEOUT_SECONDS`` (a module attribute read at
call time, so tests patch it), and never raise: any failure, a
missing client or a missing hook is logged once (connector id only: a platform error can carry
a response body) and answers ``None``. Callers run them BEFORE taking the process write lock or
an agent lock (DD11): the in-transaction checks stay authoritative, a lookup only learns a name
or a thread's parent.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Literal

from the_one.connectors.base import ChannelOption, PeerOption
from the_one.connectors.manager import get_manager

logger = logging.getLogger(__name__)

# The one budget for a platform lookup: the options listing, a single describe, and the whole
# describe pass of an agent save.
CHANNEL_LOOKUP_TIMEOUT_SECONDS = 5.0
# At most this many describe calls in flight in the agent save's pre-pass.
DESCRIBE_CONCURRENCY = 4


def _hook(connector_id: str, name: str):
    manager = get_manager()
    client = manager.client_for(connector_id) if manager is not None else None
    return getattr(client, name, None) if client is not None else None


@dataclass(frozen=True, slots=True)
class UserLookup:
    status: Literal["found", "not_found", "unknown"]
    option: PeerOption | None = None


def own_user_id(connector_id: str) -> str | None:
    """The live client's own bot id, or ``None`` (no live client or no attribute)."""
    manager = get_manager()
    client = manager.client_for(connector_id) if manager is not None else None
    value = getattr(client, "own_user_id", None) if client is not None else None
    return value if isinstance(value, str) and value else None


async def describe_user(connector_id: str, user_id: str) -> UserLookup:
    """One user by id. A ``PeerOption`` is ``found``, ``None`` is ``not_found``; no client, no
    hook, a timeout or any exception is ``unknown`` (logged with the connector id only)."""
    hook = _hook(connector_id, "describe_user")
    if hook is None:
        return UserLookup("unknown")
    try:
        option = await asyncio.wait_for(hook(user_id), CHANNEL_LOOKUP_TIMEOUT_SECONDS)
    except Exception:  # noqa: BLE001
        logger.warning("connector %s: describing a user failed; treated as unknown", connector_id)
        return UserLookup("unknown")
    return UserLookup("not_found") if option is None else UserLookup("found", option)


async def list_channels(connector_id: str) -> list[ChannelOption] | None:
    """The platform's channel list, or ``None`` (no live client, no hook, or a failure)."""
    hook = _hook(connector_id, "list_channels")
    if hook is None:
        return None
    try:
        return await asyncio.wait_for(hook(), CHANNEL_LOOKUP_TIMEOUT_SECONDS)
    except Exception:  # noqa: BLE001  (a fake or a plugin may raise anything; fall back)
        logger.warning("connector %s: listing channels failed; using observed", connector_id)
        return None


async def describe_channel(
    connector_id: str, channel_id: str, *, timeout: float | None = None
) -> ChannelOption | None:
    """One channel by id, or ``None`` (no client, no hook, unknown id, failure, timeout)."""
    hook = _hook(connector_id, "describe_channel")
    if hook is None:
        return None
    budget = CHANNEL_LOOKUP_TIMEOUT_SECONDS if timeout is None else timeout
    if budget <= 0:
        return None
    try:
        return await asyncio.wait_for(hook(channel_id), budget)
    except Exception:  # noqa: BLE001
        logger.warning("connector %s: describing a channel failed; name unknown", connector_id)
        return None


async def describe_pasted(
    connector_id: str, channel_id: str
) -> tuple[ChannelOption | None, ChannelOption | None]:
    """A pasted id for a single add: ``(option, parent_option)``.

    ``option`` describes the id (``None`` when unknown). When it is a thread with a parent,
    ``parent_option`` is the parent looked up once more under what is left of the same budget
    (a bare ``ChannelOption`` with no name when that lookup fails), so the row stored under the
    parent's key never carries the thread's name.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + CHANNEL_LOOKUP_TIMEOUT_SECONDS
    option = await describe_channel(connector_id, channel_id)
    if option is None or option.kind != "thread" or not option.parent_id:
        return option, None
    parent = await describe_channel(
        connector_id, option.parent_id, timeout=max(deadline - loop.time(), 0.0)
    )
    return option, parent or ChannelOption(option.parent_id, None)


Pair = tuple[str, str]  # (connector_id, channel_id)


async def describe_many(
    pairs: Iterable[Pair], *, timeout: float | None = None
) -> dict[Pair, ChannelOption | None]:
    """Describe each pair, at most ``DESCRIBE_CONCURRENCY`` at once, all under one overall
    deadline (``timeout``, default the shared budget). A lookup that fails or misses the
    deadline is ``None``."""
    wanted = list(dict.fromkeys(pairs))
    gate = asyncio.Semaphore(DESCRIBE_CONCURRENCY)
    budget = CHANNEL_LOOKUP_TIMEOUT_SECONDS if timeout is None else timeout

    async def one(pair: Pair) -> ChannelOption | None:
        async with gate:
            return await describe_channel(*pair, timeout=budget)

    tasks = {pair: asyncio.ensure_future(one(pair)) for pair in wanted}
    try:
        if tasks and budget > 0:
            await asyncio.wait(tasks.values(), timeout=budget)
    finally:
        pending = [t for t in tasks.values() if not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
    return {
        pair: (task.result() if task.done() and not task.cancelled() else None)
        for pair, task in tasks.items()
    }


class PastedDirectMessage(Exception):  # noqa: N818  (a refusal carrying where it happened)
    """A channel id in an agent save turned out to be a direct message."""

    def __init__(self, connector_id: str, channel_id: str) -> None:
        super().__init__(f"{connector_id}/{channel_id} is a direct message")
        self.connector_id = connector_id
        self.channel_id = channel_id


async def resolve_unknown_channels(
    body: dict[str, dict],
    unknown: list[Pair],
    parents_unknown: Callable[[list[Pair]], Awaitable[list[Pair]]],
) -> tuple[dict[str, dict], dict[Pair, ChannelOption]]:
    """The agent save's pre-pass (DD11, DD12): look up the ``unknown`` channels (switched on,
    no row yet) before any lock, under one deadline and the concurrency cap.

    A direct message raises :class:`PastedDirectMessage` (all-or-nothing: nothing is written).
    A thread with a parent is rewritten to its parent's key in ``body`` (merged with any entry
    the body already has for the parent; ``take_over`` follows), and the parent, when it has no
    row (``parents_unknown``), is looked up once more under what is left of the deadline.
    Returns ``(body, learned)``: a rewritten copy of ``body`` and the options whose names the
    write records. A thread's own name is never recorded under its parent's id.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + CHANNEL_LOOKUP_TIMEOUT_SECONDS
    described = await describe_many(unknown)
    for pair, option in described.items():
        if option is not None and option.kind == "dm":
            raise PastedDirectMessage(*pair)
    learned: dict[Pair, ChannelOption] = {
        pair: option for pair, option in described.items() if option is not None
    }
    threads = {
        pair: option.parent_id
        for pair, option in described.items()
        if option is not None and option.kind == "thread" and option.parent_id
    }
    if not threads:
        return body, learned
    wanted_parents = await parents_unknown(
        sorted({(cid, parent) for (cid, _tid), parent in threads.items()} - set(learned))
    )
    parents = await describe_many(wanted_parents, timeout=max(deadline - loop.time(), 0.0))
    for (cid, parent), option in parents.items():
        if option is not None and option.kind == "dm":
            raise PastedDirectMessage(cid, parent)
    out = {cid: dict(spec) for cid, spec in body.items()}
    for (cid, tid), parent in threads.items():
        spec = out[cid]
        channels = dict(spec["channels"])
        state = channels.pop(tid)
        existing = channels.get(parent)
        channels[parent] = {**state, **existing, "on": True} if existing else state
        spec["channels"] = channels
        take = spec.get("take_over") or {}
        owners = take.get("channels") or {}
        if tid in owners:
            owners = dict(owners)
            expected = owners.pop(tid)
            owners.setdefault(parent, expected)
            spec["take_over"] = {**take, "channels": owners}
        learned.pop((cid, tid), None)
        key = (cid, parent)
        learned[key] = parents.get(key) or learned.get(key) or ChannelOption(parent, None)
    return out, learned
