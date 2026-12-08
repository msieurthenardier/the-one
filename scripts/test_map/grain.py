"""The grain of a raw recording dir: ``file`` (the default, no header) or ``test``.

A per-test recording (``THE_ONE_TEST_MAP_GRAIN=test``) writes ``grain.json`` at the raw dir's
root. Each builder refuses the other grain as its very first step: a ``t-<hash>`` key would
otherwise be ``unquote``d into a bogus test path by the per-file builder.
"""

from __future__ import annotations

import json
from pathlib import Path

GRAIN_FILE = "grain.json"


class GrainError(RuntimeError):
    """A builder was handed a raw dir of the other grain."""


def read_grain(raw: Path) -> str:
    header = raw / GRAIN_FILE
    if not header.is_file():
        return "file"
    try:
        return str(json.loads(header.read_text(encoding="utf-8")).get("grain", "file"))
    except (OSError, ValueError):
        return "unreadable"


def require(raw: Path, wanted: str) -> None:
    found = read_grain(raw)
    if found != wanted:
        other = "python -m scripts.test_map build" if found == "file" else "build-per-test"
        raise GrainError(
            f"{raw} is a {found}-grain raw dir, this builder needs {wanted}-grain; use `{other}`."
        )
