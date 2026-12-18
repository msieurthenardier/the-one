"""The per-worktree test catalog and its incremental sync (M40 F2 DD1-DD3).

One record per browser test function (``tests/browser/test_*.py``), kept in step with the files by
``sync``: it hashes the inputs, re-parses only the files that changed, and collects (about 3 s)
only when a collect can change the answer. The catalog is a cache: deleting it loses nothing.
"""

from __future__ import annotations

import ast
import dataclasses
import gzip
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_history import (
    aliases,
    bodies,
    classify,
    common,
    describe,
    lanes,
    renames,
    report,
    store,
)
from scripts.test_map import diff

SCHEMA = 1
TESTS_DIR = "tests/browser"
SCRIPT = "scripts/run-tests.sh"
CATALOG_DIRNAME = common.CATALOG_DIRNAME
COLLECT = report.collect_items  # the one collect seam; unit tests replace it
FILE_LANES = lanes.file_lanes  # and the lanes seam


@dataclass
class Catalog:
    header: dict[str, Any]
    records: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class SyncResult:
    catalog: Catalog
    changed_files: list[str] = field(default_factory=list)
    parsed: int = 0
    collected: bool = False
    seconds: float = 0.0
    notes: list[str] = field(default_factory=list)
    wrote: bool = False
    aliases: list[dict[str, Any]] = field(default_factory=list)
    collect_error: str | None = None  # why this sync's collect failed, when it ran and failed
    # Collected browser items before and after a collect that ran (the cap stage warns when the
    # count falls); None before when there was no previous catalog, None after when none ran.
    items_before: int | None = None
    items_after: int | None = None

    def cost_line(self) -> str:
        return (
            f"catalog sync: {self.seconds:.2f}s, {self.parsed} file(s) parsed, "
            f"collect {'ran' if self.collected else 'skipped'}"
            + ("" if self.wrote else ", not written")
        )


def history_on() -> bool:
    return os.environ.get("THE_ONE_TEST_HISTORY") != "0"


def worktree_of(repo: Path) -> str:
    return common.git(repo, "rev-parse", "--show-toplevel") or str(repo.resolve())


def worktree_key(worktree: str) -> str:
    return common.worktree_key(worktree)


def catalog_path(directory: Path, worktree: str) -> Path:
    return common.catalog_file(directory, worktree)


def python_minor() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def load(path: Path) -> Catalog | None:
    """The catalog at *path*; ``None`` when absent, unreadable or of another schema."""
    try:
        data = json.loads(gzip.decompress(path.read_bytes()))
        header, records = data["header"], data["records"]
    except (OSError, ValueError, KeyError, EOFError, TypeError):
        return None
    if not isinstance(header, dict) or header.get("schema") != SCHEMA:
        return None
    return Catalog(header, records)


def save(path: Path, catalog: Catalog) -> None:
    """Write atomically: a temp file in the same folder, then ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"header": catalog.header, "records": catalog.records}
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), 6))
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _prune_dead(directory: Path, keep: Path) -> None:
    """Delete every other catalog whose worktree no longer exists (with its ``.worktree``)."""
    folder = directory / CATALOG_DIRNAME
    for other in folder.glob("*.json.gz"):
        if other == keep:
            continue
        marker = other.with_name(other.name.removesuffix(".json.gz") + ".worktree")
        try:
            named = marker.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if named and not Path(named).exists():
            other.unlink(missing_ok=True)
            marker.unlink(missing_ok=True)


def input_paths(repo: Path) -> tuple[list[str], list[str]]:
    """``(test files, other collection inputs)`` that exist, as repo-relative paths."""
    tests = sorted(p.relative_to(repo).as_posix() for p in (repo / TESTS_DIR).glob("test_*.py"))
    other: list[str] = []
    for pattern in ("tests/conftest.py", "tests/browser/conftest.py"):
        if (repo / pattern).is_file():
            other.append(pattern)
    for pattern in ("tests/browser/_*.py", "tests/_*.py"):
        other += [p.relative_to(repo).as_posix() for p in (repo).glob(pattern)]
    other += [p for p in ("pyproject.toml", SCRIPT) if (repo / p).is_file()]
    return tests, sorted(set(other))


def _is_test_file(path: str) -> bool:
    return path.startswith(TESTS_DIR + "/test_")


def _parse(path: str, data: bytes) -> tuple[dict[str, bodies.FunctionInfo], str]:
    tree = ast.parse(data.decode("utf-8"), filename=path)
    descriptions = describe.describe_tree(tree, path)
    funcs = {
        ident: dataclasses.replace(info, description=descriptions.get(ident, ""))
        for ident, info in bodies.functions("", path, tree).items()
    }
    return funcs, bodies.skeleton_sha(tree)


def _record(path: str, ident: str, info: bodies.FunctionInfo, prev: dict | None) -> dict[str, Any]:
    prev = prev or {}
    items = prev.get("items", [])
    rec = {
        "test": ident,
        "file": path,
        "class": info.cls,
        "name": info.name,
        "collected": prev.get("collected", False),
        "items": items,
        "engines": prev.get("engines", []),
        "lane": prev.get("lane"),
        "marks": list(info.marks),
        "body_sha": info.body_sha,
        "minhash": info.minhash,
        "description": info.description or None,
    }
    rec["description_sha"] = describe.description_sha(rec)
    return rec


def _upgrade_descriptions(
    records: dict[str, dict[str, Any]], data: dict[str, bytes], skip: set[str]
) -> None:
    """Describe a catalog written before descriptions (or by another description version), in
    place, from the working-tree files already read. Files the sync just parsed or left unadvanced
    are skipped (their records are current, or stale-bodied and must not take newer source); a
    record no file described keeps the readable-name fallback."""
    for path, raw in data.items():
        if path in skip:
            continue
        try:
            funcs, _skeleton = _parse(path, raw)
        except Exception:
            continue
        for ident, info in funcs.items():
            rec = records.get(ident)
            if rec is not None:
                rec["description"] = info.description or None
                rec["description_sha"] = describe.description_sha(rec)
    for rec in records.values():
        if "description_sha" not in rec:
            rec["description"] = rec.get("description")
            rec["description_sha"] = describe.description_sha(rec)


def _read_tree(repo: Path, rev: str, notes: list[str]) -> dict[str, tuple] | None:
    """``{path: (blob sha, skeleton sha, functions)}`` for the test files at *rev* that parse
    (read with one ``cat-file``); ``None`` when the tree cannot be listed."""
    listing = common.git(repo, "ls-tree", "-r", "--name-only", rev, "--", TESTS_DIR)
    if listing is None:
        return None
    paths = [
        p
        for p in listing.splitlines()
        if p.count("/") == TESTS_DIR.count("/") + 1
        and Path(p).name.startswith("test_")
        and p.endswith(".py")
    ]
    out: dict[str, tuple] = {}
    for path, data in common.cat_files(repo, rev, paths).items():
        if data is None:
            continue
        try:
            funcs, skeleton = _parse(path, data)
        except Exception:
            notes.append(f"{path}: unparsable at {rev[:12]}; dropped")
            continue
        out[path] = (common.blob_sha(data), skeleton, funcs)
    return out


def _version_guard(repo: Path, cat: Catalog, notes: list[str]) -> Catalog | None:
    """Re-fingerprint a catalog of another scheme or Python from its header's HEAD tree."""
    h = cat.header
    notes.append("catalog fingerprints are of another scheme or Python: re-fingerprinting")
    head = h.get("head")
    tree = _read_tree(repo, head, notes) if head else None
    if tree is None:
        notes.append("catalog head unreadable: rebuilding")
        return None
    inputs = dict(h.get("inputs", {}))
    skeletons = dict(h.get("skeletons", {}))
    for key in [k for k in inputs if _is_test_file(k)]:
        inputs.pop(key)
        skeletons.pop(key, None)
    records: dict[str, dict[str, Any]] = {}
    for path, (sha, skeleton, funcs) in tree.items():
        inputs[path] = sha
        skeletons[path] = skeleton
        for ident, info in funcs.items():
            prev = cat.records.get(ident)
            if prev is not None:
                records[ident] = _record(path, ident, info, prev)
    h = {**h, "inputs": inputs, "skeletons": skeletons, "tombstones": []}
    return Catalog(h, records)


def _bootstrap(repo: Path, worktree: str, notes: list[str]) -> Catalog | None:
    """A previous catalog built from the merge-base with main (HEAD when there is none), AST only,
    so the first sync can match the renames made since the branch forked."""
    ref = diff.main_ref(repo)
    base = (common.git(repo, "merge-base", "HEAD", ref) if ref else None) or common.git(
        repo, "rev-parse", "HEAD"
    )
    tree = _read_tree(repo, base, notes) if base else None
    if tree is None:
        notes.append("bootstrap base unreadable: building the first catalog without it")
        return None
    records: dict[str, dict[str, Any]] = {}
    for path, (_sha, _skeleton, funcs) in tree.items():
        for ident, info in funcs.items():
            records[ident] = _record(path, ident, info, None)
    header = {
        "schema": SCHEMA,
        "scheme": bodies.SCHEME_VERSION,
        "python": python_minor(),
        "worktree": worktree,
        "key": worktree_key(worktree),
        "head": base,
        "dirty": False,
        "inputs": {p: v[0] for p, v in tree.items()},
        "skeletons": {p: v[1] for p, v in tree.items()},
        "collect_pending": True,
        "description_version": describe.DESCRIPTION_VERSION,
        "synced_at": common.now_iso(),
        "tombstones": [],
        "seconds": 0.0,
        "parsed": len(tree),
        "collected": False,
    }
    notes.append(f"no catalog: bootstrapped from {base[:12]}")
    return Catalog(header, records)


def _hash_inputs(repo: Path, tests: list[str], other: list[str]) -> tuple[dict, dict]:
    """``(hashes, test file bytes)`` of the inputs that could be read; an input that exists but
    cannot be read is simply absent (the caller keeps its previous entry)."""
    inputs: dict[str, str] = {}
    data: dict[str, bytes] = {}
    for path in [*tests, *other]:
        try:
            raw = (repo / path).read_bytes()
        except OSError:
            continue
        inputs[path] = common.blob_sha(raw)
        if path in tests:
            data[path] = raw
    return inputs, data


def _refresh_lanes(repo: Path, records: dict, notes: list[str]) -> None:
    if not (repo / SCRIPT).is_file():
        notes.append(f"no {SCRIPT}: lanes unknown")
        mapping: dict[str, str] = {}
    else:
        try:
            mapping = FILE_LANES(repo)
        except Exception as exc:
            notes.append(f"lanes unavailable: {type(exc).__name__}")
            return
    for r in records.values():
        lane = mapping.get(r["file"])
        if lane != r.get("lane"):  # a lane change only re-hashes: the lane is embed-time text
            r["lane"] = lane
            r["description_sha"] = describe.description_sha(r)


def _apply_collect(ids: list[str], errored: set[str], records: dict, notes: list[str]) -> None:
    grouped: dict[str, list[str]] = {}
    for item in ids:
        grouped.setdefault(classify.base_of(item), []).append(item)
    for r in records.values():
        if r["file"] in errored:
            continue
        items = sorted(grouped.get(r["test"], []))
        r["items"] = items
        r["collected"] = bool(items)
        r["engines"] = sorted({e for e in map(common.engine_of, items) if e})
    stray = len([f for f in grouped if f not in records])
    if stray:
        notes.append(f"{stray} collected function(s) not in the AST set ignored")


def sync(
    repo: Path,
    directory: Path | None = None,
    *,
    collect: bool = True,
    budget: float | None = None,
    force_collect: bool = False,
) -> SyncResult:
    """Bring the catalog in step with ``tests/browser/`` and return it with the notes.

    Never raises for a broken catalog, a parse error or a collect error. ``collect=False`` skips
    a needed collect (setting ``collect_pending``) and never builds a catalog from nothing;
    *budget* (seconds) bounds the parsing."""
    t0 = time.monotonic()
    repo = Path(repo)
    notes: list[str] = []
    worktree = worktree_of(repo)
    persist = history_on()
    directory = (directory or store.store_dir(repo=repo)) if persist else None
    path = catalog_path(directory, worktree) if directory else None
    cat = load(path) if path else None
    if path and cat is None and path.exists():
        notes.append("catalog unreadable or of another schema: rebuilding")
    guarded = False
    if cat is not None and (
        cat.header.get("scheme") != bodies.SCHEME_VERSION
        or cat.header.get("python") != python_minor()
    ):
        cat = _version_guard(repo, cat, notes)
        guarded = True
    stale_desc = (
        cat is not None and cat.header.get("description_version") != describe.DESCRIPTION_VERSION
    )
    if cat is None and not collect:
        notes.append("no catalog: a collect-free sync does not build one")
        empty = Catalog({"schema": SCHEMA, "inputs": {}, "tombstones": []})
        return SyncResult(empty, notes=notes, seconds=time.monotonic() - t0)
    fresh = cat is None
    items_before = None if fresh else len(universe_of(cat))
    if cat is None:
        cat = _bootstrap(repo, worktree, notes)

    tests, other = input_paths(repo)
    inputs, data = _hash_inputs(repo, tests, other)
    prev_inputs = cat.header.get("inputs", {}) if cat else {}
    present = {*tests, *other}
    unreadable = {p for p in present if p not in inputs}
    kept = {p: prev_inputs[p] for p in unreadable if p in prev_inputs}
    for p in unreadable:
        notes.append(f"{p}: could not be read; keeping its previous state")
    pending = bool(cat and cat.header.get("collect_pending"))
    same = {**inputs, **kept} == prev_inputs
    if cat and same and not pending and not force_collect and not guarded and not stale_desc:
        return SyncResult(cat, notes=notes, seconds=time.monotonic() - t0)

    prev_skeletons = cat.header.get("skeletons", {}) if cat else {}
    records = {k: dict(v) for k, v in (cat.records if cat else {}).items()}
    skeletons = dict(prev_skeletons)
    new_inputs = dict(prev_inputs)
    changed = [p for p in tests if p in inputs and inputs[p] != prev_inputs.get(p)]
    removed = [p for p in prev_inputs if _is_test_file(p) and p not in present]
    other_changed = [
        p
        for p in set(inputs) | set(prev_inputs)
        if not _is_test_file(p) and p not in unreadable and inputs.get(p) != prev_inputs.get(p)
    ]
    need_collect = cat is None or pending or force_collect or bool(other_changed) or bool(removed)
    for p in other:
        if p in inputs:
            new_inputs[p] = inputs[p]
    for p in [p for p in prev_inputs if p not in present]:
        new_inputs.pop(p, None)

    for p in removed:
        new_inputs.pop(p, None)
        skeletons.pop(p, None)
        for ident in [i for i, r in records.items() if r["file"] == p]:
            records.pop(ident)

    parsed = int(cat.header.get("parsed", 0)) if fresh and cat else 0
    skipped = False
    unadvanced: set[str] = set()
    parsed_files: set[str] = set()
    for p in changed:
        if budget is not None and time.monotonic() - t0 > budget:
            skipped = True
            unadvanced.add(p)
            continue
        try:
            funcs, skeleton = _parse(p, data[p])
        except Exception as exc:
            notes.append(f"{p}: could not parse ({type(exc).__name__}); keeping its records")
            unadvanced.add(p)
            continue
        parsed += 1
        parsed_files.add(p)
        if p not in prev_inputs or prev_skeletons.get(p) != skeleton:
            need_collect = True
        old = {i: r for i, r in records.items() if r["file"] == p}
        for ident in old:
            records.pop(ident)
        for ident, info in funcs.items():
            records[ident] = _record(p, ident, info, old.get(ident))
        new_inputs[p] = inputs[p]
        skeletons[p] = skeleton

    if skipped:
        need_collect = True
        notes.append("budget reached: some files were not parsed")

    res = renames.resolve(repo, cat.records if cat else {}, records, cat.header if cat else {})
    notes += res.notes
    aliases = renames.mint(repo, directory, res.matches, notes)

    collected = False
    errored: set[str] = set()
    pending_out = skipped
    collect_error: str | None = None
    if need_collect and collect and not skipped:
        ids, errored, why = COLLECT(repo)
        if ids is None:
            collect_error = why or "collect failed"
            msg = f"catalog: collect failed ({why}); keeping the last items"
            notes.append(msg)
            print(msg, file=sys.stderr)
            pending_out = True
        else:
            collected = True
            _apply_collect(ids, errored, records, notes)
            for p in errored:
                notes.append(f"{p}: collect reported an error; keeping its items")
                unadvanced.add(p)
                pending_out = True
            after, _ = _hash_inputs(repo, tests, other)
            moved = [p for p in inputs if after.get(p) != inputs[p]]
            for p in moved:
                notes.append(f"{p}: edited during the collect; will re-read")
                unadvanced.add(p)
            if moved:
                pending_out = True
    elif need_collect:
        pending_out = True

    for p in unadvanced:
        if p in prev_inputs:
            new_inputs[p] = prev_inputs[p]
            if p in prev_skeletons:
                skeletons[p] = prev_skeletons[p]
        else:
            new_inputs.pop(p, None)
            skeletons.pop(p, None)

    if stale_desc:  # not counted in ``parsed``; changes nothing but the description fields
        _upgrade_descriptions(records, data, parsed_files | unadvanced)

    prev_files = {p for p in prev_inputs if _is_test_file(p)}
    if fresh or SCRIPT in other_changed or prev_files != set(tests):
        _refresh_lanes(repo, records, notes)

    state = common.repo_state(repo)
    header = {
        "schema": SCHEMA,
        "scheme": bodies.SCHEME_VERSION,
        "python": python_minor(),
        "worktree": worktree,
        "key": worktree_key(worktree),
        "head": state["commit"],
        "dirty": state["dirty"],
        "inputs": new_inputs,
        "skeletons": skeletons,
        "collect_pending": pending_out,
        "description_version": describe.DESCRIPTION_VERSION,
        "synced_at": common.now_iso(),
        "tombstones": res.tombstones,
        "seconds": 0.0,
        "parsed": parsed,
        "collected": collected,
    }
    if aliases:
        header["minted"] = [{k: a[k] for k in ("old", "new", "how", "similarity")} for a in aliases]
    elif cat and "minted" in cat.header:
        header["minted"] = cat.header["minted"]
    out = Catalog(header, records)
    wrote = False
    if path is not None and directory is not None:
        header["seconds"] = round(time.monotonic() - t0, 3)
        try:
            save(path, out)
            path.with_name(f"{worktree_key(worktree)}.worktree").write_text(
                worktree, encoding="utf-8"
            )
            _prune_dead(directory, path)
            wrote = True
        except OSError as exc:
            notes.append(f"catalog not written ({type(exc).__name__})")
    header["seconds"] = round(time.monotonic() - t0, 3)
    return SyncResult(
        out,
        changed_files=sorted({*changed, *removed}),
        parsed=parsed,
        collected=collected,
        seconds=time.monotonic() - t0,
        notes=notes,
        wrote=wrote,
        aliases=aliases,
        collect_error=collect_error,
        items_before=items_before,
        items_after=len(universe_of(out)) if collected else None,
    )


def collected_records(cat: Catalog) -> list[dict[str, Any]]:
    """The records readers show: collected functions only, sorted by id."""
    return sorted((r for r in cat.records.values() if r["collected"]), key=lambda r: r["test"])


def universe_of(cat: Catalog) -> list[str]:
    return sorted({i for r in cat.records.values() if r["collected"] for i in r["items"]})


def durations_by_engine(
    rec: dict[str, Any],
    durations: dict[str, float],
    index: aliases.Index | None = None,
    universe: set[str] | None = None,
) -> dict[str, float]:
    """Seconds per engine of one record's items; an item with no entry takes the same suffix
    under the nearest predecessor (through *index*) that has one."""
    old = aliases.predecessors(rec["test"], universe, index) if index else []
    out: dict[str, float] = {}
    for item in rec["items"]:
        engine = common.engine_of(item) or "-"
        seconds = durations.get(item)
        if seconds is None:
            suffix = item[len(classify.base_of(item)) :]
            seconds = next((durations[o + suffix] for o in old if o + suffix in durations), 0.0)
        out[engine] = round(out.get(engine, 0.0) + float(seconds), 2)
    return out
