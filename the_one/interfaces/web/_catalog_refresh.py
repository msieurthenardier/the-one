"""Daily model-catalog refresh loop.

Moved out of ``interfaces/web/app.py`` (M41 F1 L1). The lifespan calls ``start()`` where it
used to create the task and awaits ``shutdown_drain()`` where it used to drain it.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os

# The loop's log lines were emitted on the app module's logger before the move.
logger = logging.getLogger("the_one.interfaces.web.app")

_catalog_refresh_task: asyncio.Task | None = None


def start() -> None:
    """Create and keep the refresh task (the lifespan's startup step)."""
    global _catalog_refresh_task
    _catalog_refresh_task = asyncio.create_task(_model_catalog_refresh_loop())


def _get_catalog_refresh_check_interval() -> int:
    """THE_ONE_CATALOG_REFRESH_CHECK_INTERVAL_SECONDS at call time; default 3600
    (coarse — the due-check gates the actual 24h refresh). Floored at 60s
    so a 0/negative value can't tight-loop."""
    raw = os.environ.get("THE_ONE_CATALOG_REFRESH_CHECK_INTERVAL_SECONDS")
    if raw is None:
        return 3600
    try:
        return max(60, int(raw))
    except ValueError:
        logger.warning(
            "THE_ONE_CATALOG_REFRESH_CHECK_INTERVAL_SECONDS=%r not an int; using 3600", raw
        )
        return 3600


async def _model_catalog_refresh_loop() -> None:
    """Due-based daily model-catalog refresh. Catch-up on entry, then sleep+recheck.
    M16 F05 L02 — mirrors _chat_history_purge_loop (F03 L3)."""
    from the_one.llm.model_catalog import _refresh_due, refresh_catalog_cache

    async def _maybe_refresh() -> None:
        try:
            if _refresh_due():
                await refresh_catalog_cache()
        except Exception:
            logger.exception("model-catalog refresh pass raised; continuing")

    await _maybe_refresh()  # startup catch-up (guarded)
    while True:
        await asyncio.sleep(_get_catalog_refresh_check_interval())
        await _maybe_refresh()


async def shutdown_drain() -> None:
    global _catalog_refresh_task
    task = _catalog_refresh_task
    if task is not None and not task.done():
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    _catalog_refresh_task = None
