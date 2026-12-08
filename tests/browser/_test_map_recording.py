"""Usage recording for the browser suite (Mission 39 / Flight 1 / Leg 1).

Off unless ``THE_ONE_TEST_MAP_RAW=<raw dir>`` is set (``make test-map`` sets it). With it
unset every entry point here returns its input unchanged: no wrapper, no CDP session, no
``coverage`` import. With it set, three things are recorded per test file (the key is the
test file read from ``PYTEST_CURRENT_TEST``) into the raw dir:

* (a) the test server runs under ``python -m coverage run`` (``wrap_server``), one data
  file per spawned server under ``py/<key>/``;
* (b) the pytest process records the ``the_one`` lines it runs in-process, one data file per
  test file (``on_test_start``): ``switch_context`` is not used because coverage warns
  that sysmon context data "may be incomplete" (probe result: flight log);
* (c) every Chromium page gets a CDP session with precise function coverage and
  ``Debugger`` script events (``install_playwright_patches``); coverage is taken before the
  page's scripts end and written under ``js/<key>/``.

``marks/<key>/`` holds the markers the builder reads: ``incomplete`` (a killed server or a
failed recording call), ``popup`` and ``webkit`` / ``chromium`` (which engines the file used).

A recording failure must never fail a test: every call is guarded and, on failure, marks the
file incomplete. The builder (``scripts/test_map``) turns raw records into the map.

Per-test grain (Mission 39 / Flight 2 / Leg 1): with ``THE_ONE_TEST_MAP_GRAIN=test`` as well,
the key is ``t-<sha1(node id)[:16]>`` (``node_key``) instead of the file, so the raw dir says
which function-scoped test spawned which server and drove which page. Each test's dir under
``marks/`` holds a ``node.json`` (node id, file, fixtures). A server spawned by a module,
class, package or session fixture keeps the file key and a file-level ``shared-server`` mark.
The pytest process stays per file. ``PerTestPlugin`` (registered by ``configure`` only in this
grain) adds the hooks: fixture scope, item setup, report outcome and the logfinish take. With
the grain unset none of it exists and the keys and files are those of the per-file mode.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import itertools
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

RAW_ENV = "THE_ONE_TEST_MAP_RAW"
GRAIN_ENV = "THE_ONE_TEST_MAP_GRAIN"
GRAIN_FILE = "grain.json"
NODE_FILE = "node.json"
UNATTRIBUTED = "__unattributed__"
RC_FILE = Path(__file__).with_name("_test_map_coverage.rc")

# Probe result (Leg 1): see the flight log. True takes coverage before ``goto`` / ``reload`` of
# an already-navigated page, because V8 drops a document's script counters on navigation.
TAKE_BEFORE_NAVIGATION = True

_counter = itertools.count()
_lock = threading.Lock()


def raw_dir() -> Path | None:
    value = os.environ.get(RAW_ENV)
    return Path(value) if value else None


def enabled() -> bool:
    return raw_dir() is not None


def server_command(port: int) -> list[str]:
    """The test server's command line (recording off). Pinned by a unit test."""
    return [
        sys.executable,
        "-m",
        "uvicorn",
        "the_one.interfaces.web.app:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]


def file_key(nodeid_or_current: str | None = None) -> str:
    """Filesystem-safe key for the test file of a node id (default: ``PYTEST_CURRENT_TEST``)."""
    text = nodeid_or_current
    if text is None:
        text = os.environ.get("PYTEST_CURRENT_TEST")
    if not text:
        return UNATTRIBUTED
    path = text.split("::", 1)[0].split(" (", 1)[0]
    return quote(path, safe="") if path else UNATTRIBUTED


def per_test() -> bool:
    """True when recording at the per-test grain (needs the raw dir too)."""
    return enabled() and os.environ.get(GRAIN_ENV) == "test"


def current_nodeid() -> str | None:
    """The running test's node id: ``PYTEST_CURRENT_TEST`` without its ``" (phase)"`` suffix."""
    text = os.environ.get("PYTEST_CURRENT_TEST")
    return text.rsplit(" (", 1)[0] if text else None


def node_key(nodeid: str) -> str:
    """The per-test key: ``t-`` and the first 16 hex of the node id's sha1 (never a file key)."""
    return "t-" + hashlib.sha1(nodeid.encode("utf-8")).hexdigest()[:16]


def _key(nodeid: str | None = None) -> str:
    """The key a record goes under: the test (per-test grain) or its file."""
    if not per_test():
        return file_key(nodeid)
    nodeid = nodeid or current_nodeid()
    return node_key(nodeid) if nodeid else UNATTRIBUTED


def _unique() -> str:
    worker = os.environ.get("PYTEST_XDIST_WORKER", "")
    with _lock:
        n = next(_counter)
    return f"{worker}{os.getpid()}-{time.time_ns()}-{n}"


def _sub(kind: str, key: str) -> Path | None:
    root = raw_dir()
    if root is None:
        return None
    path = root / kind / key
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_json(kind: str, key: str, name: str, data: dict[str, Any]) -> None:
    directory = _sub(kind, key)
    if directory is None:
        return
    tmp = directory / f".{name}.tmp"
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.rename(directory / name)


def mark(kind: str, key: str | None = None, nodeid: str | None = None, **info: Any) -> None:
    """Write a marker (``incomplete``, ``popup``, ``webkit``, ``chromium``). Never raises.

    The key defaults to the running test (``nodeid`` names another, per-test grain only).
    """
    try:
        key = key or _key(nodeid)
        _write_json("marks", key, f"{kind}-{_unique()}.json", {"kind": kind, **info})
    except Exception:  # noqa: BLE001 - recording must never fail a test
        pass


# ── (a) the server ─────────────────────────────────────────────────────────

# The fixtures under setup, innermost last (per-test grain): (scope, name). Empty means a spawn
# in a test body (a restart, a direct ``_spawn_app``), which counts as function scope.
_scopes: list[tuple[str, str]] = []


@contextlib.contextmanager
def fixture_scope(scope: str, name: str) -> Any:
    """Push the scope of the fixture whose setup runs inside the ``with``."""
    _scopes.append((scope, name))
    try:
        yield
    finally:
        _scopes.pop()


def _spawn_key() -> str:
    """The key of the server about to spawn: the file for a shared (non-function) fixture."""
    if per_test() and _scopes and _scopes[-1][0] != "function":
        key = file_key(current_nodeid())
        mark("shared-server", key=key, fixture=_scopes[-1][1], scope=_scopes[-1][0])
        return key
    return _key()


def wrap_server(cmd: list[str], env: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """Run the server under ``coverage run`` when recording; otherwise return the inputs."""
    if not enabled():
        return cmd, env
    try:
        directory = _sub("py", _spawn_key())
        assert directory is not None
        data_file = directory / f"server-{_unique()}.cov"
        wrapped = [
            cmd[0],
            "-m",
            "coverage",
            "run",
            f"--rcfile={RC_FILE}",
            f"--data-file={data_file}",
            *cmd[1:],
        ]
        return wrapped, {**env, "COVERAGE_CORE": "sysmon"}
    except Exception:  # noqa: BLE001
        mark("incomplete", reason="wrap_server failed")
        return cmd, env


def note_killed() -> None:
    """A server had to be SIGKILLed after the SIGTERM window: its data was not saved."""
    if enabled():
        mark("incomplete", reason="server killed after SIGTERM window")


# ── (b) the pytest process ─────────────────────────────────────────────────

_py: dict[str, Any] = {"cov": None, "file": None}


def _stop_py() -> None:
    cov = _py["cov"]
    _py["cov"] = None
    if cov is None:
        return
    try:
        cov.stop()
        cov.save()
    except Exception:  # noqa: BLE001
        mark("incomplete", key=_py["file"], reason="pytest-process coverage save failed")


def on_test_start(nodeid: str) -> None:
    """Restart the in-process coverage when the test file changes."""
    if not enabled():
        return
    key = file_key(nodeid)
    if key == _py["file"]:
        return
    try:
        _stop_py()
        import coverage

        directory = _sub("py", key)
        assert directory is not None
        cov = coverage.Coverage(
            config_file=str(RC_FILE), data_file=str(directory / f"pytest-{_unique()}.cov")
        )
        cov.start()
        _py["cov"], _py["file"] = cov, key
    except Exception:  # noqa: BLE001
        _py["file"] = key
        mark("incomplete", key=key, reason="pytest-process coverage start failed")


def finish() -> None:
    if enabled():
        _stop_py()


# ── (c) Chromium pages ─────────────────────────────────────────────────────

_pages: dict[int, "_PageState"] = {}
_in_new_page = 0
_installed = False


class _PageState:
    def __init__(self, page: Any, cdp: Any, key: str) -> None:
        self.page = page
        self.cdp = cdp
        self.key = key
        self.context = page.context
        self.browser = page.context.browser
        self.scripts: dict[str, str] = {}
        self.navigated = False
        self.marked: set[str] = set()  # keys given the ``chromium`` mark (per-test grain)


def _wanted(url: str) -> bool:
    return "/static/" in url or url.startswith("/")


def _take(state: _PageState, nodeid: str | None = None) -> None:
    """Take precise coverage (it resets V8's counters) and write one record.

    Per-test grain: the key is resolved now, from ``nodeid`` or the running test, not when the
    page was instrumented (a module-scoped page serves many tests).
    """
    key = state.key
    if per_test():
        key = _key(nodeid)
        if key not in state.marked:
            state.marked.add(key)
            mark("chromium", key=key)
    try:
        result = state.cdp.send("Profiler.takePreciseCoverage")["result"]
        scripts = []
        for script in result:
            parsed = state.scripts.get(script.get("scriptId", ""), "")
            url = script.get("url") or parsed
            if not (_wanted(url) or _wanted(parsed)):
                continue
            functions = [
                [f["functionName"], f["ranges"][0]["startOffset"], f["ranges"][0]["endOffset"]]
                + [f["ranges"][0]["count"]]
                for f in script["functions"]
                if f.get("ranges")
            ]
            scripts.append({"url": url, "parsed_url": parsed, "functions": functions})
        _write_json("js", key, f"{_unique()}.json", {"scripts": scripts})
    except Exception as exc:  # noqa: BLE001 - a crashed renderer yields no data
        text = str(exc)
        if "closed" not in text.lower() and "crash" not in text.lower():
            mark("incomplete", key=key, reason=f"js take failed: {text[:120]}")


_webkit_pages: dict[int, Any] = {}


def _instrument(page: Any) -> None:
    if id(page) in _pages:
        return
    key = _key()
    try:
        browser = page.context.browser
        engine = browser.browser_type.name if browser is not None else "chromium"
        if engine != "chromium":
            mark("webkit", key=key)
            if per_test():
                _webkit_pages[id(page)] = page  # marked again for each test it serves
            return
        cdp = page.context.new_cdp_session(page)
        state = _PageState(page, cdp, key)

        def on_parsed(params: dict[str, Any]) -> None:
            state.scripts[params.get("scriptId", "")] = params.get("url", "")

        cdp.on("Debugger.scriptParsed", on_parsed)
        cdp.send("Profiler.enable")
        cdp.send("Profiler.startPreciseCoverage", {"callCount": True, "detailed": False})
        cdp.send("Debugger.enable")
        _pages[id(page)] = state
        mark("chromium", key=key)
        state.marked.add(key)
    except Exception as exc:  # noqa: BLE001
        mark("incomplete", key=key, reason=f"js instrument failed: {str(exc)[:120]}")


def _take_where(predicate: Any) -> None:
    for pid, state in list(_pages.items()):
        if predicate(state):
            _pages.pop(pid, None)
            _take(state)


def install_playwright_patches() -> None:
    """Patch the public sync classes once. A no-op when recording is off."""
    global _installed
    if _installed or not enabled():
        return
    _installed = True
    from playwright.sync_api import Browser, BrowserContext, Page

    orig_ctx_new_page = BrowserContext.new_page
    orig_browser_new_page = Browser.new_page
    orig_new_context = Browser.new_context
    orig_page_close = Page.close
    orig_ctx_close = BrowserContext.close
    orig_browser_close = Browser.close
    orig_goto = Page.goto
    orig_reload = Page.reload

    def _creating(orig: Any, self: Any, *args: Any, **kwargs: Any) -> Any:
        global _in_new_page
        _in_new_page += 1
        try:
            page = orig(self, *args, **kwargs)
        finally:
            _in_new_page -= 1
        _instrument(page)
        return page

    @functools.wraps(orig_ctx_new_page)
    def ctx_new_page(self: Any, *args: Any, **kwargs: Any) -> Any:
        return _creating(orig_ctx_new_page, self, *args, **kwargs)

    @functools.wraps(orig_browser_new_page)
    def browser_new_page(self: Any, *args: Any, **kwargs: Any) -> Any:
        return _creating(orig_browser_new_page, self, *args, **kwargs)

    def on_popup(page: Any) -> None:
        if _in_new_page or id(page) in _pages:
            return
        # A popup: the CDP session attaches after it may have started running.
        mark("popup")
        _instrument(page)

    @functools.wraps(orig_new_context)
    def new_context(self: Any, *args: Any, **kwargs: Any) -> Any:
        context = orig_new_context(self, *args, **kwargs)
        try:
            context.on("page", on_popup)
        except Exception:  # noqa: BLE001
            mark("incomplete", reason="context.on(page) failed")
        return context

    @functools.wraps(orig_page_close)
    def page_close(self: Any, *args: Any, **kwargs: Any) -> Any:
        _webkit_pages.pop(id(self), None)
        _take_where(lambda s: s.page is self)
        return orig_page_close(self, *args, **kwargs)

    @functools.wraps(orig_ctx_close)
    def ctx_close(self: Any, *args: Any, **kwargs: Any) -> Any:
        _take_where(lambda s: s.context is self)
        return orig_ctx_close(self, *args, **kwargs)

    @functools.wraps(orig_browser_close)
    def browser_close(self: Any, *args: Any, **kwargs: Any) -> Any:
        _take_where(lambda s: s.browser is self)
        return orig_browser_close(self, *args, **kwargs)

    def _before_navigation(page: Any) -> None:
        state = _pages.get(id(page))
        if state is None:
            return
        if state.navigated and TAKE_BEFORE_NAVIGATION:
            _take(state)
        state.navigated = True

    @functools.wraps(orig_goto)
    def goto(self: Any, *args: Any, **kwargs: Any) -> Any:
        _before_navigation(self)
        return orig_goto(self, *args, **kwargs)

    @functools.wraps(orig_reload)
    def reload(self: Any, *args: Any, **kwargs: Any) -> Any:
        _before_navigation(self)
        return orig_reload(self, *args, **kwargs)

    BrowserContext.new_page = ctx_new_page
    Browser.new_page = browser_new_page
    Browser.new_context = new_context
    Page.close = page_close
    BrowserContext.close = ctx_close
    Browser.close = browser_close
    Page.goto = goto
    Page.reload = reload


# ── per-test grain: the plugin ─────────────────────────────────────────────


def write_grain() -> None:
    """The raw dir's header: which grain it holds. Atomic; every lane process writes the same."""
    root = raw_dir()
    if root is None:
        return
    target = root / GRAIN_FILE
    if target.exists():
        return
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / f".{GRAIN_FILE}.{_unique()}.tmp"
    tmp.write_text(json.dumps({"grain": "test"}), encoding="utf-8")
    tmp.rename(target)


def on_item_setup(item: Any) -> None:
    """Write the test's ``node.json`` (node id, file, fixtures) once. Never raises."""
    try:
        nodeid = item.nodeid
        key = node_key(nodeid)
        _write_json(
            "marks",
            key,
            NODE_FILE,
            {
                "nodeid": nodeid,
                "file": nodeid.split("::", 1)[0],
                "fixtures": sorted(getattr(item, "fixturenames", ()) or ()),
            },
        )
    except Exception:  # noqa: BLE001
        mark("incomplete", reason="node.json failed")


def on_report(report: Any) -> None:
    """Write one outcome record per phase (``passed``, ``failed``, ``skipped``, xfail flag)."""
    try:
        info: dict[str, Any] = {"phase": report.when, "outcome": report.outcome}
        if hasattr(report, "wasxfail"):
            info["xfail"] = True
        mark("outcome", key=node_key(report.nodeid), **info)
    except Exception:  # noqa: BLE001
        mark("incomplete", reason="outcome failed")


def on_test_finish(nodeid: str) -> None:
    """Take every live page's coverage for the test that just finished.

    ``PYTEST_CURRENT_TEST`` is unset here, so the hook's own ``nodeid`` keys the records. The
    pages stay live (a module-scoped page serves the next test).
    """
    if not per_test():
        return
    for state in list(_pages.values()):
        _take(state, nodeid)
    for pid, page in list(_webkit_pages.items()):
        try:
            if page.is_closed():
                _webkit_pages.pop(pid, None)
                continue
        except Exception:  # noqa: BLE001
            _webkit_pages.pop(pid, None)
            continue
        mark("webkit", nodeid=nodeid)


class PerTestPlugin:
    """The pytest hooks of the per-test grain, registered by ``configure`` only in that grain."""

    @pytest.hookimpl(wrapper=True)
    def pytest_fixture_setup(self, fixturedef: Any, request: Any) -> Any:
        with fixture_scope(fixturedef.scope, fixturedef.argname):
            return (yield)

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self, item: Any) -> None:
        on_item_setup(item)

    def pytest_runtest_logreport(self, report: Any) -> None:
        on_report(report)

    def pytest_runtest_logfinish(self, nodeid: str, location: Any) -> None:
        on_test_finish(nodeid)


def configure(config: Any = None) -> None:
    """Session hook: patch Playwright when recording (and add the per-test plugin)."""
    if enabled():
        install_playwright_patches()
    if per_test() and config is not None:
        write_grain()
        config.pluginmanager.register(PerTestPlugin(), "the-one-test-map-per-test")
