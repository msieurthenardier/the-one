"""The hidden start and the tray wiring (sortie 27, leg 2, DD4).

``the-one app --hidden`` (what the start-at-sign-in entry runs) starts the desktop app without
showing its window whenever something can bring it back: a tray icon, or the macOS Dock. This
module holds that decision and the tray wiring that ``shell.py``'s boot used to carry inline, so
``shell.py`` stays under its size ceiling.

Everything native is reached through its module (``tray.build_tray``,
``desktop_host.detect_tray``, ``window_control``), never by importing a name, so a test patches
it where it is defined. This module never imports ``shell``: ``wire_tray`` takes the session.
"""

from __future__ import annotations

import logging
import time
from threading import Thread as _RealThread  # unaffected by a patched threading.Thread

from the_one.interfaces.desktop import host as desktop_host
from the_one.interfaces.desktop import tray, window_control
from the_one.interfaces.desktop.session_state import state

# The shell's logger name, so every line keeps the name it had inside ``_boot``.
log = logging.getLogger("the_one.interfaces.desktop.shell")

# Linux, hidden start only: the notification area may not be up yet at sign-in, so a probe that
# says ``none`` or ``unavailable`` is retried every RETRY_INTERVAL for up to RETRY_BOUND seconds
# before the no-tray decision. A normal launch probes once. POLL is the quit check's step.
RETRY_INTERVAL = 2.0
RETRY_BOUND = 20.0
POLL = 0.05


class _NoTrayError(Exception):
    """Internal control flow: the tray decision was "no tray"."""


def _wait(seconds: float) -> bool:
    """Sleep ``seconds`` in short steps. True when a quit was requested meanwhile."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if state.quit_was_requested():
            return True
        time.sleep(POLL)
    return state.quit_was_requested()


def _detect(backend, retry: bool) -> tuple[str, str]:
    """Probe the tray once; on a hidden start keep probing while there is none (bounded)."""
    mode, reason = desktop_host.detect_tray(backend)
    waited = 0.0
    while retry and mode in ("none", "unavailable") and waited < RETRY_BOUND:
        if _wait(RETRY_INTERVAL):
            return "none", "quit requested"
        waited += RETRY_INTERVAL
        mode, reason = desktop_host.detect_tray(backend)
    return mode, reason


def wire_tray(session, policy, *, retry: bool = False) -> bool:
    """Decide and start the tray (Step 5 of the boot). True when a tray icon is running.

    Degrades gracefully: with no tray the close handler's F4 fallback applies. On Linux the tray
    is decided first (M32 F2 L02): with no StatusNotifier host or X11 tray pystray is never
    imported. ``session._icon`` is assigned before ``run_detached`` (Windows' only close-to-tray
    signal) and cleared again when ``run_detached`` raises. Sets ``state.tray_running``.
    """
    running = False
    try:
        tray_backend = None
        if policy.tray.skip:
            raise _NoTrayError  # dock mode: no tray, pystray not imported
        if policy.tray.detect:
            tray_backend = desktop_host.choose_pystray_backend()
            mode, reason = _detect(tray_backend, retry)
            if mode in ("none", "unavailable"):
                state.tray_mode = "none"
                log.info("No system tray (%s: %s); tray not started", mode, reason)
                raise _NoTrayError
        if tray_backend is not None:
            session._icon = tray.build_tray(
                on_show=session._on_show,
                on_quit=session._on_quit,
                backend=tray_backend,
            )
        else:
            session._icon = tray.build_tray(on_show=session._on_show, on_quit=session._on_quit)
        try:
            session._icon.run_detached()
        except Exception:
            session._icon = None  # a window shown later must not close to a dead tray
            raise
        running = True
        if policy.tray.records_tray_mode:
            state.tray_mode = mode
    except _NoTrayError:
        pass
    except Exception:
        if policy.tray.records_tray_mode:
            state.tray_mode = "failed"
        log.warning(
            "System tray unavailable — close button will exit the app (F4 fallback)",
            exc_info=True,
        )
    state.tray_running = running
    return running


def keep_hidden(session, policy) -> bool:
    """A hidden start's decision, before the show step: True keeps the window never shown.

    Wires the tray first (with the Linux retry). The window stays hidden when a tray icon runs,
    on macOS (the Dock brings it back) or when a quit is already under way (the publish step
    then quits); otherwise, a failed tray included, the caller shows it as a normal launch does.
    """
    running = wire_tray(session, policy, retry=True)
    keep = running or state.tray_mode == "dock" or state.quit_was_requested()
    if keep:
        window_control._mark_hidden()
        state.window_never_shown = True
        log.info("hidden start: window kept hidden (tray_running=%s)", running)
    else:
        log.info("hidden start: no way to bring the window back; showing it")
    return keep


def start_refresh() -> None:
    """After the window is published: repair a start-at-sign-in entry whose target has gone.

    Packaged builds only; a daemon thread, and ``autostart.refresh`` never raises.
    """
    from the_one.platform.env import is_frozen

    if not is_frozen():
        return
    from the_one.platform import autostart

    _RealThread(target=autostart.refresh, daemon=True, name="autostart-refresh").start()


__all__ = ["RETRY_BOUND", "RETRY_INTERVAL", "keep_hidden", "start_refresh", "wire_tray"]
