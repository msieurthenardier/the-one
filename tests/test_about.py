"""About facts and ``GET /api/about`` (sortie 26)."""

from __future__ import annotations

import platform
import sqlite3
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import the_one
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_memory
from the_one import about
from the_one.about import REPO_URL, gather_about, release_link, release_notes_url
from the_one.config import settings
from the_one.db.schema import CURRENT_VERSION
from the_one.interfaces.web import about_api

KEYS = {
    "version",
    "build",
    "python",
    "os",
    "sqlite",
    "schema_version",
    "data_dir",
    "started_at",
    "host",
    "port",
    "dev_mode",
    "links",
}


@pytest.fixture(autouse=True)
def _fresh_static_facts():
    about._static_facts.cache_clear()
    yield
    about._static_facts.cache_clear()


def _platform(monkeypatch, system, release, machine, mac="") -> None:
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "release", lambda: release)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    monkeypatch.setattr(platform, "mac_ver", lambda: (mac, ("", "", ""), machine))


async def test_every_field() -> None:
    conn = await connect_template_memory()
    try:
        data = await gather_about(conn, ("127.0.0.1", 8491))
    finally:
        await conn.close()
    assert set(data) == KEYS
    assert data["version"] == the_one.__version__
    assert data["build"] == "source"
    assert data["python"] == platform.python_version()
    assert data["sqlite"] == sqlite3.sqlite_version
    assert data["schema_version"] == CURRENT_VERSION
    assert data["data_dir"] == str(settings.data_dir)
    assert data["started_at"].endswith("+00:00")
    assert (data["host"], data["port"]) == ("127.0.0.1", 8491)
    assert data["dev_mode"] is bool(settings.dev_mode)
    assert set(data["links"]) == {"release_notes", "repository", "license"}
    assert data["links"]["release_notes"] == release_link(the_one.__version__)
    assert data["links"]["repository"] == REPO_URL
    assert data["links"]["license"] == {"name": "MIT", "url": f"{REPO_URL}/blob/main/LICENSE"}


async def test_build_is_packaged_when_frozen(monkeypatch) -> None:
    monkeypatch.setattr(about, "is_frozen", lambda: True)
    conn = await connect_template_memory()
    try:
        assert (await gather_about(conn, None))["build"] == "packaged"
    finally:
        await conn.close()


def test_release_links() -> None:
    assert release_notes_url("1.3.0") == f"{REPO_URL}/releases/tag/v1.3.0"
    assert release_notes_url("1.4.0.dev1") == f"{REPO_URL}/releases"


def test_release_link_carries_the_label_the_page_shows() -> None:
    assert release_link("1.3.0") == {
        "name": "What’s new in 1.3.0",
        "url": f"{REPO_URL}/releases/tag/v1.3.0",
    }
    assert release_link("1.4.0.dev1") == {"name": "All releases", "url": f"{REPO_URL}/releases"}


def test_os_linux_keeps_the_full_kernel_release(monkeypatch) -> None:
    _platform(monkeypatch, "Linux", "6.18.58.1-microsoft-standard-WSL2", "x86_64")
    assert about._os_string() == "Linux 6.18.58.1-microsoft-standard-WSL2 (x86_64)"


def test_os_windows(monkeypatch) -> None:
    _platform(monkeypatch, "Windows", "11", "AMD64")
    assert about._os_string() == "Windows 11 (AMD64)"


def test_os_macos(monkeypatch) -> None:
    _platform(monkeypatch, "Darwin", "24.1.0", "arm64", mac="15.1")
    assert about._os_string() == "macOS 15.1 (arm64)"


def test_os_macos_with_an_empty_mac_ver_falls_back_to_darwin(monkeypatch) -> None:
    _platform(monkeypatch, "Darwin", "24.1.0", "arm64", mac="")
    assert about._os_string() == "Darwin 24.1.0 (arm64)"


def test_os_exception_gives_the_system_name_alone(monkeypatch) -> None:
    def boom():
        raise OSError("no")

    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "release", boom)
    assert about._os_string() == "Linux"


@pytest.mark.parametrize(
    "address", [None, ("test", None), ("/run/x.sock", None), ("", 80), (None, 80)]
)
async def test_an_unusable_address_falls_back_to_settings(address, monkeypatch) -> None:
    monkeypatch.setattr(settings, "host", "10.0.0.5")
    monkeypatch.setattr(settings, "port", 9123)
    conn = await connect_template_memory()
    try:
        data = await gather_about(conn, address)
    finally:
        await conn.close()
    assert (data["host"], data["port"]) == ("10.0.0.5", 9123)
    assert isinstance(data["port"], int)


async def test_a_failing_schema_read_gives_none() -> None:
    class Broken:
        def execute(self, *_a, **_k):
            raise sqlite3.OperationalError("no such table: schema_version")

    data = await gather_about(Broken(), None)
    assert data["schema_version"] is None
    assert set(data) == KEYS


async def test_a_null_max_gives_none() -> None:
    conn = await connect_template_memory()
    try:
        await conn.execute("DELETE FROM schema_version")
        assert (await gather_about(conn, None))["schema_version"] is None
    finally:
        await conn.close()


# ── The route ──────────────────────────────────────────────────────────────


@pytest.fixture
def gated_app(tmp_path, monkeypatch):
    from the_one import api_credential
    from the_one.interfaces.web.middleware import CredentialGateMiddleware

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(api_credential, "_cache", {})
    monkeypatch.setattr(api_credential, "_sources", [api_credential.FileCredentialSource()])
    app = FastAPI()
    app.add_middleware(CredentialGateMiddleware)
    app.include_router(about_api.router, prefix="/api")
    return app


async def test_route_requires_the_credential(gated_app) -> None:
    async with AsyncClient(transport=ASGITransport(app=gated_app), base_url="http://test") as c:
        assert (await c.get("/api/about")).status_code == 401


async def test_route_returns_the_facts_with_a_credential(gated_app) -> None:
    conn = await connect_template_memory()
    try:
        with patch("the_one.interfaces.web.api.get_connection", return_value=conn):
            async with AsyncClient(
                transport=ASGITransport(app=gated_app),
                base_url="http://test",
                headers=auth_headers(),
            ) as c:
                resp = await c.get("/api/about")
                assert resp.status_code == 200, resp.text
                data = resp.json()
                assert set(data) == KEYS
                assert isinstance(data["port"], int)
                assert data["schema_version"] == CURRENT_VERSION
    finally:
        await conn.close()


def test_the_router_has_exactly_one_get_route() -> None:
    routes = about_api.router.routes
    assert len(routes) == 1
    assert routes[0].path == "/about"
    assert routes[0].methods == {"GET"}
