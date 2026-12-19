"""The types the cap stage's modules share (M40 F3, F4; ``cap`` and ``cap_rule`` both read them).

Definitions only, no logic beyond a property: ``Params`` (the ranking rule's four parameters),
``Pick``, ``Capped`` (the stage's result), ``Inputs`` (everything ``rank`` needs), ``CapError``,
and the constants their defaults and the two rules' step lists need. ``cap`` re-exports every name
here, so ``cap.Inputs``, ``cap.Pick`` and the rest are the public spelling; ``cap_rule`` reads the
types from here so it can be imported by ``cap`` at module level.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from scripts.test_history import picker

CAP = 100  # the most items a gate runs; raising it is an operator decision
BOTH_ENGINES = ("chromium", "webkit")

# The steps, in order, and the reason prefixes (DD12's --explain contract).
STEP_FLOOR, STEP_CHANGE, STEP_INFILE, STEP_QUERY, STEP_SCORE = (
    "floor",
    "change",
    "in-file",
    "query",
    "score",
)
STEP_EDITED = "edited"
STEPS = (STEP_FLOOR, STEP_EDITED, STEP_CHANGE, STEP_INFILE, STEP_QUERY, STEP_SCORE)
LEGACY_STEPS = (STEP_FLOOR, STEP_CHANGE, STEP_INFILE, STEP_QUERY, STEP_SCORE)


@dataclass(frozen=True)
class Params:
    """The four parameters of the ranking rule (``cap_rule``; M40 F4 DD6)."""

    broad_line: int  # store items: a unit run by at most this many is narrow
    change_per_file: int  # step-2 picks per test file in each pass
    edited_max: int  # items the edited step may take
    query_reserve: int  # items 3b is guaranteed


class CapError(RuntimeError):
    """The cap stage cannot run (the catalog sync's collect failed): the CLI exits non-zero and
    the gate falls back to the floor (DD12)."""


@dataclass
class Pick:
    item: str
    step: str
    reason: str


@dataclass
class Capped:
    picks: list[Pick] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)  # step -> items
    engines: list[str] = field(default_factory=list)
    query: str = ""
    warnings: list[str] = field(default_factory=list)
    children: list[list[str]] = field(default_factory=list)  # three groups of item ids
    child_seconds: list[float] = field(default_factory=list)
    seconds: float = 0.0  # the stage's own time
    cap: int = CAP
    full: bool = False
    full_reason: str = ""
    full_kind: str | None = None  # the selection's FULL cause (select.FULL_KINDS); None if not FULL
    ranked: Any = None  # the rule's ``cap_rule.Ranked`` (the explain and the survey read it)
    # The picker's report (``picker.picker_info``: the same keys whether or not it ranked)
    picker: dict = field(default_factory=lambda: picker.none("no query").info())
    # Diagnostics the replay reads (no copied logic): step 2's whole order, then the resolver's.
    step2: list[tuple[str, str, int]] = field(default_factory=list)  # item, "f"|"F", hits
    step2_functions: int = 0
    step2_files: int = 0
    fallback_lines: int = 0
    fallback_paths: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)

    @property
    def items(self) -> list[str]:
        return [p.item for p in self.picks]


@dataclass
class Inputs:
    """Everything ``rank`` needs, already resolved to catalog items under the gate engines."""

    functions: dict[str, list[str]]  # function id -> its candidate items
    engines: tuple[str, ...] = BOTH_ENGINES
    scores: dict[str, int] = field(default_factory=dict)
    churn: dict[str, int] = field(default_factory=dict)
    catch_items: dict[str, list[str]] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    default_seconds: float = 1.0
    floors: list[tuple[str, str, list[str]]] = field(default_factory=list)  # kind, name, items
    function_hits: dict[str, int] = field(default_factory=dict)
    file_hits: dict[str, int] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)  # the selector's picked files, in order
    edited: list[str] = field(default_factory=list)  # functions a changed test file edits
    run_floors: bool = False
    by_score: bool = False  # FULL
    cap: int = CAP
    # The picker's ranking (sortie 31): browser test file -> 1-based rank over the files that
    # survived its filter, and file -> the function whose span holds the file's passage. Empty
    # means no ranking (``cap_rule`` then ranks exactly as it did with no query).
    file_rank: dict[str, int] = field(default_factory=dict)
    passage_function: dict[str, str] = field(default_factory=dict)
    # The new rule's inputs (``cap_rule``; the old path reads none of them):
    breadths: dict[str, list[int]] = field(default_factory=dict)  # item -> unit breadths
    reached: dict[str, int] = field(default_factory=dict)  # function id -> least breadth
    area_functions: dict[str, set[str]] = field(default_factory=dict)  # area name -> floor ids
    area_names: tuple[str, ...] = ()  # the fixed ``AREAS``, in order
    all_areas: str = ""  # "" or why every area runs: full, error, no-base, unmeasured
    # The resolver's diagnostics, for the survey:
    units: list[tuple[str, str, int]] = field(default_factory=list)  # (label, level, n items)
    hits_error: str | None = None

    @property
    def triggered(self) -> bool:
        """The one trigger (A0): floors run, a measured hit, picked files or FULL. A change that
        triggers nothing picks nothing, a query alone included."""
        return bool(
            self.run_floors or self.function_hits or self.file_hits or self.files or self.by_score
        )
