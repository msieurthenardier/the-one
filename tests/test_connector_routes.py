"""Route tests for the connector CRUD/doctor/pairing surface (DD-7) and the
two dual-gated test seams (DD-10). Mission 23 Flight 2 Leg 2.

Uses the ``isolated_db`` global fixture (repoints the REAL
``the_one.db.connection`` singleton at a per-test DB) rather than the
``client_and_key``-style local patch used by
``tests/test_api_secret_mask_roundtrip.py`` — several tests here also
drive the connector manager's background listener tasks, which resolve
their own DB connection via function-local imports
(``the_one.connectors.inbound.dispatch_inbound``); those need to see the
SAME database the HTTP routes write to.
"""

from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from the_one.config import settings
from the_one.connectors import registry
from the_one.connectors.base import ChannelTarget
from the_one.connectors.manager import ConnectorManager, set_manager
from the_one.connectors.stub import StubPlugin
from the_one.tools.connector_send import SEND_TO_PLATFORM_CHANNEL_TOOL_NAME

pytestmark = pytest.mark.usefixtures("isolated_db")


@pytest.fixture(autouse=True)
async def _reset():
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    yield
    StubPlugin.reset_for_test()
    registry.clear_for_test()
    set_manager(None)


@pytest.fixture
async def client():
    test_app = shared_app()
    transport = ASGITransport(app=test_app)
    async with AsyncClient(
        transport=transport, base_url="http://test", headers=auth_headers()
    ) as c:
        yield c


@pytest.fixture
def stub_gate(monkeypatch: pytest.MonkeyPatch):
    """Open the dual gate (dev_mode AND THE_ONE_STUB_TEST_ENDPOINT=1) that
    makes ``"stub"`` a creatable connector type and the two ``/_test/``
    seams reachable."""
    monkeypatch.setattr(settings, "dev_mode", True)
    monkeypatch.setenv("THE_ONE_STUB_TEST_ENDPOINT", "1")


@pytest.fixture
def connected_manager(stub_gate):
    """A running ``ConnectorManager`` with the stub plugin registered —
    installed via ``set_manager`` so the routes' ``get_connector_manager()``
    resolves it. Fast poll/backoff for quick reconnect-driven tests."""
    registry.register_for_test("stub", StubPlugin())
    mgr = ConnectorManager(poll_interval=0.01, backoff_base=0.01, backoff_max=0.02)
    set_manager(mgr)
    return mgr


def _stub_payload(**overrides) -> dict:
    payload = {
        "name": "Stub Connector",
        "type": "stub",
        "config": {},
        "secrets": {"token": "s3cr3t-token-value"},
    }
    payload.update(overrides)
    return payload


async def _entries_repo():
    from the_one.db.connection import get_connection
    from the_one.db.connector_entries import ConnectorEntryRepository

    return ConnectorEntryRepository(await get_connection())


async def _make_agent(name: str) -> None:
    """A bare agent row (the owner of an entry row is a foreign key to it)."""
    from the_one.db.connection import get_connection

    conn = await get_connection()
    await conn.execute("INSERT OR IGNORE INTO agents (name) VALUES (?)", (name,))
    await conn.commit()


# ── list / get / types ──────────────────────────────────────────────────


async def test_list_empty(client: AsyncClient) -> None:
    resp = await client.get("/api/connectors")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_get_unknown_404(client: AsyncClient) -> None:
    resp = await client.get("/api/connectors/no-such-id")
    assert resp.status_code == 404


async def test_types_route_discord_and_telegram_without_gate(client: AsyncClient) -> None:
    """AC-2: 'telegram' joins 'discord' unconditionally -- both list with
    the stub gate closed."""
    resp = await client.get("/api/connectors/types")
    assert resp.status_code == 200
    values = [t["value"] for t in resp.json()]
    assert values == ["discord", "telegram"]


async def test_types_route_includes_stub_with_gate(client: AsyncClient, stub_gate) -> None:
    resp = await client.get("/api/connectors/types")
    assert resp.status_code == 200
    values = {t["value"] for t in resp.json()}
    assert values == {"discord", "stub", "telegram"}


# ── create ────────────────────────────────────────────────────────────


async def test_create_masks_secrets_in_response(client: AsyncClient, stub_gate) -> None:
    resp = await client.post("/api/connectors", json=_stub_payload())
    assert resp.status_code == 201
    body = resp.json()
    assert body["secrets"]["token"] != "s3cr3t-token-value"
    assert "s3cr3t-token-value" not in resp.text

    got = await client.get(f"/api/connectors/{body['id']}")
    assert got.status_code == 200
    assert "s3cr3t-token-value" not in got.text


async def test_create_422_does_not_echo_submitted_secret(client: AsyncClient, stub_gate) -> None:
    """Squawk 0143: a validation 422 must not echo the request body (`input`)."""
    sentinel = "SENTINEL-bot-token-0143"
    payload = _stub_payload(secrets={"bot_token": sentinel})
    del payload["name"]
    resp = await client.post("/api/connectors", json=payload)
    assert resp.status_code == 422
    assert sentinel not in resp.text
    assert any(err["loc"] == ["name"] for err in resp.json()["detail"])


async def test_create_rejects_masked_sentinel(client: AsyncClient, stub_gate) -> None:
    resp = await client.post("/api/connectors", json=_stub_payload(secrets={"token": "__MASKED__"}))
    assert resp.status_code == 422


async def test_create_rejects_bad_config_unknown_key(client: AsyncClient, stub_gate) -> None:
    resp = await client.post("/api/connectors", json=_stub_payload(config={"not_a_real_key": 1}))
    assert resp.status_code == 422


async def test_create_rejects_type_not_creatable(client: AsyncClient) -> None:
    """ "stub" is a valid Literal on the model but not creatable without
    the dual gate open (DD-Q2)."""
    resp = await client.post("/api/connectors", json=_stub_payload())
    assert resp.status_code == 422


async def test_create_starts_listener(client: AsyncClient, connected_manager) -> None:
    resp = await client.post("/api/connectors", json=_stub_payload())
    assert resp.status_code == 201
    connector_id = resp.json()["id"]
    await asyncio.sleep(0.05)
    assert StubPlugin.connect_calls == [connector_id]
    assert connected_manager.client_for(connector_id) is not None


# ── update ────────────────────────────────────────────────────────────


async def test_update_unknown_404(client: AsyncClient, stub_gate) -> None:
    resp = await client.put("/api/connectors/no-such-id", json=_stub_payload())
    assert resp.status_code == 404


async def test_update_rejects_bad_config(client: AsyncClient, stub_gate) -> None:
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    resp = await client.put(
        f"/api/connectors/{connector_id}",
        json=_stub_payload(config={"allowlist": {"peers": [1, 2]}}),
    )
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "config",
    [
        {"default_agent": "bot-1"},
        {"channel_map": {"c1": "bot-1"}},
        {"allowlist": {"peers": ["p"]}},
        {"always_listen": ["c1"]},
    ],
)
async def test_every_retired_routing_key_is_a_422_on_create_and_update(
    client: AsyncClient, stub_gate, config
) -> None:
    """Sortie 23 DD2: the config is closed over ``enabled``; the old binding keys (and the
    ``allowlist_peers_base`` merge key) are gone from the routes."""
    resp = await client.post("/api/connectors", json=_stub_payload(config=config))
    assert resp.status_code == 422, resp.text
    assert (await client.get("/api/connectors")).json() == []

    connector_id = (await client.post("/api/connectors", json=_stub_payload())).json()["id"]
    resp = await client.put(f"/api/connectors/{connector_id}", json=_stub_payload(config=config))
    assert resp.status_code == 422, resp.text
    stored = (await client.get(f"/api/connectors/{connector_id}")).json()
    assert stored["config"] == {}


async def test_update_no_longer_merges_or_accepts_allowlist_peers_base(
    client: AsyncClient, stub_gate
) -> None:
    connector_id = (await client.post("/api/connectors", json=_stub_payload())).json()["id"]
    await _make_agent("bot-1")
    await (await _entries_repo()).pair_peer(connector_id, "peer-9", "bot-1")
    resp = await client.put(
        f"/api/connectors/{connector_id}",
        json={**_stub_payload(), "allowlist_peers_base": ["peer-1"]},
    )
    assert resp.status_code == 200  # an unknown top-level key is ignored, never merged
    got = (await client.get(f"/api/connectors/{connector_id}")).json()
    assert got["config"] == {}
    assert [p["peer_id"] for p in got["peers"]] == ["peer-9"]  # a connector save never touches rows


async def test_get_returns_peers_and_channels_with_their_owners(
    client: AsyncClient, stub_gate
) -> None:
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    connector_id = (await client.post("/api/connectors", json=_stub_payload())).json()["id"]
    await _make_agent("bot-1")
    entries = await _entries_repo()
    await entries.pair_peer(connector_id, "p1", "bot-1", name="Alice", username="alice99")
    await entries.pair_peer(connector_id, "p2", None)
    await entries.add_channel(connector_id, "ch-1", "bot-1", always_listen=False)
    await entries.add_channel(connector_id, "ch-2", None)
    await ConnectorDirectoryRepository(await get_connection()).upsert(
        connector_id=connector_id,
        kind="channel",
        platform_id="ch-1",
        thread_id=None,
        display_name="general",
        username=None,
        group_name="Acme",
    )
    got = (await client.get(f"/api/connectors/{connector_id}")).json()
    peers = {p["peer_id"]: p for p in got["peers"]}
    assert set(peers["p1"]) == {
        "peer_id",
        "name",
        "username",
        "agent",
        "paired_at",
        "is_bot",
    }
    assert (peers["p1"]["name"], peers["p1"]["username"], peers["p1"]["agent"]) == (
        "Alice",
        "alice99",
        "bot-1",
    )
    assert (peers["p2"]["name"], peers["p2"]["agent"]) == (None, None)
    channels = {c["channel_id"]: c for c in got["channels"]}
    assert set(channels["ch-1"]) == {"channel_id", "name", "group", "agent", "always_listen"}
    assert channels["ch-1"] == {
        "channel_id": "ch-1",
        "name": "general",
        "group": "Acme",
        "agent": "bot-1",
        "always_listen": False,
    }
    assert channels["ch-2"]["name"] is None and channels["ch-2"]["agent"] is None
    listed = (await client.get("/api/connectors")).json()
    assert [c["id"] for c in listed] == [connector_id] and len(listed[0]["peers"]) == 2


async def test_connector_delete_removes_its_entry_rows(client: AsyncClient, stub_gate) -> None:
    from the_one.db.connection import get_connection

    a = (await client.post("/api/connectors", json=_stub_payload(name="A"))).json()["id"]
    b = (await client.post("/api/connectors", json=_stub_payload(name="B"))).json()["id"]
    entries = await _entries_repo()
    for cid in (a, b):
        await entries.pair_peer(cid, "p1", None)
        await entries.add_channel(cid, "ch-1", None)
    assert (await client.delete(f"/api/connectors/{a}")).status_code == 200
    conn = await get_connection()
    for table in ("connector_peers", "connector_channels"):
        async with conn.execute(f"SELECT connector_id FROM {table}") as cur:
            assert [r[0] for r in await cur.fetchall()] == [b]


async def test_update_restarts_listener(client: AsyncClient, connected_manager) -> None:
    """Old listener stopped, new one started; no stale-credential listener
    survives a save (Edge Cases / AC — PUT restarting semantics)."""
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    await asyncio.sleep(0.05)
    assert len(StubPlugin.connect_calls) == 1

    resp = await client.put(
        f"/api/connectors/{connector_id}",
        json=_stub_payload(name="Renamed", secrets={"token": "brand-new-secret"}),
    )
    assert resp.status_code == 200
    await asyncio.sleep(0.05)

    assert len(StubPlugin.disconnect_calls) == 1  # old listener stopped
    assert len(StubPlugin.connect_calls) == 2  # new listener started
    assert connected_manager.client_for(connector_id) is not None


# ── enabled (AC-8, Mission 23 Flight 3 Leg 2, DD-6) ─────────────────────


async def test_create_with_enabled_false_does_not_start_listener(
    client: AsyncClient, connected_manager
) -> None:
    resp = await client.post(
        "/api/connectors",
        json=_stub_payload(config={"enabled": False}),
    )
    assert resp.status_code == 201
    connector_id = resp.json()["id"]
    await asyncio.sleep(0.05)
    assert StubPlugin.connect_calls == []
    assert connected_manager.client_for(connector_id) is None


async def test_update_disabled_to_enabled_starts_listener(
    client: AsyncClient, connected_manager
) -> None:
    """New effective true covers disabled→enabled — today's stop+start."""
    create = await client.post(
        "/api/connectors",
        json=_stub_payload(config={"enabled": False}),
    )
    connector_id = create.json()["id"]
    await asyncio.sleep(0.05)
    assert connected_manager.client_for(connector_id) is None

    resp = await client.put(
        f"/api/connectors/{connector_id}",
        json=_stub_payload(config={"enabled": True}),
    )
    assert resp.status_code == 200
    await asyncio.sleep(0.05)
    assert len(StubPlugin.connect_calls) == 1
    assert connected_manager.client_for(connector_id) is not None


async def test_update_enabled_to_disabled_stops_only_never_restarts(
    client: AsyncClient, connected_manager
) -> None:
    """New effective false covers enabled→disabled — stop only, NEVER
    start. This is the deviation from the old 'restart-as-today' framing
    (amended leg-2 design review 2026-09-01)."""
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    await asyncio.sleep(0.05)
    assert len(StubPlugin.connect_calls) == 1

    resp = await client.put(
        f"/api/connectors/{connector_id}",
        json=_stub_payload(config={"enabled": False}),
    )
    assert resp.status_code == 200
    await asyncio.sleep(0.05)
    assert len(StubPlugin.disconnect_calls) == 1
    assert len(StubPlugin.connect_calls) == 1  # never restarted
    assert connected_manager.client_for(connector_id) is None


async def test_update_disabled_to_disabled_unrelated_field_does_not_start(
    client: AsyncClient, connected_manager
) -> None:
    """AC-8 trap case: a PUT to an already-disabled connector changing an
    unrelated field must not start a listener. FULL current-config resend
    (mirrors Studio's ``collectPayload()``) — the endpoint's merge is a
    shallow top-level ``dict.update()``, so a partial ``{"config": {...}}``
    body would silently drop ``enabled: false`` and test nothing."""
    create = await client.post(
        "/api/connectors",
        json=_stub_payload(config={"enabled": False}),
    )
    connector_id = create.json()["id"]
    await asyncio.sleep(0.05)
    assert connected_manager.client_for(connector_id) is None

    resp = await client.put(
        f"/api/connectors/{connector_id}",
        json=_stub_payload(name="Renamed", config={"enabled": False}),
    )
    assert resp.status_code == 200
    await asyncio.sleep(0.05)
    assert StubPlugin.connect_calls == []  # never started
    assert connected_manager.client_for(connector_id) is None


# ── doctor distinct disabled state (AC-9) ───────────────────────────────


async def test_doctor_marks_disabled_connector_distinctly(client: AsyncClient, stub_gate) -> None:
    """AC-9: doctor still runs the plugin probe (diagnosis, not traffic) on
    a disabled connector, but the response distinctly marks it disabled."""
    registry.register_for_test("stub", StubPlugin())
    create = await client.post(
        "/api/connectors",
        json=_stub_payload(config={"enabled": False}),
    )
    connector_id = create.json()["id"]

    resp = await client.post(f"/api/connectors/{connector_id}/test")
    assert resp.status_code == 200
    body = resp.json()
    assert body["disabled"] is True
    assert body["status"] == "ok"  # StubPlugin.doctor() still runs diagnosis


async def test_doctor_marks_enabled_connector_not_disabled(client: AsyncClient, stub_gate) -> None:
    registry.register_for_test("stub", StubPlugin())
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]

    resp = await client.post(f"/api/connectors/{connector_id}/test")
    assert resp.json()["disabled"] is False


# ── delete ────────────────────────────────────────────────────────────


async def test_delete_unknown_404(client: AsyncClient, stub_gate) -> None:
    resp = await client.delete("/api/connectors/no-such-id")
    assert resp.status_code == 404


async def test_delete_stops_listener_before_row_dies(
    client: AsyncClient, connected_manager
) -> None:
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    await asyncio.sleep(0.05)

    resp = await client.delete(f"/api/connectors/{connector_id}")
    assert resp.status_code == 200
    assert len(StubPlugin.disconnect_calls) == 1
    assert connected_manager.client_for(connector_id) is None

    got = await client.get(f"/api/connectors/{connector_id}")
    assert got.status_code == 404


async def test_delete_removes_directory_rows_leaves_other_connectors_untouched(
    client: AsyncClient, stub_gate
) -> None:
    """AC-8/DD-1g: deleting a connector removes its ``connector_directory``
    rows via the deterministic DELETE (no FK/cascade, per DD-4); another
    connector's rows are untouched."""
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    create_a = await client.post("/api/connectors", json=_stub_payload(name="A"))
    connector_a = create_a.json()["id"]
    create_b = await client.post("/api/connectors", json=_stub_payload(name="B"))
    connector_b = create_b.json()["id"]

    dir_repo = ConnectorDirectoryRepository(await get_connection())
    await dir_repo.upsert(
        connector_id=connector_a,
        kind="peer",
        platform_id="p1",
        thread_id=None,
        display_name="Alice",
        username=None,
    )
    await dir_repo.upsert(
        connector_id=connector_b,
        kind="peer",
        platform_id="p1",
        thread_id=None,
        display_name="Bob",
        username=None,
    )

    resp = await client.delete(f"/api/connectors/{connector_a}")
    assert resp.status_code == 200

    assert await dir_repo.get(connector_a, "peer", "p1") is None
    assert await dir_repo.get(connector_b, "peer", "p1") is not None


# ── doctor ────────────────────────────────────────────────────────────


async def test_doctor_404_unknown(client: AsyncClient) -> None:
    resp = await client.post("/api/connectors/no-such-id/test")
    assert resp.status_code == 404


async def test_doctor_no_plugin_registered_is_clean_degraded_report(
    client: AsyncClient,
) -> None:
    """No plugin registered for the type is the NORM this flight (Discord
    lands Flight 3) — a clean degraded/failed report, never a crash."""
    create = await client.post(
        "/api/connectors",
        json={
            "name": "Discord Connector",
            "type": "discord",
            "config": {},
            "secrets": {},
        },
    )
    assert create.status_code == 201
    connector_id = create.json()["id"]

    resp = await client.post(f"/api/connectors/{connector_id}/test")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in ("degraded", "failed")
    assert "no plugin registered" in body["message"]


async def test_doctor_warns_when_nothing_is_switched_on_for_an_agent(
    client: AsyncClient, stub_gate
) -> None:
    """DD12: replaces the ``default_agent`` warnings."""
    registry.register_for_test("stub", StubPlugin())
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    resp = await client.post(f"/api/connectors/{connector_id}/test")
    assert resp.status_code == 200
    warnings = resp.json()["warnings"]
    assert warnings == ["nothing on this connector is switched on for an agent"]
    # a paired person nobody answers, and a channel nobody owns, are still "nothing"
    entries = await _entries_repo()
    await entries.pair_peer(connector_id, "p1", None)
    await entries.add_channel(connector_id, "ch-1", None)
    again = (await client.post(f"/api/connectors/{connector_id}/test")).json()["warnings"]
    assert again == warnings


async def test_doctor_warns_missing_send_tool_then_clean_once_enabled(
    client: AsyncClient, stub_gate
) -> None:
    registry.register_for_test("stub", StubPlugin())
    # `enabled_tools=[]` (empty whitelist) blocks all built-in tools but current_time (M28),
    # including the send tool — `enabled_tools=None` (the plain-create
    # default) would NOT block it, since that whitelist is opt-in-only
    # when unset. See `AgentConfig.is_tool_enabled`'s docstring.
    agent = await client.post("/api/agents", json={"name": "bot-1", "enabled_tools": []})
    assert agent.status_code == 201
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    await (await _entries_repo()).add_channel(connector_id, "ch-1", "bot-1")

    resp = await client.post(f"/api/connectors/{connector_id}/test")
    body = resp.json()
    assert body["status"] == "ok"  # StubPlugin.doctor() defaults to ok
    assert any("send tool" in w for w in body["warnings"])

    await client.put(
        "/api/agents/bot-1",
        json={"name": "bot-1", "enabled_tools": [SEND_TO_PLATFORM_CHANNEL_TOOL_NAME]},
    )
    resp2 = await client.post(f"/api/connectors/{connector_id}/test")
    assert resp2.json()["warnings"] == []


# ── pairing code ──────────────────────────────────────────────────────


async def test_pairing_code_404_unknown_connector(client: AsyncClient) -> None:
    resp = await client.post("/api/connectors/no-such-id/pairing-code")
    assert resp.status_code == 404


async def test_pairing_code_returns_code_and_expiry(client: AsyncClient, connected_manager) -> None:
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    resp = await client.post(f"/api/connectors/{connector_id}/pairing-code")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body["code"], str) and len(body["code"]) > 0
    assert "expires_at" in body


async def test_pairing_code_second_request_replaces_first(
    client: AsyncClient, connected_manager
) -> None:
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    first = (await client.post(f"/api/connectors/{connector_id}/pairing-code")).json()["code"]
    second = (await client.post(f"/api/connectors/{connector_id}/pairing-code")).json()["code"]
    assert first != second
    assert connected_manager.consume_pairing_code(connector_id, first) is None
    assert connected_manager.consume_pairing_code(connector_id, second) is not None


async def test_pairing_code_one_time_consumption_through_http_path(
    client: AsyncClient, connected_manager
) -> None:
    """Full round-trip through the HTTP surface: generate a code via the
    pairing route, submit it via the dual-gated stub inbound seam, and
    assert the peer landed in the connector's ``peers`` — proving consumption
    happened through the real pipeline, not a direct manager call."""
    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    await asyncio.sleep(0.05)  # let the listener connect

    code = (await client.post(f"/api/connectors/{connector_id}/pairing-code")).json()["code"]

    inbound = await client.post(
        "/api/_test/stub/inbound",
        json={
            "connector_id": connector_id,
            "peer_id": "peer-42",
            "text": code,
            "is_dm": True,
        },
    )
    assert inbound.status_code == 200

    got = (await client.get(f"/api/connectors/{connector_id}")).json()
    assert [(p["peer_id"], p["agent"]) for p in got["peers"]] == [("peer-42", None)]

    # Second submission of the same (now-consumed) code is silently a
    # no-op — the peer list does not grow, no duplicate/error.
    await client.post(
        "/api/_test/stub/inbound",
        json={
            "connector_id": connector_id,
            "peer_id": "peer-99",
            "text": code,
            "is_dm": True,
        },
    )
    got_again = (await client.get(f"/api/connectors/{connector_id}")).json()
    assert [p["peer_id"] for p in got_again["peers"]] == ["peer-42"]


async def test_pairing_code_with_an_agent_pairs_the_person_for_that_agent(
    client: AsyncClient, connected_manager
) -> None:
    """DD6: the optional ``{"agent"}`` body is stored with the code and applied on pairing."""
    await _make_agent("bot-1")
    connector_id = (await client.post("/api/connectors", json=_stub_payload())).json()["id"]
    await asyncio.sleep(0.05)
    resp = await client.post(
        f"/api/connectors/{connector_id}/pairing-code", json={"agent": "bot-1"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["agent"] == "bot-1"
    await client.post(
        "/api/_test/stub/inbound",
        json={
            "connector_id": connector_id,
            "peer_id": "peer-7",
            "text": body["code"],
            "is_dm": True,
        },
    )
    got = (await client.get(f"/api/connectors/{connector_id}")).json()
    assert [(p["peer_id"], p["agent"]) for p in got["peers"]] == [("peer-7", "bot-1")]


async def test_pairing_code_body_validates_the_agent(
    client: AsyncClient, connected_manager
) -> None:
    """Unknown agent: a 422; a reserved name: the name-rule 422. Nothing is generated."""
    connector_id = (await client.post("/api/connectors", json=_stub_payload())).json()["id"]
    unknown = await client.post(
        f"/api/connectors/{connector_id}/pairing-code", json={"agent": "no-such-agent"}
    )
    assert unknown.status_code == 422
    assert unknown.json()["detail"][0]["loc"] == ["agent"]
    for reserved in ("default", "GleepGlorp"):
        resp = await client.post(
            f"/api/connectors/{connector_id}/pairing-code", json={"agent": reserved}
        )
        assert resp.status_code == 422
        assert resp.json()["detail"][0]["type"] == "name_rule"
    assert connected_manager.consume_pairing_code(connector_id, "anything") is None
    # an empty body, and an explicit null agent, are both "no agent"
    assert (await client.post(f"/api/connectors/{connector_id}/pairing-code")).json()[
        "agent"
    ] is None
    nulled = await client.post(f"/api/connectors/{connector_id}/pairing-code", json={"agent": None})
    assert nulled.status_code == 200 and nulled.json()["agent"] is None


# ── test seams (DD-10) ───────────────────────────────────────────────


async def test_stub_inbound_seam_409_when_not_connected(client: AsyncClient, stub_gate) -> None:
    resp = await client.post(
        "/api/_test/stub/inbound",
        json={"connector_id": "never-connected", "peer_id": "p", "text": "hi"},
    )
    assert resp.status_code == 409


async def test_stub_inbound_seam_passes_is_bot_through_and_a_bot_never_pairs(
    client: AsyncClient, connected_manager
) -> None:
    """Sortie 24: the optional ``is_bot`` body field reaches ``dispatch_inbound``, where a bot
    with no row is dropped even with the live code, and a bot row reads back ``is_bot``."""
    connector_id = (await client.post("/api/connectors", json=_stub_payload())).json()["id"]
    await asyncio.sleep(0.05)
    code = (await client.post(f"/api/connectors/{connector_id}/pairing-code")).json()["code"]
    body = {"connector_id": connector_id, "peer_id": "bot-1", "text": code, "is_dm": True}
    assert (await client.post("/api/_test/stub/inbound", json=body | {"is_bot": True})).status_code
    assert (await client.get(f"/api/connectors/{connector_id}")).json()["peers"] == []
    # The same code still pairs a person: the bot did not consume it.
    await client.post("/api/_test/stub/inbound", json=body | {"peer_id": "person-1"})
    peers = (await client.get(f"/api/connectors/{connector_id}")).json()["peers"]
    assert [(p["peer_id"], p["is_bot"]) for p in peers] == [("person-1", False)]


async def test_stub_inbound_seam_passes_through_peer_username_into_directory(
    client: AsyncClient, connected_manager
) -> None:
    """AC-4: peer_username flows from the stub seam's optional body field
    (DD-1f passthrough) through ``dispatch_inbound``'s peer hook into the
    directory -- the third of the three ``InboundEnvelope`` construction
    sites."""
    from the_one.db.connection import get_connection
    from the_one.db.repositories import ConnectorDirectoryRepository

    create = await client.post("/api/connectors", json=_stub_payload())
    connector_id = create.json()["id"]
    await _make_agent("bot-1")
    await (await _entries_repo()).pair_peer(connector_id, "peer-1", "bot-1")
    await asyncio.sleep(0.05)

    resp = await client.post(
        "/api/_test/stub/inbound",
        json={
            "connector_id": connector_id,
            "peer_id": "peer-1",
            "peer_name": "Alice",
            "peer_username": "alice99",
            "text": "/new",
            "is_dm": True,
        },
    )
    assert resp.status_code == 200

    dir_repo = ConnectorDirectoryRepository(await get_connection())
    entry = await dir_repo.get(connector_id, "peer", "peer-1")
    assert entry is not None
    assert entry.display_name == "Alice"
    assert entry.username == "alice99"


async def test_stub_outbound_seam_renders_recorded_sends(client: AsyncClient, stub_gate) -> None:
    StubPlugin.outbound_records.append(
        (ChannelTarget(connector_id="c1", channel_id="ch-1"), "hello there")
    )
    resp = await client.get("/api/_test/stub/outbound")
    assert resp.status_code == 200
    records = resp.json()["records"]
    assert records == [
        {"connector_id": "c1", "channel_id": "ch-1", "peer_id": None, "content": "hello there"}
    ]


async def test_stub_outbound_seam_lists_images_only_for_visual_records(
    client: AsyncClient, stub_gate
) -> None:
    import hashlib

    from the_one.connectors.stub import StubVisualRecord
    from the_one.visuals.outbound import OutboundImage

    data = b"\x89PNG-bytes"
    img = OutboundImage("chart-1.png", data, "Revenue", 640, 300, "```chart\n```")
    target = ChannelTarget(connector_id="c1", channel_id="ch-1")
    StubPlugin.outbound_records.append((target, "plain"))
    StubPlugin.outbound_records.append(StubVisualRecord(target, "with chart", [img]))
    records = (await client.get("/api/_test/stub/outbound")).json()["records"]
    assert records[0] == {
        "connector_id": "c1",
        "channel_id": "ch-1",
        "peer_id": None,
        "content": "plain",
    }
    assert records[1]["images"] == [
        {
            "filename": "chart-1.png",
            "title": "Revenue",
            "width": 640,
            "height": 300,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    ]
    assert set(records[1]) == {"connector_id", "channel_id", "peer_id", "content", "images"}
