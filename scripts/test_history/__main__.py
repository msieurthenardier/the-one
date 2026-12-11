"""``python -m scripts.test_history <command>`` (Mission 40 / Flight 1).

fingerprint       take a run's fingerprint (and ``run.json`` for a --parallel run)
record            record a finished run (called by ``scripts/run-tests.sh``)
report            scores, full runs passed and deletion candidates
cases             export the real catches as replay cases (--snapshot [--force]: freeze them)
import-squawks    label the tests flaky squawks name
seed-durations    seed ``durations.json`` once from Mission 39's baseline
catalog           the per-worktree test catalog (Flight 2):
                    catalog [summary]        sync, then totals, lanes, engines, cost, notes
                    catalog sync [--collect] sync (``--collect`` forces a collect), print the cost
                    catalog show <id>        one record with its seconds and report row
search            rank the collected tests by meaning, offline:
                    search "<change>" [-k 25] [--files] [--json]
search-check      replay recorded catches as queries and report where their tests rank
                  (history catches and Mission 39's backtest cases; reported, no bar)
replay            the frozen real catches through the gate's cap stage, scored against the
                  bar (7 of 10): replay [--json] [--write-capped DIR]
survey            step 2 across past changes under the candidate rule parameters (the Flight 4
                  checkpoint): survey --history-dir DIR [--expect-store SHA256] [--output FILE]
                  survey --checks --history-dir DIR: the blind checks on the survey ranges
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from scripts.test_history import store

BOTH_ENGINES = ["chromium", "webkit"]


def _csv(value: str) -> list[str]:
    return [p.strip() for p in value.split(",") if p.strip()]


def _fingerprint(args: argparse.Namespace) -> int:
    from scripts.test_history import record

    record.fingerprint(
        store.REPO,
        Path(args.out),
        run_out=Path(args.run_out) if args.run_out else None,
        mode=args.mode,
        engines=_csv(args.engines) or BOTH_ENGINES,
        lanes=_csv(args.lanes),
        capped=Path(args.capped) if args.capped else None,
    )
    return 0


def _rc(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


def _record(args: argparse.Namespace) -> int:
    from scripts.test_history import record

    try:
        if args.dir:
            rcs = {}
            for item in args.rc or []:
                lane, _, rc = item.partition("=")
                rcs[lane] = _rc(rc)
            summary = record.record_parallel(store.REPO, Path(args.dir), rcs)
        else:
            rc = _rc((args.rc or [""])[0])
            summary = record.record(
                store.REPO,
                fingerprint_path=Path(args.fingerprint),
                lanes=[(args.lane, Path(args.junit), rc)],
                mode=args.mode,
                engines=_csv(args.engines) or BOTH_ENGINES,
            )
    except Exception as exc:  # the runner's exit code never depends on the recorder
        print(f"test_history: record failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(
        f"test_history: recorded {summary['failures']} failure(s), "
        f"{summary['resolutions']} resolution(s)",
        file=sys.stderr,
    )
    return 0


def _report(args: argparse.Namespace) -> int:
    from scripts.test_history import report

    sys.stdout.write(report.run_report(store.REPO, None, since_days=args.since, as_json=args.json))
    return 0


def _cases(args: argparse.Namespace) -> int:
    from scripts.test_history import cases

    if args.force and not args.snapshot:
        print("cases: --force needs --snapshot", file=sys.stderr)
        return 2
    if args.snapshot:
        sys.stdout.write(cases.run_snapshot(store.REPO, None, force=args.force))
        return 0
    sys.stdout.write(
        cases.run_cases(store.REPO, None, as_json=args.json, browser_only=not args.all)
    )
    return 0


def _import_squawks(args: argparse.Namespace) -> int:
    from scripts.test_history import squawks

    n_squawks, n_tests, skipped = squawks.import_squawks(store.REPO)
    print(f"squawks naming flaky browser tests: {n_squawks}")
    print(f"tests imported: {n_tests} (already in the store: {skipped})")
    return 0


def _seed_durations(args: argparse.Namespace) -> int:
    from scripts.test_history import record

    n = record.seed_durations(store.REPO, force=args.force)
    if n < 0:
        print("durations.json exists or there is no baseline-f1.json; nothing seeded")
        return 0
    print(f"seeded {n} node ids into {record.durations_path()}")
    return 0


def _catalog(args: argparse.Namespace) -> int:
    from scripts.test_history import catalog_cli

    code, text = catalog_cli.run(store.REPO, None, args.action, args.id, force=args.collect)
    (sys.stdout if code == 0 else sys.stderr).write(text)
    return code


def _emit(code: int, out: str, err: str) -> int:
    sys.stderr.write(err)
    sys.stdout.write(out)
    return code


def _search(args: argparse.Namespace) -> int:
    from scripts.test_history import search

    return _emit(
        *search.run_search(
            store.REPO, None, args.query, k=args.k, files=args.files, as_json=args.json
        )
    )


def _search_check(args: argparse.Namespace) -> int:
    from scripts.test_history import search

    return _emit(*search.run_check(store.REPO, None, as_json=args.json))


def _replay(args: argparse.Namespace) -> int:
    from scripts.test_history import replay_render

    return _emit(
        *replay_render.run_command(
            store.REPO,
            as_json=args.json,
            write_capped=Path(args.write_capped) if args.write_capped else None,
        )
    )


def _survey(args: argparse.Namespace) -> int:
    from scripts.test_history import survey

    return survey.run_command(args)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.test_history")
    sub = parser.add_subparsers(dest="command", required=True)

    fp = sub.add_parser("fingerprint", help="take a run's fingerprint")
    fp.add_argument("--out", required=True)
    fp.add_argument("--run-out", help="also write run.json here (a --parallel run)")
    fp.add_argument("--mode", default="lane")
    fp.add_argument("--engines", default="")
    fp.add_argument("--lanes", default="")
    fp.add_argument("--capped", help="a capped selection file: its query and items go to run.json")
    fp.set_defaults(func=_fingerprint)

    rec = sub.add_parser("record", help="record a finished run")
    rec.add_argument("--dir", help="a --parallel run's lane dir (run.json, fingerprint.json)")
    rec.add_argument("--rc", nargs="*", help="lane=rc pairs (--dir) or one rc (--lane run)")
    rec.add_argument("--mode", default="lane")
    rec.add_argument("--junit")
    rec.add_argument("--fingerprint")
    rec.add_argument("--lane")
    rec.add_argument("--engines", default="")
    rec.set_defaults(func=_record)

    rep = sub.add_parser("report", help="scores and deletion candidates")
    rep.add_argument("--since", type=int, default=None, help="only the last DAYS days")
    rep.add_argument("--json", action="store_true")
    rep.set_defaults(func=_report)

    cas = sub.add_parser("cases", help="export real catches as replay cases")
    cas.add_argument("--json", action="store_true")
    cas.add_argument("--all", action="store_true", help="include the unit tier")
    cas.add_argument(
        "--snapshot", action="store_true", help="freeze the cases (replay-cases.json) and keep refs"
    )
    cas.add_argument("--force", action="store_true", help="--snapshot: rewrite a frozen snapshot")
    cas.set_defaults(func=_cases)

    cat = sub.add_parser("catalog", help="the test catalog: sync, summary, show <id>")
    cat.add_argument("action", nargs="?", default="summary", choices=["sync", "summary", "show"])
    cat.add_argument("id", nargs="?", help="a test id (show)")
    cat.add_argument("--collect", action="store_true", help="sync: force a collect")
    cat.set_defaults(func=_catalog)

    sea = sub.add_parser("search", help="rank the collected tests by meaning (offline)")
    sea.add_argument("query", help="a description of the change")
    sea.add_argument("-k", type=int, default=25, help="rows to print (default 25)")
    sea.add_argument("--files", action="store_true", help="roll up to test files")
    sea.add_argument("--json", action="store_true")
    sea.set_defaults(func=_search)

    chk = sub.add_parser("search-check", help="report where recorded catches rank")
    chk.add_argument("--json", action="store_true")
    chk.set_defaults(func=_search_check)

    rpl = sub.add_parser("replay", help="replay the frozen catches through the cap stage")
    rpl.add_argument("--json", action="store_true")
    rpl.add_argument("--write-capped", metavar="DIR", help="write each replay's capped file here")
    rpl.set_defaults(func=_replay)

    sur = sub.add_parser(
        "survey", help="survey step 2 across past changes (the parameter checkpoint)"
    )
    sur.add_argument("--history-dir", required=True, help="a scratch copy of the history snapshot")
    sur.add_argument("--engines", default="chromium")
    sur.add_argument("--expect-store", metavar="SHA256", help="the per-test store's sha256")
    sur.add_argument("--top", default="835178a6", help="the newest merge (default 835178a6)")
    sur.add_argument("--params", metavar="E,R,L,C", help="the sample picks' parameters")
    sur.add_argument(
        "--checks", action="store_true", help="run the blind checks (DD9) instead of the report"
    )
    sur.add_argument("--json", action="store_true")
    sur.add_argument("--output", metavar="FILE", help="write here (outside the repo)")
    sur.set_defaults(func=_survey)

    sub.add_parser("import-squawks", help="label squawk-named flaky tests").set_defaults(
        func=_import_squawks
    )
    sd = sub.add_parser("seed-durations", help="seed durations.json from baseline-f1.json")
    sd.add_argument("--force", action="store_true")
    sd.set_defaults(func=_seed_durations)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
