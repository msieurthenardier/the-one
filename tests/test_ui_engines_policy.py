"""Unit tests (unmarked, run in ``make test-unit``) for the WebKit skip/require
policy function in ``tests/browser/_ui_engines.py`` (M25 F1 L1, AC8)."""

from __future__ import annotations

import pytest
from browser._ui_engines import (
    ENGINES,
    ENGINES_ENV,
    FORCE_NOT_ISOLATED_ENV,
    FORCE_UNAVAILABLE_ENV,
    REQUIRE_ENV,
    REQUIRE_ISOLATED_ENV,
    PolicyResult,
    engines_from_env,
    isolated_chromium_policy,
    webkit_policy,
)


def test_isolated_chromium_policy() -> None:
    # Squawk 0348: the isolating-Chromium widget test must not skip silently where required.
    assert isolated_chromium_policy({}, None) == PolicyResult("ok", "")
    assert isolated_chromium_policy({REQUIRE_ISOLATED_ENV: "1"}, None).kind == "ok"
    assert isolated_chromium_policy({}, "no isolation").kind == "skip"
    assert isolated_chromium_policy({REQUIRE_ISOLATED_ENV: "0"}, "x").kind == "skip"
    r = isolated_chromium_policy({REQUIRE_ISOLATED_ENV: "1"}, "no isolation")
    assert r.kind == "fail" and "no isolation" in r.reason and REQUIRE_ISOLATED_ENV in r.reason
    assert isolated_chromium_policy({FORCE_NOT_ISOLATED_ENV: "1"}, None).kind == "skip"
    both = {FORCE_NOT_ISOLATED_ENV: "1", REQUIRE_ISOLATED_ENV: "1"}
    assert isolated_chromium_policy(both, None).kind == "fail"


def test_launch_ok_is_ok() -> None:
    assert webkit_policy({}, None) == PolicyResult("ok", "")
    assert webkit_policy({REQUIRE_ENV: "1"}, None).kind == "ok"


def test_failure_skips_when_not_required() -> None:
    r = webkit_policy({}, "libwoff missing")
    assert r.kind == "skip" and "libwoff missing" in r.reason
    assert webkit_policy({REQUIRE_ENV: "0"}, "x").kind == "skip"


def test_failure_fails_when_required() -> None:
    r = webkit_policy({REQUIRE_ENV: "1"}, "libwoff missing")
    assert r.kind == "fail" and "libwoff missing" in r.reason and REQUIRE_ENV in r.reason


def test_force_unavailable_seam() -> None:
    r = webkit_policy({FORCE_UNAVAILABLE_ENV: "1"}, None)
    assert r.kind == "skip" and FORCE_UNAVAILABLE_ENV in r.reason
    assert webkit_policy({FORCE_UNAVAILABLE_ENV: "1", REQUIRE_ENV: "1"}, None).kind == "fail"
    # A real error is kept over the forced reason.
    assert "boom" in webkit_policy({FORCE_UNAVAILABLE_ENV: "1"}, "boom").reason


# ── engines_from_env (M39 F4 DD1) ───────────────────────────────────────────


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, ["chromium", "webkit"]),
        ({ENGINES_ENV: "chromium"}, ["chromium"]),
        ({ENGINES_ENV: "webkit"}, ["webkit"]),
        ({ENGINES_ENV: "chromium,webkit"}, ["chromium", "webkit"]),
        ({ENGINES_ENV: "webkit,chromium"}, ["chromium", "webkit"]),
        ({ENGINES_ENV: " webkit , chromium "}, ["chromium", "webkit"]),
        ({ENGINES_ENV: "chromium,webkit,chromium"}, ["chromium", "webkit"]),
    ],
)
def test_engines_from_env_valid(env: dict[str, str], expected: list[str]) -> None:
    assert engines_from_env(env) == expected


@pytest.mark.parametrize("value", ["", "chromium,,webkit", "chromium,", "Chromium", "firefox"])
def test_engines_from_env_rejects_bad_values_naming_the_variable(value: str) -> None:
    with pytest.raises(ValueError, match=ENGINES_ENV):
        engines_from_env({ENGINES_ENV: value})


def test_engines_is_built_from_the_environment() -> None:
    import os

    assert ENGINES == engines_from_env(os.environ)
