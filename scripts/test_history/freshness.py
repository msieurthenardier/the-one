"""How fresh each catalog function's record of the code it runs is (M40 F2 DD6).

Mission 39's per-test store says which app lines each test ran at one commit. This module marks
every catalog function ``fresh``, ``stale``, ``shared``, ``missing`` or ``unknown`` against the
change's base (the merge-base with main), from committed history only: a dirty working tree is
never diffed, so a flight's own edits do not make its tests stale.

Limits (they are stated in ``the_one/agents.md``): edits outside every function (module level,
class bodies) mark nothing stale; a harness change (conftest, ``_*.py`` helpers) is listed in the
result but not seen by the status; a store newer than the base reads as ``unknown``. The store
holds no dirty flag, so both ``tests/`` and ``the_one/`` are assumed clean when it was recorded.
"""

from __future__ import annotations

import hashlib
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_history import aliases, catalog, common, store
from scripts.test_map import diff, per_test, select, usage
from scripts.test_map import store as map_store

CODE_FIELD = "code"  # the per-record field in the catalog
HEADER_FIELD = "freshness"  # the catalog header block
FRESHNESS_VERSION = 2  # bump whenever a rule in this module changes (it is in the cache key)
FRESH = "fresh"
STALE = "stale"
SHARED = "shared"
MISSING = "missing"
UNKNOWN = "unknown"
STATUSES = (FRESH, STALE, SHARED, MISSING, UNKNOWN)
STORE_NEWER = "the per-test store is newer than the base"
WARN_PERCENT = 10
STALE_COMMITS = select.STALE_COMMITS
REBUILD = "make test-map-per-test"
_DEFAULT: Any = object()


@dataclass
class Result:
    statuses: dict[str, str]
    counts: dict[str, int]
    store_commit: str | None = None
    base: str | None = None
    behind: int | None = None
    added: list[str] = field(default_factory=list)
    harness_changed: list[str] = field(default_factory=list)
    warning: str | None = None
    notes: list[str] = field(default_factory=list)
    key: str = ""
    store_newer: bool = False  # every status is ``unknown`` only because the store is newer

    def block(self) -> dict[str, Any]:
        """The header block the catalog caches."""
        return {
            "key": self.key,
            "store_commit": self.store_commit,
            "base": self.base,
            "behind": self.behind,
            "counts": self.counts,
            "added": self.added,
            "harness_changed": self.harness_changed,
            "warning": self.warning,
            "store_newer": self.store_newer,
        }

    @classmethod
    def cached(cls, block: dict[str, Any], records: dict[str, dict[str, Any]]) -> Result:
        return cls(
            {i: r[CODE_FIELD] for i, r in records.items()},
            block["counts"],
            block.get("store_commit"),
            block.get("base"),
            block.get("behind"),
            list(block.get("added") or []),
            list(block.get("harness_changed") or []),
            block.get("warning"),
            key=block["key"],
            store_newer=bool(block.get("store_newer")),
        )


# ── pure helpers ─────────────────────────────────────────────────────────────


def touches(flat: list[int], lo: int, hi: int) -> bool:
    """Whether the sorted flat inclusive ranges ``[a0, b0, a1, b1, ...]`` overlap ``[lo, hi]``."""
    i = bisect_left(flat, lo)
    return i % 2 == 1 or (i < len(flat) and flat[i] <= hi)


def span_touched(start: int, end: int, hunks: list[diff.Hunk]) -> bool:
    """Whether a Python function span (old-side lines) was changed by *hunks*. A pure insertion
    after line ``a`` marks the span holding ``a`` or ``a + 1`` (conservative on purpose)."""
    for h in hunks:
        if h.old_count == 0:
            if start <= h.old_start <= end or start <= h.old_start + 1 <= end:
                return True
        elif h.old_start <= end and start <= h.old_start + h.old_count - 1:
            return True
    return False


def js_touched(first: int, last: int, hunks: list[diff.Hunk]) -> bool:
    """Whether a JS entry ``[first, last]`` was changed (a pure insertion needs
    ``first <= a < last``)."""
    for h in hunks:
        if h.old_count == 0:
            if first <= h.old_start < last:
                return True
        elif h.old_start <= last and first <= h.old_start + h.old_count - 1:
            return True
    return False


def split_diff(text: str) -> dict[str, list[diff.Hunk]]:
    """``{path: hunks}`` from one ``git diff`` split on its ``diff --git`` lines."""
    parts: dict[str, list[str]] = {}
    path = None
    for line in text.splitlines():
        if line.startswith("diff --git a/"):
            path = line[len("diff --git a/") :].rsplit(" b/", 1)[0]
            parts[path] = []
        elif path is not None:
            parts[path].append(line)
    return {p: diff.parse_hunks("\n".join(lines)) for p, lines in parts.items()}


def _merge(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for lo, hi in sorted(ranges):
        if out and lo <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def warning_line(
    counts: dict[str, int], behind: int | None, reason: str | None = None
) -> str | None:
    """The one warning line (``None`` when the store is fine); also for ``search`` and selection."""
    why: list[str] = [reason] if reason else []
    recorded = counts.get("fresh", 0) + counts.get("stale", 0) + counts.get("shared", 0)
    if recorded and counts.get("stale", 0) * 100 > WARN_PERCENT * recorded:
        why.append(f"{counts['stale']} of {recorded} recorded functions are stale")
    if behind is not None and behind > STALE_COMMITS:
        why.append(f"the base is {behind} commits ahead of the store (over {STALE_COMMITS})")
    return f"per-test store: {'; '.join(why)}; re-record it with `{REBUILD}`" if why else None


# ── git and store access ─────────────────────────────────────────────────────


def default_base(repo: Path) -> str | None:
    ref = diff.main_ref(repo)
    return common.git(repo, "merge-base", "HEAD", ref) if ref else None


def _resolve(repo: Path, base: Any, store_path: Path | None) -> tuple[str | None, Path]:
    if base is _DEFAULT:
        base = default_base(repo)
    sha = common.git(repo, "rev-parse", "--verify", "-q", f"{base}^{{commit}}") if base else None
    return sha, store_path or map_store.per_test_path(common.common_dir(repo))


def cache_key(
    repo: Path,
    records: dict[str, Any],
    index: aliases.Index | None,
    *,
    base: Any = _DEFAULT,
    store_path: Path | None = None,
) -> str:
    """The key a cached result is valid for (version, store commit, store file, base, record ids
    and alias ids)."""
    sha, path = _resolve(repo, base, store_path)
    try:
        header = per_test.read_header(path)
        stat = path.stat()
        stored = f"{header.get('commit')}:{stat.st_size}:{int(stat.st_mtime)}"
    except (OSError, ValueError, EOFError):
        stored = "none"
    alias_ids = sorted(
        str(a.get("id") or f"{a['old']}>{a['new']}")
        for lst in (index.forward.values() if index else ())
        for a in lst
    )
    blob = "\n".join([str(FRESHNESS_VERSION), stored, str(sha), *sorted(records), "--", *alias_ids])
    return hashlib.blake2b(blob.encode(), digest_size=16).hexdigest()


def _file_of(ident: str) -> str:
    return ident.split("::", 1)[0]


def _all(ids: list[str], status: str, notes: list[str], **kw: Any) -> Result:
    counts = {s: 0 for s in STATUSES}
    counts[status] = len(ids)
    return Result({i: status for i in ids}, counts, notes=notes, **kw)


@dataclass
class _Acc:
    store_ids: set[str] = field(default_factory=set)
    all_shared: bool = True
    code_stale: bool = False


def _code_ranges(
    repo: Path, store_commit: str, base: str, header: dict[str, Any], notes: list[str]
) -> tuple[list[tuple[int, int]], list[tuple[int, int]], list[str]]:
    """``(py id ranges, js entry ranges, added app files)`` changed from the store commit to the
    base, each range inclusive and merged."""
    py_files: list[str] = header.get("py_files") or []
    py_base: list[int] = header.get("py_base") or []
    py_ids = dict(zip(py_files, py_base, strict=False))
    extent = {
        f: (b + 1, py_base[i + 1] if i + 1 < len(py_base) else header.get("py_size") or b + 10**7)
        for i, (f, b) in enumerate(zip(py_files, py_base, strict=False))
    }
    js_by_script: dict[str, list[tuple[int, int, int]]] = {}
    for idx, (script, first, last) in enumerate(header.get("js_ids") or []):
        js_by_script.setdefault(script, []).append((idx, first, last))
    listing = diff.git(
        repo,
        "diff",
        "--name-status",
        "--no-renames",
        "--no-color",
        store_commit,
        base,
        "--",
        "the_one/*.py",
        "the_one/*.js",
    )
    py_out: list[tuple[int, int]] = []
    js_out: list[tuple[int, int]] = []
    added: list[str] = []
    modified: list[str] = []
    for line in listing.splitlines():
        status, _, path = line.partition("\t")
        known = path in py_ids or path in js_by_script
        if status == "A":
            if not known:
                added.append(path)
        elif status == "D" and known:
            if path in extent:
                py_out.append(extent[path])
            js_out += [(i, i) for i, _, _ in js_by_script.get(path, ())]
        elif status != "D" and known:
            modified.append(path)
    hunks = (
        split_diff(
            diff.git(
                repo,
                "diff",
                "-U0",
                "--no-renames",
                "--no-color",
                store_commit,
                base,
                "--",
                *modified,
            )
        )
        if modified
        else {}
    )
    sources = common.cat_files(repo, store_commit, [p for p in modified if p in py_ids])
    for path in modified:
        if path in py_ids:
            data = sources.get(path)
            spans = usage.py_spans(data.decode("utf-8", "replace")) if data is not None else None
            if spans is None:
                notes.append(f"{path}: unreadable at the store commit; every function counts")
                py_out.append(extent[path])
                continue
            for s in spans:
                if span_touched(s.start, s.end, hunks.get(path, [])):
                    py_out.append((py_ids[path] + s.start, py_ids[path] + s.end))
        else:
            for idx, first, last in js_by_script[path]:
                if js_touched(first, last, hunks.get(path, [])):
                    js_out.append((idx, idx))
    return _merge(py_out), _merge(js_out), sorted(added)


class _Trees:
    """Test files parsed at one commit, each once; ``None`` for a missing or unparsable file."""

    def __init__(self, repo: Path, rev: str, paths: set[str]):
        self.parsed: dict[str, dict[str, Any] | None] = {}
        for path, data in common.cat_files(repo, rev, sorted(paths)).items():
            try:
                self.parsed[path] = catalog._parse(path, data)[0] if data is not None else None
            except Exception:
                self.parsed[path] = None

    def body_sha(self, ident: str) -> str | None:
        funcs = self.parsed.get(_file_of(ident))
        info = funcs.get(ident) if funcs else None
        return info.body_sha if info else None


def _stale_by_test(
    repo: Path,
    store_commit: str,
    base: str,
    entries: dict[str, _Acc],
    universe: set[str],
    index: aliases.Index,
    changed: set[str],
) -> set[str]:
    """The functions whose body at the base differs from the store commit's (see DD6)."""
    check = {
        f: acc
        for f, acc in entries.items()
        if _file_of(f) in changed or any(s != f for s in acc.store_ids)
    }
    cands = {f: [f, *aliases.predecessors(f, universe, index)] for f in check}
    store_files = {_file_of(s) for acc in check.values() for s in acc.store_ids}
    base_files = {_file_of(c) for lst in cands.values() for c in lst}
    old = _Trees(repo, store_commit, store_files)
    new = _Trees(repo, base, base_files)
    stale: set[str] = set()
    for f, acc in check.items():
        now = next((s for s in map(new.body_sha, cands[f]) if s), None)
        if now is None or any(old.body_sha(s) != now for s in acc.store_ids):
            stale.add(f)
    return stale


def status(
    repo: Path,
    records: dict[str, dict[str, Any]],
    *,
    base: Any = _DEFAULT,
    index: aliases.Index | None = None,
    store_path: Path | None = None,
) -> Result:
    """The freshness of every function in *records* (the catalog's, collected or not)."""
    repo = Path(repo)
    ids = sorted(records)
    index = index or aliases.build_index([])
    sha, path = _resolve(repo, base, store_path)
    key = cache_key(repo, records, index, base=base, store_path=store_path)
    if sha is None:
        res = _all(ids, "unknown", ["no base (no main ref or no merge-base): freshness unknown"])
        res.key = key
        return res
    try:
        header = per_test.read_header(path)
        commit = header["commit"]
    except (OSError, ValueError, EOFError, KeyError):
        reason = "the store is missing or unreadable"
        res = _all(ids, "unknown", [reason], base=sha, warning=warning_line({}, None, reason))
        res.key = key
        return res
    rel = _relation(repo, commit, sha)
    if rel != "ok":
        res = _all(ids, UNKNOWN, [rel], base=sha, store_commit=commit)
        res.store_newer = rel == STORE_NEWER
        res.warning = warning_line({}, None, rel)
        res.key = key
        return res
    behind = int(common.git(repo, "rev-list", "--count", f"{commit}..{sha}") or 0)
    notes: list[str] = []
    try:
        py_ranges, js_ranges, added = _code_ranges(repo, commit, sha, header, notes)
        names = diff.git(
            repo, "diff", "--name-only", "--no-renames", "--no-color", commit, sha, "--",
            "tests/browser",
        ).splitlines()  # fmt: skip
    except diff.GitError as exc:
        reason = f"git diff failed ({exc})"
        res = _all(ids, "unknown", [reason], base=sha, store_commit=commit, behind=behind)
        res.warning, res.key = warning_line({}, behind, reason), key
        return res
    changed = {p for p in names if catalog._is_test_file(p) and p.endswith(".py")}
    harness = sorted(set(names) - changed)

    universe = set(records)
    memo: dict[str, str] = {}
    entries: dict[str, _Acc] = {}
    for rec in per_test.iter_tests(path):
        if rec.get("out") != "passed":
            continue
        sid = per_test.base_id(rec["id"])
        if sid not in memo:
            memo[sid] = aliases.canonical(sid, universe, index)
        func = memo[sid]
        if func not in universe:
            continue
        acc = entries.setdefault(func, _Acc())
        acc.store_ids.add(sid)
        shared = bool(rec.get("shared")) and not rec.get("py")
        acc.all_shared = acc.all_shared and shared
        if not acc.code_stale:
            acc.code_stale = any(
                touches(rec.get("py") or [], lo, hi) for lo, hi in py_ranges
            ) or any(touches(rec.get("js") or [], lo, hi) for lo, hi in js_ranges)
    stale_test = _stale_by_test(repo, commit, sha, entries, universe, index, changed)
    out: dict[str, str] = {}
    for ident in ids:
        acc = entries.get(ident)
        if acc is None:
            out[ident] = "missing"
        elif ident in stale_test or acc.code_stale:
            out[ident] = "stale"
        else:
            out[ident] = "shared" if acc.all_shared else "fresh"
    counts = {s: 0 for s in STATUSES}
    counts.update(Counter(out.values()))
    return Result(
        out,
        counts,
        commit,
        sha,
        behind,
        added,
        harness,
        warning_line(counts, behind),
        notes,
        key,
    )


def _relation(repo: Path, commit: str, base: str) -> str:
    """``"ok"`` when the store commit is the base or an ancestor of it, else the reason."""
    if common.git(repo, "cat-file", "-e", f"{commit}^{{commit}}") is None:
        return "the store's commit is not in this repository"
    if commit == base or common.git(repo, "merge-base", "--is-ancestor", commit, base) is not None:
        return "ok"
    if common.git(repo, "merge-base", "--is-ancestor", base, commit) is not None:
        return STORE_NEWER
    return "the store's commit is not an ancestor of the base"


# ── annotating a sync result ─────────────────────────────────────────────────


def alias_index(directory: Path | None, found: Iterable[dict[str, Any]] = ()) -> aliases.Index:
    """The alias index over the history store's aliases and the *found* ones of a sync; the one
    index ``annotate`` and the code match both use."""
    return aliases.build_index([*aliases.store_aliases(store.read_all(directory)), *found])


def annotate(
    repo: Path,
    result: catalog.SyncResult,
    directory: Path | None,
    *,
    base: Any = _DEFAULT,
) -> Result | None:
    """Put each record's ``code`` status and the header's ``freshness`` block on *result*'s
    catalog, reusing the cached block when its key still matches (no git diff, no parse), else
    recomputing and saving the patch onto a re-loaded catalog (skipped when its record ids differ
    from the ones computed for: a concurrent sync wrote in between).

    With an explicit *base* other than the default (the merge-base with main) the statuses are
    computed in memory and returned: the records, the cached block and the file are untouched."""
    cat = result.catalog
    if not cat.records:
        return None
    directory = (directory or store.store_dir(repo=repo)) if catalog.history_on() else None
    index = alias_index(directory, result.aliases)
    if base is not _DEFAULT:
        return status(repo, cat.records, base=base, index=index)
    key = cache_key(repo, cat.records, index)
    block = cat.header.get(HEADER_FIELD)
    if (
        isinstance(block, dict)
        and block.get("key") == key
        and all(CODE_FIELD in r for r in cat.records.values())
    ):
        return Result.cached(block, cat.records)
    res = status(repo, cat.records, index=index)
    for ident, rec in cat.records.items():
        rec[CODE_FIELD] = res.statuses[ident]
    cat.header[HEADER_FIELD] = res.block()
    if directory is not None:
        path = catalog.catalog_path(directory, catalog.worktree_of(repo))
        disk = catalog.load(path)
        if disk is not None and set(disk.records) == set(cat.records):
            for ident, rec in disk.records.items():
                rec[CODE_FIELD] = res.statuses[ident]
            disk.header[HEADER_FIELD] = res.block()
            try:
                catalog.save(path, disk)
            except OSError:
                pass
    return res
