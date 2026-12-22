"""``python -m scripts.test_history <command>`` (Mission 40 / Flight 1; recording only, sortie 32).

fingerprint       take a run's fingerprint (and ``run.json`` for a --parallel run)
record            record a finished run (called by ``scripts/run-tests.sh``)
report            run totals and, per test, its failures, open failures and last failure
catalog           the per-worktree test catalog (Flight 2):
                    catalog [summary]        sync, then totals, lanes, engines, cost, notes
                    catalog sync [--collect] sync (``--collect`` forces a collect), print the cost
                    catalog show <id>        one record with its seconds and report row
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


def _catalog(args: argparse.Namespace) -> int:
    from scripts.test_history import catalog_cli

    code, text = catalog_cli.run(store.REPO, None, args.action, args.id, force=args.collect)
    (sys.stdout if code == 0 else sys.stderr).write(text)
    return code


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

    rep = sub.add_parser("report", help="run totals and each test's failures")
    rep.add_argument("--since", type=int, default=None, help="only the last DAYS days")
    rep.add_argument("--json", action="store_true")
    rep.set_defaults(func=_report)

    cat = sub.add_parser("catalog", help="the test catalog: sync, summary, show <id>")
    cat.add_argument("action", nargs="?", default="summary", choices=["sync", "summary", "show"])
    cat.add_argument("id", nargs="?", help="a test id (show)")
    cat.add_argument("--collect", action="store_true", help="sync: force a collect")
    cat.set_defaults(func=_catalog)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
