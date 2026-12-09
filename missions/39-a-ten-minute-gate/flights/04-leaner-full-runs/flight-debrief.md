# Flight Debrief: Leaner Full Runs

**Date**: 2026-12-08
**Flight**: [Leaner Full Runs](flight.md)
**Status**: landed
**Duration**: 2026-12-08 (planning after PR #423 merged; landed with commit `bf75fff7`,
squash-merged as `0dac6795` in PR #424 the same day)
**Legs Completed**: 2 of 4 (Leg 3 aborted by the operator; Leg 4 not flown)
**Plugin version**: mission-control 1.2.5

## Outcome Assessment

### Objectives Achieved

The flight delivered its two code legs. Its measurement and CI work did not happen.

- **Engine tiers (Leg 1).**
  - `THE_ONE_TEST_ENGINES` (a comma list; unset means both) is parsed strictly by
    `engines_from_env` in Python and by `parse_engines` in `run-tests.sh`. A nine-row parity
    test holds the two parsers together.
  - The Makefile sets `?= chromium` per recipe and never exports it, so the unit tier cannot
    see it. `make gate-release` overrides it with both engines.
  - The selector has a path-only engine pass after `_select`. It asks for both engines when
    the engine harness or a dependency changes, and fails safe to both on any error.
    `standard_gate.sh`'s crash fallback also runs both.
  - `--plan` and `PARALLEL_RESULT` print `engines=`. CI exports both engines explicitly.
- **Squawk 0482 is completed** (Leg 1): if the refill in `Pool.take` raises, the server just
  taken from the pool is released and the error re-raised. Three tests cover it, and each
  was falsified.
- **The combined harness (Leg 2).**
  - `tests/browser/_harness_doc.py` builds one escaped document per theme, cached on the
    mtimes of `index.html` and every asset.
  - `load_harness` does one `set_content`, or one `goto` on the widget sink's new `/harness`
    route.
  - The probe measured harness loads at 85 ms, down from 140, in Chromium, and 159 ms, down
    from 229, in WebKit.
- **DD10 at landing.** `make gate-full` runs both engines until CI's browser job runs again.
  `make gate` and a bare `make test-browser` stay Chromium-only.
- **Correctness:**
  - `make gate-release` passed on the second run: unit 13,268 passed, 15 skipped; browser
    `rc=0 total=2990s lanes=26 engines=chromium,webkit failed=-`, with 0 pool fallbacks and
    0 kills.
  - The Chromium-only contracts lanes and `layout` showed no WebKit ids.
- **Not done:**
  - **Leg 3 (`closing-readings`)** was aborted by the operator before any run, for **host
    time**: another project kept the host loaded.
  - **Leg 4 (`ci-parallel`)** was not flown. Concourse's workers, docker proxy and Vault have
    been down since about 4 December, and the `fly` token expired on 2026-11-04.

### Mission Criteria Advanced

| Criterion | Status after Flight 4 |
|---|---|
| **The full suite is faster** (both engines, quiet, at most 35 min, measured on `PARALLEL_RESULT total` of `make gate-release`) | **Not shown.** No quiet reading of this flight's code exists. The latest quiet number is the planning reading on `main` before Legs 1 and 2: 2,090 s, just under the 2,100 s bar. The harness saving (about 55 s, projected) is unmeasured in a full run. |
| CI's browser run measurably shorter | **Not done.** Leg 4 was not flown. |
| Local full and standard gates faster | **Partly, standard gate only.** The standard gate and `make test-browser` drop WebKit's 1,481 tests (about 1,008 s of summed lane time, projected about 29 min). Under DD10, `make gate-full` keeps both engines while CI is down, so the local full gate gains only the harness saving. |
| No behavior loses its only check | **Held.** WebKit still runs in `gate-release` (both runs this flight), and in `gate-full` while CI is down. |
| Lane budgets reset (squawk 0470) | **Not done**, because Leg 3 was aborted. `contracts-controls` stays over its 540 s budget, and squawk 0470 stays open. |

## What Went Well

- **The design reviews caught real defects before any code was written.**
  - Architect cycle 1 found the `</script` literal in `widget-frame.js` that broke the first
    harness probe, the dead Concourse, and an ambiguous criterion quantity.
  - Architect cycle 2 found that a global Make export would leak into the unit tier's pins,
    and that the selector's rule loop returns early, so the engine mark needed its own pass.
  - Each finding would otherwise have cost a gate run.
- **The per-recipe Make wiring paid off at landing.** DD10 was a one-line override on
  `gate-full`, because DD1 put the engine choice behind a command-line override rather than
  an export.
- **Fail-safe defaults throughout:** an unknown engine name is an error, an unreadable
  selection runs both engines, and a crashed selector runs both. The flight's own diff
  selected both engines, so the first live case was the flight itself.
- **The full both-engine gate did its job.** Gate run 1 failed on 3 WebKit tests in
  `contracts-widget` that no unit test and no Chromium run could see. The fix Developer
  found the real cause by measurement:
  - root-relative `@font-face` URLs resolve against the sink's http origin under `goto`;
  - on `about:blank` they have no base and are never fetched;
  - Chromium fetched nothing either way.

  The fix rewrites the font URLs to `url(data:,)` and leaves the sink's counting untouched.
- **A checkpoint commit after the code legs worked.** Legs 3 and 4 depended on conditions
  outside the flight (a quiet host, and the operator's Concourse revival). Reviewing and
  committing Legs 1 and 2 first meant the abort and the early landing lost no work.
- **Planning-time reconnaissance retired work with evidence.** The quiet planning reading
  showed the lanes already pack at about 98%, so the "rebalance the lanes" item was dropped
  rather than built.

## What Could Be Improved

### Process

- **Two of four legs rested on conditions the crew could not control.**
  - Leg 3 needed a quiet host on a VM shared with another project, which loads it to about
    24-30 for long stretches.
  - Leg 4 needed a Concourse revival that only the operator can do, and that design review
    cycle 1 had already found dead.

  Both were planned as ordinary legs, and the flight's headline criterion depended on them.
  A sturdier shape: the code legs, plus readings written as a conditional tail, with
  criteria stating what landing without them means.
- **Measurement was left to a closing leg.** Every timing claim waited for Leg 3, so its
  abort left the flight with no reading at all. A quiet run taken opportunistically just
  after Leg 2 landed would have been a reading. The quiet planning run on `main` shows that
  such windows do exist.
- **Gate runs on a loaded host cost wall time.** Two `make gate-release` runs took 2,345 s and
  2,990 s against about 2,090 s quiet. Run 1 still found a real defect, so it was not
  wasted. Running the both-engine `contracts-widget` lane before the full gate, as the fix
  Developer later did in about 200 s, would have found it sooner.

### Technical

- **DD3 was undertested at the unit level.** The harness unit tests passed first time. The
  font fetch and the encoding defect showed up only in browser lanes, because unit tests
  cannot see how a document resolves URLs against its origin.
  - Moving a document from `about:blank` to an http origin changes several things at once:
    the base URL, charset defaults and relative-URL resolution.
  - The probe checked only that `App.ui` was present. A network-request parity probe against
    the old loader in both engines would have found the font fetch at planning. The sink
    already counts requests.
- **DD10 is a temporary rule spread across about seven files:** the Makefile, CLAUDE.md,
  README, CONTRIBUTING, `the_one/agents.md` and the crew file. With CI down, nothing will
  prompt its removal. No test pins `gate-full`'s engines, and until DD10 is dropped
  `gate-full` and `gate-release` run the same browser engines.
- **`_harness_doc.py` is in both `HARNESS` and `ENGINE_HARNESS`.** That is fail-safe, but any
  edit to it selects FULL with both engines.
- **`TEST_MAP_DURATIONS` is unused plumbing for now.** No durable Chromium junit exists
  to feed it, because Leg 3 was aborted.
- **Squawk 0483:** a unit-tier test asserts an absolute wall-clock p95 and failed once at load
  23-27. By Flight 1's lesson, a unit-tier flake is a gate defect.

### Documentation

- `_harness_doc.py`'s module docstring now gives the real font cause; the review fix pass
  corrected it. `the_one/agents.md` does not yet say that a harness served from an http
  origin must neutralize root-relative URLs. Add it next to the combined-document entry.
- Leg 2's spec text (scripts at the start of `<body>`) is unchanged, as legs are immutable.
  The deviation and the corrected font cause are in the flight log.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| Scripts in `<head>`, not `<body>`; `<meta charset>` and a charset on the sink's Content-Type | Matches the old `add_script_tag` placement; the encoding defect. Placement was first blamed for the font fetch, wrongly. | No: specific to this harness |
| Font URLs rewritten to `url(data:,)` (gate fix 1) | Root-relative URLs resolve to the sink's origin under `goto` | Yes: any test document served from an http origin |
| `_harness_doc.py` also in `HARNESS` | A change to it should run every lane | No |
| The widget sink files added to `ENGINE_HARNESS` (review fix pass) | The WebKit escape battery depends on the sink | Yes: a harness file the WebKit tests rely on belongs in the engine set |
| Checkpoint review and commit after Legs 1 and 2 | Later legs gated on outside conditions | Yes, as a documented option |
| The Flight Director ran the full gates; Developers ran unit and quick lanes | A loaded host, and agents cannot wait for quiet without polling | Yes, when the host is shared |
| Leg 3 aborted before any run (operator) | Host time | n/a |
| Leg 4 not flown; DD10 applied at landing | Concourse down | n/a: DD10 was pre-planned |

## Key Learnings

1. **A loader that changes a document's origin changes its URL semantics.** Under
   `about:blank`, root-relative URLs go nowhere. Under an http origin they hit the server.
   WebKit fetches a font at first text layout and Chromium does not, so only a both-engine
   run saw it. Audit the base URL, the charset and relative URLs whenever a test document
   moves origin.
2. **A full suite of thousands of tests is hostage to a shared host.** Quiet windows on this
   VM are rare. The 35-min reading was possible only because planning happened to catch one,
   and later windows never came. This is the operator's stated reason for the abort, and a
   strong argument for the next mission's 100-test suite: a suite that runs in minutes can be
   measured whenever the host is free.
3. **Engine tiers are the flight's real saving.** About 1,008 s of summed lane time leaves the
   standard gate, against about 55 s from the harness. DD3's cost (a loader rewrite across
   about 220 call sites, one gate failure, one fix pass) was high for its gain. It was an
   operator-accepted trade at planning; the cost was paid, and it stays useful while the
   contract tests exist.
4. **Separating fail-safe passes from the rule loop is a reusable selector pattern.** A mark
   that must hold whatever rule matched belongs in its own pass over the change list, not
   inside a loop that returns early.

## Test Metrics

**Source: the flight's gates, reused under "Operator-deferred timing"**
(`.flightops/agent-crews/flight-debrief.md`). The operator aborted the quiet readings, so no
fresh run was made. Every timing below is reference only: the host was loaded by another
project, at load 3 rising to about 30.

| Run | Result | Note |
|---|---|---|
| `make gate-release` run 1 (Legs 1+2, before gate fix 1) | unit passed; browser `rc=1 total=2345s failed=contracts-widget` | 3 WebKit tests: the stray font fetch |
| `make gate-release` run 2 (after gate fix 1) | unit 13,268 passed, 15 skipped (181 s); browser `PARALLEL_RESULT rc=0 total=2990s lanes=26 engines=chromium,webkit failed=-` | 0 pool fallbacks, 0 kills |
| Chromium-only `--lane contracts` | 1,380 passed, 559 s | no `[webkit` ids; load 27 falling to 12.7 |
| Chromium-only `--lane layout` | 100 passed, 332 s | no `[webkit` ids |
| Review fix pass, unit | 13,269 passed, 15 skipped (352 s) | |
| DD10 pass, unit | 13,268 passed, 15 skipped, **1 failed** (457 s) | chat search p95 at load 23-27; passed alone in 12.9 s; squawk 0483 |

**Lane walls, gate run 2 (loaded; not budget readings, squawk 0259):**

| Lane | Wall (s) | Budget (s) |
|---|---|---|
| `contracts-controls` | 709 | 540 |
| `layout` | 606 | 780 |
| `shared` | 446 | 420 |
| `providers` | 441 | 420 |

`contracts-controls`, `shared` and `providers` ran over budget on this loaded host.

**Lane budgets: not measured this flight.**

**Against prior debriefs:**
- **Full browser run, quiet, both engines:**

  | Flight | Total | Load | Note |
  |---|---|---|---|
  | Flight 1 | 2,879 s | | |
  | Flight 3 | 2,074 s | 0.79 | |
  | Flight 4 planning | 2,090 s | 0.09 | `main`, before this flight's code |
  | Flight 4 code | none | | no quiet reading |

  Run 2's 2,990 s says nothing about regression, given load near 30.
- **Unit tier:** Flight 1 13,151; Flight 2 13,211/13,212; Flight 3 13,219; Flight 4
  13,268/13,269. The +49 to +50 are this flight's harness, engine and pool tests. Skips are
  15, as expected under `THE_ONE_TEST_NETNS=1`.
- **Flakes:** one, squawk 0483, a load-sensitive timing assertion. No browser flake in either
  gate run. Run 1's failure was a real defect, fixed.
- **Browser test count:** 5,468 at planning (1,481 of them WebKit-parametrized), unchanged by
  this flight.

## Methodology Observations

1. **Legs gated on external conditions were planned as ordinary legs.** Flight skill, Phase 4
   (Prerequisites verification) and Leg Identification; plugin 1.2.5.
   - What happened: the flight's prerequisites named "the operator revives Concourse before
     Leg 4". Design review cycle 1 had already found Concourse dead. Leg 3 needed a quiet
     window on a shared host. Both were planned as normal legs, and the flight's headline
     criterion depended on them.
   - Expected: the skill could ask, for a prerequisite or condition outside the crew's
     control, whether its status was checked at planning. If it is unmet, the legs that
     depend on it could be planned as a conditional tail, with criteria that say what landing
     without them means.
   - Cost: one leg aborted, one leg not flown, the headline criterion unmet, and a landing
     needing an operator decision.
2. **The skill commits once, after the last autonomous leg.** Agentic-workflow skill, Phase
   2d; plugin 1.2.5.
   - What happened: the Flight Director reviewed and committed after Legs 1 and 2, opened the
     draft PR, and left Legs 3 and 4 open, because they waited on outside conditions. The
     deviation was recorded in the flight log.
   - Expected: the skill could document a checkpoint review and commit for when the remaining
     legs depend on outside conditions.
   - Cost: none; it saved the work when Leg 3 was later aborted. Recorded as a pattern.
3. **A leg whose gate needs a quiet host had no loaded-host criterion.** Agentic-workflow
   skill, Phase 2a (acceptance criteria binary and observable); plugin 1.2.5.
   - What happened: Leg 2's criterion 8 was a full gate. The host never went quiet, so the
     Flight Director ran it loaded, as a correctness check only. That split was improvised in
     the flight log.
   - Expected: when a criterion depends on host conditions, the leg could state its fallback
     (a correctness pass on a loaded host) up front.
   - Cost: small. One Flight Director note, and an extra decision mid-flight.
4. **A probe of a loader replacement checked presence, not behavior.** Flight skill, Phase 4
   ("A DD that rests on an empirical premise should have that premise verified");
   plugin 1.2.5.
   - What happened: the planning probe for DD3 checked that `App.ui` was present. It did not
     compare network requests, or check for errors, against the old loader. The design
     review caught the broken document; the font fetch reached a full gate.
   - Expected: premise guidance could ask, for a replacement, for behavioral parity with
     what it replaces on the observables the tests assert. Here those were the sink's
     request counts. This is the same family as Flight 3's observation 1: a probe's bars
     should be in the decision's own unit.
   - Cost: one failed full gate (2,345 s), one fix pass and a re-run (2,990 s).

## Recommendations

1. **Close Mission 39's open criteria explicitly at the mission debrief.**
   - The full-suite bar has no quiet reading of the landed code. Either take one quiet
     `make gate-release` when the host is free, or record the criterion as unproven, citing
     the planning reading of 2,090 s.
   - Decide whether reviving Concourse is still wanted, given the 100-test plan.
2. **Carry machinery decisions into the 100-test mission's planning.** The new mission
   should, for each piece, decide to keep, simplify or retire it, rather than let it rot:
   - the selector and test map;
   - lane budgets and the 26 lanes;
   - engine tiers;
   - the warm pool;
   - the combined harness.

   It should also set its time target and measure before and after early, not in a closing
   leg.
3. **Make DD10's exit findable.** When CI's browser job runs again, drop the override in
   `gate-full` and the "for now" text in the seven files. A grep for `DD10` finds them.
   Alternatively, merge `gate-full` into `gate-release` if the next mission makes the
   distinction moot.
4. **Fix squawk 0483** before the next mission relies on the unit tier as a gate. It is a
   unit-tier flake under load.
5. **Record the origin rule** in `the_one/agents.md` beside the combined-document entry: a
   test document served from an http origin must neutralize root-relative URLs.

## Action Items

- [ ] Mission debrief: settle the full-suite criterion (a quiet reading, or recorded as
  unproven), CI before and after, and whether to revive Concourse.
- [ ] Mission debrief: list squawks 0470, 0480, 0481 and 0483 for decision. Squawk 0470 may
  be superseded by the 100-test mission.
- [ ] Next mission planning: keep, simplify or retire the selector, map, budgets, engine
  tiers, pool and harness.
- [ ] When CI runs again: drop DD10 (`grep -rn DD10`), then do Leg 4's work (measure CI,
  measure memory, parallelize) if it is still wanted.
- [ ] Add the origin rule for test documents to `the_one/agents.md`: **squawk 0484**
  (servicing, routine, open).
- [ ] After the next quiet reading: re-record the test map with `TEST_MAP_DURATIONS` pointing
  at a durable Chromium junit.
