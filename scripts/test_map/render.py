"""Output of a selection: the selection file (for run-tests.sh --select), --explain, --json.

Selection file format (UTF-8, one entry per line, ``#`` comment lines allowed):
  - a repo-relative browser test file path, or a node id (``path::name``, ``path::Class::name``,
    no parametrize brackets), or
  - a single line ``FULL <reason>`` (run the whole suite).
An empty selection is a file of comments only. A ``# engines: chromium,webkit (<reason>)`` comment
(written before any ``FULL`` line) says the change can break WebKit; the standard gate reads the
engines from ``--json``, never from this file, and the runner ignores comments.
"""

from __future__ import annotations

import json

from scripts.test_map.select import WORKERS, Selection


def _header(sel: Selection) -> list[str]:
    m = sel.map_info
    base = (sel.base or "-")[:8]
    return [
        f"# test-map select: base {base}, map {str(m.get('commit', '-'))[:8]}",
        *(f"# warning: {w}" for w in sel.warnings),
        *([f"# engines: {','.join(sel.engines)} ({sel.engines_reason})"] if sel.engines else []),
    ]


def selection_text(sel: Selection) -> str:
    lines = _header(sel)
    if sel.full:
        lines.append(f"FULL {sel.reason}")
    else:
        lines.extend(sel.files)
        lines.extend(sel.smoke)
    return "\n".join(lines) + "\n"


def as_json(sel: Selection) -> str:
    return json.dumps(
        {
            "full": sel.full,
            "reason": sel.reason,
            "files": sel.files,
            "smoke": sel.smoke,
            "smoke_reasons": sel.smoke_reasons,
            "lanes": sel.lanes,
            "est_browser_seconds": None if sel.full else sel.est_seconds,
            "warnings": sel.warnings,
            "engines": sel.engines,
            "engines_reason": sel.engines_reason,
            "map": sel.map_info,
            "base": sel.base,
            "measured_lines": sel.measured_lines,
            "fallback_lines": sel.fallback_lines,
        },
        indent=2,
    )


def explain(sel: Selection) -> str:
    out = [f"base: {(sel.base or '-')[:8]}  map: {str(sel.map_info.get('commit', '-'))[:8]}"]
    out.extend(f"warning: {w}" for w in sel.warnings)
    out.append(
        f"engines: {','.join(sel.engines)} ({sel.engines_reason})"
        if sel.engines
        else "engines: the caller's default (THE_ONE_TEST_ENGINES)"
    )
    if sel.full:
        out.append(f"FULL: {sel.reason}")
        return "\n".join(out) + "\n"
    inflated = (
        " (map durations divided by the recording overhead)" if sel.map_info.get("inflated") else ""
    )
    out.append(
        f"{len(sel.files)} test file(s), {len(sel.smoke)} smoke node id(s); estimated browser "
        f"time {sel.est_seconds:.0f}s over {WORKERS} workers{inflated}"
    )
    for lane, e in sorted(sel.lanes.items()):
        out.append(f"  lane {lane}: {e['files']} file(s), ~{e['est_seconds']:.0f}s")
    out.append("files:")
    for path, reasons in sel.files.items():
        out.append(f"  {path}")
        out.extend(f"      {r}" for r in reasons)
    out.append("smoke:")
    if sel.smoke:
        out.extend(f"  {n}" for n in sel.smoke)
    elif sel.smoke_empty_note:
        out.append(f"  (none: {sel.smoke_empty_note})")
    else:
        out.append("  (not requested)")
    if sel.smoke_reasons:
        out.append("smoke reasons:")
        out.extend(f"  {r}" for r in sel.smoke_reasons)
    return "\n".join(out) + "\n"
