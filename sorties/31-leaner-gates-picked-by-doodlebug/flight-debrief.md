# Flight Debrief: Leaner gates, picked by doodlebug

**Date**: 2026-12-18
**Flight**: [Leaner gates, picked by doodlebug](flight.md)
**Status**: completed (landed 2026-12-18; debriefed on the branch, PR #444)
**Duration**: 2026-12-17 (charter) – 2026-12-18 (design with two Architect cycles, three legs, flight review, `make gate-release`, landing, debrief)
**Legs Completed**: 3 of 3 (`cap-cleanup-and-baselines`, `doodlebug-picks`, `one-full-gate`). The spec listed two; leg design split the first.
**Plugin version**: mission-control 1.2.6

Sources: the flight log, a Developer interview and an Architect design review (both Sonnet, read-only), one fresh unit-tier run by a Developer, and the Flight Director's own checks of the code. The operator interview was skipped: the log holds every operator ruling.

## Outcome Assessment

### Objectives Achieved
A change now closes on the standard gate alone, doodlebug chooses that gate's query slots, and the full suite has one target that runs only before a release.
- **doodlebug is the gate's ranker.** `scripts/test_history/picker.py` makes one pinned, time-limited `dbug query` call per gate and treats the answer as data. Its file ranking spends the 30 query slots by a quota that shrinks with rank (`cap_quota.py`: 8, 6, 4, 3, 2, 2, then 1) and orders the test-map candidates (`cap_rule.step2_order`). Every fallback prints `picker: none (<reason>)` and the gate still runs.
- **The repo's own test search is gone** (`search.py`, `vectors.py`, their commands and tests).
- **A FULL change closes on the capped set.** The selector's JSON carries a `full_kind`; `scripts/standard_gate.sh` words its last line from it and asks for no second gate. A selector that fails no longer passes.
- **One full-suite target.** `make gate-release`; `make gate-full` is a stub that exits 2.
- **A Developer runs every gate.** The crew file has a "Developer: Run Gate" prompt and a definition of "nothing changed since the gate" (a tree fingerprint).
- **A gate's record says it was a gate** (`gate=standard` or `gate=release`, the cap and the query in the doodlebug record).
- **Squawk 0505 closed** (the unit skip count under the network namespace is 17).

What it buys: this sortie's own changes were all FULL changes (they edit the harness). Each standard gate ran the unit tier (about 195 s), the picker call (about 25 s) and 86 browser tests in both engines (about 55 s). Before this sortie each of those gates would have ended by asking for a full run of about 35 minutes.

### Charter Success Criteria
| Criterion | Result | Note |
|---|---|---|
| **doodlebug picks** (the 30 query slots and the candidate order come from doodlebug; cap stays 100; without doodlebug the gate runs and says which picker it used) | **Met** | Real gates printed `picker: doodlebug 0.2.0 (fused), 260 files ranked, 0 without vectors`; with `DBUG` pointed at nothing the gate exited 0 with `picker: none (dbug not found)`. The cap is unchanged. The candidate order is doodlebug's as DD3 designed it: the first key in the broad tier, a tie-break in the narrow tier. |
| **One full-suite target** | **Met** | `make gate-full` prints `gate-full is now gate-release (sortie 31)` and exits 2 (a test runs it for real). `CLAUDE.md`, `the_one/agents.md`, `README.md`, `CONTRIBUTING.md` and the crew files say the release gate runs before a release tag only (both interviewers checked). |
| **Flights and sorties close on the standard gate** | **Met** | The gates of leg 2, leg 3 and both fix passes were FULL changes and ended on `ran the capped set in chromium,webkit; the full suite next runs at the release gate`. |
| **A Developer runs every gate** | **Met** | `.flightops/agent-crews/leg-execution.md` "Gate tiers" item 1 and the Run Gate prompt; `CLAUDE.md` "Flight Director role". The Flight Director started no gate or test run in this sortie; the release gate was the new prompt's first use. |

Constraints: all held. The cap is 100, doodlebug was not changed, `the_one/agents.md` is the only file under `the_one/` in the commit, and the gate still prints `capped:` and `left out:` and writes records.

### Was a sortie the right vehicle?
Yes, at its limit. It was one outcome and the operator's rulings formed one conversation. But the spec has twelve design decisions that fall into two groups (the picker: DD1 to DD4, DD6, DD10; retiring the old gates: DD5, DD7 to DD9, DD11), the two legs became three, legs 2 and 3 each took three Developer passes, and the commit is 94 files. Sortie 30 recorded the same shape. See Methodology Observation 1.

## What Went Well
- **The design review corrected the Flight Director's evidence before any code.** Architect cycle 1 found that the charter's motivating claim (doodlebug ranks the missed file first) used a sentence written after the miss was known. With the query the Developer really gave, the file is 12th of 261. The operator's first ruling (deep fill) rested on that claim and was put again and changed to the shrinking quota.
- **Baselines on an untouched tree.** Splitting leg 1 gave "before" numbers (the survey on 43 ranges, the replay, a select-only check) that the later legs could be compared against byte for byte.
- **A stop rule set in advance and then read.** DD3's divert threshold was one displaced pick in ten. The order-only figure was 0 of 384, so nothing was argued after the fact.
- **A narrow seam to an outside tool.** One module, one call, an explicit config and repo, a version floor, an exact schema string, a kill of the whole process group on any failure, and no exception that can reach the gate.
- **`full_kind` as data.** The gate script switches on a value the selector sets and never reads the reason's words. An unknown kind is worded like a harness change, which is the safe default.
- **The flight review found a real flaw in a rule.** The documents Reviewer (Haiku) showed that the "nothing changed" check could not see a second edit to an already-modified file.
- **Developer-run gates worked on first use**, including the 37-minute release gate, with the fingerprint recorded before and after.
- **The tests shrank where the code did.** Three test files went with the deleted search; the net is +104 unit tests.

## What Could Be Improved

### Process
- **A claim by the Flight Director reached the operator unmeasured** (Important). The deep-fill ruling was made on it and withdrawn a day later. An operator choice that rests on "this would have caught X" needs the real query run first.
- **A rule that crew must carry out was reviewed as text** (Important). DD9's evidence passed two Architect cycles and a leg design review. Nobody walked it as a Developer would: gate, a second edit to the same file, commit. It cost a blocking finding, a fix pass and a gate run.
- **Several premises about the repo and about doodlebug's output were wrong when checked** (Important). The first was caught at the design review, the others during the legs:
  - the rule table's "the gate imports none of `scripts/test_history`", which the first draft took as true (the gate imports 23 of its 31 modules);
  - `index.vectors` in DD1 (the real key is `index.without_vectors`);
  - DD12's select-only check, FULL on `main` because committed `.doodlebug/results` records matched no rule;
  - DD12's "leg 1 is a FULL change in both engines" (after the split, leg 1's gate selected no browser test).
- **The legs were too large for one Developer** (Minor). Legs 2 and 3 ran as three passes each with one gate at the end. It worked, but the passes and their signals were made up during the flight.
- **One review for a 94-file diff** (Minor). It ran as two Haiku Reviewers on separate scopes and took all three allowed cycles. Cycle 3 blocked on the form of two flight-log entries.
- **A wait loop again** (Minor). One Developer wrapped its unit run in a wait loop against its prompt. Nothing was left running.

### Technical
- **Nothing yet shows that file-level ranking catches what the gate used to miss** (Important).
  - The replay caught 2 of 10 before and 0 of 10 after. All ten cases are one change with one query, and the replay is not blind and has no bar, so it is one data point.
  - doodlebug ranks files; the two lost cases were chosen by the old search and by in-file picks at function level.
  - The old search was deleted in this flight (the operator's ruling, DD5), so a paired comparison now needs it restored from `8cec1e34`.
  - The Mission 41 leg 3 miss is at the edge of the new rule: its file ranks 12th for the query really given. With the quota 8, 6, 4, 3, 2, 2, then 1, the 30 slots are spent by the 11th file when every file uses its share, so the 12th gets a slot only when an earlier file gives some back.
- **A fallback is silent by design** (Important). If doodlebug changes its schema string, its version output or its speed, the gate prints `picker: none (<reason>)` and passes on the no-query order. On a host that ranked yesterday, nothing marks that as a loss.
- **A harness fault outside the capped set now waits for the release gate** (Important). An edit to `tests/conftest.py`, `pyproject.toml` or `uv.lock` that silently skips or deselects tests closes on at most 100 tests. The gate warns when the collected count falls (`cap.collected_count_warning`), but the warning does not fail the gate, and Concourse has not run since about 4 December.
- **The per-test store is stale**: 2,089 of 2,129 recorded functions. In-file picks lean on it. `make test-map-per-test` takes about an hour and needs the operator's OK.
- **Unit tier time**: 210.8 s on a quiet host, against 176.8 s at sortie 30's debrief (about 470 fewer tests). See Test Metrics.
- **Smaller debt** (Minor):
  - `cap.py`, `cap_rule.py` and `cap_quota.py` import each other. It works because the two smaller modules read `cap` only at call time (a comment in `cap_rule.py` says so). Moving the shared constants and helpers into `cap_types.py` would end it.
  - The legacy rule (`params=None`) lives on only for the survey's "old rule" column.
  - `FULL_KINDS` in `scripts/test_map/select.py` and the `case` arms in `standard_gate.sh` are two copies of one list.
  - `picker.py` uses POSIX-only process-group calls. Fine on this host; unsaid in the docs.
  - Two picker tests about the version call's limit overlap, and the kill test rests on a CPython detail (squawk 0520).
  - `scripts/test_history/**` is now harness, so a tooling edit there is a FULL change. Acceptable because FULL is now cheap.
- **Run records are large**: the commit holds five saved diffs of 585 to 1,453 lines under `.doodlebug/results/changes/`, one per gate run.

### Documentation
- The rule copies agree with each other and with the gate script and the `Makefile` (both interviewers checked).
- `.flightops/agent-crews/leg-execution.md` "Gate tiers" says a FULL change closes on the capped set but not what risk that leaves, nor what to do when the gate prints the collected-count warning. `CLAUDE.md` has the short form ("a ceiling that can miss on a broad change").
- `.flightops/agent-crews/flight-debrief.md` still sends a debrief to a fresh browser run after a loaded gate (squawk 0521).
- `CLAUDE.md` is at its size bar (247 lines, 4,721 words against 4,735).

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| Three legs, not two | Baselines and the mechanical `cap.py` cleanup needed an untouched tree | Yes. Take "before" measurements in a leg of their own. |
| Legs 2 and 3 ran as three Developer passes each, one gate per leg | Their design reviews said one context could not carry the leg | Yes, as a named practice: passes share a leg and its gate. |
| DD3's displacement read on an order-only figure (0 of 384), the literal one reported beside it (174 of 558) | The literal definition also counts the query reserve's squeeze | Yes. Define a threshold's measure so it isolates the change under test. |
| DD9's evidence became a tree fingerprint | `git status --short` cannot see a second edit to a modified file | Yes. It is now the crew rule. |
| DD1's `index.vectors` → `index.without_vectors` | Mis-copied key | No. Probe the tool's real output at design. |
| The survey's warm-up pass removed | The picker caches per process | No (local). |
| DD12's select-only check run twice | FULL on `main` from unclaimed `.doodlebug/**` records | No. The rule table now claims them. |
| Leg 3 AC7: a paragraph, not a table row | The new prompt has no variable | No (a spec slip). |
| Two Reviewers on separate scopes | The diff's size | Yes, for a diff over about 50 files. |
| Debrief metrics: gate counts reused, unit tier run fresh, no fresh browser run | The release gate ran under load; the crew rule's "run fresh" is out of date | Yes. Squawk 0521. |

## Key Learnings
- Measure before an operator choice depends on it, with the input that was really used, not one written afterwards.
- Review a process rule by walking it: who does what, when, and what an adversarial second step looks like.
- Write a premise about the repo as a command (`grep`, a select run), and re-run it at leg design.
- "The selector proposes, the repo clamps, the answer is checked as data, every fallback names its reason" is a pattern worth reusing for any outside tool in the build path. Its cost is that a fallback is quiet.
- A cheap FULL path removes the pressure to argue about what counts as a harness change.

## Test Metrics
Sources are named for each number. The release gate ran on the tree later committed as `4d9b9957` (fingerprint unchanged before and after), with the host's load at about 10 from other projects' sessions, so its times are reference only. Only sortie artifacts changed after it. The unit tier was run fresh at the debrief on a quiet host.

| Run | Numbers | Source |
|---|---|---|
| `make gate-release`, unit tier (netns) | 14,982 passed, 17 skipped, 127 warnings, 193.97 s | gate log |
| Same run, browser | `PARALLEL_RESULT rc=0 total=2036s lanes=26 engines=chromium,webkit failed=-` | gate log |
| Same run, slowest lanes (wall s / budget) | layout 544/780, contracts-controls 396/540, agents 359/780, routing 357/810, agent-tabs 349/750, chats 323/540 | gate log, reference only |
| Same run, tightest margins | connectors 162/210, contracts-controls 396/540, contracts-widget 212/300, contracts-overlay 169/240 | gate log, reference only |
| Debrief `THE_ONE_TEST_NETNS=1 make test-unit` (load 0.81 at start) | 14,982 passed, 17 skipped, 0 failed, 127 warnings, 210.79 s | debrief Developer, fresh run |
| Last standard gate (fix pass 2, a FULL change) | unit 14,982 passed, 17 skipped; 86 browser tests in both engines; `PARALLEL_RESULT rc=0 total=55s lanes=3` | flight log |

- **Unit count**: +104 over Mission 41 Flight 1 (14,878). New picker, quota, displacement and gate tests, less the deleted search, model and vector tests. No test was made redundant beyond those deleted; one overlapping pair is noted above.
- **Unit time**: 210.8 s quiet. Earlier readings: 215 s (Mission 41 Flight 1's full gate, loaded), 177 s (sortie 30, both its loaded gate and its debrief's fresh run), 182 s (sortie 29). The suite is 3% larger than at sortie 30 and this reading is 19% slower. This sortie added about 100 tests, several of which start real child processes (the picker rig, the gate script, `make gate-full`); Mission 41 Flight 1 added 366. The gate's own 194 s under load shows the spread between runs is about 15 s, so part of the rise may be noise. Worth one look at `--durations` at the next debrief.
- **Browser total**: 2,036 s, against 2,289 s (Mission 41 Flight 1) and 2,083 s (sortie 30). All three ran under load. No browser test or app code changed here, so the difference is host load.
- **Lane budgets**: not measured this flight (no quiet-host release gate).
- **Flake**: `tests/test_run_tests_lanes.py::test_select_run_with_a_failing_lane_fails_the_run` timed out once at load 4 to 5 (squawk 0519). It passed in the release gate and in the debrief run.

## Methodology Observations
Plugin version 1.2.6 for all of these.

1. **sortie, Plan step 5 (re-check the gate), and agentic-workflow Phase 2a (leg design): the size check passed, then leg design outgrew it.**
   - What happened: the designed flight had two legs, so the re-check passed. Leg design split one leg, and two legs needed three Developer passes each. Twelve design decisions in two groups; 94 files.
   - Expected: a re-check that counts design decisions or surfaces as well as legs, or a prompt to repeat it when leg design splits a leg.
   - Cost: no rework. Second sortie in a row at this size (sortie 30, observation 3).
2. **flight, Phase 5b (Architect design review), and agentic-workflow Phase 2a step 3: a rule for crew to carry out was reviewed as text.**
   - What happened: DD9's evidence for "nothing changed since the gate" passed two Architect cycles and a leg design review, then failed at the flight review.
   - Expected: the review prompts to ask for a step-by-step walk of any rule a crew member must execute, with one adversarial case.
   - Cost: one blocking finding, one fix pass, one more gate run.
3. **sortie, Plan step 2 (charter): the charter's "Why Now" carried an unmeasured claim as evidence.**
   - What happened: the Flight Director wrote that doodlebug ranks the missed file first. The operator ruled on it. The Architect measured it with the real query (12th) and the ruling was changed.
   - Expected: the charter step to mark each piece of evidence as measured or asserted.
   - Cost: one operator ruling made and withdrawn, and part of a design cycle.
4. **agentic-workflow, Phase 2b: the skill knows one Developer per leg.**
   - What happened: two legs ran as three sequential Developer passes with one gate at the end. The Flight Director invented pass signals (`[PASS-A:done]`) and spot checks between passes.
   - Expected: a named way to run a leg in passes, or guidance to split the leg instead.
   - Cost: none observed.
5. **agentic-workflow, Phase 2d: one Reviewer for everything uncommitted.**
   - What happened: the diff was too large for one Haiku Reviewer, so it was split by scope into two. The review used all three cycles; cycle 3 blocked on the wording of two flight-log entries, which the Flight Director fixed before resuming the same Reviewer.
   - Expected: guidance on splitting a large review, and on a finding that concerns only an artifact the Flight Director wrote.
   - Cost: one extra cycle.
6. **flight-debrief, Phase 2 (test metrics): "run the full suite once".**
   - What happened: the project's crew file narrows this to reusing the flight's gate, and this sortie made that narrowing partly out of date (squawk 0521). The first Developer was told to run the unit tier only on a quiet host, found the load at 2.4 and correctly ran nothing; a second spawn ran it at 0.8.
   - Expected: nothing different from the skill. A data point on cost: one extra spawn.

## Recommendations
1. **Measure whether file-level ranking is enough** (Important). Take the real misses on record (the test history's fixes, the Mission 41 leg 3 miss), each with the query given at the time, and record where the failing file ranks and whether its failing test gets a slot under the quota. Keep the request to the doodlebug project for ranking below file level. Until then the replay's 0 of 10 is the only figure.
2. **Decide how loud a fallback should be** (Important). Options: the gate's last line names a fallback; or the gate fails when doodlebug is installed but its answer was refused (version, schema, timeout). An operator's call.
3. **Decide what a fall in collected browser tests does on a FULL change** (Important): warn as now, or fail. Then put the remaining risk and the rule in the crew file's "Gate tiers".
4. **Refresh the per-test store** (`make test-map-per-test`, about an hour, on the operator's OK).
5. **In design**: walk every crew-executed rule; write repo premises as commands; probe an outside tool's real output; mark evidence as measured or asserted.
6. **Run squawks 0519 to 0521.**

## Action Items
- [ ] Operator: say if the deleted search should come back as the in-file chooser. It is recoverable from `8cec1e34`. Default: it stays deleted.
- [ ] Operator, for the doodlebug project: ranking below file level; a version key in the query's JSON (the gate makes a second call for it); whether a branch should keep one saved diff per run; a way to tell a schema change from "not installed".
- [ ] Operator: rulings on Recommendations 2 and 3.
- [ ] Operator's OK, then a Developer: `make test-map-per-test`.
- [ ] Squawk 0519: the nested-runner unit test's 60 s limit under load.
- [ ] Squawk 0520: the picker's kill test rests on a CPython detail.
- [ ] Squawk 0521: the debrief crew file's test-metrics rule still asks for a fresh browser run.
- [ ] Next release gate on a quiet host: take the lane budget reading this sortie could not.
- [ ] Next flight that touches `scripts/test_history/cap*.py`: end the import cycle; drop the legacy rule if the survey's "old rule" column is no longer read; pin `FULL_KINDS` against the gate script's arms.
- [ ] Next debrief: `--durations` on the unit tier (210.8 s on a quiet host against 176.8 s at sortie 30's debrief).
