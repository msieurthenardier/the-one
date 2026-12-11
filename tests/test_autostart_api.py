"""``GET`` / ``PUT /api/window/autostart`` (sortie 27 leg 1, AC9)."""

from __future__ import annotations

from typing import Any

import pytest
from starlette.testclient import TestClient

from tests._credential_helpers import auth_headers
from the_one.interfaces.desktop import window_control
from the_one.interfaces.desktop.session_state import state
from the_one.platform import autostart
from the_one.platform.autostart import AutostartError, AutostartStatus

pytestmark = pytest.mark.usefixtures("reset_lifespan_singletons")

URL = "/api/window/autostart"


@pytest.fixture()
def client() -> Any:
    from the_one.interfaces.web.app import app

    with TestClient(app, headers=auth_headers()) as c:
        yield c


class Fake:
    """A stand-in for the module's real functions: a stored on/off flag, no OS access."""

    def __init__(self, monkeypatch, supported=True, reason=None, enabled=False):
        self.st = AutostartStatus(supported, enabled, reason)
        self.calls: list[str] = []
        self.error: Exception | None = None
        monkeypatch.setattr(autostart, "status", lambda: self.st)
        monkeypatch.setattr(autostart, "enable", lambda: self._set(True))
        monkeypatch.setattr(autostart, "disable", lambda: self._set(False))

    def _set(self, on: bool):
        self.calls.append("enable" if on else "disable")
        if self.error:
            raise self.error
        self.st = AutostartStatus(self.st.supported, on, self.st.reason)
        return self.st


def desktop(monkeypatch, mode="window", tray=True):
    monkeypatch.setattr(window_control, "_mode", lambda: mode)
    monkeypatch.setattr(state, "tray_running", tray)


def test_get_has_exactly_the_documented_keys(client, monkeypatch):
    Fake(monkeypatch, enabled=True)
    desktop(monkeypatch, tray=None)
    body = client.get(URL).json()
    assert set(body) == {"supported", "enabled", "reason", "platform", "tray"}
    assert body["supported"] is True and body["enabled"] is True and body["reason"] is None
    assert body["platform"] in ("windows", "linux", "macos")
    assert body["tray"] is None


def test_get_reports_tray_running(client, monkeypatch):
    Fake(monkeypatch)
    desktop(monkeypatch, tray=False)
    assert client.get(URL).json()["tray"] is False


def test_no_desktop_is_checked_before_the_modules_reasons(client, monkeypatch):
    Fake(monkeypatch, supported=False, reason="source")
    desktop(monkeypatch, mode="serve")
    body = client.get(URL).json()
    assert body["supported"] is False and body["reason"] == "no_desktop"


def test_module_reason_when_a_desktop_exists(client, monkeypatch):
    Fake(monkeypatch, supported=False, reason="not_installed")
    desktop(monkeypatch)
    assert client.get(URL).json()["reason"] == "not_installed"


def test_put_toggles_and_returns_the_new_state(client, monkeypatch):
    fake = Fake(monkeypatch)
    desktop(monkeypatch)
    on = client.put(URL, json={"enabled": True})
    assert on.status_code == 200 and on.json()["enabled"] is True
    off = client.put(URL, json={"enabled": False})
    assert off.status_code == 200 and off.json()["enabled"] is False
    assert fake.calls == ["enable", "disable"]


@pytest.mark.parametrize("reason", ["source", "not_installed"])
def test_put_unsupported_is_409(client, monkeypatch, reason):
    fake = Fake(monkeypatch, supported=False, reason=reason)
    desktop(monkeypatch)
    r = client.put(URL, json={"enabled": True})
    assert r.status_code == 409 and reason in r.json()["detail"]
    assert fake.calls == []


def test_put_on_a_serve_session_is_409_even_when_the_module_supports_it(client, monkeypatch):
    fake = Fake(monkeypatch)  # a packaged `the-one serve`: module supported, no desktop
    desktop(monkeypatch, mode="serve")
    r = client.put(URL, json={"enabled": True})
    assert r.status_code == 409 and "no_desktop" in r.json()["detail"]
    assert fake.calls == []


def test_put_os_error_is_500_with_the_message(client, monkeypatch):
    fake = Fake(monkeypatch)
    fake.error = AutostartError("access is denied")
    desktop(monkeypatch)
    r = client.put(URL, json={"enabled": True})
    assert r.status_code == 500 and r.json()["detail"] == "access is denied"


def test_put_status_read_error_after_a_write_is_500_with_the_message(client, monkeypatch):
    fake = Fake(monkeypatch)
    desktop(monkeypatch)

    def status():
        if fake.calls:  # the read after the write fails
            raise AutostartError("status unreadable")
        return fake.st

    monkeypatch.setattr(autostart, "status", status)
    r = client.put(URL, json={"enabled": True})
    assert r.status_code == 500 and r.json()["detail"] == "status unreadable"
    assert fake.calls == ["enable"]


@pytest.mark.parametrize(
    "body",
    [{}, {"enabled": "true"}, {"enabled": 1}, {"enabled": None}, {"enabled": True, "path": "/x"}],
)
def test_put_bad_body_is_422(client, monkeypatch, body):
    fake = Fake(monkeypatch)
    desktop(monkeypatch)
    assert client.put(URL, json=body).status_code == 422
    assert fake.calls == []


def test_both_routes_require_a_credential() -> None:
    from the_one.interfaces.web.app import app

    with TestClient(app) as bare:
        assert bare.get(URL).status_code == 401
        assert bare.put(URL, json={"enabled": True}).status_code == 401


def test_the_handlers_are_plain_def():
    import inspect

    from the_one.interfaces.web import window_api

    assert not inspect.iscoroutinefunction(window_api.window_autostart_get)
    assert not inspect.iscoroutinefunction(window_api.window_autostart_put)
