# Leg: merge-pilot

**Status**: completed

**Revert (2026-12-08).** The merges were reverted on the operator's decision ("Revert, keep ledger"); the three test files equal `HEAD`. The ledger and the measurements stay as evidence.
**Flight**: [Less Dead Weight](../flight.md)

## Objective

Prove or disprove the same-file merge lever on three uniform files before any bulk work:
- merge same-file tests that share setup into fewer tests that keep every check
  byte-for-byte;
- measure the boot share of a test's time and the real saving per removed boot;
- report a projection for the whole same-file cut, so the operator can choose to continue
  (Legs 2b to 2d), stop, or move the effort to per-file server reuse.

Many tests are expected to stay `keep`; that is a result, not a failure.

## Context

- **The operator chose "Same-file merges" after Leg 1** (flight log Decisions, 2026-12-08).
  The pivot note is at the top of the flight's Technical Approach.
- **This leg was re-scoped at its design review, from `consolidate-chats`** (flight log).
  - Server boot is a `python -m uvicorn` Popen, imports, the database copy from the template,
    and the `/api/live` poll (`tests/browser/conftest.py:299-309`). The review estimated it
    at about 1.5 to 1.8 s per test.
  - The browser is module-scoped (`conftest.py:394`), so Chromium already launches once per
    file. Context plus handoff costs about 0.1 to 0.3 s (`conftest.py:417-426`).
  - So the saving is about one boot per removed test, and the review put the chats group's
    ceiling at about 100 to 150 s summed, roughly 2% of flow scope. The pilot measures this
    instead of assuming it.
  - The Flight Director's earlier "3.2 s" figure was the mean test time, not the boot time.
- **The pilot files** were chosen because each uses one fixture signature throughout:
  - `tests/browser/test_flow_gleepglorp_fill.py` (`app_with_data_dir`; 39 tests);
  - `tests/browser/test_flow_chat_proposals.py` (`app_with_data_dir`; 15 tests);
  - `tests/browser/test_flow_chat_transcript_library.py` (`app_clean`).
  - Check each file's real signature, lane and smoke ids at the start.
- **Leg 1's outputs** (uncommitted):
  - the shortlist, `/tmp/claude-1000/s/959950925507/scratchpad/leg1/shortlist.json` and
    `.git/the-one-test-map/shortlist-f2.json`;
  - the baseline per-test times, `.git/the-one-test-map/baseline-f1.json`.
  - The per-test store goes stale for merged node ids (the recorder keys by node id, not by
    subtest). Later legs keep using the Leg 1 shortlist and do not re-record.
- **pytest 9.0.3's built-in `subtests`**, as checked by the review in a scratch run:
  - a failing subtest does not stop the test; later blocks run;
  - the parent test fails ("contains N failed subtests"), and the run's rc is non-zero;
  - in junit, the failures are extra `<failure>` elements inside the one `<testcase>`. The
    subtest's name is only in the console line, `SUBFAILED[<msg>]`;
  - per-test seconds cover the whole merged test.

## Rules

1. **Byte-identical bodies.**
   - Each merged original test `test_x(<params>)` is renamed `_check_x(<params>)`, with its
     body unchanged. Its `@pytest.mark.parametrize` and other test-only decorators are removed
     (the pilot merges only non-parametrized tests).
   - One new `test_<group>(<shared fixtures>, subtests)` calls each helper in turn, inside
     `with subtests.test(msg="test_x"):`, rebuilding the per-block state first (rule 3).
   - The new test's docstring lists the original names, each with its old docstring summary.
2. **What may merge.**
   - Tests in the same file that request the same spawn fixture, with the same setup (seam
     flags, provider, agent).
   - Non-parametrized tests only.
   - Never merge:
     - smoke tests;
     - tests marked `xfail` or `skip`;
     - `page.route` or `add_init_script` tests;
     - tests that change provider timing (`delay_ms`);
     - restart tests (`app_restartable`);
     - two-window or two-context tests;
     - any test whose baseline time is over about 8 s.
   - Group size: at most 6 tests or 30 s of baseline time, whichever is smaller.
3. **State reset between blocks.**
   - **Browser:** each block gets a fresh context and page through
     `credentialed_context(browser, base_url)` (`conftest.py:429`), closed after the block.
     That clears localStorage and cookies and drops the WebSocket. The merged test does not
     share one `page` across blocks.
   - **Server state:** a block either uses names no other block in the group uses, or cleans
     up through the API afterwards. Blocks that assert an empty, first-run or "no
     conversations yet" state run first, and only one such block per group.
   - A test that seeds a fixed world (fixed chat or agent names) merges only if every other
     block in its group tolerates that world. Otherwise it is `keep`.
   - Each merge row in the ledger states its isolation argument in one line.
4. **`delete-covered` only for exact duplicates**: assertions read side by side, the same
   inputs. **`delete-uncovered`** is a draft for the operator's checkpoint only.
5. **Pins.** Grep these for every removed node id and update any pin:
   - `tests/`;
   - `scripts/`, including `backtest_cases.json` and the smoke list;
   - `tests/behavior/`;
   - `the_one/agents.md`;
   - `docs/`.

   Past mission artifacts are history; they are not edited.
6. **No product changes** (flight DD10).

## Outputs

- The merged pilot files.
- **`missions/39-a-ten-minute-gate/flights/02-less-dead-weight/ledger.md`** (flight DD3),
  created here. It has one row per original test in the pilot files:
  - the original node id;
  - the decision (`merge`, `delete-covered`, `keep`, or `delete-uncovered` draft);
  - `into`;
  - the baseline seconds;
  - a one-line reason or isolation argument.

  Each file's summary gives the tests before and after, and the summed seconds before and
  after.
- **A scratchpad checker**, `/tmp/claude-1000/s/959950925507/scratchpad/leg2/body_check.py`.
  For each `_check_x` helper, it compares the `ast.dump` of its body with the body of `test_x`
  at `HEAD`, and prints match or mismatch per helper.
- **The pilot report** in the flight log, "### merge-pilot":
  - the boot share, from pytest's per-phase durations before and after;
  - the measured seconds saved per removed boot;
  - the projection to the whole same-file cut (538 units), as summed seconds and as an
    estimated effect on a `--parallel 3` full run;
  - the Flight Director's continue or stop input.

## Acceptance Criteria

1. **Ledger.** Every test in the three pilot files has a row. The per-file summaries add up to
   the totals in the flight log.
2. **Bodies unchanged.** `body_check.py` reports every helper's body identical to the HEAD
   original. Its output goes in the flight log.
3. **Rules hold.**
   - No merged smoke, parametrized, routed, restart or two-window test.
   - No group over the cap.
   - Each block in a merged test opens its own context.
   - Every merge row has an isolation argument.
4. **Boot share measured before the edits.**
   - Run the three files from `HEAD`'s versions, via their lanes with `-k`/file filters or a
     `--select` file of the three paths (`scripts/run-tests.sh --help` gives the format: one
     repo-relative path per line). Pass pytest `--durations=0 --durations-min=0`.
   - Record the setup, call and teardown sums per file.
   - Then edit, and run the same way after.
5. **The merged tests pass.** All three files pass through `run-tests.sh` with
   `THE_ONE_TEST_NETNS=1`. A known flake is re-run alone and recorded by subtest name.
6. **Falsified.**
   - In two merged tests from different files, each with at least two blocks after the
     edited one, break one block's assertion by editing, and run.
   - Confirm from the console `SUBFAILED[test_x]` line that the named block failed, and that
     the later blocks ran.
   - Restore by editing, and report yes or no for each.
7. **Pilot report.**
   - Report per file: the tests before and after, the summed junit seconds before and after,
     and the setup seconds before and after.
   - Report the saving per removed test, and the projection.
   - The before figures come from criterion 4's own run on this host, at the load recorded,
     not from the baseline file. The baseline-file figures are shown beside them.
8. **Guards.**
   - `THE_ONE_TEST_NETNS=1 make test-unit` passes (smoke, nav, lanes and module-size guards
     included). Run it after the browser runs, never at the same time.
   - ruff check and format are clean.
   - `python -m scripts.test_map backtest` has no replay (a) miss and no "test gone" case.

## Implementation Guidance

1. Read the three files, and confirm each one's fixture signature, lane and smoke ids. If a
   file turns out mixed, take its largest uniform group, and say so.
2. Run the before-measurement (criterion 4), after checking the host is quiet (`uptime`,
   `ps`).
3. Write the ledger rows for each file, then merge with the edit tool, then run
   `body_check.py`.
4. Run the after-measurement and the falsifications. Then run the unit tier, then the
   backtest.
5. Write the pilot report. Land, and signal `[LAND:leg]`. Do not start any other file.

## Edge Cases

- **A helper's parameter that was a fixture only the original requested:** the merged test
  requests the union of fixtures, and passes each helper its own.
- **A test that uses the `page` fixture:** its helper takes a `page` argument, and the merged
  test passes the fresh page for that block.
- **A cascade after a timeout:** the fresh context per block limits it. If it still happens,
  record it.

## Citation Audit

From the Leg 2a design review (2026-12-08), checked against the tree:
- `conftest.py:299-309` (spawn), `:394` (module-scoped browser), `:417-426` (handoff),
  `:429` (`credentialed_context`);
- `test_flow_chats_list_mark_read.py:25-32` (a fixed seeded world);
- the subtests behavior, from the reviewer's scratch run on pytest 9.0.3;
- `the_one/agents.md` cites tests by name (around :1863, :3319, :3537, :3574).
