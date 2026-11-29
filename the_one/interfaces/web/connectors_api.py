"""Connector account routes, split out of ``api.py`` (Mission 37 F2 L1).

The router has no prefix; ``api.py`` attaches it to ``api.router`` (prefix ``/api``) at the
bottom of that module. Handlers reach ``api.py`` helpers through ``_api`` at call time, so
tests that patch ``the_one.interfaces.web.api.get_connection`` / ``.get_encryptor`` /
``.settings`` and friends still apply. ``/connectors/types`` is declared before
``/connectors/{connector_id}``: routes match in declaration order. The connector test seams
(``/_test/stub/*``, ``/_test/discord/sever``) stay in ``api.py``.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import ValidationError

from the_one.agent.service import agent_write_lock
from the_one.agent.write_checks import validation_detail as _validation_detail
from the_one.connectors import channel_lookup
from the_one.connectors import registry as connector_registry
from the_one.connectors.base import ConnectorClientError, DoctorReport
from the_one.connectors.manager import PAIRING_TTL_SECONDS
from the_one.connectors.manager import get_manager as get_connector_manager
from the_one.db.connector_entries import ConnectorEntryRepository, EntryChangeError
from the_one.db.models import Connector
from the_one.naming import is_reserved_agent_name, name_rule_detail
from the_one.secret_mask import looks_masked as _looks_masked


class _ApiModule:
    """Call-time lookup of ``api.py`` names (no import at load: ``api`` imports this module)."""

    def __getattr__(self, name: str) -> Any:
        from the_one.interfaces.web import api

        return getattr(api, name)


_api = _ApiModule()

router = APIRouter()

_DIRECT_MESSAGE_MESSAGE = "That's a direct message, not a channel"

# ── Connector Accounts (Mission 23 Flight 2 Leg 2, DD-7) ───────────────────
#
# Seven CRUD/doctor/pairing routes over the kept ``connectors`` table, plus
# an eighth ``/connectors/types`` route (design review Q2) gating "stub"
# creatability behind the same dual gate as the two test seams below.
# Masking mirrors the MCP source pattern (``Connector.secrets`` is a
# free-form dict like ``MCPSource.secrets``) — reuses ``_mask_secrets`` /
# ``_looks_masked`` verbatim, NOT the single-column ``_mask_api_key``
# pattern. PUT always stops the old listener and starts a fresh one from
# the just-persisted row (Edge Cases: "MUST NOT leave a listener running on
# stale credentials" — unconditional restart is the implementer's-choice
# variation that satisfies this without a connection-relevant-change diff).


async def _entries() -> ConnectorEntryRepository:
    return ConnectorEntryRepository(await _api.get_connection())


async def _connector_response(account: Connector) -> dict[str, Any]:
    """Render a Connector into the masked HTTP response shape.

    Mirrors ``_mcp_source_response`` minus the OAuth-managed-keys strip
    (connectors have no OAuth-managed keys) and the ``_cache`` flag (no
    lazy-install cache to reflect). ``model_dump()`` populates
    ``data["secrets"]`` with the decrypted plaintext dict; the overwrite
    below is the load-bearing anti-leak step — see
    ``tests/test_api_secret_mask_roundtrip.py``. ``peers`` and ``channels``
    (Sortie 23 DD12) are the connector's entry rows with their owning agent.
    """
    data = account.model_dump()
    data["secrets"] = _api._mask_secrets(account.secrets)
    entries = await _entries()
    data["peers"] = await entries.list_peers(account.id)
    data["channels"] = await entries.list_channels(account.id)
    return data


async def _checked_owner(value: object, loc: list[str]) -> str | None:
    """Validate an optional owning-agent name: 422 when it is not a string, reserved
    (the name-rule refusal) or unknown. ``None`` passes (no agent)."""
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise HTTPException(
            status_code=422, detail=[{"type": "value_error", "loc": loc, "msg": "Choose an agent."}]
        )
    if is_reserved_agent_name(value):
        msg = _api._reserved_binding_message(value)
        raise HTTPException(status_code=422, detail=[{"type": "name_rule", "loc": loc, "msg": msg}])
    store = await _api._agent_store()
    if not await store.exists(value):
        raise HTTPException(
            status_code=422,
            detail=[{"type": "value_error", "loc": loc, "msg": f"Agent '{value}' not found."}],
        )
    return value


def _creatable_connector_types() -> set[str]:
    """Types selectable in the UI / accepted by ``create_connector`` on
    THIS running instance. "discord" is always creatable (Flight 3 ships
    the plugin; the type exists on the model today per DD-1); "telegram"
    joins it unconditionally (Mission 23 Flight 4 DD-1b — the plugin ships
    in leg 2, but the type is admitted here in leg 1's lockstep set same
    as "discord" was in Flight 3). "stub" is creatable only when BOTH
    gates are open — ``settings.dev_mode`` AND
    ``THE_ONE_STUB_TEST_ENDPOINT=1`` — the same dual gate as the two
    ``/_test/stub/...`` seams below and the lifespan startup hook that
    registers the stub plugin (``interfaces/web/app.py``). Mirrors the
    provider/MCP ``/types`` precedent (``list_provider_types`` /
    ``list_mcp_source_types``)."""
    types = {"discord", "telegram"}
    if _api.settings.dev_mode and os.environ.get("THE_ONE_STUB_TEST_ENDPOINT") == "1":
        types.add("stub")
    return types


async def _connector_doctor_warnings(account: Connector) -> list[str]:
    """Routing-health warnings (DD-4 trade-offs, Sortie 23 DD12): nothing on the
    connector may be switched on for an agent, or an owning agent may lack the send
    tool — operator foot-guns the doctor probe surfaces alongside the plugin's own
    report, never as a crash."""
    from the_one.tools.connector_send import SEND_TO_PLATFORM_CHANNEL_TOOL_NAME

    warnings: list[str] = []
    entries = await _entries()
    owners = sorted(
        {
            row["agent"]
            for row in [
                *await entries.list_peers(account.id),
                *await entries.list_channels(account.id),
            ]
            if row["agent"]
        }
    )
    if not owners:
        warnings.append("nothing on this connector is switched on for an agent")
        return warnings
    store = await _api._agent_store()
    for owner in owners:
        if not await store.exists(owner):
            continue
        agent_cfg = await store.load(owner)
        if not agent_cfg.is_tool_enabled(SEND_TO_PLATFORM_CHANNEL_TOOL_NAME):
            warnings.append(f"agent {owner!r} does not have the send tool enabled")
    return warnings


@router.get("/connectors")
async def list_connectors() -> list[dict[str, Any]]:
    repo = await _api._connector_repo()
    return [await _connector_response(a) for a in await repo.list()]


@router.get("/connectors/types")
async def list_connector_types() -> list[dict[str, str]]:
    """MUST be registered BEFORE ``/connectors/{connector_id}`` — FastAPI
    matches routes in registration order; reordering would resolve GET
    ``/connectors/types`` to ``get_connector`` with ``connector_id="types"``
    and 404. Mirrors ``list_mcp_source_types`` / ``list_provider_types``."""
    return [{"value": t, "label": t.capitalize()} for t in sorted(_creatable_connector_types())]


@router.get("/connectors/{connector_id}")
async def get_connector(connector_id: str) -> dict[str, Any]:
    repo = await _api._connector_repo()
    try:
        account = await repo.get(connector_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Connector not found: {connector_id}")
    return await _connector_response(account)


@router.post("/connectors", status_code=201)
async def create_connector(request: Request) -> dict[str, Any]:
    data = await _api._read_json(request)
    if "id" not in data:
        data["id"] = uuid.uuid4().hex[:12]
    # Edge Case: a masked sentinel on CREATE is rejected — there is no
    # stored secret yet to preserve.
    incoming_secrets = data.get("secrets")
    if isinstance(incoming_secrets, dict):
        for key, value in incoming_secrets.items():
            if _looks_masked(value):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"secrets[{key!r}] is a masked placeholder; there is no stored "
                        "secret to preserve on create."
                    ),
                )
    try:
        account = Connector.model_validate(data)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=_validation_detail(e))
    if account.type not in _creatable_connector_types():
        raise HTTPException(
            status_code=422,
            detail=f"Connector type {account.type!r} is not creatable on this instance.",
        )
    repo = await _api._connector_repo()
    await repo.create(account)
    # Edge Case: a connector must start listening on create, not only on
    # the next app restart. DD-6: honor ``enabled`` (absent key = enabled)
    # — a connector created with ``enabled: false`` does not start.
    manager = get_connector_manager()
    if manager is not None and account.config.get("enabled", True) is not False:
        manager.start(account, _api.get_encryptor(_api.settings.data_dir), repo=repo)
    return await _connector_response(account)


@router.put("/connectors/{connector_id}")
async def update_connector(connector_id: str, request: Request) -> dict[str, Any]:
    data = await _api._read_json(request)
    data["id"] = connector_id
    repo = await _api._connector_repo()
    try:
        existing = await repo.get(connector_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Connector not found: {connector_id}")

    # Per-key __MASKED__ resolution — verbatim mirror of the MCP source PUT
    # handler's block (minus the OAuth-managed-keys step, which has no
    # connector analog).
    incoming_secrets = data.get("secrets")
    if incoming_secrets is not None:
        if not isinstance(incoming_secrets, dict):
            raise HTTPException(status_code=422, detail="secrets must be a dict.")
        resolved_secrets: dict[str, Any] = {}
        for key, value in incoming_secrets.items():
            if _looks_masked(value):
                if key in existing.secrets:
                    resolved_secrets[key] = existing.secrets[key]
                # else: client sent __MASKED__ for a key we don't have; drop
                # it silently — same as an omitted key.
            else:
                resolved_secrets[key] = value
        data["secrets"] = resolved_secrets

    # ``model_copy(update=...)`` does NOT re-run field validators in
    # Pydantic v2 — round-trip through model_dump()|data→model_validate so
    # the DD-2 config validator fires on the merged payload. Mirrors
    # ``update_mcp_source``.
    try:
        merged = existing.model_dump()
        merged.update(data)
        updated = Connector.model_validate(merged)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=_validation_detail(e))
    if updated.type not in _creatable_connector_types():
        raise HTTPException(
            status_code=422,
            detail=f"Connector type {updated.type!r} is not creatable on this instance.",
        )
    await repo.update(updated)

    # PUT restarting semantics (DD-6, amended leg-2 design review
    # 2026-09-01): branch on the NEW row's effective ``enabled`` value
    # ONLY — never on whether it changed. Effective true (covers
    # enabled→enabled config edits AND disabled→enabled) → today's
    # unconditional stop+start, satisfying "no stale-credential listener
    # survives a save". Effective false (covers enabled→disabled AND
    # disabled→disabled) → stop only, NEVER start — the original
    # "restart-as-today" framing let a disabled→disabled PUT on an
    # unrelated field wake a listener that should stay down. ``repo`` is
    # threaded through so the DD-Q3 rotation fix's fresh-row re-fetch
    # applies to this listener's future reconnects too.
    # Squawk 0033: this stop() before start() is load-bearing — see the
    # stale-entry invariant documented on ConnectorManager._run's
    # PermanentConnectorFailure branch (connectors/manager.py).
    manager = get_connector_manager()
    if manager is not None:
        await manager.stop(connector_id)
        if updated.config.get("enabled", True) is not False:
            manager.start(updated, _api.get_encryptor(_api.settings.data_dir), repo=repo)

    return await _connector_response(updated)


@router.delete("/connectors/{connector_id}")
async def delete_connector(connector_id: str) -> dict[str, str]:
    """DELETE stops the listener BEFORE the row dies (DD-7); DD-1g's
    directory cleanup runs after the connector row itself is confirmed
    gone (a deterministic DELETE — no FK/cascade, per DD-4)."""
    repo = await _api._connector_repo()
    try:
        await repo.get(connector_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Connector not found: {connector_id}")
    manager = get_connector_manager()
    if manager is not None:
        await manager.stop(connector_id)
    try:
        await repo.delete(connector_id)
    except KeyError:
        # Race: another caller deleted between our get and delete.
        raise HTTPException(status_code=404, detail=f"Connector not found: {connector_id}")
    directory_repo = await _api._connector_directory_repo()
    await directory_repo.delete_for_connector(connector_id)
    return {"status": "ok"}


@router.post("/connectors/{connector_id}/test")
async def test_connector(connector_id: str) -> dict[str, Any]:
    """Doctor probe: plugin report + binding-health warnings (DD-4).

    With no plugin registered for the type — the NORM this flight, since
    Discord lands Flight 3 — this returns a clean degraded/failed report,
    never a crash (design review catch #1). Doctor runs on a disabled
    connector too — diagnosis, not traffic — and the response's
    ``disabled`` field distinctly marks that state (DD-6, Mission 23
    Flight 3 Leg 2; supersedes the prior "no enabled gate to check" note).
    A connector can be both disabled AND carry a stale plugin-side
    permanent-failure marker (disabled after a permanent failure); the two
    facts are independent and both surface — disabled never masks a prior
    failure, and vice versa.
    """
    repo = await _api._connector_repo()
    try:
        account = await repo.get(connector_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Connector not found: {connector_id}")

    plugin = connector_registry.get_plugin(account.type)
    if plugin is None:
        report = DoctorReport(
            status="failed",
            message=f"no plugin registered for type {account.type!r}",
        )
    else:
        try:
            report = await plugin.doctor(account, _api.get_encryptor(_api.settings.data_dir))
        except ConnectorClientError as exc:
            report = DoctorReport(status="failed", message=str(exc))
        except Exception as exc:
            _api.logger.exception("connector %s: doctor probe raised", connector_id)
            report = DoctorReport(status="failed", message=f"doctor probe raised: {exc}")

    warnings = await _connector_doctor_warnings(account)
    return {
        "status": report.status,
        "message": report.message,
        "details": report.details,
        "warnings": warnings,
        "disabled": account.config.get("enabled", True) is False,
    }


@router.post("/connectors/{connector_id}/pairing-code")
async def generate_connector_pairing_code(
    connector_id: str, request: Request
) -> dict[str, str | None]:
    """Generate (or regenerate) the one-time pairing code (DD-3).

    An optional body ``{"agent": "<name>"}`` (Sortie 23 DD6) stores that agent with the
    code: whoever pairs with it is switched on for that agent. An unknown agent is a 422,
    a reserved name the name-rule 422.

    404s on an unknown connector id — repo-checked FIRST, before touching
    the manager's in-memory pairing store. A second request replaces
    (invalidates) the first: ``ConnectorManager.generate_pairing_code``
    simply overwrites the prior ``_PairingEntry`` for this connector id.
    Allowed even when the connector's listener isn't running — the code
    just expires unused by TTL (Edge Case, stated rather than left
    implicit).
    """
    repo = await _api._connector_repo()
    try:
        await repo.get(connector_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Connector not found: {connector_id}")
    agent_name: str | None = None
    if await request.body():
        body = await _api._read_json(request)
        agent_name = await _checked_owner(body.get("agent"), ["agent"])
    manager = get_connector_manager()
    if manager is None:
        raise HTTPException(status_code=503, detail="connector manager is not running")
    code = manager.generate_pairing_code(connector_id, agent_name)
    from datetime import datetime, timedelta, timezone

    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=PAIRING_TTL_SECONDS)).isoformat()
    return {"code": code, "expires_at": expires_at, "agent": agent_name}


async def _require_connector(connector_id: str) -> Connector:
    repo = await _api._connector_repo()
    try:
        return await repo.get(connector_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Connector not found: {connector_id}")


def _peer_422(msg: str) -> HTTPException:
    return HTTPException(
        status_code=422, detail=[{"type": "value_error", "loc": ["peer_id"], "msg": msg}]
    )


def _is_own_telegram_bot(connector: Connector, peer_id: str) -> bool:
    """True when ``peer_id`` is the token's prefix before ``:``. The prefix stays a local;
    nothing here logs or returns the token, and a malformed token skips the check."""
    token = connector.secrets.get("token") if isinstance(connector.secrets, dict) else None
    if not isinstance(token, str) or ":" not in token:
        return False
    return token.split(":", 1)[0] == peer_id


async def _peer_label(entries: ConnectorEntryRepository, connector_id: str, peer_id: str) -> str:
    row = next((p for p in await entries.list_peers(connector_id) if p["peer_id"] == peer_id), None)
    if row is None:
        return peer_id
    return row["name"] or (f"@{row['username']}" if row["username"] else peer_id)


@router.post("/connectors/{connector_id}/peers", status_code=201)
async def add_connector_bot(connector_id: str, request: Request) -> dict[str, Any]:
    """Add a bot by its numeric id (Library add, Sortie 24 DD6), optionally switched on for an
    agent. An id already on the list is a 409; the connector's own bot and, on Discord, a person
    or a missing user are a 422."""
    connector = await _require_connector(connector_id)
    data = await _api._read_json(request)
    raw = data.get("peer_id")
    peer_id = raw.strip() if isinstance(raw, str) else ""
    if not (peer_id.isascii() and peer_id.isdigit() and len(peer_id) <= 20):
        raise _peer_422("Enter the bot's numeric id.")
    peer_id = str(int(peer_id))
    agent_name = await _checked_owner(data.get("agent"), ["agent"])
    entries = await _entries()
    if await entries.peer(connector_id, peer_id) is not None:
        label = await _peer_label(entries, connector_id, peer_id)
        raise HTTPException(status_code=409, detail=f"{label} is already on this list.")
    own = channel_lookup.own_user_id(connector_id) if connector.type == "discord" else None
    if own == peer_id or (
        connector.type == "telegram" and _is_own_telegram_bot(connector, peer_id)
    ):
        raise _peer_422("That's this connector's own bot.")
    lookup = await channel_lookup.describe_user(connector_id, peer_id)
    option = lookup.option
    if lookup.status == "not_found":
        raise _peer_422("No Discord user has that id. Check it and try again.")
    if lookup.status == "found" and option is not None and option.is_bot is False:
        raise _peer_422("That id belongs to a person, not a bot. People pair with a code.")
    name = option.name if option is not None else None
    username = option.username if option is not None else None
    if not await entries.add_bot(connector_id, peer_id, agent_name, name=name, username=username):
        label = await _peer_label(entries, connector_id, peer_id)
        raise HTTPException(status_code=409, detail=f"{label} is already on this list.")
    row = next((p for p in await entries.list_peers(connector_id) if p["peer_id"] == peer_id), None)
    return row or {
        "peer_id": peer_id,
        "name": name,
        "username": username,
        "agent": agent_name,
        "paired_at": None,
        "is_bot": True,
    }


@router.delete("/connectors/{connector_id}/peers/{peer_id}")
async def delete_connector_peer(connector_id: str, peer_id: str) -> dict[str, str]:
    """Remove a paired person from the connector, for every agent (Library trash)."""
    await _require_connector(connector_id)
    if not await (await _entries()).delete_peer(connector_id, peer_id):
        raise HTTPException(status_code=404, detail=f"Peer not found: {peer_id}")
    return {"status": "ok"}


@router.delete("/connectors/{connector_id}/channels/{channel_id}")
async def delete_connector_channel(connector_id: str, channel_id: str) -> dict[str, str]:
    """Remove a channel from the connector, for every agent (Library trash)."""
    await _require_connector(connector_id)
    if not await (await _entries()).delete_channel(connector_id, channel_id):
        raise HTTPException(status_code=404, detail=f"Channel not found: {channel_id}")
    return {"status": "ok"}


@router.post("/connectors/{connector_id}/channels", status_code=201)
async def add_connector_channel(connector_id: str, request: Request) -> dict[str, Any]:
    """Add a channel by id (Library add), optionally switched on for an agent. An existing
    row is a 409."""
    await _require_connector(connector_id)
    data = await _api._read_json(request)
    channel_id = data.get("channel_id")
    if not isinstance(channel_id, str) or not channel_id.strip():
        raise HTTPException(
            status_code=422,
            detail=[{"type": "value_error", "loc": ["channel_id"], "msg": "Enter a channel id."}],
        )
    channel_id = channel_id.strip()
    agent_name = await _checked_owner(data.get("agent"), ["agent"])
    # DD11/DD13: look the id up (best-effort) BEFORE the write transaction. A thread is stored
    # as its parent channel; a direct message is refused; a failed lookup stores the id as given.
    option, parent = await channel_lookup.describe_pasted(connector_id, channel_id)
    name = group = None
    if option is not None and option.kind == "dm":
        raise HTTPException(
            status_code=422,
            detail=[{"type": "value_error", "loc": ["channel_id"], "msg": _DIRECT_MESSAGE_MESSAGE}],
        )
    if option is not None and option.kind == "thread" and parent is not None:
        channel_id, name, group = parent.channel_id, parent.name, parent.group
    elif option is not None:
        name, group = option.name, option.group
    entries = await _entries()
    if not await entries.add_channel(
        connector_id, channel_id, agent_name, name=name, group_name=group
    ):
        raise HTTPException(status_code=409, detail="That channel is already on this connector.")
    return next(
        c for c in await entries.list_channels(connector_id) if c["channel_id"] == channel_id
    )


@router.get("/connectors/{connector_id}/channel-options")
async def get_connector_channel_options(connector_id: str) -> dict[str, Any]:
    """The channels the add box can offer by name (DD13). ``source`` is ``"platform"`` when the
    connector has a live client whose ``list_channels`` answered, else ``"observed"`` (the
    directory's channels, never threads or people). A platform failure of any kind (401, 403,
    429, transport, timeout) falls back to observed: this route never answers an error for it.
    Channels that already have a row are included, with their owner in ``agent``."""
    await _require_connector(connector_id)
    entries = await _entries()
    listed = await channel_lookup.list_channels(connector_id)
    if listed is None:
        return {"options": await entries.observed_channels(connector_id), "source": "observed"}
    owners = {c["channel_id"]: c["agent"] for c in await entries.list_channels(connector_id)}
    options = [
        {
            "channel_id": o.channel_id,
            "name": o.name,
            "group": o.group,
            "agent": owners.get(o.channel_id),
        }
        for o in listed
    ]
    return {"options": options, "source": "platform"}


def _bad_connectors_body(loc: list[str], msg: str) -> HTTPException:
    return HTTPException(
        status_code=422, detail=[{"type": "value_error", "loc": ["body", *loc], "msg": msg}]
    )


def _parse_agent_connectors(data: dict) -> dict[str, dict]:
    """Shape-check the agent connectors PUT body; a bad part is a 422 with its ``loc``."""
    out: dict[str, dict] = {}
    for cid, spec in data.items():
        if not isinstance(spec, dict):
            raise _bad_connectors_body([cid], "Expected an object.")
        parsed: dict[str, Any] = {}
        peers = spec.get("peers")
        if peers is not None:
            if not isinstance(peers, dict):
                raise _bad_connectors_body([cid, "peers"], "Expected an object.")
            for pid, on in peers.items():
                if not isinstance(on, bool):
                    raise _bad_connectors_body([cid, "peers", pid], "Expected true or false.")
            parsed["peers"] = peers
        channels = spec.get("channels")
        if channels is not None:
            if not isinstance(channels, dict):
                raise _bad_connectors_body([cid, "channels"], "Expected an object.")
            for chid, state in channels.items():
                if not isinstance(state, dict) or not isinstance(state.get("on"), bool):
                    raise _bad_connectors_body(
                        [cid, "channels", chid], 'Expected {"on": true or false}.'
                    )
                if "always_listen" in state and not isinstance(state["always_listen"], bool):
                    raise _bad_connectors_body(
                        [cid, "channels", chid, "always_listen"], "Expected true or false."
                    )
            parsed["channels"] = channels
        take = spec.get("take_over")
        if take is not None:
            if not isinstance(take, dict):
                raise _bad_connectors_body([cid, "take_over"], "Expected an object.")
            parsed_take: dict[str, dict] = {}
            for axis in ("peers", "channels"):
                owners = take.get(axis)
                if owners is None:
                    continue
                if not isinstance(owners, dict) or not all(
                    isinstance(v, str) and v for v in owners.values()
                ):
                    raise _bad_connectors_body(
                        [cid, "take_over", axis], "Expected an object of owner names."
                    )
                parsed_take[axis] = owners
            parsed["take_over"] = parsed_take
        out[cid] = parsed
    return out


@router.put("/agents/{name}/connectors")
async def update_agent_connectors(name: str, request: Request) -> dict[str, Any]:
    """The agent page's Save for its Connectors section (Sortie 23 DD12, DD11).

    Body ``{connector_id: {"peers": {id: bool}, "channels": {id: {"on", "always_listen"}},
    "take_over": {"peers": {id: owner}, "channels": {id: owner}}}}``; entries left out are
    unchanged. All-or-nothing across connectors, in one write transaction under the agent's
    write lock. Returns the connectors list and any switch-offs that were no-ops.
    """
    data = await _api._read_json(request)
    if is_reserved_agent_name(name):
        raise HTTPException(
            status_code=422, detail=name_rule_detail(_api._reserved_binding_message(name))
        )
    # 404 before any network I/O; the transaction below re-checks (the agent could vanish).
    if not await (await _api._agent_store()).exists(name):
        raise HTTPException(status_code=404, detail=f"Agent not found: {name}")
    body = _parse_agent_connectors(data)
    entries = await _entries()
    # DD11/DD13: channels switched on that have no row yet are looked up BEFORE any lock; a
    # thread is rewritten to its parent, a direct message refuses the whole save.
    pairs = [
        (cid, chid)
        for cid, spec in body.items()
        for chid, state in (spec.get("channels") or {}).items()
        if state["on"]
    ]
    unknown = await entries.unknown_channels(pairs) if pairs else []
    try:
        body, learned = await channel_lookup.resolve_unknown_channels(
            body, unknown, entries.unknown_channels
        )
    except channel_lookup.PastedDirectMessage as e:
        raise _bad_connectors_body(
            [e.connector_id, "channels", e.channel_id], _DIRECT_MESSAGE_MESSAGE
        ) from None
    async with agent_write_lock(name):
        if not await (await _api._agent_store()).exists(name):
            raise HTTPException(status_code=404, detail=f"Agent not found: {name}")
        try:
            result = await entries.apply_agent_changes(name, body, learned)
        except EntryChangeError as e:
            loc = e.loc if e.loc[0] in ("body", "path") else ["body", *e.loc]
            raise HTTPException(
                status_code=e.status, detail=[{"type": "value_error", "loc": loc, "msg": e.msg}]
            ) from None
    repo = await _api._connector_repo()
    return {
        "connectors": [await _connector_response(a) for a in await repo.list()],
        "skipped": result.skipped,
    }
