"""Unit tests for the selector backtest and its supporting options (Mission 39 / Flight 1 / Leg 4).

Each test builds a throwaway git repo (the fixtures of ``test_test_map_select``) and checks the
``--source-only`` / ``--only`` filters, the new-side translation used when the map descends from
the change, the developer-script rule, the fallback counters and the backtest report. No browser.
"""

from __future__ import annotations

import json

import pytest
from test_test_map_select import (  # noqa: F401 - repo is a fixture
    MOD,
    MOD_SRC,
    build_map,
    cli,
    names,
    replace_line,
    repo,
    run,
)

from scripts.test_map import backtest, render, rules, select

EDIT_F2 = replace_line(MOD_SRC, 10, "    return x * 3")  # f2's body: only test_b ran it


def test_source_only_drops_changed_test_paths(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    edits = {MOD: EDIT_F2, "tests/browser/test_c.py": "def test_c():\n    assert True\n"}
    new = repo.commit(edits)
    both = select.select(repo.root, f"{repo.base}..{new}", mp)
    only_source = select.select(repo.root, f"{repo.base}..{new}", mp, source_only=True)
    assert names(both) == {"test_b", "test_c"}
    assert names(only_source) == {"test_b"}


def test_source_only_does_not_hide_a_harness_file_outside_tests(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2, "Makefile": "x:\n"})
    sel = select.select(repo.root, f"{repo.base}..{new}", mp, source_only=True)
    assert sel.full and "Makefile" in sel.reason


def test_only_keeps_the_changed_paths_matching_its_globs(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2, "Makefile": "x:\n"})
    sel = select.select(repo.root, f"{repo.base}..{new}", mp, only=("the_one/**",))
    assert not sel.full and names(sel) == {"test_b"}


def test_a_map_built_on_the_change_translates_its_new_side_lines(repo, tmp_path) -> None:  # noqa: F811
    new = repo.commit({MOD: EDIT_F2})
    mp = build_map(repo, tmp_path, commit=new)  # the map descends from (here: is) the change
    sel = select.select(repo.root, f"{repo.base}..{new}", mp)
    assert names(sel) == {"test_b"}
    assert (sel.measured_lines, sel.fallback_lines) == (1, 0)


def test_a_map_older_than_the_change_still_reads_the_old_side(repo, tmp_path) -> None:  # noqa: F811
    """Control: the forward direction (map before the change) is unchanged."""
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2})
    sel = select.select(repo.root, f"{repo.base}..{new}", mp)
    assert names(sel) == {"test_b"}
    assert (sel.measured_lines, sel.fallback_lines) == (1, 0)


def test_new_side_mode_counts_a_line_changed_since_the_map_as_fallback(repo, tmp_path) -> None:  # noqa: F811
    c1 = repo.commit({MOD: EDIT_F2})
    c2 = repo.commit({MOD: replace_line(EDIT_F2, 10, "    return x * 4")})
    mp = build_map(repo, tmp_path, commit=c2)
    sel = select.select(repo.root, f"{repo.base}..{c1}", mp)
    # the map's commit descends from c1, and line 10 changed again in between
    assert names(sel) == {"test_a", "test_b", "test_m"}
    assert (sel.measured_lines, sel.fallback_lines) == (1, 1)


def test_a_deletion_at_a_boundary_is_module_level_never_smoke_only(repo, tmp_path) -> None:  # noqa: F811
    lines = MOD_SRC.splitlines()
    without_unused = "\n".join(lines[:17] + lines[19:]) + "\n"  # drops def f_unused and its body
    new = repo.commit({MOD: without_unused})
    mp = build_map(repo, tmp_path, commit=new)
    sel = select.select(repo.root, f"{repo.base}..{new}", mp)
    assert names(sel) == {"test_a", "test_b", "test_m"}


def test_a_deletion_inside_a_function_resolves_to_that_function(repo, tmp_path) -> None:  # noqa: F811
    base_lines = MOD_SRC.splitlines()
    trimmed = "\n".join(base_lines[:4] + base_lines[5:]) + "\n"  # drops `y = x + 1` in f1
    new = repo.commit({MOD: trimmed})
    mp = build_map(repo, tmp_path, commit=new)
    sel = select.select(repo.root, f"{repo.base}..{new}", mp)
    assert names(sel) == {"test_a"}  # f1's remaining body ran only in test_a


def test_a_developer_script_selects_only_the_tests_that_name_it(repo, tmp_path) -> None:  # noqa: F811
    named = repo.commit({"tests/browser/test_a.py": "def test_a():\n    return 'widget_sink'\n"})
    mp = build_map(repo, tmp_path, commit=named)
    new = repo.commit({"scripts/widget_sink.py": "x = 1\n"})
    sel = select.select(repo.root, f"{named}..{new}", mp)
    assert not sel.full and names(sel) == {"test_a"}
    assert "dev-scripts" in sel.files["tests/browser/test_a.py"][0]


def test_an_unnamed_developer_script_selects_nothing_and_is_not_full(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({"scripts/probe/x.js": "// probe\n", "scripts/other.py": "x = 1\n"})
    sel = select.select(repo.root, f"{repo.base}..{new}", mp)
    assert not sel.full and not sel.files


def test_dev_script_rule_does_not_shadow_the_harness_files() -> None:
    assert rules.match("scripts/run-tests.sh").name == "full-suite-harness"
    assert rules.match("scripts/test_map/select.py").name == "full-suite-harness"
    assert rules.match("scripts/ui_capture.py").name == "dev-scripts"
    assert rules.match("scripts/probe/narrow/report.js").name == "dev-scripts"


def test_json_carries_the_line_counters(repo, tmp_path) -> None:  # noqa: F811
    new = repo.commit({MOD: EDIT_F2})
    mp = build_map(repo, tmp_path, commit=new)
    sel = select.select(repo.root, f"{repo.base}..{new}", mp)
    j = json.loads(render.as_json(sel))
    assert (j["measured_lines"], j["fallback_lines"]) == (1, 0)


def test_cli_select_takes_source_only_and_only(repo, tmp_path, monkeypatch, capsys) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2, "Makefile": "x:\n"})
    monkeypatch.setattr(cli, "REPO", repo.root)
    args = ["select", "--range", f"{repo.base}..{new}", "--map", mp, "--json"]
    cli.main([*args, "--only", "the_one/**"])
    assert not json.loads(capsys.readouterr().out)["full"]
    cli.main([*args, "--source-only"])
    assert json.loads(capsys.readouterr().out)["full"]


def test_subject_prefixes_split_small_and_large_changes() -> None:
    kind = backtest._kind
    assert kind("squawk/0479: prompt boxes (#419)") == "small"
    assert kind("release: v1.3.0 (#420)") == "small"
    assert kind("docs: record the rule (#398)") == "small"
    assert kind("flight/3: Alignment (Mission 38) (#418)") == "large"
    assert kind("sortie/24: Add bots by id (#410)") == "large"
    assert kind("Mission 37 Flight 1: Unit-tier runtime III (#390)") == "large"
    assert kind("Merge pull request #394 from x/flight/02-y") == "large"
    assert kind("squawk: turnaround 2026-11-29 (#413)") == "small"


def test_percentile_is_nearest_rank() -> None:
    values = [float(n) for n in range(1, 11)]
    assert backtest._percentile(values, 0.9) == 9.0
    assert backtest._percentile(values, 1.0) == 10.0
    assert backtest._percentile([5.0], 0.9) == 5.0


def test_full_reasons_group_by_path() -> None:
    sel = select.Selection()
    sel.set_full("harness or build file changed: Makefile (rule full-suite-harness)", "harness")
    assert backtest._category(sel) == "harness: Makefile"
    sel.set_full("unmapped path foo/bar.py: no rule claims it", "unmapped")
    assert backtest._category(sel) == "unmapped: foo/bar.py"


def _cases(path, commit: str, failing: list[str], breaking: list[str]) -> str:
    data = {
        "cases": [
            {
                "id": "t1",
                "kind": "recorded",
                "title": "t",
                "source": "s",
                "commit": commit,
                "breaking_paths": breaking,
                "failing": [{"file": f, "now": f} for f in failing],
            },
            {"id": "t2", "kind": "excluded", "title": "u", "source": "s", "reason": "unit tier"},
        ]
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_the_report_finds_hits_and_names_a_miss_first(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2, "tests/browser/test_c.py": "def test_c():\n    pass\n# x\n"})
    cases = _cases(
        tmp_path / "cases.json",
        new,
        ["tests/browser/test_b.py", "tests/browser/test_chat.py"],
        [MOD],
    )
    text = backtest.report(repo.root, cases, mp, head=new, since="1970-01-01")
    divert = text.split("## Divert check")[1].split("##")[0]
    assert "1 failing file(s) were NOT selected" in divert and "test_chat.py" in divert
    assert "| t1 | recorded |" in text and "| hit |" in text and "MISS" in text
    assert "t2 (excluded): unit tier" in text
    assert "## Replay (b): the last 1 first-parent changes" in text


def test_the_report_has_no_miss_line_when_every_failing_file_is_selected(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2})
    cases = _cases(tmp_path / "cases.json", new, ["tests/browser/test_b.py"], [MOD])
    text = backtest.report(repo.root, cases, mp, head=new, since="1970-01-01")
    assert "every failing browser test file of every replayable case is selected" in text


def test_a_failing_test_gone_today_is_reported_not_counted_as_a_miss(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2})
    cases = _cases(tmp_path / "cases.json", new, ["tests/browser/test_deleted.py"], [MOD])
    text = backtest.report(repo.root, cases, mp, head=new, since="1970-01-01")
    assert "test gone" in text and "every failing browser test file" in text


def test_the_report_is_the_same_twice(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2})
    cases = _cases(tmp_path / "cases.json", new, ["tests/browser/test_b.py"], [MOD])
    first = backtest.report(repo.root, cases, mp, head=new, since="1970-01-01")
    again = backtest.report(repo.root, cases, mp, head=new, since="1970-01-01")
    assert first == again


def test_the_report_shows_before_and_after_and_the_remaining_causes(repo, tmp_path) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({"the_one/__init__.py": '__version__ = "2"\n', "docs/a.md": "doc 2\n"})
    cases = _cases(tmp_path / "cases.json", new, ["tests/browser/test_b.py"], [MOD])
    text = backtest.report(repo.root, cases, mp, head=new, since="1970-01-01")
    assert "gate before (min)" in text and "| all, before |" in text and "| all, after |" in text
    assert "## What keeps a change above 10 min" in text
    run(repo.root, "status")  # the temporary repo is still healthy


def _junit(directory, seconds: dict[str, float]):
    directory.mkdir()
    cases = "".join(
        f'<testcase classname="tests.browser.{stem}" name="t" time="{s}"/>'
        for stem, s in seconds.items()
    )
    (directory / "lane.xml").write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>")
    return directory


def _browser_seconds(text: str, sha: str) -> float:
    (row,) = [ln for ln in text.splitlines() if ln.startswith(f"| {sha[:7]} ")]
    return float(row.split("|")[6])


def test_durations_from_changes_the_replay_b_estimate_without_rewriting_the_map(
    repo,  # noqa: F811
    tmp_path,
) -> None:
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2})
    cases = _cases(tmp_path / "cases.json", new, ["tests/browser/test_b.py"], [MOD])
    on_disk = open(mp, "rb").read()
    fast = backtest.report(
        repo.root, cases, mp, new, "1970-01-01", None, _junit(tmp_path / "j1", {"test_b": 5.0})
    )
    slow = backtest.report(
        repo.root, cases, mp, new, "1970-01-01", None, _junit(tmp_path / "j2", {"test_b": 500.0})
    )
    assert _browser_seconds(fast, new) == 5.0
    assert _browser_seconds(slow, new) == 500.0
    assert open(mp, "rb").read() == on_disk  # the map is only overridden in memory
    plain = backtest.report(repo.root, cases, mp, new, "1970-01-01")
    assert _browser_seconds(plain, new) not in (5.0, 500.0)  # no override leaks out of a report


def test_cli_backtest_accepts_durations_from(repo, tmp_path, monkeypatch, capsys) -> None:  # noqa: F811
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: EDIT_F2})
    cases = _cases(tmp_path / "cases.json", new, ["tests/browser/test_b.py"], [MOD])
    junit = _junit(tmp_path / "j", {"test_b": 7.0})
    argv = ["backtest", "--cases", cases, "--map", mp, "--head", new, "--since", "1970-01-01"]
    monkeypatch.setattr(cli, "REPO", repo.root)
    assert cli.main([*argv, "--durations-from", str(junit)]) == 0
    assert _browser_seconds(capsys.readouterr().out, new) == 7.0


def test_an_unknown_rule_name_is_refused_not_ignored(repo) -> None:  # noqa: F811
    with pytest.raises(ValueError):
        backtest.report(repo.root, None, None, rules=("nope",))
