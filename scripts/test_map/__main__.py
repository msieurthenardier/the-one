"""CLI: ``python -m scripts.test_map {record,build,show,select}`` (from the repo root)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scripts.test_map import build, grain, store, tree_check

REPO = Path(__file__).resolve().parents[2]
DEFAULT_TEST_TIMEOUT = "5400"


def _common_dir_or_exit() -> Path:
    try:
        return tree_check.common_dir(REPO)
    except tree_check.NotAGitCheckoutError as exc:
        sys.exit(f"test-map: refusing, not a git checkout ({exc}); the map records a commit.")


def _build_and_install(raw: Path, args: argparse.Namespace, common: Path) -> int:
    commit = tree_check.head_commit(REPO)
    data = build.build_map(
        raw,
        REPO,
        commit=commit,
        harness_dirty=args.harness_dirty or tree_check.harness_dirty(REPO),
        durations_dir=Path(args.durations_from) if args.durations_from else None,
    )
    target = Path(args.out) if args.out else store.map_path(common)
    store.write_map_atomic(target, data)
    print(f"test-map: wrote {target} ({target.stat().st_size} bytes)")
    _print_stats(data)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    """Build a map from RAW (the caller asserts the run passed). Keeps RAW."""
    try:
        return _build_and_install(Path(args.raw), args, _common_dir_or_exit())
    except grain.GrainError as exc:
        print(f"test-map: refusing: {exc}", file=sys.stderr)
        return 1


def cmd_build_per_test(args: argparse.Namespace) -> int:
    """Build the per-test store from a kept raw dir (what ``record --per-test`` ends with)."""
    from scripts.test_map import record_per_test, spawners

    in_scope, excluded = spawners.derive(REPO)
    return record_per_test.build_and_check(
        Path(args.raw), REPO, _common_dir_or_exit(), in_scope, excluded, 0, args.out
    )


def cmd_baseline(args: argparse.Namespace) -> int:
    """Write ``baseline-f1.json`` (node id, file, lane, seconds) from a plain run's junit dir."""
    from scripts.test_map import baseline, testfiles

    directory = Path(args.junit)
    rows = baseline.rows_from_junit(directory, REPO, testfiles.Lanes(REPO).lane_of())
    target = Path(args.out) if args.out else store.baseline_path(_common_dir_or_exit())
    baseline.write_baseline(target, directory, rows)
    print(f"test-map: wrote {target}: {len(rows)} rows")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    common = _common_dir_or_exit()
    if args.per_test:
        from scripts.test_map import record_per_test

        return record_per_test.cmd(args, REPO, common)
    reasons, harness = tree_check.check_clean(REPO)
    if reasons:
        for reason in reasons:
            print(f"test-map: refusing: {reason}", file=sys.stderr)
        return 1
    if harness:
        print(f"test-map: harness files differ from HEAD (listed in the map): {harness}")
    store.store_dir(common).mkdir(parents=True, exist_ok=True)
    raw = Path(
        tempfile.mkdtemp(
            prefix=f"raw-{time.strftime('%Y%m%d-%H%M%S')}-", dir=store.store_dir(common)
        )
    )
    (raw / "junit").mkdir()
    env = {
        **os.environ,
        "THE_ONE_TEST_MAP_RAW": str(raw),
        "TEST_LANE_DIR": str(raw / "junit"),
        "TEST_TIMEOUT": os.environ.get("TEST_TIMEOUT", DEFAULT_TEST_TIMEOUT),
    }
    env.setdefault("PYTHON", sys.executable)
    start = time.monotonic()
    done = subprocess.run(
        ["bash", "scripts/run-tests.sh", "--parallel", "3", "--tb=short"],  # per-file grain
        cwd=REPO,
        env=env,
        check=False,
    )
    print(f"test-map: recording run exited {done.returncode} after {time.monotonic() - start:.0f}s")
    if done.returncode != 0:
        print(f"test-map: the run did not pass; the stored map is unchanged. Raw kept: {raw}")
        return done.returncode
    args.harness_dirty = harness
    _build_and_install(raw, args, common)
    shutil.rmtree(raw)
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    path = Path(args.map) if args.map else store.map_path(_common_dir_or_exit())
    if not path.is_file():
        print(f"test-map: no map at {path}", file=sys.stderr)
        return 1
    data = store.read_map(path)
    print(f"map: {path}")
    for field in ("schema", "coverage_version", "coverage_core", "commit", "recorded_at"):
        print(f"  {field}: {data[field]}")
    print(f"  harness_dirty: {data['harness_dirty']}")
    print(f"  durations: {data['durations']['source']} inflated={data['durations']['inflated']}")
    _print_stats(data)
    return 0


def cmd_select(args: argparse.Namespace) -> int:
    """Pick the browser tests a change touches (always exits 0; trouble becomes FULL)."""
    from scripts.test_map import render, select

    if args.query is not None and args.cap is None:
        print("test-map: --query needs --cap", file=sys.stderr)
        return 2
    if args.cap is not None and args.cap < 1:
        print("test-map: --cap must be at least 1", file=sys.stderr)
        return 2
    sel = select.select(
        REPO, args.range, args.map, source_only=args.source_only, only=tuple(args.only)
    )
    if args.cap is not None:
        return _select_capped(args, sel)
    if args.output:
        Path(args.output).write_text(render.selection_text(sel), encoding="utf-8")
    if args.json:
        print(render.as_json(sel))
    elif args.explain:
        print(render.explain(sel), end="")
    elif not args.output:
        print(render.selection_text(sel), end="")
    return 0


def _select_capped(args: argparse.Namespace, sel) -> int:
    """``select --cap N``: the capped selection (the cap stage is imported only here, so a broken
    history package cannot break a plain ``select`` or ``floor``). Exit 1 when the stage raises."""
    import json

    from scripts.test_map import render

    try:
        from scripts.test_history import cap, cap_render

        change, files = cap.change_and_files(
            REPO, args.range, source_only=args.source_only, only=tuple(args.only)
        )
        capped = cap.run(REPO, sel, change, cap=args.cap, query=args.query or "", files=files)
        # Render before writing or printing anything, so a failure here is the same clean exit.
        text = cap_render.capped_text(capped)
        out = ""
        if args.json:
            out = cap_render.as_json(capped, json.loads(render.as_json(sel))) + "\n"
        elif args.explain:
            out = cap_render.explain(render.explain(sel), capped)
        elif not args.output:
            out = text
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
    except Exception as exc:  # the gate runs the floor fallback on a non-zero exit (DD12)
        print(f"test-map: the cap stage failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(out, end="")
    return 0


def cmd_floor(args: argparse.Namespace) -> int:
    """Write the floor alone as a capped selection (the crash fallback; imports nothing from
    ``scripts.test_history``)."""
    from scripts.test_map import floor

    text = floor.capped_text(REPO)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    """Replay the selector against history and print the report (always exits 0)."""
    from scripts.test_map import backtest

    rules = None if args.rules is None else tuple(r for r in args.rules.split(",") if r)
    text = backtest.report(
        REPO,
        args.cases,
        args.map,
        args.head,
        args.since,
        rules,
        Path(args.durations_from) if args.durations_from else None,
    )
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


def _print_stats(data: dict) -> None:
    s = data["stats"]
    print(f"  unattributed: {data['unattributed']}")
    for name, value in s.items():
        print(f"  {name}: {value}")
    if s["python_files_measured"]:
        print(f"  python used: {100 * s['python_files_used'] / s['python_files_measured']:.1f}%")
    if s["js_files_measured"]:
        print(f"  js scripts used: {100 * s['js_scripts_used'] / s['js_files_measured']:.1f}%")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.test_map")
    sub = parser.add_subparsers(dest="cmd", required=True)
    rec = sub.add_parser(
        "record", help="record the browser suite, then build the map (make test-map)"
    )
    rec.add_argument("--durations-from", help="a plain --parallel run's junit dir")
    rec.add_argument("--out", help="write the map (or, per-test, the store) here instead")
    rec.add_argument(
        "--per-test",
        action="store_true",
        help="record each test that can spawn a server, one test at a time, into "
        "per-test.json.gz (make test-map-per-test); the map itself is untouched",
    )
    rec.set_defaults(func=cmd_record)
    bpt = sub.add_parser(
        "build-per-test", help="build per-test.json.gz from a kept per-test raw dir"
    )
    bpt.add_argument("raw")
    bpt.add_argument("--out")
    bpt.set_defaults(func=cmd_build_per_test)
    base = sub.add_parser("baseline", help="write baseline-f1.json from a plain run's junit dir")
    base.add_argument("junit")
    base.add_argument("--out")
    base.set_defaults(func=cmd_baseline)
    bld = sub.add_parser("build", help="build a map from a raw dir (assumes the run passed)")
    bld.add_argument("raw")
    bld.add_argument("--durations-from")
    bld.add_argument("--out")
    bld.add_argument("--harness-dirty", nargs="*", default=None)
    bld.set_defaults(func=cmd_build)
    shw = sub.add_parser("show", help="print the stored map's header and counts")
    shw.add_argument("map", nargs="?")
    shw.set_defaults(func=cmd_show)
    sel = sub.add_parser("select", help="select the browser tests a change touches")
    sel.add_argument("--range", help="A..B: diff two commits instead of the working tree")
    sel.add_argument("--map", help="a map file instead of the stored one")
    sel.add_argument("--output", help="write the selection file here")
    sel.add_argument("--explain", action="store_true", help="print every entry with its reasons")
    sel.add_argument("--json", action="store_true", help="print the selection as JSON")
    sel.add_argument(
        "--source-only",
        action="store_true",
        help="drop changed paths under tests/ first (the failure replay of a squashed commit)",
    )
    sel.add_argument(
        "--only", action="append", default=[], help="keep only changed paths matching this glob"
    )
    sel.add_argument(
        "--cap",
        type=int,
        help="write a capped selection of at most N items (floors, measured hits, in-file "
        "picks; see scripts/test_history/cap.py) instead of files",
    )
    sel.add_argument(
        "--query",
        help="--cap only: what the change is about (written as --query=TEXT, so a leading - "
        "is not an option); doodlebug ranks the files by it, which orders the in-file picks "
        "and the reserved query slots, and without doodlebug the no-query order is used",
    )
    sel.set_defaults(func=cmd_select)
    flr = sub.add_parser(
        "floor", help="write the floor alone as a capped selection (the gate's crash fallback)"
    )
    flr.add_argument("--output", help="write the capped file here instead of stdout")
    flr.set_defaults(func=cmd_floor)
    bt = sub.add_parser(
        "backtest", help="replay the selector against recorded failures and merged changes"
    )
    bt.add_argument("--cases", help="a case file instead of scripts/test_map/backtest_cases.json")
    bt.add_argument("--map", help="a map file instead of the stored one")
    bt.add_argument("--head", help="newest first-parent commit of replay (b); default: map commit")
    bt.add_argument("--since", default="2026-11-25", help="replay (b) covers commits since this")
    bt.add_argument(
        "--rules",
        help="comma list of the precision rules to keep on (new-files, version-line, imports, "
        "run-tests-lanes; empty: the Leg 4 selector); default: all",
    )
    bt.add_argument(
        "--durations-from",
        help="a plain run's junit dir: override the map's per-file durations in memory",
    )
    bt.add_argument("--output", help="write the markdown report here instead of stdout")
    bt.set_defaults(func=cmd_backtest)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
