"""Settings > General > About (sortie 26).

The page shows which build is running and where it keeps its data, from ``GET /api/about``,
with Copy details. Falls in the ``settings`` browser lane (``test_flow_settings_*``). No
snapshot baselines; the clipboard is not read, only the button's own "Copied" text.
"""

from __future__ import annotations

from urllib.parse import urlsplit

import pytest
from browser import _lists, _nav
from playwright.sync_api import Page, expect

from the_one import __version__

pytestmark = pytest.mark.browser

ROUTE = "settings/about"
FACTS = (
    "version",
    "build",
    "started",
    "address",
    "dev-mode",
    "python",
    "os",
    "sqlite",
    "data-dir",
    "schema-version",
)
LINKS = ("release-notes", "repository", "license")


def tid(page: Page, testid: str):
    return page.locator(f'[data-testid="{testid}"]')


def _open(page: Page, base: str) -> None:
    _nav.goto_settled(page, base, ROUTE)
    expect(_lists.settings_page_title(page)).to_have_text("About")


def test_every_fact_is_filled_and_the_version_is_the_running_one(
    app_clean: str, page: Page
) -> None:
    _open(page, app_clean)
    assert page.title() == "Settings — About · GleepGlorp AI"
    expect(page.locator("h1")).to_have_count(1)
    expect(tid(page, "about-page")).not_to_have_attribute("aria-busy", "true")
    expect(tid(page, "about-copy")).to_be_enabled()
    for fact in FACTS:
        value = tid(page, f"about-{fact}")
        expect(value).to_have_count(1)
        expect(value).not_to_have_text("…")
        expect(value).not_to_have_text("")
    expect(tid(page, "about-version")).to_have_text(__version__)
    expect(tid(page, "about-build")).to_have_text("From source")
    # The address is the socket the page was served from, not the settings default.
    expect(tid(page, "about-address")).to_have_text(f"127.0.0.1:{urlsplit(app_clean).port}")
    expect(tid(page, "about-error")).to_be_hidden()


def test_the_page_is_busy_while_the_request_is_pending(app_clean: str, page: Page) -> None:
    held: list = []
    page.route("**/api/about", lambda route: held.append(route))
    _nav.goto(page, app_clean, ROUTE)
    expect(tid(page, "about-page")).to_have_attribute("aria-busy", "true")
    expect(tid(page, "about-version")).to_have_text("…")
    expect(tid(page, "about-copy")).to_be_disabled()
    held[0].continue_()
    expect(tid(page, "about-page")).not_to_have_attribute("aria-busy", "true")
    expect(tid(page, "about-version")).to_have_text(__version__)


def test_links_open_in_the_browser_safely(app_clean: str, page: Page) -> None:
    _open(page, app_clean)
    for name in LINKS:
        link = tid(page, f"about-link-{name}")
        expect(link).to_have_count(1)
        expect(link).to_have_attribute("target", "_blank")
        expect(link).to_have_attribute("rel", "noopener noreferrer")
        expect(link).to_contain_text("(opens in your browser)")
        assert (link.get_attribute("href") or "").startswith(
            "https://github.com/msieurthenardier/the-one"
        )
    # The label is the server's: a plain release has its tag page, any other the list.
    expect(tid(page, "about-link-release-notes")).to_contain_text(
        f"What’s new in {__version__}" if __version__.count(".") == 2 else "All releases"
    )
    href = tid(page, "about-link-license").get_attribute("href")
    assert href.endswith("/blob/main/LICENSE")


def test_copy_details_is_enabled_after_load_and_reports_copied(app_clean: str, page: Page) -> None:
    _open(page, app_clean)
    copy = tid(page, "about-copy")
    expect(copy).to_have_text("Copy details")
    expect(copy).to_be_enabled()
    copy.click()
    expect(copy).to_have_text("Copied")


def test_a_failed_request_keeps_the_version_and_hides_the_rest(app_clean: str, page: Page) -> None:
    page.route(
        "**/api/about",
        lambda route: route.fulfill(
            status=500, body='{"detail":"boom"}', content_type="application/json"
        ),
    )
    _open(page, app_clean)
    expect(tid(page, "about-error")).to_be_visible()
    expect(tid(page, "about-error")).to_contain_text("The app details are unavailable.")
    # The failure is announced: the status sits in a role=alert region that was in the page
    # before the request settled, and the page is no longer busy.
    expect(page.locator('[role="alert"] [data-testid="about-error"]')).to_have_count(1)
    expect(tid(page, "about-page")).not_to_have_attribute("aria-busy", "true")
    expect(tid(page, "about-version")).to_have_text(__version__)
    expect(tid(page, "about-copy")).to_be_hidden()
    for hidden in ("runtime", "data", "project"):
        expect(tid(page, f"about-section-{hidden}")).to_be_hidden()
    for fact in FACTS[1:]:
        expect(tid(page, f"about-{fact}")).to_be_hidden()
    for name in LINKS[1:]:
        expect(tid(page, f"about-link-{name}")).to_be_hidden()
    # The release-notes link needs the facts, so the failed state has none.
    expect(tid(page, "about-link-release-notes")).to_have_count(0)
