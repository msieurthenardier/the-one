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


def cmd_redundancy(args: argparse.Namespace) -> int:
    """Shortlist the tests whose usage others cover (the audit's evidence, never a verdict)."""
    from scripts.test_map import redundancy

    common = _common_dir_or_exit()
    result = redundancy.run(
        REPO,
        Path(args.store) if args.store else store.per_test_path(common),
        Path(args.baseline) if args.baseline else store.baseline_path(common),
    )
    text = redundancy.render_json(result) if args.json else redundancy.render_markdown(result)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    if args.json_out:
        Path(args.json_out).write_text(redundancy.render_json(result), encoding="utf-8")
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

    sel = select.select(
        REPO, args.range, args.map, source_only=args.source_only, only=tuple(args.only)
    )
    if args.output:
        Path(args.output).write_text(render.selection_text(sel), encoding="utf-8")
    if args.json:
        print(render.as_json(sel))
    elif args.explain:
        print(render.explain(sel), end="")
    elif not args.output:
        print(render.selection_text(sel), end="")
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
    red = sub.add_parser(
        "redundancy", help="shortlist tests whose usage other tests cover (per-test store)"
    )
    red.add_argument("--store", help="a per-test store instead of the stored one")
    red.add_argument("--baseline", help="a baseline file instead of the stored one")
    red.add_argument("--output", help="write the report here instead of stdout")
    red.add_argument("--json", action="store_true", help="print or write JSON, not markdown")
    red.add_argument("--json-out", help="also write the JSON report here")
    red.set_defaults(func=cmd_redundancy)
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
    sel.set_defaults(func=cmd_select)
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
