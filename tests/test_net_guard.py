"""The test-run network guard (sortie 34, ``tests/_net_guard.py``).

No test here needs, or reaches, an outside address: refusals happen before a connection, the
loopback cases use a port nothing listens on, and the scratch runs use an ``.invalid`` name.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import httpx
import httpx2
import pytest

from tests import _net_guard

REPO = Path(__file__).resolve().parent.parent
LIBRARIES = pytest.mark.parametrize("library", [httpx, httpx2], ids=["httpx", "httpx2"])
# An address reserved for documentation and a name that only looks like loopback.
OUTSIDE = ["192.0.2.1", "localhost.example", "128.0.0.1", "[2001:db8::1]"]
LOOPBACK = ["localhost", "127.0.0.1", "127.1.2.3", "[::1]"]


def _error(library, host: str) -> Exception | None:
    transport = library.HTTPTransport()
    try:
        transport.handle_request(library.Request("GET", f"http://{host}:9/"))
    except library.HTTPError as exc:
        return exc
    finally:
        transport.close()
    return None


async def _async_error(library, host: str) -> Exception | None:
    transport = library.AsyncHTTPTransport()
    try:
        await transport.handle_async_request(library.Request("GET", f"http://{host}:9/"))
    except library.HTTPError as exc:
        return exc
    finally:
        await transport.aclose()
    return None


def _assert_refused(library, host: str, error: Exception | None) -> None:
    assert isinstance(error, library.ConnectError), repr(error)
    assert f"{_net_guard.REFUSAL} {host.strip('[]')!r}" in str(error)


@LIBRARIES
@pytest.mark.parametrize("host", OUTSIDE)
def test_sync_transport_refuses_an_outside_host(library, host):
    _assert_refused(library, host, _error(library, host))


@LIBRARIES
@pytest.mark.parametrize("host", OUTSIDE)
async def test_async_transport_refuses_an_outside_host(library, host):
    _assert_refused(library, host, await _async_error(library, host))


@LIBRARIES
@pytest.mark.parametrize("host", LOOPBACK)
async def test_loopback_passes_the_guard(library, host):
    # Nothing listens on port 9: a connection error is expected, the guard's refusal is not.
    for error in (_error(library, host), await _async_error(library, host)):
        assert _net_guard.REFUSAL not in str(error)


# ── through a proxy ──────────────────────────────────────────────────────────


def _use_proxy(monkeypatch, url: str) -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setenv("HTTP_PROXY", url)


async def _proxied_errors(library) -> list[Exception]:
    """A loopback request from a sync and an async client that read the environment's proxy."""
    errors: list[Exception] = []
    try:
        with library.Client(timeout=0.5) as client:
            client.get("http://127.0.0.1:9/")
    except library.HTTPError as exc:
        errors.append(exc)
    try:
        async with library.AsyncClient(timeout=0.5) as client:
            await client.get("http://127.0.0.1:9/")
    except library.HTTPError as exc:
        errors.append(exc)
    return errors


@LIBRARIES
async def test_a_loopback_request_through_an_outside_proxy_is_refused(library, monkeypatch):
    _use_proxy(monkeypatch, "http://192.0.2.1:9")
    errors = await _proxied_errors(library)
    assert len(errors) == 2
    for error in errors:
        _assert_refused(library, "127.0.0.1", error)
        assert "through the proxy '192.0.2.1'" in str(error)


@LIBRARIES
async def test_a_loopback_proxy_passes_the_guard(library, monkeypatch):
    # Nothing listens on port 9: a connection error is expected, the guard's refusal is not.
    _use_proxy(monkeypatch, "http://127.0.0.1:9")
    errors = await _proxied_errors(library)
    assert len(errors) == 2
    for error in errors:
        assert _net_guard.REFUSAL not in str(error)


# ── a scratch run of its own ─────────────────────────────────────────────────

_GUARD_FILE = """
import httpx
import pytest


def _refused():
    try:
        httpx.get("http://guard.invalid/", timeout=0.5, trust_env=False)
    except httpx.ConnectError as exc:
        return "network guard" in str(exc)
    raise AssertionError("a .invalid name answered")


@pytest.mark.parametrize("n", range(4))
def test_guarded(n):
    assert _refused()


@pytest.mark.live
def test_lifted_for_a_live_item():
    assert not _refused()


@pytest.mark.parametrize("n", range(4))
def test_guarded_again(n):
    assert _refused()
"""

_LIVE_FILE = """
from pathlib import Path

import pytest


@pytest.mark.live
def test_live():
    Path(__file__).with_name("live.ran").write_text("ran")


def test_plain():
    Path(__file__).with_name("plain.ran").write_text("ran")
"""


def _scratch_run(tmp_path: Path, source: str, *args: str, inside: bool):
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers =\n    live: live\n")
    (tmp_path / "test_scratch.py").write_text(source)
    drop = ("THE_ONE_TEST_IN_NETNS", "PYTEST_ADDOPTS", "PYTEST_XDIST_WORKER")
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env["PYTHONPATH"] = str(REPO)
    if inside:
        env["THE_ONE_TEST_IN_NETNS"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "tests._net_guard", "-p", "no:cacheprovider",
         "-c", "pytest.ini", "--rootdir", ".", "test_scratch.py", *args],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )  # fmt: skip


@pytest.mark.timeout(120)
@pytest.mark.parametrize("workers", [(), ("-n", "2")], ids=["serial", "xdist"])
def test_the_guard_stays_between_tests_and_lifts_only_for_a_live_item(tmp_path, workers):
    done = _scratch_run(tmp_path, _GUARD_FILE, *workers, inside=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "9 passed" in done.stdout


_AFTER_CONFTEST = """
from pathlib import Path

import httpx


def pytest_sessionfinish(session):
    try:
        httpx.get("http://guard.invalid/", timeout=0.5, trust_env=False)
    except httpx.ConnectError as exc:
        Path(__file__).with_name("after.txt").write_text(str(exc))
"""


@pytest.mark.timeout(120)
def test_the_guard_is_back_once_a_live_item_has_finished(tmp_path):
    (tmp_path / "conftest.py").write_text(_AFTER_CONFTEST)
    done = _scratch_run(tmp_path, _LIVE_FILE, "-m", "live", inside=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert _net_guard.REFUSAL in (tmp_path / "after.txt").read_text()


@pytest.mark.timeout(120)
@pytest.mark.parametrize("workers", [(), ("-n", "2")], ids=["serial", "xdist"])
def test_a_selected_live_item_ends_the_run_inside_the_namespace(tmp_path, workers):
    done = _scratch_run(tmp_path, _LIVE_FILE, *workers, inside=True)
    output = done.stdout + done.stderr
    assert done.returncode == 4, output
    assert _net_guard.LIVE_REFUSAL in output and "INTERNALERROR" not in output
    for part in ("THE_ONE_TEST_NETNS=0", "THE_ONE_TEST_URL", "dev instance"):
        assert part in _net_guard.LIVE_REFUSAL
    assert not list(tmp_path.glob("*.ran")), "a test ran"


@pytest.mark.timeout(120)
@pytest.mark.parametrize("workers", [(), ("-n", "2")], ids=["serial", "xdist"])
def test_a_marker_expression_with_not_live_is_unaffected(tmp_path, workers):
    done = _scratch_run(tmp_path, _LIVE_FILE, "-m", "not live", *workers, inside=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert [p.name for p in tmp_path.glob("*.ran")] == ["plain.ran"]


@pytest.mark.timeout(120)
def test_outside_the_namespace_a_live_item_runs(tmp_path):
    done = _scratch_run(tmp_path, _LIVE_FILE, inside=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert sorted(p.name for p in tmp_path.glob("*.ran")) == ["live.ran", "plain.ran"]
