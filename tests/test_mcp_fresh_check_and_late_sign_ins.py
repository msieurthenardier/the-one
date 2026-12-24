"""Sortie 36: every connection check starts fresh, and no sign-in follows a changed address.

Driven through the real routes against ``OAuthASStub``. The races are ordered by ``Gate``
(the server holds its answer until the test releases it), never by sleeping.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from mcp.shared.auth import OAuthToken

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_db
from tests.fixtures.oauth import Gate, OAuthASStub
from the_one.agent.config import AgentConfig
from the_one.db.models import MCPSource
from the_one.db.repositories import (
    AgentMcpToolCacheRepository,
    MCPSourceRepository,
    SQLiteAgentStore,
)
from the_one.encryption import Encryptor
from the_one.interfaces.web.app import _inflight_resume_tasks
from the_one.mcp import _era, _pool
from the_one.mcp.client import MCPClient
from the_one.mcp.errors import MCPAuthRequired, MCPConnectionError
from the_one.mcp.oauth import _state, build_oauth_provider_for_source
from the_one.mcp.oauth.sign_ins import sign_in_number
from the_one.mcp.oauth.storage import OAUTH_MANAGED_SECRET_KEYS, MCPSourceTokenStorage

SID = "src-fresh"
URL = f"/api/mcp-sources/{SID}"
CHECK = f"{URL}/test/connect"
OLD_TOKEN = "old-server-access"
TOOLS = [{"name": "old", "description": "d", "input_schema": {}}]


@pytest.fixture(autouse=True)
async def _clean_state():
    await _pool._clear_for_test()
    _era._clear_for_test()
    _state._pending.clear()
    _state._cancelled.clear()
    yield
    await _pool._clear_for_test()
    _era._clear_for_test()
    _state._pending.clear()
    _state._cancelled.clear()


@pytest.fixture
async def world(tmp_path):
    conn = await connect_template_db(tmp_path / "fresh.db")
    enc = Encryptor(Fernet.generate_key(), key_path=tmp_path / "test.key")
    with (
        patch("the_one.interfaces.web.api.get_connection", return_value=conn),
        patch("the_one.interfaces.web.api.get_encryptor", return_value=enc),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app()),
            base_url="http://test",
            headers=auth_headers(),
        ) as c:
            yield SimpleNamespace(c=c, conn=conn, enc=enc, repo=MCPSourceRepository(conn, enc))
    await conn.close()


def _sign_in(base_url: str, **over) -> dict:
    """A sign-in as this version stores it."""
    return {
        "dcr_credentials": {
            "client_id": "stub-client-1",
            "redirect_uris": ["http://127.0.0.1:8484/api/oauth/callback"],
            "token_endpoint_auth_method": "none",
            "issuer": base_url,
        },
        "access_token": OLD_TOKEN,
        "token_type": "Bearer",
        "refresh_token": "old-server-refresh",
        "token_expires_at": time.time() + 3600,
        "bound_issuer": base_url,
        "bound_client_id": "stub-client-1",
        **over,
    }


async def _seed(world, base_url: str, *, secrets=None, cache=None, headers=None) -> MCPSource:
    config: dict = {"url": f"{base_url}/mcp"}
    if headers:
        config["headers"] = headers
    if cache is not None:
        config["_cache"] = cache
    source = MCPSource(
        id=SID, name="Fresh", type="streamable-http", config=config, secrets=secrets or {}
    )
    await world.repo.create(source)
    return await world.repo.get(SID)


async def _move(world, base_url: str) -> None:
    resp = await world.c.put(URL, json={"config": {"url": f"{base_url}/mcp"}})
    assert resp.status_code == 200, resp.text


async def _sign_out(world) -> None:
    assert (await world.c.delete(f"{URL}/connection")).status_code == 200


async def _flows_done() -> None:
    await asyncio.wait_for(asyncio.gather(*_inflight_resume_tasks, return_exceptions=True), 10)


def _managed(row: MCPSource) -> set[str]:
    return set(row.secrets) & OAUTH_MANAGED_SECRET_KEYS


async def _start_sign_in(world) -> str:
    """Check, get the consent URL, return its state token."""
    body = (await world.c.post(CHECK)).json()
    assert body["status"] == "auth_required", body
    return parse_qs(urlsplit(body["consent_url"]).query)["state"][0]


@asynccontextmanager
async def _held_check(world, gate: Gate):
    """A check whose request is waiting in the server; yields the running call."""
    task = asyncio.create_task(world.c.post(CHECK))
    try:
        await gate.wait_arrived()
        yield task
    finally:
        gate.release.set()
        await asyncio.wait({task}, timeout=15)


# --- renewal (DD1) ------------------------------------------------------------------------


async def _expire(world, *, drop=()) -> MCPSource:
    row = await world.repo.get(SID)
    row.secrets = {k: v for k, v in row.secrets.items() if k not in drop}
    row.secrets.update(access_token="expired-token", token_expires_at=time.time() - 60)
    await world.repo.update(row)
    return await world.repo.get(SID)


async def _connect_like_the_pool(world, source: MCPSource) -> None:
    """A fresh provider that can't ask the user, as after a restart."""
    provider = build_oauth_provider_for_source(
        source, world.repo, "chat-1", interactive=False, sign_in_number=sign_in_number(SID)
    )

    async def run() -> None:
        async with MCPClient(source, auth_provider=provider) as client:
            await client.list_tools()

    await asyncio.create_task(run())


async def test_a_sign_in_stored_by_this_version_renews_and_one_from_2_3_needs_a_new_one(
    world,
) -> None:
    with OAuthASStub() as stub:
        await _seed(world, stub.base_url)
        state = await _start_sign_in(world)
        assert _state.resolve(state, "fake-auth-code", state, stub.base_url)
        await _flows_done()
        row = await world.repo.get(SID)
        assert row.secrets["bound_issuer"].rstrip("/") == stub.base_url
        assert row.secrets["bound_client_id"] == "stub-client-1"

        source = await _expire(world)
        await _connect_like_the_pool(world, source)
        assert stub.token_requests == ["authorization_code", "refresh_token"]
        assert "Bearer expired-token" not in stub.credentials_seen
        assert (await world.repo.get(SID)).secrets["access_token"] == "stub-access-token"

        source = await _expire(world, drop=("bound_issuer", "bound_client_id"))
        with pytest.raises(MCPAuthRequired):
            await _connect_like_the_pool(world, source)


# --- a changed address and a sign-out (DD7) -----------------------------------------------


async def test_a_new_address_never_receives_the_old_sign_in(world) -> None:
    """No ``_cache`` on the row: the sign-in goes whether or not there is one."""
    with OAuthASStub() as old, OAuthASStub() as new:
        await _seed(
            world, old.base_url, secrets={**_sign_in(old.base_url), "X-Api-Key": "users-key"}
        )
        await _move(world, new.base_url)
        row = await world.repo.get(SID)
        assert row.secrets == {"X-Api-Key": "users-key"}
        await world.c.post(CHECK)
        assert new.mcp_requests and set(new.credentials_seen) == {None}


@pytest.mark.parametrize("ending", ["moved", "signed_out"])
async def test_a_sign_in_that_finishes_late_stores_nothing(world, ending) -> None:
    gate = Gate()
    with OAuthASStub(token_gate=gate) as old, OAuthASStub() as new:
        await _seed(world, old.base_url)
        state = await _start_sign_in(world)
        assert _state.resolve(state, "fake-auth-code", state, old.base_url)
        await gate.wait_arrived()  # the code is being exchanged
        await (_move(world, new.base_url) if ending == "moved" else _sign_out(world))
        saved = await world.repo.get(SID)
        gate.release.set()
        await _flows_done()

        row = await world.repo.get(SID)
        assert old.token_requests == ["authorization_code"]
        assert _managed(row) == set()
        assert row.config == saved.config and row.updated_at == saved.updated_at
        await world.c.post(CHECK)
        assert "Bearer stub-access-token" not in new.credentials_seen


@pytest.mark.parametrize("ending", ["moved", "signed_out"])
async def test_a_sign_in_still_waiting_for_the_user_is_ended(world, ending) -> None:
    """Otherwise the sign-in window would say "successful" for a sign-in that is not kept."""
    with OAuthASStub() as old, OAuthASStub() as new:
        await _seed(world, old.base_url)
        state = await _start_sign_in(world)
        await (_move(world, new.base_url) if ending == "moved" else _sign_out(world))
        assert _state.resolve(state, "fake-auth-code", state, old.base_url) is False
        await _flows_done()
        assert old.token_requests == []


@pytest.mark.parametrize("ending", ["moved", "signed_out"])
async def test_a_renewal_that_finishes_late_stores_nothing_and_fails(world, ending) -> None:
    gate = Gate()
    with OAuthASStub(token_gate=gate) as old, OAuthASStub() as new:
        expired = _sign_in(old.base_url, token_expires_at=time.time() - 60)
        source = await _seed(world, old.base_url, secrets=expired)
        renewing = asyncio.create_task(_connect_like_the_pool(world, source))
        await gate.wait_arrived()
        await (_move(world, new.base_url) if ending == "moved" else _sign_out(world))
        saved = await world.repo.get(SID)
        gate.release.set()
        with pytest.raises(MCPAuthRequired):
            await renewing

        assert old.token_requests == ["refresh_token"]
        row = await world.repo.get(SID)
        assert _managed(row) == set()
        assert row.config == saved.config and row.updated_at == saved.updated_at
        await world.c.post(CHECK)
        assert "Bearer stub-access-token" not in new.credentials_seen


async def test_sign_out_keeps_a_save_that_lands_while_it_runs(world, monkeypatch) -> None:
    """Closing the connections takes a while; a save in that time must survive."""
    await _seed(world, "https://a.example", secrets=_sign_in("https://a.example"))
    real = _pool._evict_all_for_source
    saves: list[int] = []

    async def closing(source_id):
        if not saves:
            saves.append(1)
            config = {"url": "https://a.example/mcp", "headers": {"X-New": "1"}}
            assert (await world.c.put(URL, json={"config": config})).status_code == 200
        return await real(source_id)

    monkeypatch.setattr(_pool, "_evict_all_for_source", closing)
    await _sign_out(world)
    row = await world.repo.get(SID)
    assert saves and row.config["headers"] == {"X-New": "1"}
    assert _managed(row) == set()


# --- every check starts fresh (DD4) -------------------------------------------------------


async def _with_agent_list(world) -> AgentMcpToolCacheRepository:
    store = SQLiteAgentStore(world.conn, world.enc)
    await store.save(AgentConfig(name="helper", system_prompt="p"))
    async with world.conn.execute("SELECT updated_at FROM agents WHERE name='helper'") as cur:
        updated_at = (await cur.fetchone())[0]
    lists = AgentMcpToolCacheRepository(world.conn)
    assert await lists.put_if_unchanged("helper", SID, TOOLS, updated_at)
    return lists


async def test_a_check_closes_connections_and_forgets_the_protocol_before_it_asks(
    world, monkeypatch
) -> None:
    order: list = []
    real = _pool._evict_all_for_source

    async def closing(source_id):
        order.append("close")
        return await real(source_id)

    async def probe(url, *, request_headers=None, timeout=5.0):
        order.append(("probe", _era.era_for(SID)))
        return "error"

    monkeypatch.setattr(_pool, "_evict_all_for_source", closing)
    monkeypatch.setattr("the_one.mcp.transports.streamable_http._probe_auth_posture", probe)
    await _seed(world, "https://a.example")
    _era.remember_era(SID, "2025-06-18")
    assert (await world.c.post(CHECK)).json()["status"] == "error"
    assert order == ["close", ("probe", None)]


async def test_a_server_that_was_open_can_ask_for_a_sign_in(world) -> None:
    """The stored posture is no shortcut."""
    with OAuthASStub() as stub:
        await _seed(world, stub.base_url, cache={"auth_posture": "no_auth", "tools": TOOLS})
        await _start_sign_in(world)
        cache = (await world.repo.get(SID)).config["_cache"]
        assert cache["auth_posture"] == "oauth" and cache["tools"] == TOOLS


async def test_a_failed_check_keeps_every_list_and_a_good_one_replaces_them(world) -> None:
    with OAuthASStub(auth_required_methods=set(), mcp_after_signin="rpc_error") as stub:
        await _seed(world, stub.base_url, cache={"auth_posture": "no_auth", "tools": TOOLS})
        lists = await _with_agent_list(world)
        assert (await world.c.post(CHECK)).json()["status"] == "error"
        cache = (await world.repo.get(SID)).config["_cache"]
        assert cache["tools"] == TOOLS and cache["last_check"]["status"] == "error"
        assert len(await lists.list_all()) == 1
        assert _era.era_for(SID) is None

        stub.config["mcp_after_signin"] = "ok"
        assert (await world.c.post(CHECK)).json()["status"] == "ok"
        cache = (await world.repo.get(SID)).config["_cache"]
        assert [t["name"] for t in cache["tools"]] == ["echo"]
        assert await lists.list_all() == []
        assert _era.era_for(SID) == cache["protocol_version"]


async def test_a_server_that_does_not_answer_keeps_its_sign_in(world, monkeypatch) -> None:
    monkeypatch.setattr("the_one.mcp.MCP_DEFAULT_TIMEOUT_SECONDS", 0.5)
    gate = Gate()
    with OAuthASStub(mcp_gate=gate) as stub:
        secrets = _sign_in(stub.base_url)
        await _seed(world, stub.base_url, secrets=secrets)
        try:
            body = (await world.c.post(CHECK)).json()
        finally:
            gate.release.set()
        assert body["status"] == "error" and "did not respond" in body["error"], body
        assert (await world.repo.get(SID)).secrets == secrets
        assert stub.registrations == []


@pytest.mark.parametrize("outage", ["503", "429", "metadata", "no answer"])
async def test_a_sign_in_server_that_is_down_does_not_sign_the_user_out(
    world, monkeypatch, outage
) -> None:
    """The renewal fails for a passing reason: the sign-in stays, the check says so, and the
    next one renews."""
    gate = Gate()
    if outage == "no answer":
        monkeypatch.setattr("the_one.mcp.MCP_DEFAULT_TIMEOUT_SECONDS", 1.0)
    down = {
        "503": {"refresh_status": 503},
        "429": {"refresh_status": 429},
        "metadata": {"metadata_status": 503},
        "no answer": {"token_gate": gate},
    }[outage]
    with OAuthASStub(**down) as stub:
        await _seed(world, stub.base_url, secrets=_sign_in(stub.base_url))
        source = await _expire(world)
        try:
            body = (await world.c.post(CHECK)).json()
        finally:
            gate.release.set()
        assert body["status"] == "error" and "could not be renewed" in body["error"], body
        assert (await world.repo.get(SID)).secrets == source.secrets
        assert stub.registrations == []

        if outage == "no answer":
            return
        with pytest.raises(MCPConnectionError, match="could not be renewed"):
            await _connect_like_the_pool(world, source)
        for key in down:
            del stub.config[key]
        assert (await world.c.post(CHECK)).json()["status"] == "ok"
        assert (await world.repo.get(SID)).secrets["access_token"] == "stub-access-token"


@pytest.mark.parametrize("status", [400, 401])
async def test_a_refused_renewal_asks_for_a_new_sign_in(world, status) -> None:
    with OAuthASStub(refresh_status=status) as stub:
        await _seed(world, stub.base_url, secrets=_sign_in(stub.base_url))
        await _expire(world)
        assert (await world.c.post(CHECK)).json()["status"] == "auth_required"
        assert "refresh_token" not in (await world.repo.get(SID)).secrets


@pytest.mark.parametrize(
    ("stub_config", "drop"),
    [
        ({"first_prm_status": 500}, ("refresh_token",)),
        ({"first_prm_status": 500, "refresh_status": 403}, ()),
        ({"metadata_status": 500}, ("refresh_token",)),
    ],
    ids=["one address fails", "one fails, renewal refused", "no metadata, no refresh token"],
)
async def test_a_sign_in_that_cannot_be_renewed_is_not_kept_for_ever(
    world, stub_config, drop
) -> None:
    """An address that always answers 500 is no passing outage when another one works, or
    when there is nothing to renew: the user is asked to sign in."""
    with OAuthASStub(**stub_config) as stub:
        await _seed(world, stub.base_url, secrets=_sign_in(stub.base_url))
        dead = await _expire(world, drop=drop)
        with pytest.raises(MCPAuthRequired):
            await _connect_like_the_pool(world, dead)
        assert (await world.c.post(CHECK)).json()["status"] == "auth_required"
        assert ("refresh_token" in stub.token_requests) == (not drop)


async def test_a_rejected_key_starts_no_registration(world) -> None:
    with OAuthASStub(bare_401=True) as stub:
        await _seed(
            world,
            stub.base_url,
            secrets={"Authorization": "Bearer revoked-key"},
            cache={"auth_posture": "no_auth"},
        )
        body = (await world.c.post(CHECK)).json()
        assert body["status"] == "error"
        assert body["error"].startswith("MCPCredentialsRejected"), body
        assert stub.registrations == []
        assert (await world.repo.get(SID)).config["_cache"]["auth_posture"] == "no_auth"


# --- an outdated check (DD5) --------------------------------------------------------------


async def _save_header(world, stub) -> None:
    config = {"url": f"{stub.base_url}/mcp", "headers": {"X-New": "1"}}
    assert (await world.c.put(URL, json={"config": config})).status_code == 200


@pytest.mark.parametrize("server_says", ["yes", "no"])
async def test_a_check_of_older_settings_writes_and_clears_nothing(world, server_says) -> None:
    gate = Gate()
    valid = OLD_TOKEN if server_says == "yes" else "another"
    # The refused token can't be renewed either, so only the comparison stops the clearing.
    with OAuthASStub(mcp_gate=gate, valid_token=valid, refresh_status=400) as stub:
        secrets = _sign_in(stub.base_url)
        await _seed(world, stub.base_url, secrets=secrets)
        async with _held_check(world, gate) as running:
            await _save_header(world, stub)
            saved = await world.repo.get(SID)
        body = (await running).json()
        assert body["status"] == "superseded" and body["error"]
        row = await world.repo.get(SID)
        assert row.secrets == secrets
        assert row.config == saved.config and "_cache" not in row.config
        assert _era.era_for(SID) is None
        assert stub.registrations == [] and _state._pending == {}


async def test_a_sign_out_or_a_delete_during_a_check_supersedes_it(world) -> None:
    for ending in ("signed_out", "deleted"):
        gate = Gate()
        with OAuthASStub(mcp_gate=gate, valid_token=OLD_TOKEN) as stub:
            await _seed(world, stub.base_url, secrets=_sign_in(stub.base_url))
            async with _held_check(world, gate) as running:
                if ending == "signed_out":
                    await _sign_out(world)
                else:
                    assert (await world.c.delete(URL)).status_code == 200
            assert (await running).json()["status"] == "superseded"
        if ending == "signed_out":
            row = await world.repo.get(SID)
            assert _managed(row) == set() and "_cache" not in row.config
            assert (await world.c.delete(URL)).status_code == 200


async def test_a_change_just_before_the_sign_in_starts_none(world, monkeypatch) -> None:
    """The row moves on while the old connections close, after the server asked to sign in."""
    with OAuthASStub() as stub:
        await _seed(world, stub.base_url)
        real = _pool._evict_all_for_source
        calls: list[int] = []

        async def closing(source_id):
            calls.append(1)
            if len(calls) == 2:
                await _save_header(world, stub)
            return await real(source_id)

        monkeypatch.setattr(_pool, "_evict_all_for_source", closing)
        assert (await world.c.post(CHECK)).json()["status"] == "superseded"
        assert stub.registrations == [] and _state._pending == {}


@pytest.mark.parametrize("error", ["access_denied", "server_error"])
async def test_the_server_record_names_the_cancelled_sign_in(world, error: str) -> None:
    """The desktop app gets no message from the callback page: the page's poll learns it here."""
    with OAuthASStub() as stub:
        await _seed(world, stub.base_url)
        answers = [(await world.c.post(CHECK)).json() for _ in range(2)]
        ids = [a["sign_in_id"] for a in answers]
        states = [parse_qs(urlsplit(a["consent_url"]).query)["state"][0] for a in answers]
        assert ids[0] != ids[1]
        assert (await world.c.get(URL)).json()["cancelled_sign_in_id"] is None
        params = {"state": states[1], "error": error, "error_description": "said no at idp.test"}
        await world.c.get("/api/oauth/callback", params=params)
        resp = await world.c.get(URL)
        assert resp.json()["cancelled_sign_in_id"] == (ids[1] if error == "access_denied" else None)
        assert not any(secret in resp.text for secret in (*states, "said no"))
        _state.fail_for_source(SID, RuntimeError)
        await _flows_done()


async def test_a_newer_sign_in_is_not_cleared_by_a_check_of_the_old_one(world) -> None:
    """The settings are the same, so only the token tells the two sign-ins apart."""
    gate = Gate()
    with OAuthASStub(mcp_gate=gate, refresh_status=400) as stub:
        source = await _seed(world, stub.base_url, secrets=_sign_in(stub.base_url))
        async with _held_check(world, gate) as running:
            newer = OAuthToken(access_token="newer-access", token_type="Bearer")
            storage = MCPSourceTokenStorage(world.repo, source, number=sign_in_number(SID))
            await storage.set_tokens(newer)
        body = (await running).json()
        assert body["status"] == "error" and "sign-in changed" in body["error"], body
        assert (await world.repo.get(SID)).secrets["access_token"] == "newer-access"
        assert stub.registrations == []
