"""TokenStorage round-trip tests for MCPSourceTokenStorage."""

from __future__ import annotations

import time
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from tests._schema_template import connect_template_db
from the_one.db.models import MCPSource
from the_one.db.repositories import MCPSourceRepository
from the_one.encryption import Encryptor
from the_one.mcp.oauth.errors import SignInSuperseded
from the_one.mcp.oauth.sign_ins import sign_in_number
from the_one.mcp.oauth.storage import OAUTH_MANAGED_SECRET_KEYS, MCPSourceTokenStorage


@pytest.fixture
async def repo_with_source(tmp_path):
    """An MCPSourceRepository with one seeded streamable-http source."""
    db_path = tmp_path / "oauth-storage-test.db"
    conn = await connect_template_db(db_path)

    encryptor = Encryptor(Fernet.generate_key(), key_path=tmp_path / "test.key")
    repo = MCPSourceRepository(conn, encryptor)
    source = MCPSource(
        id="src-oauth-1",
        name="Remote MCP",
        type="streamable-http",
        config={"url": "https://api.example.com/mcp"},
        secrets={},
    )
    await repo.create(source)
    try:
        yield repo, "src-oauth-1"
    finally:
        await conn.close()


async def test_token_storage_full_contract(repo_with_source, monkeypatch) -> None:
    """A2 — full TokenStorage contract:

    - get-when-absent → None;
    - set/get round-trip with all fields persists access_token,
      refresh_token, token_type, scope, and ``token_expires_at``
      (translated from ``expires_in``);
    - refresh-token rotation overwrites both tokens in one
      ``repo.update``;
    - ``set_tokens(expires_in=None)`` clears any prior epoch;
    - clock translation: write at t0 with ``expires_in=300``, read
      at t0+100 returns ``expires_in=200``;
    - malformed ``token_expires_at`` returns ``expires_in=None``
      rather than crashing;
    - partial state (no refresh_token persisted) round-trips with
      ``refresh_token=None``.
    """
    repo, sid = repo_with_source
    storage = MCPSourceTokenStorage(repo, await repo.get(sid), number=sign_in_number(sid))

    assert await storage.get_tokens() is None

    # Full set
    before = time.time()
    await storage.set_tokens(
        OAuthToken(
            access_token="acc-tok-1",
            token_type="Bearer",
            expires_in=300,
            refresh_token="ref-tok-1",
            scope="read write",
        )
    )
    after = time.time()
    src = await repo.get(sid)
    assert src.secrets["access_token"] == "acc-tok-1"
    assert src.secrets["refresh_token"] == "ref-tok-1"
    assert src.secrets["scope"] == "read write"
    assert src.secrets["token_type"] == "Bearer"
    assert before + 300 - 1 <= src.secrets["token_expires_at"] <= after + 300 + 1
    loaded = await storage.get_tokens()
    assert loaded is not None
    assert loaded.access_token == "acc-tok-1"
    assert loaded.refresh_token == "ref-tok-1"
    assert 295 <= (loaded.expires_in or 0) <= 301

    # Rotation overwrites both
    await storage.set_tokens(
        OAuthToken(access_token="new-acc", refresh_token="new-ref", expires_in=600)
    )
    loaded = await storage.get_tokens()
    assert loaded is not None
    assert loaded.access_token == "new-acc"
    assert loaded.refresh_token == "new-ref"
    assert 595 <= (loaded.expires_in or 0) <= 601

    # expires_in=None clears prior epoch.
    await storage.set_tokens(OAuthToken(access_token="t1", expires_in=None))
    src = await repo.get(sid)
    assert "token_expires_at" not in src.secrets

    # Clock translation
    fake_now = 1_700_000_000.0
    monkeypatch.setattr("the_one.mcp.oauth.storage.time.time", lambda: fake_now)
    await storage.set_tokens(OAuthToken(access_token="a", expires_in=300))
    monkeypatch.setattr("the_one.mcp.oauth.storage.time.time", lambda: fake_now + 100.0)
    loaded = await storage.get_tokens()
    assert loaded is not None
    assert loaded.expires_in == 200
    monkeypatch.undo()

    # Malformed token_expires_at + partial state (no refresh_token).
    src = await repo.get(sid)
    src.secrets = {"access_token": "acc-only", "token_expires_at": "not-a-number"}
    await repo.update(src)
    loaded = await storage.get_tokens()
    assert loaded is not None
    assert loaded.access_token == "acc-only"
    assert loaded.refresh_token is None
    assert loaded.expires_in is None


async def test_set_tokens_leaves_nothing_of_the_earlier_set(repo_with_source) -> None:
    """Sortie 36, DD1: an old refresh token beside a new issuer would go to the wrong server."""
    repo, sid = repo_with_source
    storage = MCPSourceTokenStorage(repo, await repo.get(sid), number=sign_in_number(sid))
    first = OAuthToken(
        access_token="a1",
        refresh_token="r1",
        scope="read",
        expires_in=60,
        bound_issuer="https://one.example",
        bound_client_id="c1",
    )
    await storage.set_tokens(first)
    loaded = await storage.get_tokens()
    assert (loaded.bound_issuer, loaded.bound_client_id) == ("https://one.example", "c1")
    await storage.set_tokens(OAuthToken(access_token="a2"))
    assert (await repo.get(sid)).secrets == {"access_token": "a2", "token_type": "Bearer"}


async def test_a_storage_of_another_address_reads_and_writes_nothing(repo_with_source) -> None:
    repo, sid = repo_with_source
    old = MCPSourceTokenStorage(repo, await repo.get(sid), number=sign_in_number(sid))
    row = await repo.get(sid)
    row.config = {"url": "https://api.example.com/mcp?tenant=2"}
    row.secrets = {"access_token": "new", "dcr_credentials": {"client_id": "x"}}
    await repo.update(row)
    assert await old.get_tokens() is None and await old.get_client_info() is None
    with pytest.raises(SignInSuperseded):
        await old.set_tokens(OAuthToken(access_token="late"))
    with pytest.raises(SignInSuperseded):
        await old.set_client_info(
            OAuthClientInformationFull(client_id="c", redirect_uris=["http://127.0.0.1:1/cb"])
        )
    assert (await repo.get(sid)).secrets == row.secrets
    assert old.tokens_saved is False


async def test_client_info_round_trip(repo_with_source) -> None:
    """A2 — get/set OAuthClientInformationFull through ``dcr_credentials``.

    Verifies that set_client_info persists the OAuthClientInformationFull
    payload and get_client_info returns an equal value.
    """
    repo, sid = repo_with_source
    storage = MCPSourceTokenStorage(repo, await repo.get(sid), number=sign_in_number(sid))

    assert await storage.get_client_info() is None

    info = OAuthClientInformationFull(
        client_id="cid-1",
        client_secret="sek-1",
        redirect_uris=["http://127.0.0.1:8484/api/oauth/callback"],
    )
    await storage.set_client_info(info)

    source = await repo.get(sid)
    assert isinstance(source.secrets["dcr_credentials"], dict)
    assert source.secrets["dcr_credentials"]["client_id"] == "cid-1"

    loaded = await storage.get_client_info()
    assert loaded is not None
    assert loaded.client_id == "cid-1"
    assert loaded.client_secret == "sek-1"
    assert str(loaded.redirect_uris[0]).startswith("http://127.0.0.1:8484/api/oauth/callback")


async def test_set_tokens_writes_only_managed_secret_keys() -> None:
    """`set_tokens` must NOT write a secrets key absent from OAUTH_MANAGED_SECRET_KEYS.

    Fails loud if a future PR adds a `secrets["foo"] = ...` write without also
    updating the frozenset; api.py / streamable_http.py rely on the frozenset
    to strip-and-preserve OAuth state on PUT and to filter non-string values
    out of the merged HTTP-headers dict.
    """
    # Build a stub MCPSource with empty starting secrets.
    src = MCPSource(
        id="src-test",
        name="test",
        type="streamable-http",
        config={"url": "https://example.test/mcp"},
        secrets={},
    )

    # Recording-stub repo: update_in_txn applies the change and keeps the
    # post-write secrets dict for assertion.
    repo = MagicMock()
    written: dict = {}

    async def _capture(source_id, mutate):
        written.update(mutate(src).secrets)

    repo.update_in_txn = _capture

    storage = MCPSourceTokenStorage(repo, src, number=sign_in_number(src.id))
    token = OAuthToken(
        access_token="at",
        token_type="Bearer",
        expires_in=3600,
        refresh_token="rt",
        scope="scope1 scope2",
        bound_issuer="https://as.example.test",
        bound_client_id="cid",
    )
    await storage.set_tokens(token)
    assert set(written) == OAUTH_MANAGED_SECRET_KEYS - {"dcr_credentials"}

    extra_keys = set(written.keys()) - OAUTH_MANAGED_SECRET_KEYS
    assert not extra_keys, (
        f"set_tokens wrote keys outside OAUTH_MANAGED_SECRET_KEYS: {extra_keys}. "
        f"Either update the frozenset or remove the unmanaged write."
    )
