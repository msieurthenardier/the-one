# Leg: groundwork

**Status**: completed
**Flight**: [Cheaper Startup](../flight.md)

## Objective

Clear the way for the warm pool:
- give squawk 0467's `_view` a bounded wait, record the race's likely cause, and complete the
  squawk;
- retire Flight 2's redundancy shortlister, keeping the per-test recorder and the baseline;
- write Flight 2's measured facts and this flight's probe into `the_one/agents.md`.

## Context

- Flight DD3 (0467), DD4 (the shortlister's retirement, with the full removal list from the
  design review), DD6 (the facts) and DD7 (no product changes).
- **0467:** the design review found the squawk's "read before the fill exists" does not match
  the code.
  - The test seeds the fill with a committed sync `sqlite3` insert (`browser/seeders.py`
    around :812-850) before `_view` runs (`test_flow_gleepglorp_fill_provider.py` around
    :231-238).
  - The GET goes through the server's shared aiosqlite connection in WAL mode
    (`the_one/db/connection.py` around :57). A stale snapshot inside an open transaction on
    that connection is a plausible cause.
- **The facts to record** (Flight 2 debrief, and this flight's log):
  - boot is 1.46 s a test (1.28 s to ready plus 0.18 s of teardown), a 62% boot share, paid
    by about 2,100 flow tests;
  - importing the app is 1.25 to 1.43 s (`mcp` about 0.48 s), so startup is mostly import;
  - line and function coverage cannot discriminate UI tests (2,041 of 2,125 units were
    candidates);
  - merging was measured at 1.37 s per removed test, 2 to 3% of a full run, and dropped;
  - a per-block reset (a fresh `credentialed_context` plus API cleanup) costs about 0.1 s;
  - pytest 9 subtests double-count in junit: `<testcase time>` adds the subtest durations,
    and subtest names appear only in the console `SUBFAILED[...]` line;
  - the pool probe: a spare is ready in a median 1.505 s under 3 lanes; the wait at take is
    0.425 s at depth 1 and 0 at depth 2; the overlap slows a running test by about 65 ms
    (13.9%); the operator chose depth 2.

## Inputs

- `tests/browser/test_flow_gleepglorp_fill.py` `_fills` (:530-537) and `_view` (:540-541):
  `return _fills(w)[fid]`.
- `squawks/0467-gleepglorp-fill-view-helper-reads-before-fill-exists.md` (status open).
- The shortlister's references:
  - `scripts/test_map/redundancy.py`;
  - `tests/test_test_map_redundancy.py`;
  - `scripts/test_map/__main__.py` `cmd_redundancy` (:74-90), and the `redundancy` parser
    (:229-236);
  - `scripts/test_map/store.py` `SHORTLIST_NAME` (:48) and `shortlist_path` (:59-60);
  - CLAUDE.md:63 (the `make test-map-per-test` comment names the redundancy shortlist);
  - `the_one/agents.md` :3732 (the heading), :3739 (the store line mentions the
    shortlister), :3740 (the shortlister), :3741 ("The shortlister's seconds come from
    it").

## Outputs

- **`_view`** polls `_fills(w)` until `fid` is present, for at most about 5 s at a short
  interval. On timeout it raises an `AssertionError` that names the fill id, the session and
  the ids it did see. `_fills` is unchanged.
- **Squawk 0467:**
  - the evidence section gains the design review's finding and the suspected cause, with
    citations;
  - the corrective action is the bounded wait;
  - verification is the two lanes' runs;
  - status `completed`, with the sign-off filled in at the flight's commit;
  - if reading the code makes a product-side cause likely (the server's shared connection
    serving a stale snapshot), log a new `routine` defect squawk for the product, with the
    evidence. This flight makes no product change.
- **The shortlister removed**, every reference listed above included.
  - Anything that still needs a store path, such as the per-test store, keeps its own name.
  - Grep `scripts/`, `tests/`, `Makefile`, CLAUDE.md, `the_one/agents.md` and `docs/` for
    `redundancy`, `shortlist` and `SHORTLIST` afterwards. Only historical mission and squawk
    artifacts may still mention them.
- **`the_one/agents.md`:**
  - the "Per-test usage" section is re-titled without the shortlist, and its lines no longer
    describe the shortlister;
  - a short "Measured startup and redundancy facts (M39 F2, F3)" subsection holds the facts
    in Context.
- **The flight log:** "### groundwork" under Leg Progress.

## Acceptance Criteria

1. **`_view` waits.** A unit-level check is not possible without a browser, so the wait is
   verified by these lane runs, plus reading the code:
   - `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane gleepglorp-fill`
     passes;
   - `--lane gleepglorp-kinds` passes too (run one after the other, not at once with
     anything else);
   - the timeout message names the fill id and the ids seen.
2. **Squawk 0467** is `completed`, with evidence, the suspected cause, the corrective action
   and verification. Any product squawk logged has the next id and `open` status.
3. **The shortlister is gone.**
   - The grep above finds no live reference.
   - `python -m scripts.test_map --help` has no `redundancy` subcommand.
   - `make help` and `make test-map-per-test` still work: `make -n test-map-per-test` shows
     the recorder command.
4. **The kept tooling still works.**
   - `tests/test_test_map_per_test.py`, `tests/test_test_map.py` and
     `tests/test_test_map_backtest.py` pass.
   - `python -m scripts.test_map show` and `python -m scripts.test_map backtest` run, and the
     backtest has no replay (a) miss.
5. **The docs.** `the_one/agents.md` has the facts subsection with every item in Context, and
   no shortlister text. CLAUDE.md:63 describes `make test-map-per-test` without the
   shortlist.
6. **No regressions.**
   - `THE_ONE_TEST_NETNS=1 make test-unit` passes. Expect 15 skips; the count drops by the
     shortlister's 24 tests.
   - ruff check and format are clean.
   - `tests/test_python_module_size.py` passes.

## Verification Steps

- Criterion 1: the lane outputs.
- Criteria 2 and 5: the files.
- Criteria 3, 4 and 6: command outputs.

## Implementation Guidance

1. Retire the shortlister first, then run its neighbours' unit tests (criterion 4).
2. Write the `_view` wait. Read the server's fills route and the connection code to judge the
   cause, then update the squawk.
3. Write the agents.md facts and the CLAUDE.md line.
4. Check the host is quiet (`uptime`, `ps`). Run the two lanes one after the other, then
   `make test-unit`, never at the same time.

## Gate (the Flight Director's decision, flight Technical Approach)

- Deleting `scripts/test_map/redundancy.py` is a harness path, so `make gate` would pick
  FULL.
- This leg closes on criterion 1's two lanes plus the unit tier. Leg 2's full pool-on run
  gates both legs, because the flight commits once.

## Citation Audit

Checked at design (2026-12-08) against `38ae93a3`:
- `_fills` :530-537 and `_view` :540-541 in `test_flow_gleepglorp_fill.py`;
- `__main__.py` :74-90 and :229-236;
- `store.py` :48 and :59-60;
- CLAUDE.md:63;
- agents.md :3732 and :3739-3741.

The seeders and connection line numbers are approximate, from the design review; the
Developer re-checks them when writing the squawk evidence.
