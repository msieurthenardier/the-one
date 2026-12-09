"""A warm pool of fresh app servers for ``app_clean`` and ``app_with_data_dir`` (M39 F3 L2).

Server startup (about 1.3 s of Python import) is most of a flow test. The pool starts spares
ahead of need, so a test takes a server that has been booting during the tests before it. Each
spare is still a fresh process with its own port, data directory and credential, handed out at
most once; nothing is shared or reset, so tests stay independent.

No threads: ``_credential_registry`` is a plain dict, an autouse fixture swaps
``httpx.Client.send`` per test, and the readiness wait uses httpx. Everything runs on the main
thread: ``take`` waits for the oldest spare (zero at depth 2 in the probe), registers its
credential, and starts a replacement with ``Popen``, which takes milliseconds.

``THE_ONE_TEST_APP_POOL=<depth>``: unset is 2, ``0`` turns the pool off. It is also off
whenever ``THE_ONE_TEST_MAP_RAW`` is set (the recorder keys a server's data by the test current
at spawn). Only ``app_clean`` and ``app_with_data_dir`` use it; every other spawn is direct.

A spare's environment is the one in place when it was spawned: ``tests/browser`` makes no
``os.environ`` write after ``pytest_configure`` (``tests/test_browser_env_writes.py`` pins it).
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections import deque
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
from browser import _test_map_recording as recording
from browser._app_spawn import AppHandle, _spawn_app, start_app, wait_app
from browser._credential_registry import register as _register_credential
from browser._credential_registry import unregister as _unregister_credential

ENV = "THE_ONE_TEST_APP_POOL"
DEFAULT_DEPTH = 2
KILL_AFTER = 10.0
POOLED_FIXTURES = ("app_clean", "app_with_data_dir")

AppTuple = tuple[str, subprocess.Popen, Any, Path]


def parse_depth(value: str | None) -> int:
    """Unset is the default depth; otherwise an int of at least 0. A bad value raises."""
    if value is None or value.strip() == "":
        return DEFAULT_DEPTH
    try:
        depth = int(value.strip())
    except ValueError:
        depth = -1
    if depth < 0:
        raise ValueError(
            f"{ENV} must be an integer of at least 0 (0 turns the pool off); got {value!r}"
        )
    return depth


def depth_from_env(env: Mapping[str, str] | None = None) -> int:
    """The configured depth: parsed from ``THE_ONE_TEST_APP_POOL``, 0 when recording is on."""
    env = os.environ if env is None else env
    depth = parse_depth(env.get(ENV))
    if env.get(recording.RAW_ENV):
        return 0
    return depth


class Pool:
    """The warm pool. Dependencies are injectable so unit tests need no browser or server."""

    def __init__(
        self,
        depth: int,
        demand: int,
        make_root: Callable[[], Path],
        *,
        start: Callable[..., AppHandle] | None = None,
        wait: Callable[[AppHandle], None] | None = None,
        spawn: Callable[..., AppTuple] | None = None,
        register: Callable[[str, Any], None] = _register_credential,
        unregister: Callable[[str], None] = _unregister_credential,
        clock: Callable[[], float] = time.monotonic,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.depth = depth
        self.demand = demand
        self._make_root = make_root
        self._start = start or start_app
        self._wait = wait or wait_app
        self._spawn = spawn or _spawn_app
        self._register = register
        self._unregister = unregister
        self._clock = clock
        self._log = log or (lambda line: print(line, file=sys.stderr, flush=True))
        self._root: Path | None = None
        self._ids = 0
        self.spares: deque[AppHandle] = deque()
        self.dying: list[tuple[subprocess.Popen, float]] = []
        self.started = 0
        self.taken = 0
        self.direct = 0
        self.fallbacks = 0
        self.kills = 0
        self.peak = 0

    # ── spares ──────────────────────────────────────────────────────────

    def fill(self) -> None:
        """Start spares up to ``min(depth, remaining demand)``."""
        while len(self.spares) < min(self.depth, self.demand):
            if self._root is None:
                self._root = self._make_root()
            spare_dir = self._root / f"spare-{self._ids}"
            self._ids += 1
            spare_dir.mkdir()
            self.spares.append(self._start(spare_dir))
            self.started += 1
            self.peak = max(self.peak, len(self.spares))

    def take(self, tmp_path: Path) -> AppTuple:
        """Hand out the oldest spare, ready and registered, or spawn directly."""
        self.reap()
        result: AppTuple | None = None
        if self.spares:
            spare = self.spares.popleft()
            result = self._claim(spare)
            if result is None:
                self.fallbacks += 1
                result = self._spawn(tmp_path)
            else:
                self.taken += 1
        else:
            self.direct += 1
            result = self._spawn(tmp_path)
        self.demand = max(0, self.demand - 1)
        try:
            self.fill()
        except BaseException:
            # The fixture never yields, so release would never run: give the
            # produced server back before re-raising (squawk 0482).
            self.release(result[1], result[0])
            raise
        return result

    def _claim(self, spare: AppHandle) -> AppTuple | None:
        """The spare as a result tuple, or None (logged, terminated) when it is unusable."""
        if spare.proc.poll() is not None:
            self._log(
                f"[app-pool] spare on {spare.base_url} exited with code {spare.proc.returncode} "
                "before take; spawning directly"
            )
            return None
        try:
            self._wait(spare)
        except (TimeoutError, RuntimeError) as exc:
            self._log(
                f"[app-pool] spare on {spare.base_url} not ready ({exc!s:.200}); spawning directly"
            )
            self._terminate(spare.proc)
            return None
        self._register(spare.base_url, spare.credential)
        return spare.base_url, spare.proc, spare.credential, spare.data_dir

    def _terminate(self, proc: subprocess.Popen) -> None:
        proc.send_signal(signal.SIGTERM)
        self.dying.append((proc, self._clock()))

    # ── release ─────────────────────────────────────────────────────────

    def release(self, proc: subprocess.Popen, base_url: str) -> None:
        """Unregister the credential and SIGTERM the server, without waiting for it."""
        self._unregister(base_url)
        self._terminate(proc)
        self.reap()

    def reap(self) -> None:
        """Forget exited servers; SIGKILL any alive more than ``KILL_AFTER`` s after SIGTERM."""
        now = self._clock()
        alive: list[tuple[subprocess.Popen, float]] = []
        for proc, since in self.dying:
            if proc.poll() is not None:
                continue
            if now - since > KILL_AFTER:
                self._kill(proc)
                continue
            alive.append((proc, since))
        self.dying = alive

    def _kill(self, proc: subprocess.Popen) -> None:
        self.kills += 1
        recording.note_killed()
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass

    # ── finish ──────────────────────────────────────────────────────────

    def finish(self) -> str:
        """Terminate the spares, drain the dying list, and return the summary line."""
        while self.spares:
            self._terminate(self.spares.popleft().proc)
        for proc, _since in self.dying:
            try:
                proc.wait(timeout=KILL_AFTER)
            except subprocess.TimeoutExpired:
                self._kill(proc)
        self.dying = []
        return (
            f"[app-pool] depth={self.depth} started={self.started} taken={self.taken} "
            f"direct={self.direct} fallbacks={self.fallbacks} kills={self.kills} "
            f"peak_spares={self.peak}"
        )


_pool: Pool | None = None


def validate(config: pytest.Config) -> None:
    """Fail early, with a clear message, on a bad ``THE_ONE_TEST_APP_POOL``."""
    try:
        parse_depth(os.environ.get(ENV))
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from None


def count_demand(items: list[Any]) -> int:
    """Collected items whose fixture closure includes a pooled fixture. An estimate."""
    return sum(1 for item in items if any(n in item.fixturenames for n in POOLED_FIXTURES))


def configure(session: pytest.Session, env: Mapping[str, str] | None = None) -> None:
    """From ``pytest_collection_finish``: size the demand and start the first spares."""
    global _pool
    config = session.config
    if config.option.collectonly:
        return
    depth = depth_from_env(env)
    if depth <= 0:
        return
    demand = count_demand(session.items)
    if demand <= 0:
        return

    def make_root() -> Path:
        return config._tmp_path_factory.mktemp("app-pool", numbered=False)  # type: ignore[attr-defined]

    _pool = Pool(depth, demand, make_root)
    _pool.fill()


def active() -> bool:
    return _pool is not None


def take(tmp_path: Path) -> AppTuple:
    assert _pool is not None
    return _pool.take(tmp_path)


def release(proc: subprocess.Popen, base_url: str) -> None:
    assert _pool is not None
    _pool.release(proc, base_url)


def finish() -> None:
    """From ``pytest_sessionfinish``. A no-op when nothing was configured."""
    global _pool
    if _pool is None:
        return
    pool, _pool = _pool, None
    print(pool.finish(), file=sys.stderr, flush=True)
