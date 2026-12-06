"""The desktop window routes (``/api/window/*``), moved out of ``app.py`` in Mission 38 Flight 1
(DD10). Plain ``def`` handlers so FastAPI runs them in its threadpool; the desktop modules are
imported lazily so the web app imports without the GUI stack. ``app.py`` includes ``router``."""

from __future__ import annotations

import logging
import os
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter()


class WindowFocusBody(BaseModel):
    """Optional body of ``POST /api/window/focus`` (all fields optional)."""

    # The launching desktop's XDG_ACTIVATION_TOKEN / DESKTOP_STARTUP_ID: opaque,
    # used only to raise our window, and only a short prefix is ever logged.
    activation_token: str | None = Field(default=None, max_length=256, pattern=r"^[\x21-\x7e]*$")


@router.post("/api/window/focus")
def window_focus(body: WindowFocusBody | None = None) -> dict[str, Any]:
    # Lazy import: the web app must stay importable without the GUI stack
    # (serve mode, CI). The desktop module pulls pywebview only when present.
    from the_one.interfaces.desktop.window_control import focus_window

    token = body.activation_token if body is not None else None
    return {"focused": focus_window(token) if token else focus_window()}


@router.get("/api/window/state")
def window_state_get() -> dict[str, Any]:
    """The desktop window's state, visibility read from GTK itself (M32 F2 L03)."""
    try:
        from the_one.interfaces.desktop.window_control import window_state

        return window_state()
    except Exception:
        logger.warning("window_state: raised", exc_info=True)
        # The shell could not be read: no desktop session is reachable from here,
        # which is the same rule as ``mode: "serve"`` (``_session is None``).
        return {
            "desktop": False,
            "mode": "serve",
            "visible": None,
            "mapped": None,
            "pid": os.getpid(),
        }


@router.post("/api/window/quit")
def window_quit() -> dict[str, Any]:
    """Quit the desktop session (M32 F2 L03, L05).

    ``state`` is what was quit: ``"window"``, ``"booting"`` (the quit is honoured
    at the boot's next checkpoint), ``"browser"`` (the fallback server drains), or
    null (a bare ``serve``: nothing to quit). ``quit`` is true for the first three.
    """
    try:
        from the_one.interfaces.desktop.window_control import quit_desktop

        state = quit_desktop()
    except Exception:
        logger.warning("window_quit: raised", exc_info=True)
        state = None
    return {"quit": state is not None, "pid": os.getpid(), "state": state}


class WindowChromeBody(BaseModel):
    """Body of ``POST /api/window/chrome``: the page's resolved theme."""

    theme: Literal["light", "dark"]


@router.post("/api/window/chrome")
def window_chrome_post(body: WindowChromeBody) -> dict[str, Any]:
    """Tell the desktop shell the page's resolved theme (M25 F5 L2).

    A plain ``def`` so FastAPI runs it in its threadpool: the UI-thread apply
    (bounded wait) must not block the event loop that serves the chat
    WebSockets. Returns ``{"theme", "desktop", "tinted"}``; ``tinted`` is true,
    false or ``"pending"``. Lazy import, as ``window_focus``.
    """
    from the_one.interfaces.desktop.window_control import set_window_theme

    return set_window_theme(body.theme)


@router.get("/api/window/chrome")
def window_chrome_get() -> dict[str, Any]:
    """The chrome state read-back (requested, last applied, HRESULTs, pending)."""
    from the_one.interfaces.desktop import chrome

    return chrome.snapshot()
