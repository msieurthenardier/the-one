"""The runner's capped mode (M40 F3 L2, DD11): ``run-tests.sh --parallel N --select FILE`` where the
file's first line is ``# capped`` runs up to three ``capped-N`` children of explicit item ids.

The helpers (the fake pytest, ``_run_parallel``, the history-hook environment) live in
``tests/_runner_helpers.py``, shared with ``tests/test_run_tests_lanes.py`` (squawk 0486).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from _runner_helpers import (
    _HISTORY_TIMEOUT,
    FAIL_XML,
    REPO,
    SCRIPT,
    _calls,
    _children,
    _history_run,
    _run_parallel,
    _selection,
    _store,
)

from scripts.test_history import record
from scripts.test_map import shell_lanes

A = "tests/browser/test_flow_picker.py::test_a[chromium]"
B = "tests/browser/test_flow_picker.py::test_a[webkit]"
SPACED = "tests/browser/test_x.py::test_y[after-5 times-want1]"
BARE = "tests/browser/test_flow_chat.py::test_chat_send_receives_mock_response"


CANDIDATES = "# candidates: change=2244 in-file=10 edited=98 area=7/13"


def _capped(
    tmp_path: Path,
    *,
    engines: str = "chromium",
    query: str = "",
    body=None,
    candidates: str | None = None,
) -> Path:
    lines = ["# capped", f"# engines: {engines}", f"# query: {query}"]
    if candidates is not None:
        lines.append(candidates)
    lines += (
        body if body is not None else ["# child 1", A, B, "# child 2", SPACED, "# child 3", BARE]
    )
    return _selection(tmp_path, *lines)


def test_a_header_only_file_selects_nothing_and_exits_0(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s", body=["# child 1", "# child 2", "# child 3"])
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stderr
    assert "no browser tests selected" in proc.stdout
    assert not list(out.glob("args.*"))
    plan, _ = _run_parallel(tmp_path / "p", "--select", str(sel), "--plan")
    assert plan.returncode == 0 and "no browser tests selected" in plan.stdout


@pytest.mark.parametrize(
    "lines, why",
    [
        (["# capped", "# child 1", A], "no '# engines:' line"),
        (["# capped", "# engines: chromium", "# child 4", A], "only child 1, 2 and 3 exist"),
        (["# capped", "# engines: chromium", A], "before any '# child N' line"),
        (["# capped", "# engines: chromium", "# child 1", "FULL harness"], "holds a FULL line"),
        (["# capped", "# engines: firefox", "# child 1", A], "expected a comma list"),
        (["# capped", "# engines: chromium,,webkit", "# child 1", A], "no empty element"),
    ],
)
def test_a_malformed_capped_file_exits_2(tmp_path: Path, lines: list[str], why: str) -> None:
    sel = _selection(tmp_path / "s", *lines)
    for extra in ((), ("--plan",)):
        proc, out = _run_parallel(tmp_path / f"r{len(extra)}", "--select", str(sel), *extra)
        assert proc.returncode == 2, proc.stdout + proc.stderr
        assert why in proc.stderr, proc.stderr
        assert not list(out.glob("args.*"))


def test_a_capped_file_schedules_its_children_and_plan_lists_them(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s", engines="chromium,webkit")
    plan, _ = _run_parallel(tmp_path / "p", "--select", str(sel), "--plan")
    assert plan.returncode == 0, plan.stderr
    rows = re.findall(r"^\s+\d+\. (capped-\d)\s+items=(\d+)(.*)$", plan.stdout, re.M)
    assert [(n, c) for n, c, _ in rows] == [("capped-1", "2"), ("capped-2", "1"), ("capped-3", "1")]
    assert all("webkit=required" in w for _, _, w in rows)
    assert "engines: chromium,webkit" in plan.stdout
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PARALLEL_RESULT rc=0" in proc.stdout and "lanes=3" in proc.stdout
    assert "budget=" not in proc.stdout.split("summary")[1]
    kids = _children(out)
    assert set(kids) == {"capped-1", "capped-2", "capped-3"}
    items = {k: [a for a in args if a.startswith("tests/")] for k, (args, _e) in kids.items()}
    assert items == {"capped-1": [A, B], "capped-2": [SPACED], "capped-3": [BARE]}
    args, env = kids["capped-1"]
    assert args[:4] == ["-m", "pytest", "-m", "browser"]
    assert "no:cacheprovider" in args and "--tb=short" in args
    assert env["select"] == "unset"  # a capped child never reads the selection file
    for banned in ("--parallel", "--plan", "--lane", "--select"):
        assert all(banned not in a for args, _e in kids.values() for a in args)


def test_a_candidates_line_does_not_disturb_the_runner(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s", candidates=CANDIDATES)
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    kids = _children(out)
    items = {k: [a for a in args if a.startswith("tests/")] for k, (args, _e) in kids.items()}
    assert items == {"capped-1": [A, B], "capped-2": [SPACED], "capped-3": [BARE]}


def test_an_id_with_a_space_reaches_the_child_as_one_argument(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s")
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stderr
    assert SPACED in _children(out)["capped-2"][0]


def test_trailing_whitespace_is_trimmed_and_an_unknown_comment_is_ignored(tmp_path: Path) -> None:
    sel = _selection(
        tmp_path / "s",
        "# capped",
        "# engines: chromium   ",
        "# full: harness or build file changed",
        "# child 1",
        f"{A}   ",
    )
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stderr
    assert [a for a in _children(out)["capped-1"][0] if a.startswith("tests/")] == [A]


def test_the_headers_engines_reach_every_child_and_webkit_requires_the_browser(
    tmp_path: Path,
) -> None:
    both = _capped(tmp_path / "b", engines="chromium,webkit")
    _, out = _run_parallel(tmp_path / "rb", "--select", str(both), THE_ONE_TEST_ENGINES="chromium")
    for _args, env in _children(out).values():
        assert env["engines"] == "chromium,webkit" and env["webkit"] == "1"
    one = _capped(tmp_path / "c", engines="chromium")
    proc, out = _run_parallel(tmp_path / "rc", "--select", str(one))
    for _args, env in _children(out).values():
        assert env["engines"] == "chromium" and env["webkit"] == "unset"
    assert "engines: chromium" in proc.stdout and "engines=chromium" in proc.stdout
    _, out = _run_parallel(
        tmp_path / "rd", "--select", str(both), THE_ONE_REQUIRE_WEBKIT="0"
    )  # a caller's own value wins
    for _args, env in _children(out).values():
        assert env["webkit"] == "0"


def test_the_file_wins_over_the_callers_engines_with_a_warning(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s", engines="webkit")
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel), THE_ONE_TEST_ENGINES="chromium")
    assert "differs from the capped file's engines" in proc.stderr
    assert "PARALLEL_RESULT rc=0" in proc.stdout and "engines=webkit" in proc.stdout
    assert {e["engines"] for _a, e in _children(out).values()} == {"webkit"}


def test_floor_cases_are_set_only_for_a_file_that_asks(tmp_path: Path) -> None:
    plain = _capped(tmp_path / "p")
    _, out = _run_parallel(tmp_path / "rp", "--select", str(plain))
    assert {e["floor"] for _a, e in _children(out).values()} == {"unset"}
    fb = _capped(tmp_path / "f", body=["# floor-cases", "# child 1", A])
    _, out = _run_parallel(tmp_path / "rf", "--select", str(fb))
    assert {e["floor"] for _a, e in _children(out).values()} == {"1"}


def test_children_write_junit_into_the_lane_dir(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s")
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    lane_dir = tmp_path / "r" / "lanes"
    for name, (args, _env) in _children(out).items():
        assert f"--junitxml={lane_dir}/{name}.xml" in args
        assert (lane_dir / f"{name}.xml").is_file()
    assert proc.returncode == 0


def test_a_failing_child_fails_the_run(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s")
    proc, _ = _run_parallel(tmp_path / "r", "--select", str(sel), FAKE_RC="1")
    assert proc.returncode == 1
    assert re.search(r"failed=capped-1,capped-2,capped-3", proc.stdout)


def test_the_capped_code_is_outside_every_lane_only_region() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    regions = shell_lanes.regions(text)
    hits = [
        n
        for n, line in enumerate(text.splitlines(), 1)
        if "capped" in line and not line.strip().startswith("#")
    ]
    assert len(hits) > 10, "the capped code moved or was renamed"
    inside = [n for n in hits if any(a <= n <= b for a, b in regions)]
    assert not inside, f"capped lines inside a lane-only region: {inside}"


def test_a_non_capped_selection_still_schedules_lanes_and_the_smoke_child(tmp_path: Path) -> None:
    rail = "tests/browser/test_flow_chats_list_rail.py"
    node = "tests/browser/test_flow_picker.py::test_skip_link_first_tab"
    sel = _selection(tmp_path / "s", rail, node)
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert set(_children(out)) == {"chats-list", "selected-smoke"}
    assert not re.search(r"capped-\d", proc.stdout)


# --- The run record (D4, D6) ---------------------------------------------------------------


def test_read_capped_reads_the_query_the_items_and_the_candidates_only(tmp_path: Path) -> None:
    long_query = "q" * 700
    f = _selection(
        tmp_path,
        "# capped",
        "# engines: chromium",
        f"# query: {long_query}",
        CANDIDATES,
        "# full: a reason that never reaches a record",
        "# child 1",
        A,
        SPACED,
    )
    got = record.read_capped(f)
    assert got == {
        "query": "q" * 500,
        "items": [A, SPACED],
        "candidates": {
            "change": 2244,
            "in-file": 10,
            "edited": 98,
            "area": 7,
            "area_total": 13,
        },
    }
    assert record.read_capped(tmp_path / "missing") == {}


@pytest.mark.parametrize(
    "line, want",
    [
        ("# candidates: change=5 bogus=3 edited=x in-file=-1 noequals area=7", {"change": 5}),
        ("# candidates: area=7/x area=a/13 area=7/ change=1.5 edited=2", {"edited": 2}),
        ("# candidates: area=-7/13 change=٣ in-file=4", {"in-file": 4}),
        ("# candidates:", None),
        ("# candidates: junk only", None),
        (None, None),
    ],
)
def test_read_capped_skips_a_bad_candidates_token_and_omits_the_key_when_none_survive(
    tmp_path: Path, line: str | None, want: dict | None
) -> None:
    f = _capped(tmp_path, query="q", candidates=line)
    got = record.read_capped(f)
    assert got.get("candidates") == want
    assert ("candidates" in got) == (want is not None)
    assert got["items"] == [A, B, SPACED, BARE]


def test_fingerprint_writes_query_items_and_candidates_into_run_json_only_when_capped(
    tmp_path: Path,
) -> None:
    f = _capped(tmp_path / "s", query="chat composer", candidates=CANDIDATES)
    out, run_out = tmp_path / "fp.json", tmp_path / "run.json"
    record.fingerprint(REPO, out, run_out=run_out, mode="capped", engines=["chromium"], capped=f)
    run = json.loads(run_out.read_text())
    assert run["query"] == "chat composer" and run["items"] == [A, B, SPACED, BARE]
    assert run["candidates"] == {
        "change": 2244,
        "in-file": 10,
        "edited": 98,
        "area": 7,
        "area_total": 13,
    }
    record.fingerprint(REPO, out, run_out=run_out, mode="select", engines=["chromium"])
    run = json.loads(run_out.read_text())
    assert "query" not in run and "items" not in run and "candidates" not in run


@_HISTORY_TIMEOUT
def test_a_capped_run_is_recorded_with_its_query_and_items(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s", query="chat composer", body=["# child 1", A, "# child 2", B])
    proc, out, store_dir = _history_run(tmp_path / "a", "--parallel", "3", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    fp = [c for c in _calls(out) if " fingerprint " in f" {c} "]
    assert len(fp) == 1
    assert "--mode capped" in fp[0] and f"--capped {sel}" in fp[0]
    assert "chat composer" not in fp[0]  # the query never crosses argv
    (run,) = _store(store_dir, "run")  # read back from the store, not run.json
    assert run["mode"] == "capped" and run["origin"] == "gate"
    assert run["query"] == "chat composer" and run["items"] == [A, B]
    assert set(run["lanes"]) == {"capped-1", "capped-2"}
    assert run["engines"] == ["chromium"]


@_HISTORY_TIMEOUT
def test_a_capped_run_records_its_candidates_in_the_store(tmp_path: Path) -> None:
    sel = _capped(
        tmp_path / "s",
        query="chat composer",
        candidates=CANDIDATES,
        body=["# child 1", A, "# child 2", B],
    )
    proc, _out, store_dir = _history_run(tmp_path / "a", "--parallel", "3", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    (run,) = _store(store_dir, "run")  # read back from the store, not run.json
    assert run["candidates"] == {
        "change": 2244,
        "in-file": 10,
        "edited": 98,
        "area": 7,
        "area_total": 13,
    }
    # a capped file without the line (the floor fallback, an old file) has no key
    sel2 = _capped(tmp_path / "s2", query="q", body=["# child 1", A])
    _, _o, store2 = _history_run(tmp_path / "b", "--parallel", "3", "--select", str(sel2))
    (run2,) = _store(store2, "run")
    assert "candidates" not in run2 and run2["items"] == [A]


@_HISTORY_TIMEOUT
def test_a_capped_failure_carries_its_child_as_the_lane(tmp_path: Path) -> None:
    sel = _capped(tmp_path / "s", body=["# child 1", A])
    proc, _out, store_dir = _history_run(
        tmp_path / "a", "--parallel", "3", "--select", str(sel), xml=FAIL_XML, FAKE_RC="1"
    )
    assert proc.returncode == 1
    (failure,) = _store(store_dir, "failure")
    assert failure["lane"] == "capped-1" and failure["mode"] == "capped"


@_HISTORY_TIMEOUT
def test_a_run_without_capped_stores_neither_query_nor_items(tmp_path: Path) -> None:
    sel = _selection(tmp_path / "s", "tests/browser/test_flow_chats_list_rail.py")
    _, _out, store_dir = _history_run(tmp_path / "a", "--parallel", "3", "--select", str(sel))
    (run,) = _store(store_dir, "run")
    assert run["mode"] == "select" and "query" not in run and "items" not in run
    assert "candidates" not in run


def test_no_consumer_requires_a_lane_to_be_canonical() -> None:
    """``capped-N`` is not in CANON_LANES: nothing under scripts/test_history keys a lookup on
    the canonical list except the full-run accounting, which only reads ``mode == "full"``."""
    package = REPO / "scripts" / "test_history"
    users = [
        p.name
        for p in sorted(package.glob("*.py"))
        if "CANON_LANES" in p.read_text(encoding="utf-8")
    ]
    assert users == ["lanes.py"], users  # the one reader of the list (file -> lane mapping)
