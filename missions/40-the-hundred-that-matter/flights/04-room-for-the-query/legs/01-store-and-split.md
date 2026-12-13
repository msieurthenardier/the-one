# Leg: store-and-split

**Status**: completed
**Flight**: [Room for the query](../flight.md)

## Objective
Split `cap.rank()` into one function per step, with output byte-identical to today on the
re-recorded store. Nothing in this leg changes what any gate, `select`, `--explain`, `--json` or
the replay prints.

## Context
- **Flight DDs:** DD1 (the store, its pin and the frozen snapshot), DD2 (the split and the proof),
  DD9 (the proof's new-side replay is the held-back baseline).
- **Done by the Flight Director, not the Developer:**
  - the old store backed up (`3daba587`, sha256 `cbcf401c…`);
  - `THE_ONE_TEST_NETNS=1 make test-map-per-test` run on a quiet host from the detached worktree
    `.claude/worktrees/f4-store` at `origin/main` (`835178a6`), with its own venv;
  - the ancestor assertion, the store pin and the frozen history snapshot (all in the flight
    log);
  - the old side of the proof, run from that worktree.
- **The Developer never sees the proof's outputs.** The FD runs both sides with a scratch
  driver, compares them by sha256, and returns "identical" or "different" per file. The replay
  output on the new side is DD9's held-back baseline. It stays at an FD-only path until the
  Leg 1b checkpoint approves the values.
- **Why the split comes first:** Flight 3's debrief (Recommendation 4) found `rank()` holds
  every step inline (`cap.py:266-353`). Leg 1b builds a parameterized rule beside it. A
  behaviour-preserving split, proven byte-identical first, keeps the rule change readable and
  any later difference attributable.
- **The step functions stay in `cap.py`.** Tests patch module constants on `cap`
  (`monkeypatch.setattr(cap, "INFILE_PER_FILE", 2)`,
  `tests/test_test_history_cap.py:160` and `:256`). A step moved to another module would read
  that module's constant, and the patch would silently stop applying. `cap.py` is 602 lines and
  stays under 800. Moving code into a new module is Leg 1b's call, made with its own rule code
  in view.

## Inputs
- `scripts/test_history/cap.py` at `835178a6` (602 lines): `_Filler` (181), `step2_items`
  (227), `_sim` (253), `_query_order` (257), `rank` (266-353).
- The consumers of `rank`, `step2_items`, `Pick`, `Inputs` and `Capped`:
  - `scripts/test_history/replay.py` and `replay_render.py`, through `cap.`;
  - `scripts/test_history/cap_render.py` (`from scripts.test_history.cap import CHILDREN,
    STEPS, Capped`);
  - `tests/test_test_history_cap.py`, `tests/test_test_history_replay.py` and
    `tests/test_test_map_select.py`.

## Outputs
- `scripts/test_history/cap.py`:
  - `rank()` becomes a short driver that builds one `_Filler` and calls, in order:
    - `_floor_picks(inp, fill)`;
    - `_change_picks(inp, fill)`;
    - `_infile_picks(inp, fill)`;
    - `_query_picks(inp, fill)`;
    - `_score_picks(inp, fill)`.
  - It then extends `warnings` with `fill.skipped`, and returns `(fill.picks, fill.counts)` as
    today.
  - Each step function holds exactly the code of its step today, including its guard (`if
    inp.run_floors`, `if by_query and inp.triggered`, `if inp.by_score`).
  - Shared helpers (the `unpicked` closure, `score`, `seconds`, `fkey`) become small private
    module functions taking `inp` and `fill` where needed.
  - The module docstring's step list names the functions.
- No other source file changes. No test file changes.
- Flight log: the Developer's entry.

## Acceptance Criteria
- [ ] `rank(inp, warnings)` keeps its signature and return type. Its body is a driver over the
      five named step functions, called in step order, sharing one `_Filler`.
- [ ] Each step function's picks, reasons and `counts` are those of today's inline code for
      every input. The order of `fill.add` calls is unchanged, so `_Filler.skipped` warnings
      keep their order.
- [ ] `step2_items`, `_Filler`, `Pick`, `Inputs`, `Capped`, `run`, every constant and every name
      a consumer imports keep their names, signatures and behaviour.
- [ ] `tests/test_test_history_cap.py`, `tests/test_test_history_replay.py` and
      `tests/test_test_map_select.py` pass **unedited** (`git diff --stat -- tests/` is empty).
- [ ] `cap.py` is under 800 lines, and `ruff check` and `ruff format --check` pass on it.
- [ ] `make test-unit` passes (skip count as CLAUDE.md states).
- [ ] The standard gate ran with the query below, and its `capped:` line is in the flight log.
      It will be FULL (`scripts/test_history/**` is HARNESS, DD10).
- [ ] **The FD's byte-identical proof passes:** 87 normalized outputs per side (43 ranges × no
      query and `strip_title` query, plus `replay --json`). The FD records "identical" in the
      flight log. A "different" goes back to the Developer as a list of file names only.

## Verification Steps
- `git diff --stat -- tests/` is empty; `git diff --stat` shows `cap.py` and this flight's
  artifacts only.
- `wc -l scripts/test_history/cap.py`; `.venv/bin/ruff check scripts/test_history/cap.py`;
  `.venv/bin/ruff format --check scripts/test_history/cap.py`.
- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_test_history_cap.py
  tests/test_test_history_replay.py tests/test_test_map_select.py -x --timeout 60` while
  iterating; then `make test-unit`.
- `THE_ONE_TEST_NETNS=1 make gate QUERY='the capped gate ranking split into one function per step (floors, measured hits, in-file picks, query picks, by score); the order, reasons or counts of the capped picks changing'`.
- The FD runs the proof's new side from the main checkout and compares `SHA256SUMS`.

## Implementation Guidance

1. **Read `cap.py:178-353` and the tests that pin it** (`tests/test_test_history_cap.py`,
   especially the `rank` tests at 60-260) before moving anything.

2. **Extract each step verbatim, top to bottom.**
   - `_floor_picks`: the `if inp.run_floors:` block.
   - `_change_picks`: the step-2 loop, with `show_sim`. Keep `step2_items(inp)` as the source,
     and keep the `if fill.full: break` exactly where it is.
   - `_infile_picks`: the edited loop, the queue building, the file order (both the `by_query`
     and the score branch) and the pass loop.
   - `_query_picks`: the 3b block, with its `by_query and inp.triggered` guard.
   - `_score_picks`: the `inp.by_score` block.
   - `by_query = bool(inp.similarity)` is derived from `inp` inside each function that needs
     it, never passed as a flag that could drift.

3. **Keep lazy reads of module constants.** `INFILE_PER_FILE`, `QUERY_PER_FILE` and
   `QUERY_MAX_ITEMS` stay global reads at call time, never default arguments. A default
   argument binds at import, and the tests' `monkeypatch.setattr(cap, "INFILE_PER_FILE", 2)`
   would stop applying.

4. **Shared helpers.** `unpicked(function)` reads `fill.seen` and `inp.functions`. Make it
   `_unpicked(inp, fill, function)`, or keep a closure inside each step that needs it. Either
   way the 3a and 3b checks run against the live `fill.seen` at the moment of each check, as
   today.

5. **Run the three test files after each extraction**, then `make test-unit` once, then the
   gate.

6. **Report the landing, and the FD then runs the proof.** If the FD returns "different" for
   some files, the difference is a bug in the split. Fix it by reading the diff against the
   base (`git diff 835178a6 -- scripts/test_history/cap.py`), never by asking for the outputs.

## Edge Cases
- **`fill.full` inside `_infile_picks`:** the `while any(queues.values()) and not fill.full`
  loop must keep popping batches exactly as today, including a batch popped and partly picked
  when the cap fills.
- **`_query_picks` with an empty `remaining`:** `_query_order` on an empty dict returns
  `([], {})`, as today.
- **`file_rank` in 3a:** it is `{}` with no query and used only under `by_query`. Keep that
  exact pairing.
- **Floors skipped for want of slots** still append to `fill.skipped` in the same order, and
  `warnings` receives them after every step, as today.

## Files Affected
- `scripts/test_history/cap.py`: `rank` split into the five step functions; docstring.
- `missions/40-the-hundred-that-matter/flights/04-room-for-the-query/flight-log.md`: the
  Developer's entry.
- This leg's status.

## Citation Audit
Checked against the working tree at `a2b390f9` (`scripts/` identical to `835178a6`), FD,
2026-12-10:
- `scripts/test_history/cap.py::rank` (266-353): every step inline. Closures `score`,
  `seconds`, `unpicked`, `fkey`; `by_query = bool(inp.similarity)`; 3b guarded by `by_query and
  inp.triggered` - verified.
- `cap.py::_Filler.add` (187): all-or-nothing, and `skipped` is appended when the group does not
  fit - verified.
- `cap.py::step2_items` (227) is called by `rank` and again by `run` (595) for `out.step2` -
  verified.
- `tests/test_test_history_cap.py:160` and `:256`: `monkeypatch.setattr(cap,
  "INFILE_PER_FILE", 2)` - verified.
- `scripts/test_history/cap_render.py:23` imports `CHILDREN, STEPS, Capped` from `cap` -
  verified.
- `scripts/test_history/replay.py:237-288`: the clock fields `load`, `capped_files` and
  `seconds` that the proof normalizes out - verified.
- `scripts/test_history/search.py::strip_title` (224) - verified.
