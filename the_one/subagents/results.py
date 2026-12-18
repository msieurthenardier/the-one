"""What ``wait_for_subagents`` says, sized to the parent's own result budget (M41 DD7, DD14).

Pure: no awaits, no database. The tool reads the rows and the last tool call names, calls
``build_wait_result`` and only then writes the delivered marks, so a report is marked delivered
only when it is in the text that is returned.

The text is filled to at most ``avail_bytes`` (UTF-8 bytes, the parent's tool-result budget less
a margin). One report takes at most a third of that, cut at a character boundary with a line
saying the full report is kept in the record. An ended run whose report does not fit in what
is left is listed as ready, with "call again", and is not delivered.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass
from datetime import datetime

from the_one.db import _subagent_runs as store

CHECKIN_ENV = "THE_ONE_SUBAGENT_CHECKIN_SECONDS"
DEFAULT_CHECKIN_SECONDS = 900.0
MIN_CHECKIN_SECONDS = 5.0
MARGIN_BYTES = 1024
SEPARATOR = "\n\n"
CUT_LINE = "[Report cut here to fit your context. The full report is kept in the record.]"

_HANDLE = re.compile(r"^s([1-9][0-9]{0,8})$")

# DD14, said to the agent. ``error`` and ``needs_sign_in`` add the stored reason.
_ENDINGS = {
    store.DONE: "finished",
    store.STOPPED_BY_AGENT: "you stopped it",
    store.STOPPED_BY_OPERATOR: "your operator stopped it",
    store.STOPPED_WITH_TURN: "it was stopped when the turn ended",
    store.ERROR: "it ended with an error",
    store.NEEDS_SIGN_IN: "it needs a sign-in to an MCP server",
    store.STEP_LIMIT: "it reached its step limit",
    store.OUT_OF_ROOM: "its reply ran out of room",
    store.INTERRUPTED: "the app stopped while it was running",
}


def checkin_seconds() -> float:
    """The check-in interval: ``THE_ONE_SUBAGENT_CHECKIN_SECONDS``, 900 by default, never under
    5. Read at call time; text that is not a finite number is the default."""
    raw = os.environ.get(CHECKIN_ENV, "").strip()
    try:
        value = float(raw) if raw else DEFAULT_CHECKIN_SECONDS
    except ValueError:
        return DEFAULT_CHECKIN_SECONDS
    if not math.isfinite(value):
        return DEFAULT_CHECKIN_SECONDS
    return max(value, MIN_CHECKIN_SECONDS)


def handle_of(row: dict) -> str:
    return f"s{row['seq']}"


def parse_handle(text: object) -> str | None:
    """``s1``-style text, trimmed and lowercased, or ``None`` when it is not a handle."""
    match = _HANDLE.match(str(text).strip().lower())
    return match.group(0) if match else None


def ending_words(state: str, reason: str | None) -> str:
    """A run's ending in plain words (DD14)."""
    words = _ENDINGS.get(state, state)
    if state == store.ERROR and reason:
        return f"{words}: {reason}"
    if state == store.NEEDS_SIGN_IN and reason:
        text = reason.rstrip(".")
        return text[:1].lower() + text[1:]
    return words


def last_tool_name(steps: list[tuple[int, str]]) -> str | None:
    """The name of the last tool call in a run's recent steps (newest first), or ``None``."""
    for _, text in steps:
        try:
            message = json.loads(text)
        except ValueError:
            continue
        calls = message.get("tool_calls") if isinstance(message, dict) else None
        if message.get("role") == "assistant" and calls:
            name = calls[-1].get("name")
            if isinstance(name, str) and name:
                return name
    return None


def elapsed_words(seconds: float) -> str:
    total = max(int(seconds), 0)
    if total < 60:
        return f"{total} s"
    minutes, secs = divmod(total, 60)
    if minutes < 60:
        return f"{minutes} min {secs} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min"


def cut_bytes(text: str, limit: int) -> str:
    """``text`` cut to at most ``limit`` UTF-8 bytes, on a character boundary."""
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    return raw[: max(limit, 0)].decode("utf-8", errors="ignore")


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


@dataclass
class WaitItem:
    """One named handle: its row (``None`` for a handle that is not a run of this chat) and,
    for a live run, its last tool call's name."""

    handle: str
    row: dict | None
    last_tool: str | None = None


def _label(row: dict) -> str:
    return f'{handle_of(row)} "{row["name"]}"'


def _live_line(row: dict, last_tool: str | None, now: datetime) -> str:
    if row["state"] == store.WAITING or not row.get("started_at"):
        return f"{_label(row)}: waiting for a free slot (model {row['model']}); not started."
    try:
        seconds = (now - datetime.fromisoformat(row["started_at"])).total_seconds()
    except (TypeError, ValueError):
        seconds = 0.0
    tool = f", last tool: {last_tool}" if last_tool else ", no tool call yet"
    return (
        f"{_label(row)}: still running (model {row['model']}), {elapsed_words(seconds)} so far, "
        f"{row['step_count']} steps{tool}."
    )


def _held_line(row: dict) -> str:
    return (
        f"{_label(row)}: ended ({ending_words(row['state'], row['reason'])}). Its report is "
        "ready but did not fit in this result. Call wait_for_subagents again to receive it."
    )


def _report_block(row: dict, report_cap: int) -> str:
    head = f"{_label(row)}: {ending_words(row['state'], row['reason'])}."
    report = row["report"]
    if not report or not str(report).strip():
        return f"{head}\nIt left no report."
    report = str(report)
    title = "Report:" if row["state"] == store.DONE else "Its last message before it ended:"
    body = cut_bytes(report, report_cap)
    if body != report:
        body = f"{body}\n{CUT_LINE}"
    return f"{head}\n{title}\n{body}"


def is_ended(row: dict) -> bool:
    return row["state"] not in store.LIVE_STATES


def build_wait_result(
    items: list[WaitItem], *, avail_bytes: int, now: datetime
) -> tuple[str, list[str]]:
    """``(text, delivered_ids)``: one block per handle, in the order named. ``text`` is at most
    ``avail_bytes`` bytes; ``delivered_ids`` are the ended runs whose reports are in it."""
    texts: list[str | None] = [None] * len(items)
    ready: list[int] = []
    held: dict[int, str] = {}
    for i, item in enumerate(items):
        row = item.row
        if row is None:
            texts[i] = f"{item.handle}: no sub-agent with that handle in this chat."
        elif not is_ended(row):
            texts[i] = _live_line(row, item.last_tool, now)
        elif row["delivered_at"]:
            texts[i] = f"{_label(row)}: ended; you already received its report."
        else:
            ready.append(i)
            held[i] = _held_line(row)
    used = sum(_size(t) for t in texts if t is not None) + sum(_size(t) for t in held.values())
    used += len(SEPARATOR) * max(len(items) - 1, 0)
    report_cap = max(avail_bytes // 3, 0)
    delivered: list[str] = []
    for i in ready:
        row = items[i].row
        assert row is not None
        block = _report_block(row, report_cap)
        grown = used - _size(held[i]) + _size(block)
        if grown <= avail_bytes:
            texts[i] = block
            used = grown
            delivered.append(row["id"])
        else:
            texts[i] = held[i]
    text = SEPARATOR.join(t for t in texts if t is not None)
    return cut_bytes(text, avail_bytes), delivered
