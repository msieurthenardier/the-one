"""Pure unit tests: ``classify`` row by row and ``RunRegistry`` (M33 F1 L4, AC1, AC8)."""

from __future__ import annotations

import asyncio

from the_one.routines import runner
from the_one.routines.runner import RunRegistry, classify


def c(state="done", info=None, *, timed_out=False, timeout=900.0):
    return classify(state, info or {}, timed_out=timed_out, timeout_seconds=timeout)


def test_clean_ok():
    assert c(info={"started": True}) == ("ok", None)


def test_a_turn_that_never_started_is_failed_not_ok():
    """F-H1-1: no turn means no message and no reply; fail closed."""
    assert c() == ("failed", runner.NO_TURN_REASON)
    assert c(info={"step_limit": True})[0] == "failed"


def test_step_limit_ok():
    assert c(info={"started": True, "step_limit": True}) == ("ok", "Stopped at the step limit.")


def test_cut_off_ok_with_a_reason():
    assert c(info={"started": True, "cut_off": "max_tokens"}) == (
        "ok",
        "The reply ran out of room.",
    )


def test_cut_off_loses_to_error_pause_and_cancel():
    base = {"started": True, "cut_off": "max_tokens"}
    assert c(info={**base, "error": "kaput"}) == ("failed", "kaput")
    assert c(info={**base, "paused": "Notion"})[0] == "failed"
    assert c(info={**base, "cancelled": True})[0] == "stopped"


def test_paused():
    assert c(info={"paused": "Notion"}) == (
        "failed",
        "Needs a sign-in to Notion. Sign in on its page in Library, then run it again.",
    )


def test_error():
    assert c(info={"error": "kaput"}) == ("failed", "kaput")


def test_timeout_before_start_is_failed():
    assert c("cancelled", timed_out=True, timeout=900) == (
        "failed",
        "The run took longer than 15 minutes.",
    )


def test_timeout_after_start_is_failed():
    assert c("done", {"started": True, "cancelled": True}, timed_out=True, timeout=900) == (
        "failed",
        "The run took longer than 15 minutes.",
    )


def test_minutes_floor_and_rounding():
    assert c(timed_out=True, timeout=20)[1] == "The run took longer than 1 minute."
    assert c(timed_out=True, timeout=150)[1] == "The run took longer than 2 minutes."


def test_stop():
    assert c("cancelled") == ("stopped", "Stopped from the chat.")
    assert c("done", {"started": True, "cancelled": True}) == ("stopped", "Stopped from the chat.")


def test_interrupted():
    assert c("interrupted") == ("interrupted", "The app stopped during this run.")


def test_timeout_env_and_floor(monkeypatch):
    monkeypatch.delenv("THE_ONE_ROUTINE_RUN_TIMEOUT_SECONDS", raising=False)
    assert runner.routine_run_timeout_seconds() == 900
    monkeypatch.setenv("THE_ONE_ROUTINE_RUN_TIMEOUT_SECONDS", "10")
    assert runner.routine_run_timeout_seconds() == 60
    monkeypatch.setattr(runner, "_TIMEOUT_FLOOR_SECONDS", 0.05)
    monkeypatch.setenv("THE_ONE_ROUTINE_RUN_TIMEOUT_SECONDS", "0.2")
    assert runner.routine_run_timeout_seconds() == 0.2
    monkeypatch.setenv("THE_ONE_ROUTINE_RUN_TIMEOUT_SECONDS", "x")
    assert runner.routine_run_timeout_seconds() == 900


async def test_registry_try_spawn_is_synchronous_and_exclusive():
    reg = RunRegistry()
    gate = asyncio.Event()
    made = []

    async def work():
        made.append(1)
        await gate.wait()

    t1 = reg.try_spawn("r", work)
    assert t1 is not None and reg.is_running("r")
    called = []
    assert reg.try_spawn("r", lambda: called.append(1)) is None
    assert called == []  # no coroutine was created
    gate.set()
    await t1
    await asyncio.sleep(0)
    assert not reg.is_running("r")
    assert reg.try_spawn("r", work) is not None
    await reg.drain(1)


async def test_registry_drain_cancels_and_bounds():
    reg = RunRegistry()

    async def forever():
        await asyncio.sleep(60)

    t = reg.try_spawn("r", forever)
    await asyncio.sleep(0)
    await reg.drain(1.0)
    assert t.cancelled() and not reg.is_running("r")
