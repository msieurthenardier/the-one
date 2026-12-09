"""The selector's engines pass (Mission 39 / Flight 4 / Leg 1, DD9).

A change that can break WebKit (the engine harness: ``rules.ENGINE_HARNESS``) makes the selection
ask for both engines, whatever else the selection says; an ordinary change leaves ``engines`` at
``None`` (the caller's ``THE_ONE_TEST_ENGINES``). Each test builds a throwaway git repo (the
fixtures of ``test_test_map_select``). No browser.
"""

# ruff: noqa: F811
# (the ``repo`` fixture is imported from test_test_map_select and taken as a parameter)

from __future__ import annotations

import json
from pathlib import Path

from test_test_map_select import (  # noqa: F401 - repo is a fixture
    MOD,
    Repo,
    build_map,
    names,
    pick,
    repo,
)

from scripts.test_map import render, rules, select

REPO_ROOT = Path(__file__).resolve().parent.parent
BOTH = ["chromium", "webkit"]
UI_ENGINES = "tests/browser/_ui_engines.py"
SETUP = "scripts/setup-webkit-userland.sh"
SINK = ("tests/browser/_widget_sink.py", "scripts/widget_sink.py")


def test_makefile_plus_ui_engines_is_full_and_both_engines(repo, tmp_path) -> None:
    # The ordering case: the FULL rule fires first and returns early; the engines still stand.
    sel = pick(repo, {"Makefile": "all:\n", UI_ENGINES: "ENGINES = []\n"}, tmp_path)
    assert sel.full and sel.engines == BOTH
    assert "Makefile" in sel.engines_reason and UI_ENGINES in sel.engines_reason
    text = render.selection_text(sel).splitlines()
    assert text[-1].startswith("FULL ")  # the pin the runner and test_test_map_select read
    assert any(line.startswith("# engines: chromium,webkit (") for line in text[:-1])


def test_a_no_map_selection_touching_ui_engines_gives_both_engines(repo, tmp_path) -> None:
    new = repo.commit({UI_ENGINES: "ENGINES = []\n"})
    sel = select.select(repo.root, f"{repo.base}..{new}", str(tmp_path / "missing.json.gz"))
    assert sel.full and "no usage map" in sel.reason
    assert sel.engines == BOTH and UI_ENGINES in sel.engines_reason


def test_a_no_map_ordinary_change_leaves_the_engines_alone(repo, tmp_path) -> None:
    new = repo.commit({MOD: "x = 1\n"})
    sel = select.select(repo.root, f"{repo.base}..{new}", str(tmp_path / "missing.json.gz"))
    assert sel.full and sel.engines is None and sel.engines_reason == ""


def test_uv_lock_alone_gives_both_engines(repo, tmp_path) -> None:
    sel = pick(repo, {"uv.lock": "version = 1\n"}, tmp_path)
    assert sel.full and sel.engines == BOTH and "uv.lock" in sel.engines_reason


def test_the_webkit_userland_script_gives_both_engines_over_a_non_full_selection(
    repo, tmp_path
) -> None:
    sel = pick(repo, {SETUP: "#!/usr/bin/env bash\n"}, tmp_path)
    assert not sel.full  # an ordinary dev script: no FULL rule fires
    assert sel.engines == BOTH and SETUP in sel.engines_reason
    assert any(
        line.startswith("# engines: chromium,webkit (")
        for line in render.selection_text(sel).splitlines()
    )
    out = json.loads(render.as_json(sel))
    assert out["engines"] == BOTH and SETUP in out["engines_reason"]
    assert f"engines: chromium,webkit ({out['engines_reason']})" in render.explain(sel)


def test_the_harness_document_builder_gives_both_engines(repo, tmp_path) -> None:
    # Leg 2's builder module: a change to it can break WebKit only.
    path = "tests/browser/_harness_doc.py"
    assert rules.engine_harness_match(path)
    sel = pick(repo, {path: "X = 1\n"}, tmp_path)
    assert sel.engines == BOTH and path in sel.engines_reason


def test_the_widget_sink_gives_both_engines_without_going_full(repo, tmp_path) -> None:
    # The sink serves the combined harness document the WebKit escape battery loads; it is not
    # FULL (helper-browser / dev-scripts), so the engines ask is its only effect.
    for path in SINK:
        assert rules.engine_harness_match(path)
        assert rules.match(path).name != "full-suite-harness"
        sel = pick(repo, {path: "X = 1\n"}, tmp_path)
        assert sel.engines == BOTH and path in sel.engines_reason, path


def test_an_ordinary_change_gives_no_engines(repo, tmp_path) -> None:
    sel = pick(
        repo, {"the_one/interfaces/web/static/js/areas/chat/c.js": "// js2\n" * 10}, tmp_path
    )
    assert not sel.full and names(sel)
    assert sel.engines is None and sel.engines_reason == ""
    out = json.loads(render.as_json(sel))
    assert out["engines"] is None and out["engines_reason"] == ""
    assert not any(
        line.startswith("# engines:") for line in render.selection_text(sel).splitlines()
    )
    assert "the caller's default" in render.explain(sel)


def test_filtering_the_change_does_not_hide_an_engine_harness_path(repo, tmp_path) -> None:
    # `source_only` drops tests/ paths from the change `_select` works on; the engines pass
    # reads the unfiltered one.
    mp = build_map(repo, tmp_path)
    new = repo.commit({UI_ENGINES: "ENGINES = []\n"})
    sel = select.select(repo.root, f"{repo.base}..{new}", mp, source_only=True)
    assert sel.engines == BOTH and UI_ENGINES in sel.engines_reason


def test_an_uncomputable_change_gives_both_engines(repo, tmp_path) -> None:
    sel = select.select(repo.root, "nope..alsonope", str(tmp_path / "missing.json.gz"))
    assert sel.full and sel.engines == BOTH
    assert sel.engines_reason


def test_the_change_is_computed_once_when_the_map_is_loaded(repo, tmp_path, monkeypatch) -> None:
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: "x = 2\n"})
    calls = []
    real = select.diff.compute_change
    monkeypatch.setattr(
        select.diff, "compute_change", lambda *a, **k: calls.append(1) or real(*a, **k)
    )
    select.select(repo.root, f"{repo.base}..{new}", mp)
    assert len(calls) == 1


def test_every_non_glob_engine_harness_path_exists() -> None:
    for entry in rules.ENGINE_HARNESS:
        if "*" in entry:
            continue
        assert (REPO_ROOT / entry).exists(), entry


def test_engine_harness_is_a_subset_of_what_the_gate_cares_about() -> None:
    # Every entry but the WebKit userland script and the widget sink is already FULL.
    for entry in rules.ENGINE_HARNESS:
        if entry == SETUP or entry in SINK:
            assert rules.match(entry).name != "full-suite-harness"
        else:
            assert rules.match(entry).name == "full-suite-harness", entry
