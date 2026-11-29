"""Tests for the validator on ``Connector.config``.

Mission 23 Flight 2 Leg 1 introduced a compact reserved-key validator; Sortie 23 (DD2)
closed it over ``enabled`` alone: routing (peers, channels, owners, always-listen) lives
in ``connector_peers`` / ``connector_channels``, so any old routing key is an error.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from the_one.db.models import Connector


def _connector(config: dict) -> Connector:
    return Connector(id="c1", name="Test", type="stub", config=config)


def test_empty_config_is_valid() -> None:
    conn = _connector({})
    assert conn.config == {}


def test_only_enabled_is_accepted() -> None:
    assert _connector({"enabled": False}).config == {"enabled": False}


def test_unknown_top_level_key_rejected() -> None:
    with pytest.raises(ValidationError, match="unknown key"):
        _connector({"routing_rules": []})


@pytest.mark.parametrize(
    "key, value",
    [
        ("default_agent", "bot"),
        ("channel_map", {"ch-1": "bot"}),
        ("allowlist", {"peers": ["p1"], "channels": ["ch-1"]}),
        ("always_listen", ["ch-1"]),
    ],
)
def test_every_retired_routing_key_is_rejected(key: str, value: object) -> None:
    """The old binding keys are a validation error, even when well-formed."""
    with pytest.raises(ValidationError, match="unknown key"):
        _connector({key: value})


def test_enabled_key_absent_validates() -> None:
    conn = _connector({})
    assert "enabled" not in conn.config


def test_enabled_true_is_accepted() -> None:
    conn = _connector({"enabled": True})
    assert conn.config["enabled"] is True


def test_enabled_false_is_accepted() -> None:
    conn = _connector({"enabled": False})
    assert conn.config["enabled"] is False


def test_enabled_must_be_bool() -> None:
    with pytest.raises(ValidationError, match="enabled"):
        _connector({"enabled": "yes"})


def test_enabled_int_rejected() -> None:
    """Pydantic/Python bool is an int subclass — an int literal must still
    be rejected (not silently truthy-coerced)."""
    with pytest.raises(ValidationError, match="enabled"):
        _connector({"enabled": 1})
