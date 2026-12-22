"""The gate's output (sortie 32 DD5, DD12): the capped file, the lines and the JSON.

The capped file (UTF-8; ``run-tests.sh --parallel N --select FILE`` reads it; its first line is
``# capped``)::

    # capped
    # engines: chromium            (the gate engines, a comma list)
    # cap: <N>
    # query: <the sanitized query, or empty>
    # candidates: floor=N edited=N ranked=N   (items each step could have taken)
    # child 1
    <item id>                      (one per line, verbatim: brackets and spaces included)
    # child 2
    ...
    # child 3

Pure: it formats a ``scripts.gate.stage.Outcome`` and imports nothing from the stage.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from scripts.gate.rule import EDITED_MAX, STEPS

if TYPE_CHECKING:
    from scripts.gate.stage import Outcome


def capped_text(out: Outcome) -> str:
    cand = out.result.candidates
    lines = [
        "# capped",
        f"# engines: {','.join(out.engines)}",
        f"# cap: {out.cap}",
        f"# query: {out.query}",
        f"# candidates: floor={cand['floor']} edited={cand['edited']} ranked={cand['ranked']}",
    ]
    for n, group in enumerate(out.children):
        lines.append(f"# child {n + 1}")
        lines.extend(group)
    return "\n".join(lines) + "\n"


def left_out_line(out: Outcome) -> str | None:
    parts: list[str] = []
    edited = len(out.result.edited_left_out)
    if edited:
        parts.append(f"edited {edited} function(s) over the {EDITED_MAX} limit")
    missed = len(out.result.ranked_not_reached)
    if missed:
        parts.append(f"ranked {missed} file(s) not reached of {out.ranked_files}")
    return "left out: " + ", ".join(parts) if parts else None


def lines(out: Outcome, explain: bool = False) -> list[str]:
    """The selection lines the shell prints after ``standard gate: ``."""
    counts = out.result.counts
    result = [f"warning: {w}" for w in out.warnings]
    result.append(
        f"capped: {len(out.result.picks)} item(s) of at most {out.cap} "
        f"(floor {counts['floor']}, edited {counts['edited']}, ranked {counts['ranked']})"
    )
    if (left := left_out_line(out)) is not None:
        result.append(left)
    joined = ",".join(out.engines)
    result.append(
        f"engines: {joined} ({out.engines_why})" if out.engines_why else f"engines: {joined}"
    )
    if out.query:
        result.append(f"query: {out.query}")
    result.append(f"ranked: {out.ranked_line}")
    if explain:
        result.extend(f"{p.step} {p.reason} {p.item}" for p in out.result.picks)
    return result


def as_json(out: Outcome, explain: bool = False, error: str | None = None) -> str:
    return json.dumps(
        {
            "cap": out.cap,
            "engines": out.engines,
            "query": out.query,
            "picker": out.picker,
            "counts": {s: out.result.counts[s] for s in STEPS},
            "candidates": {s: out.result.candidates[s] for s in STEPS},
            "count": len(out.result.picks),
            "picks": [
                {"item": p.item, "step": p.step, "reason": p.reason} for p in out.result.picks
            ],
            "children": [
                {"items": g, "est_seconds": out.child_seconds[n]}
                for n, g in enumerate(out.children)
            ],
            "warnings": out.warnings,
            "lines": lines(out, explain),
            "error": error,
        },
        indent=2,
    )


def error_json(message: str) -> str:
    """The JSON of a failed selection: ``error`` set, nothing picked."""
    return json.dumps(
        {
            "cap": 0,
            "engines": [],
            "query": "",
            "picker": {},
            "counts": dict.fromkeys(STEPS, 0),
            "candidates": dict.fromkeys(STEPS, 0),
            "count": 0,
            "picks": [],
            "children": [],
            "warnings": [],
            "lines": [],
            "error": message,
        },
        indent=2,
    )
