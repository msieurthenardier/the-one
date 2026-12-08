"""Script identity and offset arithmetic for the usage map (pure; no I/O except ``LineIndex``).

V8 reports a script by URL. Three shapes matter:

* ``http://127.0.0.1:PORT/static/js/x.js?v=HASH``: served verbatim from
  ``the_one/interfaces/web/static/js/x.js``;
* an absolute file path (a script injected with ``add_script_tag(path=...)`` carries
  ``/*# sourceURL=<absolute path>*/``), possibly in another worktree: normalised to the
  repo-relative path by its ``the_one/interfaces/web/static/`` suffix;
* anything else (inline evaluates, ``about:``, extensions): dropped (``None``).
"""

from __future__ import annotations

import bisect
import re
from urllib.parse import urlsplit

STATIC_REPO_PREFIX = "the_one/interfaces/web/static/"
_STATIC_SUFFIX = re.compile(r"(?:^|/)(the_one/interfaces/web/static/.+)$")
_SERVED_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}


def resolve_script(url: str) -> str | None:
    """Return the repo-relative path for a V8 script URL, or ``None`` to drop it."""
    if not url:
        return None
    if url.startswith("/"):
        match = _STATIC_SUFFIX.search(url.split("?", 1)[0].split("#", 1)[0])
        return match.group(1) if match else None
    parts = urlsplit(url)
    if parts.scheme in ("http", "https") and parts.hostname in _SERVED_HOSTS:
        if parts.path.startswith("/static/") and len(parts.path) > len("/static/"):
            return STATIC_REPO_PREFIX + parts.path[len("/static/") :]
    return None


def normalise_python_path(path: str) -> str | None:
    """A coverage path as ``the_one/...py`` (relative, or absolute in any worktree), else None."""
    path = path.replace("\\", "/")
    if path.startswith("the_one/"):
        return path
    idx = path.rfind("/the_one/")
    return path[idx + 1 :] if idx >= 0 else None


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


class LineIndex:
    """Map V8 offsets (UTF-16 code units into the script source) to 1-based file lines."""

    def __init__(self, text: str) -> None:
        starts = [0]
        total = 0
        for line in text.split("\n")[:-1]:
            total += utf16_length(line) + 1
            starts.append(total)
        self._starts = starts
        self.length = utf16_length(text)
        self.line_count = len(starts)

    def line_of(self, offset: int) -> int:
        """1-based line holding *offset*, clamped to the file's last line."""
        offset = max(0, offset)
        return min(bisect.bisect_right(self._starts, offset), self.line_count)

    def end_line(self, end_offset: int) -> int:
        """Line of the last character of a range whose end offset is exclusive."""
        return self.line_of(max(end_offset - 1, 0))
