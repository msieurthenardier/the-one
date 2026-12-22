"""``python -m scripts.gate``: the gate's selector (sortie 32).

- ``select --cap N --output F [--json] [--explain] [--query=Q] [--range A..B]``: write the capped
  selection to F and print the lines (or, with ``--json``, the JSON ``scripts/standard_gate.sh``
  reads: ``picks``, ``counts``, ``count``, ``engines``, ``picker``, ``lines``, ``error``). Exit 0
  on success; on any failure it prints JSON with ``error`` set (nothing else on stdout) and exits
  1, so the gate takes the floor fallback. A usage error exits 2.
- ``floor --output F``: the floor alone as a capped file (the crash fallback). It imports nothing
  from the history package and not the rule or stage, so a broken history package cannot
  break it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent


def cmd_select(args: argparse.Namespace) -> int:
    import json

    if args.cap < 1:
        print("gate: --cap must be at least 1", file=sys.stderr)
        return 2
    try:
        from scripts.gate import render, stage

        out = stage.run(REPO, cap=args.cap, query=args.query, range_spec=args.range)
        text = render.capped_text(out)
        body = render.as_json(out, args.explain)
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
    except Exception as exc:  # the gate runs the floor fallback on a non-zero exit
        from scripts.gate.render import error_json

        message = f"{type(exc).__name__}: {exc}"
        print(f"gate: the selection failed: {message}", file=sys.stderr)
        print(error_json(message))
        return 1
    if args.json:
        print(body)
    else:
        print("\n".join(json.loads(body)["lines"]))
    return 0


def cmd_floor(args: argparse.Namespace) -> int:
    from scripts.gate import floor

    text = floor.capped_text(REPO)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.gate")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sel = sub.add_parser("select", help="pick the gate's browser tests for the change")
    sel.add_argument("--cap", type=int, default=100)
    sel.add_argument("--output", help="write the capped selection file here")
    sel.add_argument("--json", action="store_true", help="print the selection as JSON")
    sel.add_argument("--explain", action="store_true", help="add one line per pick")
    sel.add_argument("--query", help="what the change is about (written --query=TEXT)")
    sel.add_argument("--range", help="A..B: diff two commits instead of the working tree")
    sel.set_defaults(func=cmd_select)
    flr = sub.add_parser("floor", help="write the floor alone (the gate's crash fallback)")
    flr.add_argument("--output", help="write the capped file here instead of stdout")
    flr.set_defaults(func=cmd_floor)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
