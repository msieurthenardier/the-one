"""Settings > General > Startup (sortie 27, flight DD8, leg 3).

The page holds the "Start GleepGlorp when I sign in" switch, read from and saved to
``/api/window/autostart``. Every state is driven by stubbing that route with ``page.route``,
except the last test, which asks the real test server (it answers ``no_desktop``). Falls in the
``settings`` browser lane (``test_flow_settings_*``). No snapshot baselines.
"""

from __future__ import annotations

import json

import pytest
from browser import _lists, _nav
from playwright.sync_api import Page, Route, expect

pytestmark = pytest.mark.browser

ROUTE = "settings/startup"

HELP_TRAY = (
    "It starts in the background, in the system tray, so routines run and chats are ready. "
    "Open it from the tray icon."
)
HELP_MAC = (
    "It starts in the background with its icon in the Dock, so routines run and chats are ready."
)
HELP_NO_TRAY = "It opens its window when you sign in, because this desktop has no system tray."
FOOT_WINDOWS = (
    "Saves as soon as you choose. You can also turn it off in Windows Settings, Apps, Startup."
)
FOOT = "Saves as soon as you choose."


def tid(page: Page, testid: str):
    return page.locator(f'[data-testid="{testid}"]')


def flip(page: Page) -> None:
    """Click the switch the way a user does: its input is visually hidden, its track is not."""
    tid(page, "startup-toggle").locator("xpath=ancestor::label[1]").locator(
        ".ui-toggle-track"
    ).click()


def state(platform: str = "windows", enabled: bool = False, tray: bool = True, **kw) -> dict:
    out = {
        "supported": True,
        "enabled": enabled,
        "reason": None,
        "platform": platform,
        "tray": tray,
    }
    out.update(kw)
    return out


class Stub:
    """Stubs GET and PUT /api/window/autostart; records each PUT body."""

    def __init__(self, page: Page, get: dict | None, *, get_status: int = 200) -> None:
        self.get = get
        self.get_status = get_status
        self.puts: list[dict] = []
        self.put_status = 200
        self.put_body: dict | None = None
        page.route("**/api/window/autostart", self._handle)

    def _handle(self, route: Route) -> None:
        req = route.request
        if req.method == "PUT":
            body = json.loads(req.post_data or "{}")
            self.puts.append(body)
            if self.put_status != 200:
                route.fulfill(status=self.put_status, json=self.put_body or {})
                return
            route.fulfill(json=self.put_body or {**(self.get or {}), "enabled": body["enabled"]})
            return
        if self.get_status != 200:
            route.fulfill(status=self.get_status, json={"detail": "boom"})
            return
        route.fulfill(json=self.get)


def _open(page: Page, base: str) -> None:
    _nav.goto_settled(page, base, ROUTE)
    expect(_lists.settings_page_title(page)).to_have_text("Startup")


def test_supported_off_on_windows(app_clean: str, page: Page) -> None:
    Stub(page, state("windows", enabled=False))
    _open(page, app_clean)
    assert page.title() == "Settings — Startup · GleepGlorp AI"
    expect(page.locator("h1")).to_have_count(1)
    expect(page.locator("#admin-startup-heading")).to_have_text("Startup")
    expect(
        page.get_by_text("Choose whether GleepGlorp starts on its own", exact=False)
    ).to_be_visible()
    toggle = tid(page, "startup-toggle")
    expect(toggle).to_be_enabled()
    expect(toggle).not_to_be_checked()
    expect(page.get_by_label("Start GleepGlorp when I sign in")).to_have_count(1)
    expect(tid(page, "startup-help")).to_have_text(HELP_TRAY)
    expect(tid(page, "startup-foot")).to_have_text(FOOT_WINDOWS)
    expect(tid(page, "startup-unavailable")).to_have_count(0)
    expect(tid(page, "startup-error")).to_be_empty()
    # Startup is the second General link, right after Appearance.
    links = page.locator('[data-testid^="settings-nav-"]')
    ids = [links.nth(i).get_attribute("data-testid") for i in range(links.count())]
    assert ids.index("settings-nav-startup") == ids.index("settings-nav-appearance") + 1


def test_the_switch_is_disabled_until_the_get_answers(app_clean: str, page: Page) -> None:
    held: list[Route] = []
    page.route("**/api/window/autostart", lambda r: held.append(r))
    _nav.goto(page, app_clean, ROUTE)
    toggle = tid(page, "startup-toggle")
    expect(toggle).to_be_disabled()
    expect(tid(page, "startup-page")).to_have_attribute("aria-busy", "true")
    expect(tid(page, "startup-help")).to_have_count(0)
    held[0].fulfill(json=state("windows"))
    expect(toggle).to_be_enabled()
    expect(tid(page, "startup-help")).to_be_visible()


def test_toggling_on_sends_put_and_shows_checked(app_clean: str, page: Page) -> None:
    stub = Stub(page, state("windows", enabled=False))
    _open(page, app_clean)
    toggle = tid(page, "startup-toggle")
    flip(page)
    expect(toggle).to_be_checked()
    expect(toggle).to_be_enabled()
    assert stub.puts == [{"enabled": True}]
    expect(tid(page, "startup-error")).to_be_empty()


def test_save_failure_reverts_the_switch_and_shows_the_error(app_clean: str, page: Page) -> None:
    stub = Stub(page, state("windows", enabled=False))
    stub.put_status = 500
    stub.put_body = {"detail": "Registry write refused"}
    _open(page, app_clean)
    toggle = tid(page, "startup-toggle")
    flip(page)
    error = tid(page, "startup-error")
    expect(error).to_contain_text("Couldn’t turn on start at sign-in. The switch is back to off.")
    expect(error).to_have_attribute("role", "alert")
    expect(toggle).not_to_be_checked()
    expect(toggle).to_be_enabled()
    details = tid(page, "startup-error-details")
    expect(details).to_contain_text("Technical details")
    assert details.evaluate("e => e.open") is False
    expect(error.get_by_text("Registry write refused")).to_be_hidden()
    details.locator("summary").click()
    expect(error.get_by_text("Registry write refused")).to_be_visible()
    # A later success clears the error and keeps the switch on.
    stub.put_status = 200
    stub.put_body = None
    flip(page)
    expect(toggle).to_be_checked()
    expect(error).to_be_empty()
    assert stub.puts == [{"enabled": True}, {"enabled": True}]


def test_switch_keeps_focus_after_a_successful_and_a_failed_save(
    app_clean: str, page: Page
) -> None:
    stub = Stub(page, state("windows", enabled=False))
    _open(page, app_clean)
    toggle = tid(page, "startup-toggle")
    flip(page)
    expect(toggle).to_be_checked()
    expect(toggle).to_be_focused()
    stub.put_status = 500
    stub.put_body = {"detail": "Registry write refused"}
    flip(page)
    expect(tid(page, "startup-error")).to_contain_text("Couldn’t turn off")
    expect(toggle).to_be_enabled()
    expect(toggle).to_be_focused()


def test_the_switch_is_described_by_the_help_and_foot_lines(app_clean: str, page: Page) -> None:
    Stub(page, state("windows", enabled=False))
    _open(page, app_clean)
    expect(tid(page, "startup-help")).to_be_visible()
    ids = tid(page, "startup-toggle").get_attribute("aria-describedby").split()
    assert ids == [
        tid(page, "startup-help").get_attribute("id"),
        tid(page, "startup-foot").get_attribute("id"),
    ]


def test_turning_off_failure_names_the_direction(app_clean: str, page: Page) -> None:
    stub = Stub(page, state("windows", enabled=True))
    stub.put_status = 409
    stub.put_body = {"detail": "nope"}
    _open(page, app_clean)
    toggle = tid(page, "startup-toggle")
    expect(toggle).to_be_checked()
    flip(page)
    expect(tid(page, "startup-error")).to_contain_text(
        "Couldn’t turn off start at sign-in. The switch is back to on."
    )
    expect(toggle).to_be_checked()


def test_the_response_refreshes_the_help_line(app_clean: str, page: Page) -> None:
    stub = Stub(page, state("linux", enabled=False, tray=True))
    stub.put_body = state("linux", enabled=True, tray=False)
    _open(page, app_clean)
    expect(tid(page, "startup-help")).to_have_text(HELP_TRAY)
    flip(page)
    expect(tid(page, "startup-help")).to_have_text(HELP_NO_TRAY)


def test_macos_copy(app_clean: str, page: Page) -> None:
    Stub(page, state("macos", enabled=True))
    _open(page, app_clean)
    expect(tid(page, "startup-toggle")).to_be_checked()
    expect(tid(page, "startup-help")).to_have_text(HELP_MAC)
    expect(tid(page, "startup-foot")).to_have_text(FOOT)


def test_linux_with_a_tray(app_clean: str, page: Page) -> None:
    Stub(page, state("linux", tray=True))
    _open(page, app_clean)
    expect(tid(page, "startup-help")).to_have_text(HELP_TRAY)
    expect(tid(page, "startup-foot")).to_have_text(FOOT)


def test_linux_without_a_tray(app_clean: str, page: Page) -> None:
    Stub(page, state("linux", tray=False))
    _open(page, app_clean)
    expect(tid(page, "startup-help")).to_have_text(HELP_NO_TRAY)
    expect(tid(page, "startup-foot")).to_have_text(FOOT)


@pytest.mark.parametrize(
    ("platform", "reason", "sentence"),
    [
        ("windows", "no_desktop", "Start at sign-in is set in the GleepGlorp desktop app."),
        (
            "linux",
            "source",
            "Start at sign-in is available in the installed app, not when GleepGlorp runs "
            "from source.",
        ),
        ("macos", "not_installed", "Move GleepGlorp to Applications to start it at sign-in."),
        (
            "linux",
            "not_installed",
            "Start at sign-in needs GleepGlorp installed from its .deb package or AppImage.",
        ),
    ],
)
def test_unsupported_reasons_render_no_switch(
    app_clean: str, page: Page, platform: str, reason: str, sentence: str
) -> None:
    Stub(page, state(platform, supported=False, reason=reason))
    _open(page, app_clean)
    expect(page.locator("#admin-startup-heading")).to_have_text("Startup")
    expect(tid(page, "startup-unavailable")).to_have_text(sentence)
    expect(tid(page, "startup-toggle")).to_have_count(0)
    expect(tid(page, "startup-help")).to_have_count(0)
    expect(tid(page, "startup-foot")).to_have_count(0)


def test_get_failure_shows_the_unavailable_sentence(app_clean: str, page: Page) -> None:
    Stub(page, None, get_status=500)
    _open(page, app_clean)
    expect(tid(page, "startup-unavailable")).to_have_text(
        "Start at sign-in settings are unavailable."
    )
    expect(tid(page, "startup-toggle")).to_have_count(0)
    expect(page.locator("#admin-startup-heading")).to_have_text("Startup")


def test_the_real_server_answers_no_desktop(app_clean: str, page: Page) -> None:
    # Nothing is stubbed: the test server runs `serve`, not the desktop app.
    _open(page, app_clean)
    expect(tid(page, "startup-unavailable")).to_have_text(
        "Start at sign-in is set in the GleepGlorp desktop app."
    )
    expect(tid(page, "startup-toggle")).to_have_count(0)
