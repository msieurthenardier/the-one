"""Split a long reply into platform-sized messages (squawks 0463, 0464).

Discord refuses a message ``content`` over 2,000 characters and Telegram a message over 4,096
UTF-16 code units. ``split_message`` is pure and platform-neutral: text whose length is at or
under ``limit`` comes back unchanged as one part; longer text becomes ordered parts of at most
``limit`` (as measured by ``length``), cut at a blank line, else a line break, else a space,
and mid-run only when a run has no break. A cut inside a fenced code block closes the fence at
the end of the part and reopens it (same info string) at the start of the next.
"""

from __future__ import annotations

from collections.abc import Callable

_FENCE = "```"
_CLOSE = "\n" + _FENCE
_SEPARATORS = ("\n\n", "\n", " ")
MIN_LIMIT = 16  # smallest cap ``split_message`` accepts; below it a fence leaves no room


def utf16_len(text: str) -> int:
    """Length in UTF-16 code units, the way Telegram counts a message."""
    return len(text.encode("utf-16-le")) // 2


def _fence_after(text: str, fence: str | None) -> str | None:
    """The open fence's info string (``""`` if none) after ``text``, or None when closed.

    Only complete lines toggle a fence; a trailing partial line never does."""
    lines = text.split("\n")
    for line in lines[:-1]:
        stripped = line.lstrip()
        if stripped.startswith(_FENCE):
            fence = None if fence is not None else stripped[len(_FENCE) :].strip()
    return fence


def _seen(rem: str, cut: int) -> str:
    """``rem[:cut]``, plus the newline at ``cut`` so the part's last line counts as complete."""
    return rem[: cut + 1] if rem.startswith("\n", cut) else rem[:cut]


def _cut(rem: str, limit: int) -> int:
    """Index at which to cut ``rem`` (longer than ``limit``) into a part of at most ``limit``."""
    for sep in _SEPARATORS:
        idx = rem.rfind(sep, 1, limit + len(sep))
        if idx > 0:
            return idx
    return limit


def _fit(rem: str, limit: int, length: Callable[[str], int]) -> int:
    """The most characters of ``rem`` whose ``length`` is at most ``limit`` (at least 1)."""
    if length is len:
        return limit
    lo, hi = 1, min(len(rem), limit)  # a character is at least one unit, so hi bounds it
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if length(rem[:mid]) <= limit:
            lo = mid
        else:
            hi = mid - 1
    return lo


def split_message(text: str, limit: int, length: Callable[[str], int] = len) -> list[str]:
    """Split ``text`` into ordered parts of at most ``limit`` as measured by ``length``.

    Raises ``ValueError`` when ``limit`` is below ``MIN_LIMIT``, whatever the text: at a tiny cap
    an open fence's reopen and close markers leave no room for content."""
    if limit < MIN_LIMIT:
        raise ValueError(f"limit must be at least {MIN_LIMIT}, got {limit}")
    if length(text) <= limit:
        return [text]
    parts: list[str] = []
    rem = text
    fence: str | None = None
    while rem:
        prefix = ""
        if fence is not None:
            prefix = f"{_FENCE}{fence}\n"
            if length(prefix) > limit // 2:
                prefix = f"{_FENCE}\n"
        room = limit - length(prefix)
        if length(rem) <= room:
            if rem.strip():  # a blank tail is dropped; the previous part is already fence-closed
                parts.append(prefix + rem)
            break
        cut = _cut(rem, _fit(rem, room, length))
        state = _fence_after(_seen(rem, cut), fence)
        if state is not None:
            cut = _cut(rem, _fit(rem, room - length(_CLOSE), length))
            state = _fence_after(_seen(rem, cut), fence)
            last_nl = rem.rfind("\n", 0, cut)
            if (
                fence is None
                and state is not None
                and last_nl > 0
                and rem.startswith("\n", cut)
                and rem[last_nl + 1 : cut].lstrip().startswith(_FENCE)
            ):
                # the part would end on a bare opener: cut before it instead
                cut = last_nl
                state = _fence_after(_seen(rem, cut), fence)
        if cut <= 0:  # defence in depth: a part must consume input, or the loop never ends
            raise RuntimeError(f"split_message made no progress (limit {limit})")
        body = rem[:cut]
        if state is not None:
            body += _CLOSE
        if body.strip():
            parts.append(prefix + body)
        fence = state
        rest = rem[cut:]
        rem = rest.lstrip("\n") if rest.startswith("\n") else rest.removeprefix(" ")
    return parts or [text[: _fit(text, limit, length)]]  # blank over-cap text: still one part
