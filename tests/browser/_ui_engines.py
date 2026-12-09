"""Engine-parametrized browser fixtures and the disk harness for the
``App.ui`` control-library contract tests (M25 F1 L1, DD9).

Fixture family (names deliberately avoid every pytest-playwright 0.7.2 name:
``browser_name``, ``browser_type``, ``browser``, ``page``, ``context``,
``playwright``, ``browser_context_args``, ``browser_type_launch_args``):

- ``engine_browser`` - module-scoped, params ``chromium`` / ``webkit``. WebKit is
  launched lazily (only when a webkit param runs). After launch it runs
  ``about:blank`` + ``evaluate("1")``; a crash there is a launch failure too.
- ``engine_page`` - function-scoped page on ``engine_browser``; records the
  launched engine name and version (``record_property`` + a printed line, so it
  shows in ``-rA`` output - ``report-what-you-got``).

Every test using the family must carry ``@pytest.mark.browser``.

WebKit skip/require policy (a pure function, :func:`webkit_policy`):

- ``THE_ONE_REQUIRE_WEBKIT`` unset: a launch failure SKIPS the webkit param, with
  the failure in the reason.
- ``THE_ONE_REQUIRE_WEBKIT=1``: the same failure FAILS.
- ``THE_ONE_WEBKIT_FORCE_UNAVAILABLE=1``: TEST-ONLY seam. Makes the launch count
  as failed so the skip path can be demonstrated on a host where WebKit works.

Engine selection (M39 F4 DD1): ``THE_ONE_TEST_ENGINES`` (comma list of ``chromium`` /
``webkit``; unset means both) sets :data:`ENGINES`, so a Chromium-only run collects no
``[webkit`` params and launches no WebKit. See :func:`engines_from_env`.

Userland WebKit (no sudo; see ``scripts/setup-webkit-userland.sh``): when
``$THE_ONE_WEBKIT_DEPS`` (default ``~/.cache/the-one-webkit-deps``) holds the
generated ``webkit-wrapper.sh``, the WebKit launch uses it as ``executable_path``
and gets ``GST_PLUGIN_PATH`` through ``launch(env=...)``. A wrapper is needed
because Playwright's bundled MiniBrowser script overwrites ``LD_LIBRARY_PATH``.
Neither ``os.environ`` nor any chromium launch is touched.

Disk harness (:func:`load_harness`): loads static assets WITHOUT spawning the app.
Load order is derived from ``static/index.html`` (never a hardcoded file list):
the ``@layer`` order statement first, then every ``/static/css/*.css`` link, then
``icons.js``, then every ``/static/js/ui/*.js`` script, then a themed root.
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import NamedTuple

import pytest
from browser._harness_doc import (  # noqa: F401 - re-exported for the contract tests
    INDEX_HTML,
    STATIC_DIR,
    harness_document,
    index_css_paths,
    index_layer_statement,
    index_ui_script_paths,
)
from playwright.sync_api import Browser, Page, Playwright

ENGINES_ENV = "THE_ONE_TEST_ENGINES"
ALL_ENGINES = ("chromium", "webkit")


def engines_from_env(env: Mapping[str, str]) -> list[str]:
    """The engines to parametrize over, from ``THE_ONE_TEST_ENGINES`` (M39 F4 DD1).

    Absent (``name not in env``) means both. Otherwise a comma list of exactly the
    lowercase names ``chromium`` and ``webkit`` (whitespace around a name trimmed),
    returned in canonical order with duplicates removed. A set-but-empty value, an
    empty element or any other name raises ``ValueError`` naming the variable, so a
    typo fails loudly instead of running nothing. ``scripts/run-tests.sh``
    ``parse_engines`` applies the same rules (pinned by
    ``tests/test_run_tests_lanes.py``)."""
    if ENGINES_ENV not in env:
        return list(ALL_ENGINES)
    raw = env[ENGINES_ENV]
    names = [part.strip() for part in raw.split(",")]
    for name in names:
        if name not in ALL_ENGINES:
            raise ValueError(
                f"{ENGINES_ENV}={raw!r}: expected a comma list of "
                f"{' and '.join(ALL_ENGINES)}, got {name!r}"
            )
    return [engine for engine in ALL_ENGINES if engine in names]


ENGINES = engines_from_env(os.environ)

REQUIRE_ENV = "THE_ONE_REQUIRE_WEBKIT"
FORCE_UNAVAILABLE_ENV = "THE_ONE_WEBKIT_FORCE_UNAVAILABLE"
DEPS_ENV = "THE_ONE_WEBKIT_DEPS"


class PolicyResult(NamedTuple):
    kind: str  # "ok" | "skip" | "fail"
    reason: str


def webkit_policy(env: Mapping[str, str], launch_error: str | None) -> PolicyResult:
    """Pure skip/require decision for a WebKit launch.

    ``launch_error`` is None when WebKit launched and passed its smoke check, else
    the failure text. ``THE_ONE_WEBKIT_FORCE_UNAVAILABLE=1`` turns a success into a
    failure (test-only seam)."""
    if env.get(FORCE_UNAVAILABLE_ENV) == "1" and launch_error is None:
        launch_error = f"forced unavailable ({FORCE_UNAVAILABLE_ENV}=1)"
    if launch_error is None:
        return PolicyResult("ok", "")
    if env.get(REQUIRE_ENV) == "1":
        return PolicyResult(
            "fail", f"WebKit required ({REQUIRE_ENV}=1) but unavailable: {launch_error}"
        )
    return PolicyResult("skip", f"WebKit unavailable: {launch_error}")


REQUIRE_ISOLATED_ENV = "THE_ONE_REQUIRE_ISOLATED_CHROMIUM"
FORCE_NOT_ISOLATED_ENV = "THE_ONE_ISOLATED_CHROMIUM_FORCE_UNAVAILABLE"


def isolated_chromium_policy(env: Mapping[str, str], problem: str | None) -> PolicyResult:
    """Pure skip/require decision for the isolating-Chromium widget test (squawk 0348).

    ``problem`` is None when an isolating Chromium launched and showed the early 0 width, else
    why not. ``THE_ONE_REQUIRE_ISOLATED_CHROMIUM=1`` turns the skip into a failure;
    ``THE_ONE_ISOLATED_CHROMIUM_FORCE_UNAVAILABLE=1`` is a TEST-ONLY seam that counts as a problem.
    """
    if problem is None and env.get(FORCE_NOT_ISOLATED_ENV) == "1":
        problem = f"forced unavailable ({FORCE_NOT_ISOLATED_ENV}=1)"
    if problem is None:
        return PolicyResult("ok", "")
    if env.get(REQUIRE_ISOLATED_ENV) == "1":
        return PolicyResult(
            "fail", f"isolating Chromium required ({REQUIRE_ISOLATED_ENV}=1) but: {problem}"
        )
    return PolicyResult("skip", problem)


def _deps_dir() -> Path:
    return Path(os.environ.get(DEPS_ENV) or Path.home() / ".cache" / "the-one-webkit-deps")


def _webkit_launch_kwargs() -> dict:
    """Launch kwargs for WebKit; userland wrapper + gst env only when set up."""
    deps = _deps_dir()
    wrapper = deps / "webkit-wrapper.sh"
    if not wrapper.is_file():
        return {}
    gst = next(iter(sorted((deps / "root").glob("usr/lib/*/gstreamer-1.0"))), None)
    env = dict(os.environ)
    if gst is not None:
        env["GST_PLUGIN_PATH"] = str(gst)
    return {"executable_path": str(wrapper), "env": env}


def _launch(playwright: Playwright, engine: str) -> Browser:
    if engine == "chromium":
        return playwright.chromium.launch(headless=True)
    return playwright.webkit.launch(headless=True, **_webkit_launch_kwargs())


def _smoke(browser: Browser) -> None:
    page = browser.new_page()
    try:
        page.goto("about:blank")
        assert page.evaluate("1") == 1
    finally:
        page.close()


@pytest.fixture(scope="module", params=ENGINES, ids=ENGINES)
def engine_browser(
    request: pytest.FixtureRequest, playwright_instance: Playwright
) -> Iterator[Browser]:
    """The launched engine, per param. Uses conftest's module-scoped
    ``playwright_instance`` so no second driver is started."""
    engine: str = request.param
    browser: Browser | None = None
    error: str | None = None
    if engine == "webkit" and os.environ.get(FORCE_UNAVAILABLE_ENV) == "1":
        error = None  # policy applies the force below without paying for a launch
    else:
        try:
            browser = _launch(playwright_instance, engine)
            _smoke(browser)
        except Exception as exc:  # noqa: BLE001 - any launch/smoke failure counts
            error = str(exc).strip().splitlines()[-1][:300] if str(exc).strip() else repr(exc)
            if browser is not None:
                try:
                    browser.close()
                except Exception:  # noqa: BLE001
                    pass
                browser = None
    if engine == "webkit":
        result = webkit_policy(os.environ, error if browser is None and error else None)
        if result.kind == "skip":
            pytest.skip(result.reason)
        if result.kind == "fail":
            pytest.fail(result.reason)
    elif error is not None:
        pytest.fail(f"{engine} failed to launch: {error}")
    assert browser is not None
    assert browser.browser_type.name == engine, (
        f"asked for {engine}, launched {browser.browser_type.name}"
    )
    try:
        yield browser
    finally:
        browser.close()


@pytest.fixture
def engine_page(engine_browser: Browser, record_property) -> Iterator[Page]:
    name = engine_browser.browser_type.name
    version = engine_browser.version
    record_property("engine", name)
    record_property("engine_version", version)
    print(f"[ui-engine] {name} {version}")
    context = engine_browser.new_context()
    page = context.new_page()
    try:
        yield page
    finally:
        context.close()


# ── Disk harness ────────────────────────────────────────────────────────────


def load_harness(page: Page, theme: str = "dark", url: str | None = None) -> None:
    """Load the harness as one document (M39 F4 L2, DD3; built by ``_harness_doc``).

    ``url is None``: one ``set_content``. ``url`` (M35 F2 L1): one ``goto`` of a real http page
    that serves the same document under the page's own frame policy header (the sink's
    ``/harness``); ``theme`` is appended as a query parameter. Page errors during the load are
    collected and reported if the harness did not come up.

    ``@font-face`` URLs are rewritten to ``url(data:,)`` in the harness document, so no font
    request is made."""
    assert theme in ("dark", "light"), theme
    errors: list[str] = []

    def on_error(exc: object) -> None:
        errors.append(str(exc))

    page.on("pageerror", on_error)
    try:
        if url is None:
            page.set_content(harness_document(theme))
        else:
            page.goto(url + ("&" if "?" in url else "?") + "theme=" + theme)
        ok = page.evaluate("window.__harnessReady === true && !!window.App && !!App.ui")
    finally:
        page.remove_listener("pageerror", on_error)
    assert ok, f"contract harness did not load; page errors: {errors or 'none'}"
