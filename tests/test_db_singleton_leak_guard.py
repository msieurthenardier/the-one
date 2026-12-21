"""The leak guard behind the autouse ``_no_db_singleton_outlives_its_test`` fixture
(``_close_leaked_db_singleton`` in tests/conftest.py).

A test that leaves the ``get_connection()`` singleton open hands the next test on the worker a
connection bound to a closed event loop: whatever awaits it never returns and the unit tier
stalls to its timeout. These tests call the helper directly with fake connections, so none
depends on test order or on which xdist worker runs it.
"""

from __future__ import annotations

import warnings

import pytest

from tests.conftest import _close_leaked_db_singleton
from the_one.db import connection as db_connection


class _FakeConnection:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.closed = False

    async def close(self) -> None:
        if self.fail:
            raise RuntimeError("event loop is closed")
        self.closed = True


def test_closes_a_planted_open_singleton(monkeypatch) -> None:
    fake = _FakeConnection()
    monkeypatch.setattr(db_connection, "_connection", fake)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert _close_leaked_db_singleton("some/test.py::leaker") is True
    assert fake.closed
    assert db_connection._connection is None


def test_a_connection_that_will_not_close_is_still_dropped(monkeypatch) -> None:
    monkeypatch.setattr(db_connection, "_connection", _FakeConnection(fail=True))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert _close_leaked_db_singleton("some/test.py::leaker") is True
    assert db_connection._connection is None


def test_nothing_planted_is_a_no_op(monkeypatch) -> None:
    monkeypatch.setattr(db_connection, "_connection", None)
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # a warning here would raise
        assert _close_leaked_db_singleton("some/test.py::clean") is False
    assert db_connection._connection is None


def test_a_leak_warns_naming_the_leaking_test(monkeypatch) -> None:
    monkeypatch.setattr(db_connection, "_connection", _FakeConnection())
    with pytest.warns(UserWarning, match=r"some/test\.py::leaker"):
        _close_leaked_db_singleton("some/test.py::leaker")
