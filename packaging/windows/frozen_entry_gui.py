"""Windowed (console-less) GUI entry for the frozen Windows app.

Built into ``the-one-app.exe`` with ``console=False`` so the Start-menu / Desktop
shortcut opens the native web-view window WITHOUT a stray console window (the
operator-HAT defect: the console-subsystem ``the-one.exe`` popped a blank cmd
window when launched as the GUI).

This launcher always runs the ``app`` (native window) path regardless of argv (only
``--hidden``, which the start-at-sign-in entry passes, is kept), so the shortcut needs no
parameters. The console ``the-one.exe`` remains the CLI
(``chat`` / ``serve`` / ``doctor`` / ``version``) and backs the CI packaged-smoke.
"""

from __future__ import annotations

import multiprocessing
import sys

# M15 F6 review-fix: redirect None stdout/stderr to a log file BEFORE anything
# imports uvicorn.  PyInstaller console=False sets both streams to None; uvicorn
# calls sys.stdout.isatty() during Config() setup → AttributeError → crash.
# ensure_stdio_streams() is idempotent so the double-call in run_desktop() is safe.
from the_one.platform.env import ensure_stdio_streams

ensure_stdio_streams()

from the_one.main import cli_entry  # noqa: E402 (must come after stdio fix)


def gui_args(argv: list[str]) -> list[str]:
    """The argv for the windowed ``app`` path: ``--hidden`` (the start-at-sign-in entry) is kept."""
    if "--hidden" in argv[1:]:
        return [argv[0], "app", "--hidden"]
    return [argv[0], "app"]


if __name__ == "__main__":
    multiprocessing.freeze_support()  # DD7: no-op off-Windows; fork-bomb insurance
    # Force the windowed `app` path; the CLI lives in the separate console exe.
    sys.argv = gui_args(sys.argv)
    cli_entry()
