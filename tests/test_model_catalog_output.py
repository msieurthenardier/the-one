"""Sortie 30 DD7: the catalog's ``output`` section (``output_limit_for``, the refresh, the
script's ``--output-only`` mode, the bundled seed)."""

from __future__ import annotations

import importlib.resources
import importlib.util
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import the_one.llm.model_catalog as mod
from the_one.llm.model_catalog import (
    _reset_for_tests,
    output_limit_for,
    project_raw_output,
    refresh_catalog_cache,
)


@pytest.fixture(autouse=True)
def _fresh_catalog():
    _reset_for_tests(None)
    yield
    _reset_for_tests(None)


def _seed_file() -> dict:
    path = importlib.resources.files("the_one.llm").joinpath("data").joinpath("model_catalog.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _payload(models_by_provider: dict[str, dict[str, tuple[int, int | None]]]) -> dict:
    """A models.dev nested payload: ``{provider: {model: (context, output)}}``."""
    return {
        p: {
            "id": p,
            "models": {
                m: {"id": m, "limit": {"context": c, **({"output": o} if o else {})}}
                for m, (c, o) in models.items()
            },
        }
        for p, models in models_by_provider.items()
    }


def _full_seed_payload(output_overrides: dict | None = None) -> dict:
    """A payload covering every seed (provider, model) pair so the zero-model guard passes."""
    seed = _seed_file()
    out = {p: dict(m) for p, m in seed.get("output", {}).items()}
    for p, m in (output_overrides or {}).items():
        out.setdefault(p, {}).update(m)
    contexts = {p: dict(m) for p, m in seed["providers"].items()}
    for p, models in out.items():  # a model with an output limit but no context row
        for m in models:
            contexts.setdefault(p, {}).setdefault(m, 1_000_000)
    return _payload(
        {
            p: {m: (c, out.get(p, {}).get(m)) for m, c in models.items()}
            for p, models in contexts.items()
        }
    )


# ---------------------------------------------------------------- output_limit_for


def test_exact_match_beats_prefix():
    _reset_for_tests({"output": {"anthropic": {"claude-x": 1000, "claude-x-1": 2000}}}, seed={})
    assert output_limit_for("anthropic", "claude-x-1") == 2000
    assert output_limit_for("anthropic", "claude-x") == 1000


def test_longest_prefix_wins():
    _reset_for_tests(
        {"output": {"openai": {"gpt-4": 100, "gpt-4o": 200, "gpt-4o-mini": 300}}}, seed={}
    )
    assert output_limit_for("openai", "gpt-4o-2024-08-06") == 200
    assert output_limit_for("openai", "gpt-4o-mini-2024") == 300


def test_miss_and_load_failure_return_none(monkeypatch):
    _reset_for_tests({"output": {"openai": {"gpt-4o": 200}}}, seed={})
    assert output_limit_for("openai", "unknown") is None
    assert output_limit_for("anthropic", "claude-x") is None

    def boom():
        raise OSError("no seed")

    _reset_for_tests(None)
    monkeypatch.setattr(mod, "_load_catalog", boom)
    monkeypatch.setattr(mod, "_load_seed", boom)
    assert output_limit_for("anthropic", "claude-fable-5-2") is None


def test_a_cache_without_output_reads_the_seeds():
    _reset_for_tests({"providers": {}}, seed={"output": {"anthropic": {"claude-x": 777}}})
    assert output_limit_for("anthropic", "claude-x") == 777


def test_a_blanked_seed_hides_the_bundled_output():
    _reset_for_tests({"providers": {}}, seed={})
    assert output_limit_for("anthropic", "claude-fable-5-2") is None


# ---------------------------------------------------------------- the bundled seed


def test_the_seed_gives_claude_fable_5_2_128000():
    assert output_limit_for("anthropic", "claude-fable-5-2") == 128000


def test_the_seed_holds_an_exact_claude_fable_5_2_entry():
    """Recorded for the flight log: 128,000 is an exact entry, not the ``claude-fable-5`` prefix."""
    assert _seed_file()["output"]["anthropic"]["claude-fable-5-2"] == 128000


def test_the_seed_still_has_its_context_sections():
    seed = _seed_file()
    assert {"generated_at", "source", "providers", "output"} <= set(seed)
    assert "claude-fable-5" in seed["providers"]["anthropic"]


# ---------------------------------------------------------------- projection


def test_project_raw_output_reads_limit_output():
    raw = _payload({"anthropic": {"claude-a": (200_000, 64_000), "claude-b": (1, None)}})
    assert project_raw_output(raw) == {"anthropic": {"claude-a": 64_000}}


def test_project_raw_output_ignores_other_providers_and_bad_values():
    raw = {
        "openai": {"models": {"gpt-x": {"limit": {"output": "big"}}, "gpt-y": {"limit": {}}}},
        "mistral": {"models": {"m": {"limit": {"output": 5}}}},
    }
    assert project_raw_output(raw) == {}


# ---------------------------------------------------------------- refresh_catalog_cache


def _mock_response(payload) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = payload
    resp.raise_for_status = MagicMock()
    return resp


async def _refresh(tmp_path, monkeypatch, payload) -> dict | None:
    monkeypatch.setattr(mod.settings, "data_dir", tmp_path)
    with patch("httpx.AsyncClient.get", AsyncMock(return_value=_mock_response(payload))):
        ok = await refresh_catalog_cache()
    cache = tmp_path / "model_catalog.json"
    return json.loads(cache.read_text(encoding="utf-8")) if ok else None


async def test_refresh_writes_the_output_section(tmp_path, monkeypatch):
    written = await _refresh(
        tmp_path, monkeypatch, _full_seed_payload({"anthropic": {"claude-fable-5-2": 99_000}})
    )
    assert written["output"]["anthropic"]["claude-fable-5-2"] == 99_000
    _reset_for_tests(None)
    assert output_limit_for("anthropic", "claude-fable-5-2") == 99_000


async def test_a_lowered_upstream_value_replaces_the_seeds_higher_one(tmp_path, monkeypatch):
    assert _seed_file()["output"]["anthropic"]["claude-fable-5"] == 128000
    written = await _refresh(
        tmp_path, monkeypatch, _full_seed_payload({"anthropic": {"claude-fable-5": 64_000}})
    )
    assert written["output"]["anthropic"]["claude-fable-5"] == 64_000


async def test_a_seed_output_pair_upstream_lacks_is_kept(tmp_path, monkeypatch):
    seed = _seed_file()
    payload = _full_seed_payload()
    del payload["anthropic"]["models"]["claude-fable-5-2"]["limit"]["output"]
    written = await _refresh(tmp_path, monkeypatch, payload)
    assert (
        written["output"]["anthropic"]["claude-fable-5-2"]
        == seed["output"]["anthropic"]["claude-fable-5-2"]
    )


async def test_a_fetch_with_providers_and_no_output_still_writes(tmp_path, monkeypatch):
    payload = _full_seed_payload()
    for entry in payload.values():
        for model in entry["models"].values():
            model["limit"].pop("output", None)
    written = await _refresh(tmp_path, monkeypatch, payload)
    assert written is not None
    # Every seed output pair survives as the floor.
    assert written["output"] == _seed_file()["output"]


# ---------------------------------------------------------------- the script


def _script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "refresh_model_catalog.py"
    spec = importlib.util.spec_from_file_location("refresh_model_catalog_output_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_output_only_rewrites_only_the_output_section(tmp_path):
    script = _script()
    seed_path = tmp_path / "seed.json"
    original = {
        "generated_at": "2026-01-01",
        "providers": {"anthropic": {"claude-a": 200_000}},
        "source": "models.dev",
    }
    seed_path.write_text(json.dumps(original, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    raw = _payload({"anthropic": {"claude-a": (999, 64_000)}})

    count = script.write_output_only(raw, seed_path)

    after = json.loads(seed_path.read_text(encoding="utf-8"))
    assert count == 1
    assert after["output"] == {"anthropic": {"claude-a": 64_000}}
    assert {k: v for k, v in after.items() if k != "output"} == original
    assert after["providers"] == {"anthropic": {"claude-a": 200_000}}  # context untouched


def test_output_only_keeps_a_seed_pair_upstream_dropped_and_lets_upstream_win(tmp_path):
    script = _script()
    seed_path = tmp_path / "seed.json"
    seed_path.write_text(
        json.dumps(
            {"providers": {}, "output": {"anthropic": {"old": 8_192, "both": 128_000}}},
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    script.write_output_only(_payload({"anthropic": {"both": (1, 64_000)}}), seed_path)
    after = json.loads(seed_path.read_text(encoding="utf-8"))
    assert after["output"]["anthropic"] == {"old": 8_192, "both": 64_000}
