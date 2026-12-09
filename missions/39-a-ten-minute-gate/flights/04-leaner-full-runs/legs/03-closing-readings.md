# Leg: closing-readings

**Status**: aborted

> **Aborted by the operator (2026-12-08), before any run started** ("abort the readings").
> The host was loaded by another project at the time. No reading was taken, no budget changed,
> and squawk 0470 stays open. The spec below is kept as written.
**Flight**: [Leaner Full Runs](../flight.md)

## Objective

Take Mission 39's closing quiet readings (both engines, and Chromium only), reset every lane
budget from the both-engine reading, complete squawk 0470, and record the full-suite criterion
against the 35-minute bar.

## Context

- Flight DD6 and DD7, and the criterion's measured quantity: the browser half's
  `PARALLEL_RESULT total` in a quiet `make gate-release` (bar 2,100 s), with the unit tier
  reported beside it.
- Legs 1 and 2 are committed (`ae3e4ea4`). Their gates ran on a host loaded by another project
  (load up to 30), so no reading exists yet.
- **The quiet-host rule** (squawk 0259, CLAUDE.md): a reading counts only from a `--parallel 3`
  run started at a 1-minute load below about 1.0 with no other test process, and none appearing
  during the run. Concourse is down (its workers have exited), so no CI build can start; check
  anyway (`docker ps`) in case the operator revived it.
- **The Flight Director runs this leg itself.** It is runs, number-keeping and one table of
  budget edits. Agents cannot wait for a quiet host without polling. The budget-table edit and
  the docs are a small Developer spawn after the readings.

## Inputs

- The flight branch at `86cf88b8` or later, with nothing uncommitted except this leg's edits.
- A quiet host.

## Outputs

- Two quiet readings with logs, and junit copied durably to the git common dir:
  `the-one-test-map/f4-closing-both/` and `the-one-test-map/f4-closing-chromium/` (local,
  uncommitted).
- `scripts/run-tests.sh`: every lane's budget set from the both-engine reading (wall plus about
  25%, rounded up to 30 s), each with a comment naming the reading. The header comment says
  this was a deliberate full reset (DD6).
- `the_one/agents.md`: a budget-history row for the reset; "Gate tiers" names the durable
  Chromium junit as the first `TEST_MAP_DURATIONS` source.
- `squawks/0470-...md`: completed, with the `chats-list` reading.
- The mission doc: the full-suite criterion's reading recorded.
- The flight log: both readings (start and end load, `PARALLEL_RESULT`, every lane wall,
  `[app-pool]` totals), and the comparison with the planning reading (2,090 s).

## Acceptance Criteria

1. [ ] **The both-engine reading:** `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 make
   gate-release`, quiet at start (load below about 1.0, no other test process, no Concourse
   build), with load sampled at the end. Its `PARALLEL_RESULT` shows
   `engines=chromium,webkit` and `rc=0`. If it fails, triage per the gate-flake rule; a real
   failure stops the leg.
2. [ ] **The Chromium-only reading:** `make test-browser` (Chromium by default), run quiet the
   same way, after the first and never alongside it. It shows `engines=chromium` and `rc=0`.
3. [ ] **If the host gets loaded during a run** (another project starts), that run is recorded
   as reference only and repeated when quiet. Each reading names its quiet evidence: start
   load, end load, `ps` at start.
4. [ ] **Budgets:** every lane in `run-tests.sh`'s `BUDGET` table is set from the both-engine
   reading. `tests/test_run_tests_lanes.py` passes (it checks the table's shape).
   `run-tests.sh --help` lists the new budgets.
5. [ ] **Squawk 0470** is completed with the `chats-list` wall and its new budget.
6. [ ] **The criterion** is recorded in the mission doc's success criterion and in the flight
   log: the reading against 2,100 s, with the unit tier's time beside it, and the
   Chromium-only reading against the planning projection (about 1,740 s).
7. [ ] **Optional pool-off A/B** (Flight Director's call, DD6): only if the contracts lanes did
   not fall as projected. Both engines, quiet, `THE_ONE_TEST_APP_POOL=0`.
8. [ ] The junit directories are copied to the two durable directories, and `make test-map
   TEST_MAP_DURATIONS=<durable chromium dir>` is noted as the post-merge step for the mission
   debrief. It is not run here.

## Verification Steps

- Read `PARALLEL_RESULT` and the lane table from each run's log, and `uptime` before and after.
- `.venv/bin/python -m pytest tests/test_run_tests_lanes.py -x --timeout 60 -q` after the
  budget edit, then `ruff`.
- `git diff scripts/run-tests.sh` shows only budget values and comments.

## Implementation Guidance

1. Check quiet: `uptime`, `ps` for pytest, uvicorn, chromium, webkit and docker, and
   `docker ps`.
2. Run criterion 1 in the background with its own `TEST_LANE_DIR` in the scratchpad.
3. When quiet again, run criterion 2 the same way.
4. Copy the junit directories durably.
5. Spawn a Developer (Sonnet) for the budget table, squawk 0470 and the agents.md rows, from
   the recorded walls. It closes on `tests/test_run_tests_lanes.py` plus ruff, because a
   budget-only edit changes no test behavior.
6. Flight log, mission doc, leg status.

## Edge Cases

- **A lane over its old budget** is not a failure; the reset absorbs it.
- **A reading missing the bar:** record it, and divert to the operator (flight Adaptation
  Criteria).
- **The selector and budgets:** `run-tests.sh` is a harness path, so a later `make gate` on
  this branch selects FULL with both engines. That is expected.

## Files Affected

- `scripts/run-tests.sh` (budgets and comments only)
- `the_one/agents.md`
- `squawks/0470-...md`
- `missions/39-a-ten-minute-gate/mission.md`, the flight log, this leg

## Citation Audit

- `scripts/run-tests.sh:66-93` — the `BUDGET` associative array, one row per canonical lane,
  each with a comment — verified at `fd6f0b16`. Leg 1 edited `run-tests.sh` elsewhere, so
  re-check the line numbers before editing.
- `squawks/0470-...md` — status `open`, Verification names a quiet `--parallel 3` reading —
  verified.
