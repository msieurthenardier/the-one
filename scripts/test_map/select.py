"""The change selector: a change plus the usage map in, the browser tests to run out (M39 F1 L2).

``select(repo, range_spec, map_file)`` never raises: any failure becomes ``FULL <reason>``.
Output formats (selection file, ``--explain``, ``--json``) are in ``render``.
"""

from __future__ import annotations

import contextlib
import statistics
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from scripts.test_map import diff, rules, shell_lanes, store, testfiles, tree_check, tuning
from scripts.test_map.usage import Resolution, Resolver, Usage

SCHEMA = 1
INFLATION = 1.13  # the recording run's measured overhead (M39 F1 L1); durations are divided
WORKERS = 3
STALE_COMMITS = 200
UNLANED = "unlaned"
# The causes of a FULL selection: a harness or build file (`harness`), a path no rule claims
# (`unmapped`), a change with no base to diff against (`change`), no usable map (`map`) and the
# selector's own failure (`error`).
FULL_KINDS = ("harness", "unmapped", "change", "map", "error")


@dataclass
class Selection:
    full: bool = False
    reason: str = ""
    # Why the change is FULL, as data the gate switches on (never the reason's words): one of
    # FULL_KINDS; None when not FULL.
    full_kind: str | None = None
    files: dict[str, list[str]] = field(default_factory=dict)
    smoke_reasons: list[str] = field(default_factory=list)  # the floor trigger's reasons
    lanes: dict[str, dict] = field(default_factory=dict)
    est_seconds: float = 0.0
    warnings: list[str] = field(default_factory=list)
    map_info: dict = field(default_factory=dict)
    # Engines (M39 F4 DD9): None means the caller's default (THE_ONE_TEST_ENGINES); a list
    # (both) means the change can break WebKit. Independent of `full`; set_full leaves them.
    engines: list[str] | None = None
    engines_reason: str = ""
    # The unfiltered changed paths `_select` saw (before source_only / only); None when it
    # returned before computing the change. Private: not in any output.
    _changed: list[str] | None = field(default=None, repr=False)
    base: str | None = None
    measured_lines: int = 0  # changed lines of modified measured files (backtest)
    fallback_lines: int = 0  # of those, the lines selected at file level for want of a function
    # True when the change makes the gate run the floor (a measured change, a floor rule,
    # an unmeasured path or a new file), even if no test file is picked. Always False on a FULL
    # selection: every FULL return comes before it is set and ``set_full`` clears it (the cap
    # stage of Flight 3 runs the floors on FULL anyway).
    floor_trigger: bool = False
    # True when the floor trigger is not just a measured change: a rule's ("smoke",) action, a
    # path the map never measured, or a new file. Never set by a measured change's resolution.
    # Private to the cap stage (the conditional area floor): in no output.
    unmeasured_trigger: bool = False

    def set_full(self, reason: str, kind: str) -> None:
        if kind not in FULL_KINDS:
            raise ValueError(f"unknown FULL kind {kind!r}")
        self.full, self.reason, self.full_kind = True, reason, kind
        self.files, self.smoke_reasons = {}, []
        self.floor_trigger = False
        self.unmeasured_trigger = False


class _Collector:
    def __init__(self, usage: Usage, universe: set[str], lanes: testfiles.Lanes):
        self.usage, self.universe, self.lanes = usage, universe, lanes
        self.files: dict[str, list[str]] = {}
        self.smoke = False
        self.unmeasured_trigger = False  # smoke from a rule, an unmeasured path or a new file
        self.smoke_reasons: list[str] = []
        self.relevant = False
        self.js_changed = False
        self.unmeasured_edited: list[str] = []  # existing paths the map never measured

    def file(self, path: str, reason: str) -> None:
        if path in self.universe:
            reasons = self.files.setdefault(path, [])
            if reason not in reasons:
                reasons.append(reason)

    def ids(self, reason: str, ids) -> None:
        for t in sorted(ids):
            self.file(self.usage.tests[t], reason)

    def lane_specs(self, specs: list[str], reason: str) -> None:
        for lane in self.lanes.expand(specs):
            for f in self.lanes.files(lane):
                self.file(f, reason)

    def resolution(self, res: Resolution) -> None:
        self.relevant = self.smoke = True
        for reason, ids in res.items:
            self.ids(reason, ids)
        self.smoke_reasons.extend(res.smoke_reasons)


def select(
    repo: Path,
    range_spec: str | None = None,
    map_file: str | None = None,
    source_only: bool = False,
    tests_rev: str | None = None,
    only: tuple[str, ...] = (),
    shared: tuple | None = None,
) -> Selection:
    """``source_only`` drops changed paths under ``tests/`` (the failure replay); ``only`` keeps
    just the changed paths matching one of its globs; ``tests_rev`` reads the test universe,
    helper imports and smoke tags from that revision instead of the change's own (the backtest
    passes the map's commit: what a gate would run today); ``shared`` is a ``(Sources, Lanes)``
    pair a caller reuses across many selections of one ``tests_rev``."""
    sel = Selection()
    try:
        _select(repo, range_spec, map_file, sel, (source_only, tests_rev, only, shared))
    except Exception as exc:  # the fail-safe: anything unexpected runs everything
        sel.set_full(f"selector error: {type(exc).__name__}: {exc}", "error")
    _engines(repo, range_spec, sel)
    return sel


BOTH_ENGINES = ["chromium", "webkit"]


def _engines(repo: Path, range_spec: str | None, sel: Selection) -> None:
    """The path-only engines pass (DD9): both engines when any changed path is in the engine
    harness, or when the change cannot be computed (fail safe); otherwise ``None``. Runs even
    when ``_select`` returned early or raised, and reuses the change ``_select`` computed."""
    try:
        changed = sel._changed
        if changed is None:
            change = diff.compute_change(repo, range_spec)
            if change.full_reason:
                sel.engines = list(BOTH_ENGINES)
                sel.engines_reason = f"change not computable: {change.full_reason}"
                return
            changed = [f.path for f in change.files]
        hits = [p for p in changed if rules.engine_harness_match(p)]
        if hits:
            shown = ", ".join(hits[:3]) + (f" (+{len(hits) - 3} more)" if len(hits) > 3 else "")
            sel.engines = list(BOTH_ENGINES)
            sel.engines_reason = f"engine harness changed: {shown}"
    except Exception as exc:  # fail safe: an error here means both engines
        sel.engines = list(BOTH_ENGINES)
        sel.engines_reason = f"engines pass failed: {type(exc).__name__}: {exc}"


def _load_map(repo: Path, map_file: str | None, sel: Selection) -> dict | None:
    path = Path(map_file) if map_file else store.map_path(tree_check.common_dir(repo))
    if not path.is_file():
        sel.set_full(f"no usage map at {path} (make test-map builds one)", "map")
        return None
    try:
        data = store.read_map(path)
    except Exception as exc:
        sel.set_full(f"usage map unreadable ({type(exc).__name__}: {exc})", "map")
        return None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        schema = data.get("schema") if isinstance(data, dict) else "?"
        sel.set_full(f"usage map schema {schema}", "map")
        return None
    if _SECONDS_OVERRIDE is not None:
        data["durations"] = {
            "source": "plain",
            "inflated": False,
            "seconds": {
                str(i): _SECONDS_OVERRIDE[p]
                for i, p in enumerate(data["tests"])
                if p in _SECONDS_OVERRIDE
            },
        }
    return data


_SECONDS_OVERRIDE: dict[str, float] | None = None


@contextlib.contextmanager
def durations_override(seconds_by_file: dict[str, float] | None):
    """Replace the loaded map's per-file durations (in memory only) inside the ``with``."""
    global _SECONDS_OVERRIDE
    saved, _SECONDS_OVERRIDE = _SECONDS_OVERRIDE, seconds_by_file
    try:
        yield
    finally:
        _SECONDS_OVERRIDE = saved


def _warnings(repo, data, change, in_history) -> list[str]:
    out: list[str] = []
    commit = data["commit"]
    if not in_history:
        out.append(f"map commit {commit[:8]} is not in local history: file-level fallback")
    else:
        done = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, change.base],
            capture_output=True,
            check=False,
        )
        if done.returncode != 0:
            out.append(f"map commit {commit[:8]} is not an ancestor of the base")
        else:
            n = diff.git(repo, "rev-list", "--count", f"{commit}..{change.base}").strip()
            if n.isdigit() and int(n) > STALE_COMMITS:
                out.append(f"the base is {n} commits ahead of the map (over {STALE_COMMITS})")
    if data.get("harness_dirty"):
        dirty = data["harness_dirty"]
        out.append(
            f"the map was recorded with {len(dirty)} harness file(s) modified "
            f"({', '.join(dirty[:3])}{', ...' if len(dirty) > 3 else ''})"
        )
    if change.ignored_untracked:
        shown = ", ".join(change.ignored_untracked[:5])
        more = len(change.ignored_untracked) - 5
        out.append(
            f"ignoring {len(change.ignored_untracked)} untracked file(s) outside "
            f"the_one/, tests/, scripts/: {shown}" + (f" (+{more} more)" if more > 0 else "")
        )
    return out


def _descends(repo: Path, new_rev: str | None, map_commit: str) -> bool:
    """True when the map's commit is the change's end revision or a descendant of it."""
    if new_rev is None:
        return False
    done = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", new_rev, map_commit],
        capture_output=True,
        check=False,
    )
    return done.returncode == 0


def _apply_rule(rule, fc, col, sources, resolve) -> str | None:
    """Apply a rule's actions; returns a FULL reason, or None."""
    reason = f"rule {rule.name}: {fc.path}"
    for action in rule.actions:
        kind = action[0]
        if kind == "full":
            return f"harness or build file changed: {fc.path} (rule {rule.name})"
        if kind == "none":
            continue
        col.relevant = True
        if kind == "self":
            if fc.status != "D":
                col.file(fc.path, f"changed test file ({fc.path})")
        elif kind == "smoke":
            col.smoke = col.unmeasured_trigger = True
            col.smoke_reasons.append(reason)
        elif kind == "lanes":
            col.lane_specs(action[1], reason)
        elif kind == "js-users":
            for g in action[1]:
                col.ids(reason, col.usage.js_glob_functions(g))
        elif kind == "py-users":
            for g in action[1]:
                col.ids(reason, col.usage.py_glob(g))
        elif kind == "usage":
            resolve(fc)
        elif kind == "importers":
            for p, why in testfiles.importers(sources, [fc.path]).items():
                col.file(p, f"{why} (rule {rule.name})")
        elif kind == "refs":
            name = fc.path.removeprefix("tests/browser/")
            for p, why in testfiles.references(sources, [name], f"names {name}").items():
                col.file(p, f"{why} (rule {rule.name})")
        elif kind == "script-refs":
            name = Path(fc.path).name
            terms = [name, Path(name).stem] if name.endswith((".py", ".sh")) else [fc.path]
            for p, why in testfiles.references(sources, terms, f"names script {name}").items():
                col.file(p, f"{why} (rule {rule.name})")
        elif kind == "fixture-refs":
            rel = fc.path.removeprefix("tests/fixtures/")
            terms = [rel, Path(rel).name, "fixtures/" + rel.split("/", 1)[0]]
            for p, why in testfiles.references(sources, terms, f"names fixture {rel}").items():
                col.file(p, f"{why} (rule {rule.name})")
    return None


def _select(
    repo: Path,
    range_spec: str | None,
    map_file: str | None,
    sel: Selection,
    opts: tuple = (False, None, (), None),
) -> None:
    source_only, tests_rev, only, shared = opts
    data = _load_map(repo, map_file, sel)
    if data is None:
        return
    sel.map_info = {"commit": data["commit"], "inflated": bool(data["durations"]["inflated"])}
    change = diff.compute_change(repo, range_spec)
    if change.full_reason:
        sel.set_full(change.full_reason, "change")
        return
    sel._changed = [f.path for f in change.files]  # unfiltered, for the engines pass
    if source_only:
        change.files = [f for f in change.files if not f.path.startswith("tests/")]
    if only:
        change.files = [f for f in change.files if any(rules.glob_match(g, f.path) for g in only)]
    sel.base = change.base
    in_history = diff.commit_exists(repo, data["commit"])
    sel.warnings = _warnings(repo, data, change, in_history)
    sources, lanes = shared or (testfiles.Sources(repo, tests_rev or change.new_rev), None)
    usage = Usage(data)
    col = _Collector(usage, set(sources.browser_tests()), lanes or testfiles.Lanes(repo))
    new_rev = (
        change.new_rev if in_history and _descends(repo, change.new_rev, data["commit"]) else None
    )
    resolver = Resolver(
        repo, usage, data["commit"], change.base, in_history, new_rev, change.new_rev
    )

    def resolve(fc: diff.FileChange) -> None:
        hunks: list[diff.Hunk] | None = None
        if (
            fc.path == tuning.VERSION_FILE
            and fc.status == "M"
            and tuning.enabled(tuning.VERSION_LINE)
        ):
            hunks = diff.file_hunks(repo, change, fc.path)
            if tuning.version_only(hunks):
                return  # a release's version bump moves no browser test
        if fc.status == "A" and tuning.enabled(tuning.NEW_FILES):
            _new_file(col, fc)
        elif not usage.measured(fc.path):
            if fc.status != "A":
                col.unmeasured_edited.append(fc.path)
            col.relevant = col.smoke = col.unmeasured_trigger = True
            col.smoke_reasons.append(f"{fc.path} is not in the map's measured set (new file)")
        elif fc.status == "D":
            col.resolution(resolver.deleted(fc.path))
        elif fc.status == "A":
            col.resolution(resolver.file_level(fc.path, "added path already measured"))
        else:
            hunks = hunks or diff.file_hunks(repo, change, fc.path)
            col.resolution(resolver.modified(fc.path, hunks))

    for fc in change.files:
        if rules.is_static_js(fc.path) or fc.path == f"{rules.STATIC}/index.html":
            col.js_changed = True
        rule = rules.match(fc.path)
        if (
            rule is not None
            and rule.name == "full-suite-harness"
            and fc.path == shell_lanes.SCRIPT
            and fc.status == "M"
            and tuning.enabled(tuning.RUN_TESTS_LANES)
            and _lane_membership(repo, change, col)
        ):
            continue
        if rule is not None:
            full = _apply_rule(rule, fc, col, sources, resolve)
            if full:
                sel.set_full(full, "harness")
                return
        elif rules.is_measured_kind(fc.path):
            resolve(fc)
        else:
            sel.set_full(f"unmapped path {fc.path}: no rule claims it", "unmapped")
            return
    if col.relevant:
        _always(col, data, sources)
    if col.unmeasured_edited:
        shown = ", ".join(sorted(set(col.unmeasured_edited))[:5])
        sel.warnings.append(
            f"not in the map (created after the map commit?): {shown}; "
            "rebuild the map with make test-map"
        )
    sel.files = dict(sorted(col.files.items()))
    sel.measured_lines, sel.fallback_lines = resolver.measured_lines, resolver.fallback_lines
    sel.smoke_reasons = col.smoke_reasons
    sel.floor_trigger = col.smoke
    sel.unmeasured_trigger = col.unmeasured_trigger
    _estimate(sel, data, sources, col)


def _lane_membership(repo: Path, change: diff.Change, col: _Collector) -> bool:
    """A pure lane-definition edit of run-tests.sh selects the files that moved lane; False when
    the edit is anything else (the caller goes FULL)."""
    try:
        outcome = shell_lanes.moved_files(repo, change)
    except Exception:  # an unreadable revision or script is not a safe lane edit
        return False
    if isinstance(outcome, str):
        return False
    files, why = outcome
    for p in sorted(files):
        col.file(p, why)
    return True


def _new_file(col: _Collector, fc: diff.FileChange) -> None:
    """A path the change adds, handled the same with or without the map knowing it (the map
    describes the code as recorded, so it cannot say who runs a file that did not exist)."""
    path, why = fc.path, f"{fc.path} is a new file"
    col.relevant = col.smoke = col.unmeasured_trigger = True
    if rules.is_python_source(path):
        col.smoke_reasons.append(f"{why} (floor; the code that wires it in is in the diff)")
        return
    col.smoke_reasons.append(f"{why} (floor)")
    usage, static = col.usage, f"{rules.STATIC}/js/"
    rel = path.removeprefix(static)
    area = rel.split("/")[1] if rel.startswith("areas/") and rel.count("/") >= 2 else None
    if area is not None:
        for g in (f"{static}areas/{area}/**", f"{static}areas/{area}.js"):
            col.ids(f"{why} (functions of areas/{area})", usage.js_glob_functions(g, path))
    elif rel.startswith("gleepglorp-drawer/"):
        col.ids(
            f"{why} (functions of the drawer)",
            usage.js_glob_functions(f"{static}gleepglorp-drawer/**", path),
        )
    else:
        if rel.startswith("ui/"):
            # The leg's narrower rule (contracts lanes and layout alone) missed replay (a)'s
            # m35f2-chart-notice-selectors: a flow test in Chats pinned a new ui file's markup.
            # So a ui script also takes the directory rule below; the lanes stay as a floor.
            col.lane_specs(["contracts-*", "layout"], f"{why} (ui control: contracts and layout)")
        where = path.rpartition("/")[0]
        col.ids(
            f"{why} (top level of the scripts in {where.removeprefix(static)})",
            usage.js_top_in_dir(where, path),
        )


def _always(col: _Collector, data: dict, sources: testfiles.Sources) -> None:
    tests = data["tests"]
    laned = set(col.lanes.lane_of())  # a file in no lane (the visual snapshots) never gates
    for p in sorted((col.universe & laned) - set(tests)):
        col.file(p, "not in the usage map (usage unknown)")
    col.ids("recording incomplete (usage may be short)", data["incomplete"])
    if col.js_changed:
        col.ids("not instrumented (its JavaScript use is unknown)", data["not_instrumented"])


def _durations(data: dict) -> tuple[dict[str, float], float]:
    ratio = INFLATION if data["durations"]["inflated"] else 1.0
    secs = data["durations"]["seconds"]
    per = {data["tests"][int(i)]: s / ratio for i, s in secs.items() if int(i) < len(data["tests"])}
    default = statistics.median(per.values()) if per else 60.0
    return per, default


def makespan(loads: list[float], workers: int = WORKERS) -> float:
    """Longest-first over *workers*; the finish time of the last one."""
    bins = [0.0] * workers
    for load in sorted(loads, reverse=True):
        bins[bins.index(min(bins))] += load
    return max(bins) if loads else 0.0


def estimate(files: list[str], data: dict, lanes) -> dict:
    per, default = _durations(data)
    lane_of = lanes.lane_of()
    out: dict[str, dict] = {}
    for path in files:
        e = out.setdefault(lane_of.get(path, UNLANED), {"files": 0, "est_seconds": 0.0})
        e["files"] += 1
        e["est_seconds"] += per.get(path, default)
    for e in out.values():
        e["est_seconds"] = round(e["est_seconds"], 1)
    return out


def _estimate(sel: Selection, data: dict, sources, col: _Collector) -> None:
    sel.lanes = estimate(list(sel.files), data, col.lanes)
    sel.est_seconds = round(makespan([e["est_seconds"] for e in sel.lanes.values()]), 1)
