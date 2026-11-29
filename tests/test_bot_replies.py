"""Sortie 24 DD5: ``BotReplyCap`` with an injected clock."""

from __future__ import annotations

from the_one.connectors.bot_replies import (
    BOT_REPLY_CAP,
    BOT_REPLY_IDLE_RESET_SECONDS,
    BotReplyCap,
)

KEY = ("c", "ch", None)


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_constants_are_the_decided_values():
    assert (BOT_REPLY_CAP, BOT_REPLY_IDLE_RESET_SECONDS) == (5, 600)


def test_the_sixth_count_is_refused():
    cap = BotReplyCap(_Clock())
    assert [cap.try_count(KEY) for _ in range(6)] == [True] * 5 + [False]


def test_keys_are_independent():
    cap = BotReplyCap(_Clock())
    for _ in range(5):
        cap.try_count(KEY)
    assert cap.try_count(("c", "ch", "thread")) is True
    assert cap.try_count(("c2", "ch", None)) is True
    assert cap.try_count(KEY) is False


def test_a_person_resets_the_count():
    cap = BotReplyCap(_Clock())
    for _ in range(5):
        cap.try_count(KEY)
    cap.note_person(KEY)
    assert cap.try_count(KEY) is True
    cap.note_person(("never", "seen", None))  # a person in an untouched chat is harmless


def test_idle_reset_runs_from_the_last_counted_message():
    clock = _Clock()
    cap = BotReplyCap(clock)
    for _ in range(5):
        cap.try_count(KEY)  # counted at t=0
    clock.now = 600
    assert cap.try_count(KEY) is False  # exactly 600 s: not yet older than the window
    clock.now = 601
    assert cap.try_count(KEY) is True


def test_a_capped_message_does_not_refresh_the_timer():
    clock = _Clock()
    cap = BotReplyCap(clock)
    for _ in range(5):
        cap.try_count(KEY)
    clock.now = 500
    assert cap.try_count(KEY) is False  # dropped at t=500; must not move last_counted_at
    clock.now = 601
    assert cap.try_count(KEY) is True


def test_a_counted_message_refreshes_the_timer():
    clock = _Clock()
    cap = BotReplyCap(clock)
    for t in (0, 300, 500, 700, 900):  # five counted messages spread over 900 s
        clock.now = t
        assert cap.try_count(KEY) is True
    clock.now = 1400  # 500 s after the last counted message
    assert cap.try_count(KEY) is False
    clock.now = 1501  # 601 s after it
    assert cap.try_count(KEY) is True
