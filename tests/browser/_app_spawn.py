"""The browser suite's app-spawn path (M39 F3 L2).

Moved out of ``conftest.py`` so the warm pool (``_app_pool.py``) can import it without importing
the conftest. ``conftest.py`` re-exports every public name here (canonical import plus
convenience re-export), so ``from browser.conftest import _spawn_app, _teardown_proc`` keeps
working in the test files that use it.

``_spawn_app`` is ``start_app`` (mkdir, seed, credential, env, ``Popen``) plus ``wait_app``
(readiness, with diagnostics on failure) plus credential registration unless it is a restart.
The pool calls the two halves apart: a spare is started ahead of need and waited on at take.

Squawk 0438: ``ready_timeout = app_ready_timeout()`` is resolved in ``start_app`` before
``subprocess.Popen(``, so a bad ``THE_ONE_TEST_APP_READY_TIMEOUT`` fails before a child exists.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
from browser._app_ready import app_ready_timeout
from browser._credential_registry import register as _register_credential

from tests._schema_template import copy_template
from the_one import api_credential
from the_one.api_credential import LocalApiCredential

# A small catalog covering all four statuses (the shape the seam pins: name, size in
# bytes or null, status). Sizes are the registry's real layers + config for the two
# llama3.2 variants. ``shaky:7b`` is the `unknown` entry; `wizardlm` and `kimi-k3` are
# real `missing` / `cloud` cases.
OLLAMA_LIBRARY_TEST_CATALOG = {
    "models": [
        {"name": "llama3.2:1b", "size": 1321098329, "status": "ok"},
        {"name": "llama3.2:3b", "size": 2019377376, "status": "ok"},
        {"name": "nomic-embed-text", "size": 274302915, "status": "ok"},
        {"name": "kimi-k3", "size": None, "status": "cloud"},
        {"name": "wizardlm", "size": None, "status": "missing"},
        {"name": "shaky:7b", "size": None, "status": "unknown"},
    ]
}


def server_command(port: int) -> list[str]:
    """The test server's command line. Pinned by a unit test."""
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


def _free_port() -> int:
    """Return an OS-allocated free TCP port on 127.0.0.1.

    Tiny race window between this call and the subprocess actually binding
    the port. Acceptable at the test scale of this flight (~5 flow tests).
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for_ready(
    base_url: str,
    proc: subprocess.Popen | None = None,
    timeout: float | None = None,
) -> None:
    """Poll ``/api/live`` until 200, or raise TimeoutError.

    Mission 20 / Flight 1 / Leg 3: polls the unauthenticated liveness
    endpoint (DD5) rather than ``/api/info`` — the exemption exists
    precisely so a bootstrap probe like this one works before any
    credential is presented. Using ``/api/info`` here would also leak the
    agent's system prompt to every readiness poll (DD5's rationale) even
    before the gate is registered.

    If ``proc`` is given and the subprocess dies during startup, raises
    RuntimeError immediately rather than waiting for the full timeout —
    saves the whole timeout per port-collision/import-error scenario.

    ``timeout`` defaults to ``app_ready_timeout()`` (45 s, overridable by
    ``THE_ONE_TEST_APP_READY_TIMEOUT``; squawk 0438).
    """
    if timeout is None:
        timeout = app_ready_timeout()
    deadline = time.monotonic() + timeout
    last_exc: Exception | None = None
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"App subprocess exited with code {proc.returncode} during startup")
        try:
            r = httpx.get(f"{base_url}/api/live", timeout=1.0)
            if r.status_code == 200:
                return
        except httpx.HTTPError as exc:
            last_exc = exc
        time.sleep(0.03)
    raise TimeoutError(f"App at {base_url} not ready within {timeout}s (last error: {last_exc})")


def _write_credential(data_dir: Path) -> LocalApiCredential:
    """Write a fresh long-lived local-API credential into *data_dir* and
    return it.

    Mission 20 / Flight 1 / Leg 3 (leg Edge Cases: "Which Leg 1 entry point
    writes the credential"). Deliberately uses the path-taking writer
    (``api_credential._write_new_credential_atomic``) rather than
    ``get_credential()``: every caller of this function spawns a SEPARATE
    SUBPROCESS with its own ``THE_ONE_DATA_DIR``, so ``get_credential()``'s
    ambient ``settings.data_dir`` read would resolve to the pytest
    PROCESS's own data dir, not the fixture's isolated one — the exact
    "natural-looking call is wrong here" trap the leg artifact calls out.
    Writing directly to the known *data_dir* removes the ambiguity (and
    the race the leg's acceptance criteria also forbid solving by polling
    for server-side creation): the fixture owns the directory and writes
    the credential into it before ``subprocess.Popen`` ever runs.
    """
    credential = LocalApiCredential.generate()
    api_credential._write_new_credential_atomic(
        data_dir / api_credential._CREDENTIAL_FILENAME, credential
    )
    return credential


@dataclass
class AppHandle:
    """A started (maybe not yet ready) app server."""

    base_url: str
    proc: subprocess.Popen
    credential: LocalApiCredential
    data_dir: Path
    ready_timeout: float
    reuse: bool = False

    @property
    def port(self) -> int:
        return int(self.base_url.rsplit(":", 1)[1])


def start_app(
    tmp_path: Path,
    extra_env: dict[str, str] | None = None,
    *,
    seed_db: bool = True,
    data_dir: Path | None = None,
    port: int | None = None,
    credential: LocalApiCredential | None = None,
) -> AppHandle:
    """The start half of ``_spawn_app``: directory, seed, credential, env, ``Popen``.

    Returns at once, without waiting for readiness (see ``wait_app``). Unless
    ``seed_db=False``, ``data_dir / "the-one.db"`` is seeded from the session's migrated schema
    template before ``Popen``. Restart (M38 F1 L3): pass ``data_dir``, ``port`` and
    ``credential`` together to respawn over an existing instance; they skip the ``mkdir``, the
    seed and the credential write.
    """
    reuse = data_dir is not None
    if reuse:
        assert port is not None and credential is not None, "reuse needs data_dir, port, credential"
    else:
        port = _free_port()
        data_dir = tmp_path / "the-one-data"
        data_dir.mkdir()
        if seed_db:
            copy_template(data_dir / "the-one.db")
        credential = _write_credential(data_dir)

    env = os.environ.copy()
    env["THE_ONE_DATA_DIR"] = str(data_dir)
    env["THE_ONE_DEV_MODE"] = "true"
    # Default Ollama pull catalog (stateless seam, dev mode only): no browser test ever
    # reaches ollama.com / registry.ollama.ai. Set before ``extra_env`` so a test can
    # override it.
    env["THE_ONE_OLLAMA_LIBRARY_TEST_JSON"] = json.dumps(OLLAMA_LIBRARY_TEST_CATALOG)
    # Note: THE_ONE_PORT/THE_ONE_HOST omitted — uvicorn binds via the explicit
    # --host/--port flags below; nothing in app.py reads settings.port post-init.
    if extra_env:
        env.update(extra_env)

    # Resolve the ready timeout before spawning: a bad THE_ONE_TEST_APP_READY_TIMEOUT
    # raises here, not after a child is already running (squawk 0438).
    ready_timeout = app_ready_timeout()

    # Use python -m uvicorn so the app is importable via the editable install
    # without depending on the `the-one` console script.
    proc = subprocess.Popen(
        server_command(port),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return AppHandle(
        base_url=f"http://127.0.0.1:{port}",
        proc=proc,
        credential=credential,
        data_dir=data_dir,
        ready_timeout=ready_timeout,
        reuse=reuse,
    )


def wait_app(handle: AppHandle) -> None:
    """The wait half of ``_spawn_app``: block until the server is ready.

    On failure the process is terminated and a ``RuntimeError`` carries its output.
    """
    proc = handle.proc
    try:
        _wait_for_ready(handle.base_url, proc=proc, timeout=handle.ready_timeout)
    except (TimeoutError, RuntimeError):
        # Capture subprocess output to help diagnose startup failures.
        proc.terminate()
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
        raise RuntimeError(
            f"App subprocess on port {handle.port} did not become ready.\n"
            f"--- stdout ---\n{stdout.decode(errors='replace')}\n"
            f"--- stderr ---\n{stderr.decode(errors='replace')}"
        )


def _spawn_app(
    tmp_path: Path,
    extra_env: dict[str, str] | None = None,
    *,
    seed_db: bool = True,
    data_dir: Path | None = None,
    port: int | None = None,
    credential: LocalApiCredential | None = None,
) -> tuple[str, subprocess.Popen, LocalApiCredential, Path]:
    """Spawn a fresh app subprocess and return ``(base_url, proc, credential,
    data_dir)``.

    Mission 20 / Flight 1 / Leg 3 (``harness-credential-plumbing``) — THE consolidated
    app-spawn path: every app fixture funnels through it, so the credential work (and any
    future change to how the app is spawned) happens once.

    The credential is written into the isolated data dir BEFORE ``subprocess.Popen`` (leg
    acceptance criterion): the caller-supplied *tmp_path* is entirely ours before the server
    process exists, so there is no server-side-creation race to poll for.

    Unless ``seed_db=False``, the database is seeded from the session's schema template, so
    the server's ``init_db`` replays no migrations at boot. Pass ``seed_db=False`` for a test
    that asserts first-boot or migration behaviour.

    Restart (M38 F1 L3): pass ``data_dir``, ``port`` and ``credential`` together to respawn
    over an existing instance. They skip the ``mkdir``, the template seed, the credential
    write and the registration (a new credential would invalidate the session cookie, an
    HMAC over the credential's secret), so a browser context stays authenticated.
    """
    handle = start_app(
        tmp_path,
        extra_env,
        seed_db=seed_db,
        data_dir=data_dir,
        port=port,
        credential=credential,
    )
    wait_app(handle)
    if not handle.reuse:
        _register_credential(handle.base_url, handle.credential)
    return handle.base_url, handle.proc, handle.credential, handle.data_dir


def _teardown_proc(proc: subprocess.Popen) -> None:
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
