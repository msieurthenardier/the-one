"""The exit timer (sortie 35, DD2; squawk 0546): a leftover thread cannot keep the app alive.

The real timer ends its process, so it only ever runs in child processes here. Each child goes
through ``main.py``'s ``app`` branch with the desktop session replaced by a small function; no
window and no server is started. In-process tests get the recording stub from ``conftest.py``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from the_one import main
from the_one.interfaces.desktop import exit_timer
from the_one.interfaces.desktop.session_state import state

REPO = Path(__file__).resolve().parent.parent
TIMER_LINE = "exit timer: still running"

_CHILD = """
import atexit, logging, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

import the_one.interfaces.app as app_mod
from the_one import main
from the_one.interfaces.desktop import boot_policy, exit_timer
from the_one.interfaces.desktop.session_state import state

state.policy = boot_policy.LINUX
threads, end, grace = sys.argv[1], sys.argv[2], float(sys.argv[3])
exit_timer.GRACE_SECONDS = grace
atexit.register(lambda: print("atexit ran", flush=True))
never = threading.Semaphore(0)
handler = logging.StreamHandler()
logging.getLogger().addHandler(handler)

def hold_log_lock():
    handler.acquire()
    never.acquire()

def save_index():
    time.sleep(1.5)
    print("index saved", flush=True)

def server(work):  # a daemon thread, like the real one, so its worker is a daemon too
    pool = ThreadPoolExecutor(1, thread_name_prefix="index-worker")
    pool.submit(work)
    started.set()
    never.acquire()

def session(start_hidden=False):
    global started
    started = threading.Event()
    if threads == "leftover":
        threading.Thread(target=never.acquire, name="generate_js_object").start()
    elif threads == "log-lock":
        threading.Thread(target=hold_log_lock).start()
    elif threads == "pool":
        ThreadPoolExecutor(2).submit(int).result()
    elif threads in ("worker-stuck", "worker-saving"):
        work = never.acquire if threads == "worker-stuck" else save_index
        threading.Thread(target=server, args=(work,), daemon=True).start()
        started.wait()
        state.server_unfinished = threads == "worker-saving"
    if end == "raise":
        raise RuntimeError("boot failed")
    if end == "exit-3":
        raise SystemExit(3)

app_mod.run = session
sys.argv = ["the-one", "app"]
main.cli_entry()
"""


def _child(tmp_path: Path, threads: str, end: str, grace: float) -> subprocess.CompletedProcess:
    env = {**os.environ, "THE_ONE_DATA_DIR": str(tmp_path / "data"), "PYTHONPATH": str(REPO)}
    return subprocess.run(
        [sys.executable, "-c", _CHILD, threads, end, str(grace)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,  # without the timer a leftover thread runs into this
    )


@pytest.mark.parametrize(("end", "code"), [("clean", 0), ("raise", 1)])
def test_a_leftover_thread_does_not_keep_the_process(tmp_path, end, code) -> None:
    done = _child(tmp_path, "leftover", end, grace=2)
    assert done.returncode == code, done.stderr
    assert TIMER_LINE in done.stderr
    assert "leftover threads: generate_js_object; " in done.stderr
    # Python's own traceback still prints
    assert ("RuntimeError: boot failed" in done.stderr) is (end == "raise")


def test_a_stuck_executor_worker_is_named(tmp_path) -> None:
    done = _child(tmp_path, "worker-stuck", "clean", grace=2)
    assert done.returncode == 0, done.stderr
    assert "leftover threads: index-worker_0; " in done.stderr


def test_an_unfinished_servers_worker_gets_the_long_grace(tmp_path) -> None:
    # The worker needs 1.5 s; the ordinary grace is far shorter and would cut it off.
    done = _child(tmp_path, "worker-saving", "clean", grace=0.2)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split("\n")[:2] == ["index saved", "atexit ran"]
    assert TIMER_LINE not in done.stderr


def test_a_held_log_lock_does_not_block_the_exit(tmp_path) -> None:
    done = _child(tmp_path, "log-lock", "clean", grace=0.5)
    assert done.returncode == 0
    assert "atexit ran" not in done.stdout  # the timer ended it, though it could not log


@pytest.mark.parametrize(
    ("threads", "end", "code"),
    [("none", "clean", 0), ("pool", "clean", 0), ("none", "raise", 1), ("none", "exit-3", 3)],
)
def test_an_ordinary_exit_wins_the_race(tmp_path, threads, end, code) -> None:
    # A grace longer than the child's time limit: only an exit on its own can pass.
    done = _child(tmp_path, threads, end, grace=60)
    assert done.returncode == code, done.stderr
    assert "atexit ran" in done.stdout
    assert TIMER_LINE not in done.stderr


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (SystemExit(), 0),
        (SystemExit(0), 0),
        (SystemExit(7), 7),
        (SystemExit("text"), 1),
        (KeyboardInterrupt(), 130),
        (RuntimeError("x"), 1),
    ],
)
def test_exit_code_for(exc, code) -> None:
    assert exit_timer.exit_code_for(exc) == code


@pytest.mark.parametrize(("unfinished", "seconds"), [(False, 3.0), (True, 60.0)])
def test_the_grace_follows_the_servers_end(unfinished, seconds) -> None:
    state.server_unfinished = unfinished
    assert exit_timer.grace_seconds() == seconds


def test_no_in_process_test_can_start_the_real_timer(armed_exit_timers) -> None:
    assert exit_timer._start == armed_exit_timers.append


@pytest.mark.parametrize(
    ("platform", "armed"), [("linux", True), ("win32", False), ("darwin", False)]
)
@pytest.mark.parametrize(
    ("exc", "code"), [(None, 0), (RuntimeError("x"), 1), (SystemExit(3), 3)], ids=str
)
def test_the_app_branch_arms_after_the_session_on_linux_only(
    monkeypatch, armed_exit_timers, platform, armed, exc, code
) -> None:
    import the_one.interfaces.app as app_mod

    monkeypatch.setattr(sys, "platform", platform)
    state.reset()

    def session(**kw) -> None:
        assert armed_exit_timers == []  # not while the session runs
        if exc is not None:
            raise exc

    monkeypatch.setattr(app_mod, "run", session)
    monkeypatch.setattr(sys, "argv", ["the-one", "app"])
    if exc is None:
        main.cli_entry()
    else:
        with pytest.raises(type(exc)):
            main.cli_entry()
    assert armed_exit_timers == ([code] if armed else [])


def test_other_commands_do_not_arm(monkeypatch, armed_exit_timers) -> None:
    monkeypatch.setattr(sys, "argv", ["the-one", "version"])
    main.cli_entry()
    assert armed_exit_timers == []
