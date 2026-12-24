"""On Linux, end the desktop process when a leftover thread keeps it alive (sortie 35, DD2).

Python waits at exit for every non-daemon thread. ``pywebview`` starts such threads, and one
that waits for the window loop after the loop has ended never finishes (squawk 0546), so the
window and the server are gone but the process stays. ``main.py`` arms this timer once the
desktop session has ended and then exits the normal way. An ordinary exit wins the race and is
unchanged; otherwise the timer names the leftover threads and ends the process.

``BootPolicy.arms_exit_timer`` is true on Linux only, where the hang was seen. On Windows the
timer fired on ordinary quits that had no thread left over, so no timer thread starts there.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from concurrent.futures import thread as futures_thread

from the_one.interfaces.desktop import macos_dock
from the_one.interfaces.desktop.session_state import state

log = logging.getLogger(__name__)

# Seconds an ordinary exit gets.
GRACE_SECONDS = 3.0
# The same when the server's drain ran out of time: Python also waits at exit for that
# server's executor workers, and one of them may be saving a search index.
UNFINISHED_SERVER_GRACE_SECONDS = 60.0
# Seconds the log line and the flushes get: a hung thread can hold a log or stream lock.
REPORT_SECONDS = 1.0


def exit_code_for(exc: BaseException) -> int:
    """The exit code Python gives a process that ends with ``exc``."""
    if isinstance(exc, SystemExit):
        if exc.code is None:
            return 0
        return exc.code if isinstance(exc.code, int) else 1
    # 130 is the shell's convention: Python itself ends by the SIGINT signal, with no code.
    return 130 if isinstance(exc, KeyboardInterrupt) else 1


def grace_seconds() -> float:
    """How long the exit may take, from how the session's own server ended (if it had one)."""
    return UNFINISHED_SERVER_GRACE_SECONDS if state.server_unfinished else GRACE_SECONDS


def arm(code: int) -> None:
    """End the process with ``code`` if it still exists after ``grace_seconds()``.

    Does nothing where the platform's policy says so."""
    if state.policy.arms_exit_timer:
        _start(code)


def _start(code: int) -> None:
    threading.Thread(
        target=_end_process, args=(code, grace_seconds()), name="exit-timer", daemon=True
    ).start()


def _end_process(code: int, grace: float) -> None:
    time.sleep(grace)
    try:
        report = threading.Thread(target=_report, args=(code, grace), daemon=True)
        report.start()
        report.join(REPORT_SECONDS)
    finally:
        os._exit(code)


def _leftover_names() -> list[str]:
    """The threads Python waits for at exit: the non-daemon ones and every executor worker.

    A worker started from the server's daemon thread is a daemon itself, but
    ``concurrent.futures`` joins it all the same."""
    workers = set(getattr(futures_thread, "_threads_queues", ()))
    main = threading.main_thread()
    return [
        t.name
        for t in threading.enumerate()
        if t is not main and (not t.daemon or t in workers) and t.is_alive()
    ]


def _report(code: int, grace: float) -> None:
    log.warning(
        "exit timer: still running %.1fs after the session ended; leftover threads: %s; "
        "ending the process with code %d",
        grace,
        ", ".join(_leftover_names()) or "none",
        code,
    )
    macos_dock.flush_log_handlers()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
