"""The gate's pick rule (sortie 32 DD1, DD4, DD5): floor, then edited, then ranked. Pure.

No I/O and no import from the history package. The stage resolves everything to catalog
items under the gate engines and hands it to ``pick``:

1. **floor**: when ``run_floors``, every floor group (kind, name, items) in the order given.
2. **edited**: the functions a changed test file edits, in diff order, each adding its
   ``testfiles.floor_items(items, None)`` (the first item under each gate engine), while the
   step's items stay at or under ``EDITED_MAX``.
3. **ranked**, over doodlebug's files in its order, never visiting a file it did not rank:
   - the quota pass: a file takes a position (and its allowance of *functions*, 8, 6, 4, 3, 2, 2,
     then 1; halved under both engines, where a function costs two items) at its first visit, only
     if it has an unpicked function; a function that does not fit costs nothing; a file that runs
     out of functions before its allowance passes the rest to the next file that takes a position;
   - the fill pass: the files again in rank order, their remaining functions in the same order,
     without quota, until the cap is full or the functions run out.

Inside a file the order is the passage function, then the sum of the function's items' recorded
seconds (shortest first), then id. Nothing is picked twice; a group whose items do not all fit the
slots left is skipped (said once in ``warnings``) and the next tried.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from scripts.gate import testfiles

CAP = 100
EDITED_MAX = 20  # items
QUERY_QUOTA = (8, 6, 4, 3, 2, 2)
QUERY_QUOTA_BOTH = (4, 3, 2, 2, 1, 1)
QUERY_QUOTA_TAIL = 1
BOTH_ENGINES = ("chromium", "webkit")

STEP_FLOOR, STEP_EDITED, STEP_RANKED = "floor", "edited", "ranked"
STEPS = (STEP_FLOOR, STEP_EDITED, STEP_RANKED)


def file_of(node: str) -> str:
    return node.split("::", 1)[0]


@dataclass
class Pick:
    item: str
    step: str
    reason: str


@dataclass
class RuleInput:
    functions: dict[str, list[str]]  # function id -> its items under the gate engines
    engines: tuple[str, ...] = ("chromium",)
    floors: list[tuple[str, str, list[str]]] = field(default_factory=list)  # kind, name, items
    run_floors: bool = False
    edited: list[str] = field(default_factory=list)  # function ids, diff order
    ranked_files: list[str] = field(default_factory=list)  # doodlebug's order
    passage: dict[str, str] = field(default_factory=dict)  # file -> its passage function
    seconds: dict[str, float] = field(default_factory=dict)  # item -> recorded seconds
    default_seconds: float = 1.0
    cap: int = CAP


@dataclass
class RuleResult:
    picks: list[Pick] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STEPS, 0))
    # candidate counts, in items: what each step could have taken
    candidates: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STEPS, 0))
    edited_left_out: list[str] = field(default_factory=list)  # functions over the limit
    ranked_not_reached: list[str] = field(default_factory=list)  # files that gave nothing
    warnings: list[str] = field(default_factory=list)

    @property
    def items(self) -> list[str]:
        return [p.item for p in self.picks]


def quota_at(position: int, engines: tuple[str, ...]) -> int:
    """The functions the file at 1-based *position* may give; never 0."""
    head = QUERY_QUOTA_BOTH if len(engines) == 2 else QUERY_QUOTA
    value = head[position - 1] if position <= len(head) else QUERY_QUOTA_TAIL
    return max(1, value)


class _Filler:
    OK, DUP, CAPPED, LIMIT = "ok", "dup", "cap", "limit"

    def __init__(self, cap: int, result: RuleResult) -> None:
        self.cap, self.result = cap, result
        self.seen: set[str] = set()
        self._warned: set[str] = set()

    @property
    def full(self) -> bool:
        return len(self.result.picks) >= self.cap

    def add(self, step: str, reason: str, items: list[str], limit: int | None = None) -> str:
        """Pick the not-yet-picked *items* together, or none: ``DUP`` when none is new,
        ``CAPPED`` when they do not all fit the slots left (said in a warning, once),
        ``LIMIT`` when the step would pass its *limit* of items."""
        new = [i for i in dict.fromkeys(items) if i not in self.seen]
        if not new:
            return self.DUP
        left = self.cap - len(self.result.picks)
        if len(new) > left:
            text = f"cap: skipped {len(new)} item(s) of {step} ({reason}): {left} slot(s) left"
            if text not in self._warned:
                self._warned.add(text)
                self.result.warnings.append(text)
            return self.CAPPED
        if limit is not None and self.result.counts[step] + len(new) > limit:
            return self.LIMIT
        for item in new:
            self.result.picks.append(Pick(item, step, reason))
            self.seen.add(item)
        self.result.counts[step] += len(new)
        return self.OK

    def unpicked(self, items: list[str]) -> bool:
        return not any(i in self.seen for i in items)


def _floor_step(inp: RuleInput, fill: _Filler) -> None:
    for kind, name, items in inp.floors:
        fill.add(STEP_FLOOR, f"floor:{kind}:{name}", items)
        fill.result.candidates[STEP_FLOOR] += len(dict.fromkeys(items))


def _edited_step(inp: RuleInput, fill: _Filler) -> None:
    result = fill.result
    for function in dict.fromkeys(inp.edited):
        items = inp.functions.get(function)
        if not items:
            continue
        rep = testfiles.floor_items(items, None)
        result.candidates[STEP_EDITED] += len(rep)
        if fill.full or not fill.unpicked(items):
            continue
        status = fill.add(STEP_EDITED, f"edited:{file_of(function)}", rep, limit=EDITED_MAX)
        if status == fill.LIMIT:
            result.edited_left_out.append(function)


class _Ranked:
    """The ranked step's state: queues by file, positions, allowances and the carry."""

    def __init__(self, inp: RuleInput, fill: _Filler) -> None:
        self.inp, self.fill = inp, fill
        by_file: dict[str, list[str]] = {}
        for function in inp.functions:
            by_file.setdefault(file_of(function), []).append(function)
        self.files: list[str] = []
        self.queues: dict[str, list[str]] = {}
        for path in dict.fromkeys(inp.ranked_files):  # never an unranked file
            if path in by_file:
                self.files.append(path)
                self.queues[path] = sorted(by_file[path], key=lambda f: self._key(path, f))
        self.rank = {p: n for n, p in enumerate(self.files, start=1)}
        self.next = 0
        self.visited: list[str] = []
        self.allow: dict[str, int] = {}
        self.carry = 0

    def _key(self, path: str, function: str) -> tuple:
        inp = self.inp
        rep = testfiles.floor_items(inp.functions[function], None)
        seconds = sum(inp.seconds.get(i, inp.default_seconds) for i in rep)
        return (function != inp.passage.get(path), seconds, function)

    def label(self, path: str) -> str:
        return str(self.rank[path])

    def _left(self, path: str) -> bool:
        return any(self.fill.unpicked(self.inp.functions[f]) for f in self.queues[path])

    def _spend(self, path: str, allowance: int | None) -> None:
        inp, fill, gave = self.inp, self.fill, 0
        for function in self.queues[path]:
            if fill.full or (allowance is not None and gave >= allowance):
                break
            items = inp.functions[function]
            if not fill.unpicked(items):
                continue
            rep = testfiles.floor_items(items, None)
            if fill.add(STEP_RANKED, f"ranked:{self.label(path)}", rep) == fill.OK:
                gave += 1  # a function that did not fit gave nothing and costs no quota
        if allowance is None:
            return
        left = allowance - gave
        if left > 0 and not self._left(path):
            self.carry += left  # nothing more to give: the rest passes down
            left = 0
        self.allow[path] = left

    def quota_pass(self) -> None:
        while self.next < len(self.files) and not self.fill.full:
            path = self.files[self.next]
            self.next += 1
            if not self._left(path):
                continue  # nothing to give at its first visit: no position, no quota
            self.visited.append(path)
            allowance = quota_at(len(self.visited), self.inp.engines) + self.carry
            self.carry = 0
            self._spend(path, allowance)

    def fill_pass(self) -> None:
        for path in self.files:
            if self.fill.full:
                return
            self._spend(path, None)


def _ranked_step(inp: RuleInput, fill: _Filler) -> None:
    ranked = _Ranked(inp, fill)
    result = fill.result
    for path in ranked.files:
        for function in ranked.queues[path]:
            result.candidates[STEP_RANKED] += len(inp.functions[function])
    ranked.quota_pass()
    if not fill.full:
        ranked.fill_pass()
    gave = {p.reason for p in result.picks if p.step == STEP_RANKED}
    for path in ranked.files:
        if f"ranked:{ranked.label(path)}" not in gave:
            result.ranked_not_reached.append(path)


def pick(inp: RuleInput) -> RuleResult:
    """The picks in order, the item count and candidate count per step, and what was left out."""
    result = RuleResult()
    fill = _Filler(inp.cap, result)
    if inp.run_floors:
        _floor_step(inp, fill)
    _edited_step(inp, fill)
    _ranked_step(inp, fill)
    return result
