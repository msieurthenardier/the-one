"""The gate's one call to doodlebug: which browser test files best match the change's query
(sortie 31 DD1, DD4).

``rank_files`` asks ``dbug query`` once per (query, revision) per process, with everything pinned:
the call is bounded (``THE_ONE_GATE_PICKER_TIMEOUT``, default 60 s, the child's whole process
group killed on expiry or on any other failure while waiting), reads no standard input, never
downloads a model and never starts a background index. The answer is treated as data: it is
validated field by field, and anything unexpected is "no ranking" with a short reason a person can
act on. The function never raises.

What is read from the answer: each test's ``id.path``, ``rank`` and ``passage.start_line`` /
``passage.end_line``, ``query.mode`` and ``index.without_vectors``. A passage's text is repository
content and untrusted (doodlebug's README): it is never read into a variable, stored, logged or
printed here.
"""

from __future__ import annotations

import json
import math
import os
import re
import signal
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA = "doodlebug.query/1"
MIN_VERSION = (0, 2, 0)
TIMEOUT_ENV = "THE_ONE_GATE_PICKER_TIMEOUT"  # seconds
REFRESH_ENV = "THE_ONE_GATE_PICKER_REFRESH"  # seconds doodlebug may spend embedding new files
DEFAULT_TIMEOUT = 60.0
DEFAULT_REFRESH = 20.0
VERSION_TIMEOUT = 10.0  # the `--version` call's own cap (the smaller of this and the limit)
NAME = "doodlebug"


@dataclass(frozen=True)
class Ranking:
    """The picker's answer, or why there is none (``reason`` set, ``paths`` empty)."""

    reason: str = ""
    version: str = ""
    mode: str = ""  # "fused" or "keyword"
    paths: tuple[str, ...] = ()  # browser test files in rank order, best first
    spans: dict[str, tuple[int, int]] = field(default_factory=dict)  # path -> passage lines
    without_vectors: int = 0

    @property
    def ok(self) -> bool:
        return not self.reason

    @property
    def file_rank(self) -> dict[str, int]:
        """Path -> 1-based rank over the files this ranking holds."""
        return {p: n for n, p in enumerate(self.paths, 1)}

    def info(self) -> dict:
        """The ``picker`` object the stage reports (the same keys whether or not it ranked)."""
        return picker_info(
            NAME if self.ok else "none",
            version=self.version,
            mode=self.mode,
            ranked=len(self.paths),
            without_vectors=self.without_vectors,
            reason=self.reason,
        )


def picker_info(
    name: str,
    *,
    version: str = "",
    mode: str = "",
    ranked: int = 0,
    without_vectors: int = 0,
    reason: str = "",
    quota: list[int] | None = None,
) -> dict:
    return {
        "name": name,
        "version": version,
        "mode": mode,
        "ranked": ranked,
        "without_vectors": without_vectors,
        "reason": reason,
        "quota": list(quota or []),
    }


def none(reason: str) -> Ranking:
    return Ranking(reason=reason)


_CACHE: dict[tuple, Ranking] = {}


def clear_cache() -> None:
    _CACHE.clear()


def _seconds(env: str, default: float) -> float:
    try:
        value = float(os.environ.get(env, ""))
    except ValueError:
        return default
    return value if math.isfinite(value) and value >= 0 else default


def _fmt(value: float) -> str:
    return f"{value:g}"


class _TimeoutError(Exception):
    pass


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        try:
            proc.kill()
        except OSError:
            pass


def _run(argv: list[str], env: dict[str, str], timeout: float) -> tuple[int, str]:
    """Run *argv* in its own session with standard input closed; on timeout kill its whole
    process group. Returns (exit code, standard output)."""
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        start_new_session=True,
    )
    try:
        out, _err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        proc.communicate()
        raise _TimeoutError from None
    except BaseException:  # any other failure must not leave the child running
        _kill_group(proc)
        raise
    return proc.returncode, out.decode("utf-8", errors="replace")


def _environment() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "DOODLEBUG_CONFIG"}
    env["HF_HUB_OFFLINE"] = "1"
    env["DOODLEBUG_AUTO_INDEX"] = "0"
    return env


def _version(dbug: str, env: dict[str, str], timeout: float) -> tuple[str, str]:
    """(version text, reason): the reason is set when the version is unusable."""
    code, out = _run([dbug, "--version"], env, timeout)
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", out) if code == 0 else None
    if not found:
        return "", "dbug version unreadable"
    parts = tuple(int(g) for g in found.groups())
    text = ".".join(found.groups())
    if parts < MIN_VERSION:
        return text, f"dbug {text} is older than {'.'.join(map(str, MIN_VERSION))}"
    return text, ""


def _line(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _parse(raw: str, version: str) -> Ranking:
    """Validate the answer; only the fields named in the module docstring are read."""
    try:
        answer = json.loads(raw)
    except ValueError:
        return none("answer is not JSON")
    if not isinstance(answer, dict):
        return none("malformed answer")
    schema = answer.get("schema")
    if not isinstance(schema, str):
        return none("malformed answer")
    if schema != SCHEMA:  # the string is the answer's own: echoed only when it looks like a schema
        return none(
            f"schema {schema}"
            if re.fullmatch(r"doodlebug\.query/\d{1,3}", schema)
            else "schema unrecognized"
        )
    tests = answer.get("tests")
    if not isinstance(tests, list):
        return none("malformed answer")
    rows: list[tuple[int, int, str, tuple[int, int] | None]] = []
    for n, test in enumerate(tests):
        ident = test.get("id") if isinstance(test, dict) else None
        path = ident.get("path") if isinstance(ident, dict) else None
        rank = _line(test.get("rank")) if isinstance(test, dict) else None
        if not isinstance(path, str) or rank is None:
            return none("malformed answer")
        passage = test.get("passage")
        span = None
        if isinstance(passage, dict):
            first, last = _line(passage.get("start_line")), _line(passage.get("end_line"))
            if first is not None and last is not None:
                span = (first, last)
        rows.append((rank, n, path, span))
    rows.sort(key=lambda r: (r[0], r[1]))
    query = answer.get("query")
    mode = query.get("mode") if isinstance(query, dict) else None
    index = answer.get("index")
    missing = index.get("without_vectors") if isinstance(index, dict) else None
    paths: list[str] = []
    spans: dict[str, tuple[int, int]] = {}
    for _rank, _n, path, span in rows:
        if path in spans or path in paths:
            continue
        paths.append(path)
        if span is not None:
            spans[path] = span
    return Ranking(
        version=version,
        mode="fused" if mode == "fused" else "keyword",
        paths=tuple(paths),
        spans=spans,
        without_vectors=_line(missing) or 0,
    )


def _ask(repo: Path, query: str, rev: str | None) -> Ranking:
    dbug = os.environ.get("DBUG") or "dbug"
    env = _environment()
    timeout = _seconds(TIMEOUT_ENV, DEFAULT_TIMEOUT) or DEFAULT_TIMEOUT
    refresh = _seconds(REFRESH_ENV, DEFAULT_REFRESH)
    limit = min(timeout, VERSION_TIMEOUT)  # the limit of the call now running
    try:
        version, reason = _version(dbug, env, limit)
        if reason:
            return none(reason)
        argv = [
            dbug,
            "query",
            "--repo",
            str(repo),
            "--config",
            str(repo / "doodlebug.toml"),
            "--budget",
            "100%",
            "--shape",
            "a",
            "--refresh-budget",
            _fmt(refresh),
        ]
        if rev is not None:
            argv += ["--rev", rev]
        argv += ["--", query]
        limit = timeout
        code, out = _run(argv, env, timeout)
    except _TimeoutError:
        return none(f"timed out after {_fmt(limit)}s")
    except OSError:
        return none("dbug not found")
    if code != 0:
        return none(f"exit {code}")
    return _parse(out, version)


def rank_files(repo: Path, query: str, rev: str | None, files: set[str]) -> Ranking:
    """The browser test files of *files* in doodlebug's rank order for *query* at *rev* (``None``:
    the working tree), re-numbered over the files that survive the filter; or a ranking with a
    ``reason`` and no files. Never raises; asks doodlebug once per (query, revision)."""
    try:
        repo = Path(repo)
        key = (str(repo), query, rev, os.environ.get("DBUG") or "dbug")
        if key not in _CACHE:
            _CACHE[key] = _ask(repo, query, rev)
        got = _CACHE[key]
        if not got.ok:
            return got
        kept = tuple(p for p in got.paths if p in files)
        return Ranking(
            version=got.version,
            mode=got.mode,
            paths=kept,
            spans={p: s for p, s in got.spans.items() if p in files},
            without_vectors=got.without_vectors,
        )
    except Exception as exc:  # the stage must never crash on its ranking
        return none(f"unexpected {type(exc).__name__}")
