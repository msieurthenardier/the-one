"""The query slots and the in-file step under a doodlebug ranking (sortie 31 DD2, Rule B).

New code, reached only when ``Inputs.file_rank`` is set: ``cap_rule.rank`` calls the legacy
``cap._infile_picks`` (no query step) otherwise. Files are visited in
doodlebug's rank order (a file it did not rank sorts after every ranked file, ties by path).
Each file gets a *quota* of functions that shrinks with its position (``cap.QUERY_QUOTA``: 8, 6,
4, 3, 2, 2, then ``cap.QUERY_QUOTA_TAIL`` for every later file; halved and rounded up under both
engines, where a function costs two items: ``cap.QUERY_QUOTA_BOTH``). The sequences and the tail
are read from ``cap`` at call time.

One ``Ledger`` survives both query passes (the reserve's, then the give-back's):

- a file gets its position at its **first visit**, and only if it then has an unpicked function;
  a file empty at its first visit takes no position and no quota;
- a file that gives fewer functions than its allowance because it has no more to give passes the
  rest to the next file visited for the first time (the carry), and on down;
- a function that does not fit the items left is skipped and uses no quota (an allowance a file
  could not spend for that reason stays with it);
- pass 1 ends when the reserve's item limit is reached or the files run out; pass 2 does not
  renumber: it first spends the unspent allowance of the files already visited (in rank order),
  then goes on to files not visited yet, up to ``cap.QUERY_MAX_ITEMS``.

Inside a file the order is: functions with function-level evidence, then those with file-level
evidence only (each by the smallest index of the function's items in ``step2_order``'s list),
then the passage function, then the no-query order (``cap._fkey``). The reason is
``query:<file rank>/<hit|passage|order>``; an unranked file's rank prints as ``-``.
"""

from __future__ import annotations

from scripts.test_history import cap, classify
from scripts.test_map import testfiles

INF = float("inf")
HIT, PASSAGE, ORDER = "hit", "passage", "order"


def quota_head(engines: tuple[str, ...]) -> tuple[int, ...]:
    """The shrinking part of the sequence under *engines* (read from ``cap`` now)."""
    return tuple(cap.QUERY_QUOTA_BOTH if len(engines) == 2 else cap.QUERY_QUOTA)


def quota_at(position: int, engines: tuple[str, ...]) -> int:
    """The functions the file at 1-based *position* may give; never 0."""
    head = quota_head(engines)
    value = head[position - 1] if position <= len(head) else cap.QUERY_QUOTA_TAIL
    return max(1, value)


def quota_list(engines: tuple[str, ...]) -> list[int]:
    """The sequence including one tail entry, for ``--json``."""
    head = list(quota_head(engines))
    return [*head, max(1, cap.QUERY_QUOTA_TAIL)]


def quota_text(engines: tuple[str, ...]) -> str:
    """``8,6,4,3,2,2,1…`` (the sequence in use; the last number repeats)."""
    return ",".join(str(n) for n in quota_list(engines)) + "\u2026"


def rank_of(inp: cap.Inputs, path: str) -> float:
    return inp.file_rank.get(path, INF)


def label(inp: cap.Inputs, path: str) -> str:
    return str(inp.file_rank[path]) if path in inp.file_rank else "-"


def file_order(inp: cap.Inputs, paths: set[str] | list[str]) -> list[str]:
    """*paths* in doodlebug's rank order, unranked last, ties by path."""
    return sorted(paths, key=lambda p: (rank_of(inp, p), p))


class Ledger:
    """The state both query passes share (see the module docstring)."""

    def __init__(self, inp: cap.Inputs, order: list) -> None:
        self.inp = inp
        self.files = file_order(inp, {classify.file_of(f) for f in inp.functions})
        self.next = 0  # the next file not visited yet
        self.visited: list[str] = []  # files with a position, in position order
        self.allow: dict[str, int] = {}  # file -> its unspent allowance
        self.carry = 0
        self._queues: dict[str, list[tuple[str, str]]] = {}
        self._first_f: dict[str, int] = {}  # function -> smallest step-2 index, function level
        self._first_file: dict[str, int] = {}  # the same, file-level-only evidence
        owner = {i: f for f, items in inp.functions.items() for i in items}
        for k, s in enumerate(order):
            function = owner.get(s.item)
            if function is not None:
                target = self._first_f if s.level == "f" else self._first_file
                target.setdefault(function, k)

    def _queue(self, path: str) -> list[tuple[str, str]]:
        """The file's functions in this rule's order, each with its reason tail."""
        if path not in self._queues:
            inp = self.inp
            passage = inp.passage_function.get(path)
            rows = []
            for function in inp.functions:
                if classify.file_of(function) != path:
                    continue
                tie = cap._fkey(inp, function)
                if function in self._first_f:
                    key, why = (0, self._first_f[function]), HIT
                elif function in self._first_file:
                    key, why = (1, self._first_file[function]), HIT
                elif function == passage:
                    key, why = (2, 0), PASSAGE
                else:
                    key, why = (3, 0), ORDER
                rows.append(((*key, tie), function, why))
            rows.sort(key=lambda r: r[0])
            self._queues[path] = [(function, why) for _k, function, why in rows]
        return self._queues[path]

    def _left(self, fill: cap._Filler, path: str) -> bool:
        return any(cap._unpicked(self.inp, fill, f) for f, _w in self._queue(path))

    def _stop(self, fill: cap._Filler, limit: int) -> bool:
        return fill.full or fill.counts[cap.STEP_QUERY] >= limit

    def _spend(self, fill: cap._Filler, path: str, allowance: int, limit: int) -> None:
        inp, gave = self.inp, 0
        for function, why in self._queue(path):
            if gave >= allowance or self._stop(fill, limit):
                break
            if not cap._unpicked(inp, fill, function):
                continue
            items = testfiles.floor_items(inp.functions[function], None)
            if fill.add(cap.STEP_QUERY, f"{cap.QUERY}{label(inp, path)}/{why}", items, limit=limit):
                gave += 1  # a function that did not fit gave nothing and costs no quota
        left = allowance - gave
        if left > 0 and not self._left(fill, path):
            self.carry += left  # nothing more to give: the rest passes down
            left = 0
        self.allow[path] = left

    def run(self, fill: cap._Filler, limit: int) -> None:
        """One pass, up to *limit* items in the query step."""
        for path in list(self.visited):
            if self._stop(fill, limit):
                return
            if self.allow.get(path, 0) > 0:
                self._spend(fill, path, self.allow[path], limit)
        while self.next < len(self.files) and not self._stop(fill, limit):
            path = self.files[self.next]
            self.next += 1
            if not self._left(fill, path):
                continue  # nothing to give at its first visit: no position, no quota
            self.visited.append(path)
            allowance = quota_at(len(self.visited), self.inp.engines) + self.carry
            self.carry = 0
            self._spend(fill, path, allowance, limit)


def infile_picks(inp: cap.Inputs, fill: cap._Filler) -> None:
    """3a under a ranking: the edited functions first (as the legacy step), then the picked
    files' other functions, files in rank order (unranked last), functions in the no-query
    order, ``cap.INFILE_PER_FILE`` a file a pass; reason ``in-file:<file rank>``."""
    for function in inp.edited:
        if function in inp.functions and cap._unpicked(inp, fill, function) and not fill.full:
            items = testfiles.floor_items(inp.functions[function], None)
            fill.add(cap.STEP_INFILE, f"{cap.IN_FILE}edited", items)
    picked_files = set(inp.files)
    queues: dict[str, list[str]] = {}
    for function in inp.functions:
        path = classify.file_of(function)
        if path in picked_files and cap._unpicked(inp, fill, function):
            queues.setdefault(path, []).append(function)
    for queue in queues.values():
        queue.sort(key=lambda f: cap._fkey(inp, f))
    order = file_order(inp, set(queues))
    while any(queues.values()) and not fill.full:
        for path in order:
            batch = queues[path][: cap.INFILE_PER_FILE]
            queues[path] = queues[path][cap.INFILE_PER_FILE :]
            for function in batch:
                if cap._unpicked(inp, fill, function) and not fill.full:
                    items = testfiles.floor_items(inp.functions[function], None)
                    fill.add(cap.STEP_INFILE, f"{cap.IN_FILE}{label(inp, path)}", items)
