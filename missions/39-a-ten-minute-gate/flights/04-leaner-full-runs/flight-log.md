# Flight Log: Leaner Full Runs

**Flight**: [Leaner Full Runs](flight.md)

## Summary

*(written at landing)*

## Leg Progress

*(none yet)*

## Decisions

**Operator, at planning (2026-12-08):**
- **WebKit runs in CI and at release.** The standard gate and the local `gate-full` run
  Chromium only; CI on `main`, the release gate and the mission-end gate run both engines.
- **Contracts: a faster harness load.** One combined document, a fresh context per test, no
  page sharing. Kept after the probe measured about 55 s of wall time per both-engine run.
- **CI: measure, then parallelize.**
- **The full-suite bar is restated to 35 minutes** for the both-engine full gate, after the
  quiet planning reading of 34.8 min.
- **While CI is down, `gate-full` keeps WebKit** if Concourse is not back by landing (DD10).
- **Dependency bumps run both engines** on the standard gate (DD9).

## Flight Director Notes

- **Planning start (2026-12-08).** Branch `flight/04-leaner-full-runs` from `main` at
  `1e6f00c7` (PR #423 merged).
- **Quiet planning reading.** The host was at load 0.09 with no other test process. A full
  pool-on `--parallel 3` run on `main`: `PARALLEL_RESULT rc=0 total=2090s`, lane walls summing
  to 6,122 s, 98% packing, `contracts-controls` 589 s. WebKit-parametrized junit time was
  1,008 s, Chromium-parametrized 760 s. Taken during planning because quiet windows are rare; it
  settled the bar question with a real number.
- **Harness probe.** `load_harness` against one combined document, 40 iterations per engine:
  Chromium 138 to 88 ms, WebKit 231 to 163 ms. The saving was smaller than the question put to
  the operator implied (minutes), so the Flight Director brought the measured figure (about
  55 s) back to the operator, who kept the change. The probe's bar was stated in net seconds
  per run, applying Flight 3's Methodology Observation 1.
- **Flight rename.** The mission's "A rebalanced suite" became "Leaner full runs": a rebalance
  is retired on the 98% packing evidence (Reconnaissance Report).
- **CI access.** The `fly` token for `the-one` expired on 2026-11-04. Logging in is a
  credential step, so it waits for the operator (CLAUDE.md, ATC's exception).
- **Design review, cycle 1 (Architect, Opus): approve with changes.** Three high-severity
  issues, all taken:
  - **DD3:** inlining broke `widget-frame.js` (a literal `'</script>'` at `:439`), and the
    probe's `!!App.ui` check did not catch it. Fixed in the spec with escaping, a `pageerror`
    listener and a sentinel. The Flight Director re-ran the probe on an escaped document:
    same timings, no page errors.
  - **DD5:** the Concourse workers and Vault have been down for 4 days, and `memory.max`
    cannot measure anything. Revival is now an operator prerequisite (Vault re-seeding is a
    secrets step), memory is measured whole-VM, CI starts at `--parallel 2`, and a trial has
    an abort threshold.
  - **The criterion quantity was ambiguous.** It is now stated as the browser
    `PARALLEL_RESULT total` of a quiet `gate-release`, the quantity the operator compared with
    35 min, and the about 3% margin is written into Adaptation Criteria.

  Medium and low issues, all taken:
  - DD4's fix shape is `try/except` and release, on every branch;
  - like-for-like CI comparison (the lanes phase, a clean export, a before reading if none
    exists);
  - the map records Chromium only, and the closing junit is kept durably;
  - the full docs list and the guard tests are named;
  - `test_flow_agents_scale.py:118` is handled;
  - the budget reset is called deliberate;
  - CI is checked before each reading;
  - Legs 3 and 4 are swapped so the readings don't wait on the operator.

  Question 4 (should an engine-harness change run both engines?) became DD9, automated
  through the selector. Question 5 (close 0470 from the planning reading?): no. The criterion
  wants a post-mission reading, and Leg 3 gives one.
- **Design review, cycle 2 (Architect, Opus): approve with changes.** It confirmed every cycle-1
  fix against the code. Two high-severity issues, both taken:
  - **DD1's global `export`** would leak into `make test-unit` and break the `--plan` and
    `--parallel` pins in `tests/test_run_tests_lanes.py`. Now: per-recipe wiring, the test
    helpers strip the variable, and `gate-release` forces both engines with a command-line
    override.
  - **DD9's mark cannot live in the selector's rule loop,** which returns early. Now: a
    separate path-only pass after `_select`, carried in the JSON and a comment line, with
    `ci/tasks/browser.yml` dropped from the set and the crash fallback running both engines.

  Mediums and lows taken: the file set (`setup-webkit-userland.sh`, `conftest.py`,
  dependencies), `agents.md:3189`, the CONTRIBUTING and PR-template wording, the body and
  `<!--` wording in DD3, the always-true Verification line, and Leg 1's gate stated as an
  exception. That was the second and last review cycle.
- **Operator, after cycle 2 (2026-12-08):**
  - **The WebKit gap while CI is down** (the operator chose "WebKit in CI" before CI was found
    to be down): build the split, and if Concourse is not back by landing, `gate-full` keeps
    WebKit (DD10).
  - **Dependency bumps run both engines** on the standard gate (DD9).
- **Status `ready`.**

## Reconnaissance Report

Source items: the Flight 3 debrief's recommendations and action items, the mission's Flight 4
line, and the open squawks it names. Checked against `main` at `1e6f00c7` and the quiet
planning reading.

| Item | Classification | Evidence | Recommendation |
|---|---|---|---|
| Rebalance or split the longest lanes (mission Flight 4 line) | already-satisfied, in effect | Lane walls sum to 6,122 s against 2,041 s if perfectly spread over 3 slots, against 2,090 s actual: 98% packing | Retire; recorded as `[x]` in the flight's Open Questions |
| Rec. 1: cut summed lane time (contracts, layout) | confirmed-live | WebKit 1,008 s junit; `contracts-controls` 589 s quiet | DD1 (engines) and DD3 (harness) |
| Rec. 1: does the pool slow unpooled lanes? | partially-satisfied | Quiet reading: `contracts-controls` 589 s with no outside load, against 582 s loaded | Optional pool-off A/B (DD6) |
| Rec. 2: quiet closing reading and re-budgets (0470, `contracts-controls`) | confirmed-live | `run-tests.sh:71` `chats-list` 480 PROVISIONAL; `:91` `contracts-controls` 540, read 589 | Leg 3 (DD6) |
| Rec. 3: selector durations from a pool-on junit | confirmed-live | `scripts/test_map/__main__.py:189` has `--durations-from`; `make test-map` does not pass it (`Makefile:244`) | DD7 |
| Rec. 4: measure spare RSS before a CI job | confirmed-live | Not measured anywhere | DD5 |
| Rec. 5: squawk 0482 | confirmed-live | `tests/browser/_app_pool.py:123` `take()`: `_claim` then `fill()`, unguarded | DD4 |
| Doc: why the contracts lanes gain nothing from the pool | confirmed-live | agents.md "Warm app pool (M39 F3)" does not say so | Leg 1 docs |
| `baseline-f1.json` survives | already-satisfied | Present in the git common dir `the-one-test-map/` (2026-12-08 03:12) | Prerequisite checked |
| Squawk 0481 (fills stale snapshot) | out of scope | Product-side (DD8, no product change) | Stays open |
