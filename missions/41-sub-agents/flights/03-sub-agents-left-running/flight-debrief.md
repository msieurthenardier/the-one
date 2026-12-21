# Flight Debrief: Sub-agents left running

**Date**: 2026-12-21
**Flight**: [Sub-agents left running](flight.md)
**Status**: landed (flight marked `completed` at this debrief)
**Duration**: 2026-12-20 (design) - 2026-12-21 (landed)
**Legs Completed**: 6 of 6 (five autonomous legs and the HAT)
**Plugin version**: 1.2.6

## Outcome Assessment

### Objectives Achieved

The agent can now finish its reply while sub-agents it started keep working, and it is woken when they return.

- **Background runs (leg 1).** The manager keeps a chat's background set and an agent-off mark. A clean reply leaves the turn's runs running (`leave_running`); every other ending still stops them. The delivered mark became a claim and release (Flight 1 debrief recommendation 4). Stopping by deleting a chat, purging, resetting or switching the agent off now reaches a running turn and its runs. Squawks 0515, 0429 and 0523 were folded in.
- **The turn-end protocol and the wake mark (leg 2).** One place decides how a turn ends: the hold (`current_hold`, `live_hold`, `end_hold`), with a clean flag set last in the `try`. The `subagent_wake` mark is stored on the wake message, carried through the codec, the replay, search extract and the outside reader, and taints the wake turn as untrusted (`subagent:report`). The Chats list summary gained `subagents_running`.
- **The wake scheduler (leg 3).** `interfaces/web/_subagents_wake.py` (`WakeScheduler`, `build_wake`, `run_hold`) starts a wake turn when background runs return, collapses returns that land together into one turn, hands a return to a turn already running as a continuation (`continues` on `done`), runs a check-in every `THE_ONE_SUBAGENT_CHECKIN_SECONDS` (default 900), and stops after 20 self-started turns in a row (`wakes_paused`). The wake and check-in texts carry handles, names and fixed words only.
- **The browser (leg 4).** The transcript draws the wake and check-in lines, the dock shows a "Background" badge, the header reads "· N running in the background", a cap line shows when wakes are paused, and the Chats list reads "{agent} · N sub-agent(s) running". Unread wins over working when no turn runs (DD10).
- **Tool text and evals (leg 5).** The tool descriptions explain leaving sub-agents running. The eval harness gained wake turns and two new scenarios, and the baseline `evals/baselines/m41-subagents.json` was re-recorded on seven scenarios. Haiku was 20/20 on every cell, `worse_than_baseline` was false on all 18 old model-cells, and the tool text grew by 783 tokens.
- **The HAT (leg 6).**
  - The operator walked every surface on a scratch instance with Claude OAuth and Ollama, and kept all of them after one change. HAT fix 1 (`2a304cf3`) turned the returned line into one left-aligned muted line.
  - The behavior test `subagents-background-wake` passed 9 of 9 (run `2026-12-21-14-04-12`). Steps 2 to 6 were rerun once because the slow model outlasted the check-in.

### Mission Criteria Advanced

- **The agent can leave sub-agents running and be woken when they return.** Met:
  - The reply ends with the composer free and the dock still showing the runs (behavior steps 2 and 3).
  - A return starts a turn on its own, and the agent collects the report with `wait_for_subagents` (step 6).
  - Returns that come back together are taken in one turn. The HAT walk saw one wake for two runs.
  - A return during a running turn is handed into that turn. The unit and browser tests cover this; the live run did not exercise it.
  - The wake turn is marked in the transcript, and its reply marks the chat unread (step 5).
- **The operator can stop one sub-agent or all of them.** The last clause is met: background sub-agents stop after the reply without starting a turn (step 9).
- **Every ending is told plainly.** Advanced: `stopped_by_agent` was seen live for the first time, when the agent stopped its own run in a check-in turn. Stopping by switch-off, delete, purge and reset reaches background runs, and a shutdown ends them as `interrupted`.
- **The operator can see every sub-agent while it runs.** Advanced: the Chats list reads "N sub-agents running" while background runs live, and the dock stays shown after the reply.
- **Every new surface passes the project's gates.** The Accessibility Reviewer confirmed leg 4 and HAT fix 1. The operator checked the badge in the light theme and the smallest window.

## What Went Well

- **One place decides how a turn ends (DD1).** The hold survived two Architect cycles, five legs, a final-gate hang and the HAT without a change to its shape. Every later decision (the clean flag, the wake, the continuation, Stop during a continuation) hangs off it.
- **The wake carries handles only (DD4).** Reports stayed tool results. The stored wake text in the behavior run held no report text, and no sub-agent text reaches the user's position, so the taint and search rules needed no new exception.
- **The scheduler stayed out of the core.** `_subagents_wake.py` (618 lines) imports neither `app` nor `api`, `agent/core.py` was not changed, and the continuation reuses the loop. `app.py` grew 74 lines against a 60-line budget and a 90-line divert.
- **Sibling surfaces and enumerating tests (DD13, DD14; squawk 0518's checks).** The wake mark reached the codec, replay, search extract and outside reader as planned. The pins it broke were named in the legs, apart from two the leg reviews caught.
- **A missing trigger was caught at leg 4.** Nothing sent `subagents_changed` when `leave_running` or the cap changed state. Leg 4 added the pushes and recorded the pattern in `the_one/agents.md` ("every path that changes the state sends the frame").
- **Flight 2's forward notes were honoured.** "The chat's runs" was redefined (DD2, DD10). The drain bound was checked. The two client patterns are in `the_one/agents.md` Project Conventions.
- **The final-gate hang was traced to its root, not retried.** Fix pass 1 found a leaked aiosqlite singleton on a closed loop, a defect that predates the flight and also explains leg 5's two "all passed, never exited" gates. Fix pass 2 made the guard order-independent and visible.
- **The HAT changed one thing, quickly.** The operator's look-and-feel call on the returned line became an inline fix with a gate, both reviews and a commit within the session. The rest was kept on first sight.

## What Could Be Improved

### Process

- **The behavior spec did not account for which path the timing picks.** In attempt 1 the slow model outlasted the 120 s check-in, the check-in turn collected both reports, and step 6 had no returned line to judge. Steps 2 to 6 were rerun with a task sized to about 30 s. Step 5's wording assumed a returned wake, step 8 did not name the third outcome (the agent stops its run in the check-in turn), and step 9's pass rests on accessibility text because the dock hides once every run ends.
- **The Executor broke the no-pattern-kill rule again.** In step 8 its own `timeout` (115 s) was shorter than its script's runtime, and it ended the script with `pkill` on its name. Flight 2's run broke the same rule. A rule written in the prompt is not holding.
- **Design review load was heavy.** The flight took two Architect cycles (cycle 1 needed rework with nine high findings, cycle 2 had four high), and leg 5 took two Developer cycles. Most of the findings came from DD1 touching five other decisions; the spec's "stated once here" structure kept the fixes in one place.
- **The final gate hung before the commit.** Leg 5's two "all passed, never exited" gates were the same defect and were not triaged then. An end-of-run hang after every test passed is a signature worth stopping for.
- **Leg 5's Developer ran tests at the same time as its own gate.** This broke the host policy (the unit suite is never run alongside browser lanes) and made one gate's timing untrustworthy.

### Technical

- **83 tests leak the process-wide db singleton** (`test_mcp_pool.py` 29, `test_ws_message_branch_crash_guard.py` 11, and others in 12 files). The guard now closes the singleton and warns, so the debt is visible but not enforced. The underlying shape, one module-level connection tied to one event loop, is fragile for any code on another loop. That includes the new scheduler, which runs unattended turns from timers.
- **The unit tier's `--timeout 120` did not stop the hung test.** pytest-timeout works elsewhere in the tier, so the default signal method probably cannot interrupt a loop blocked on a dead aiosqlite future. The hang reproduced only under `--timeout-method=thread`.
- **`app.py` is at its ceiling (4,115 of 4,115 lines), and `api.py` is at 4,866.** The flight's growth was within its budget; the file's total size is the structural signal. Ceilings have been raised leg by leg across several flights.
- **A duplicate ceiling pin.** `tests/test_tool_images_types.py:255` hard-codes `<= 4115`, a second copy of `tests/test_python_module_size.py` ALLOWANCE. It failed the gate in legs 1 and 3.
- **A test gap.** No test asserts that `_resume_paused_session` calls `record_resume` (`app.py:3357`). Fix pass 1's test was deleted as redundant because it mostly tested its own stub.
- **`clip_name` keeps double quotes** (`the_one/subagents/results.py:239`), and the wake text wraps the name in them (`s1 "Reader A then B": finished`). A name containing `"` can distort that structure. The risk is small because the agent names its own runs.
- **The wake mark is a third special-cased stored mark** (after routine and proposal). Each reader checks it separately. A shared `is_system_mark` helper would protect a future reader.
- **The mock and real wake tests overlap** (`test_subagents_wake.py` 44 functions, `test_subagents_wake_real.py` 24) on the busy, paused and generation cases. Possible redundancy, not yet proven.

### Documentation

- The turn-end protocol (the hold decides, the clean flag last in the `try`, `end_hold` once per hold, `turn_ended` after the lock) is recorded in `the_one/agents.md` under the sub-agents feature, not as a Project Convention. Other long-lived turn code would benefit from it as a named pattern.
- The rule "a test that opens a process singleton closes it" lives only in the conftest guard's docstring.

## Test Metrics

Source: the flight's last gate, HAT fix 1's standard `make gate` (Chromium, capped set), reused per the crew file's rule. `git diff 2a304cf3..HEAD` touches only Markdown under `missions/` and a behavior run log under `tests/behavior/`, which pytest does not collect. Its tree fingerprint `8326c4e6…` equals commit `2a304cf3` minus `tests/behavior/`.

- **Browser:** 76 of 76 passed, 0 failed, 0 skipped, 0 flaky (`capped: 76 item(s) of at most 100`, doodlebug record `branch-flight-03-…-20261221t043608z-b6471579.json`). No `PARALLEL_RESULT` line or per-lane times were recorded for this gate.
- **Unit:** not recorded for that gate. The nearest readings, on fix pass 1 and fix pass 2's trees: 15,235 passed, 17 skipped (under `THE_ONE_TEST_NETNS=1`), about 198 s. A plain `make test-unit` on fix pass 2's tree gave 15,240 passed, 12 skipped.
- **Across the flight's gates (unit):** leg 1 15,061; leg 2 15,104; leg 3 15,187; leg 4 15,193; fix passes 15,235. 17 skipped throughout.
- **Against Flight 2's debrief:** unit 15,032 → 15,235 (+203), skips unchanged at 17, time 227 s → about 198 s. The faster time is probably host load (0.4 to 0.6 at the start of these gates), not code. The flight added 131 unit test functions in eight new files, and `test_evals_subagents.py` grew by about 700 lines. The rest of the +203 comes from parametrized cases and edited tests. Browser: 76 to 77 capped cases against Flight 2's 100. The cap was not reached because the map lacks Flight 1's server files, so the two counts are not comparable.
- **Flakes:** none on the gates. The one failure was the unit-tier hang (`test_ws_storage_edge_shim_visibility.py::test_resume_on_non_connector_session_does_not_tag`, the tier killed at 1200 s), fixed at its root.
- **Lane budgets and full-suite numbers:** not measured this flight. The release gate, the test-map rebuild and the per-test store are deferred by the operator to the end of Mission 41.
- **Tests made redundant:** fix pass 1's shim test, already deleted. The overlap between the mock and real wake tests is worth a look.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| DD1's release hook and the two done-callbacks moved from leg 2 to leg 3 | No hook should exist with no scheduler behind it | Yes: a trigger lands in the leg that builds what it triggers |
| Leg 4 added `subagents_changed` pushes for `leave_running` and the cap's two flips | The design had states with no trigger | Yes (now in `agents.md`): enumerate every path that changes a pushed state |
| `app.py` grew 30 lines in leg 3 against a 25-line target (74 for the flight, under the 90 divert) | The hold's scope and the wake mark had to sit in `_process_and_broadcast` | No: plan an extraction before a flight that hooks the turn bodies |
| Two fix passes after the final gate (tests only) | A pre-existing leaked db singleton hung the unit tier | Yes: triage an "all passed, never exited" gate when first seen |
| HAT fix 1 changed the returned line's look, and the behavior spec's copy was re-authored mid-HAT | The operator's look-and-feel call; the line had a board, but the check-in line, header, badge and cap line had none | Partly: pin behavior specs on `data-*` attributes and structure, and quote copy from the spec's copy table only |
| The behavior run's step 2 used the slow model, then the fast model with a sized task; step 9 used the slow model | The spec named one placeholder model for paths that need different timing | Yes: name the model and timing per step |
| The leg 5 baseline was re-recorded and two frozen eval modules re-pinned | New wake-turn scenarios (operator approved the re-pin) | No (one-off) |

## Key Learnings

- **Timing picks the path when a model is in the loop.** With a 120 s check-in, the sub-agent's model speed decides between a returned wake and a check-in. With a real model, the agent may also stop the run itself at the check-in. A behavior spec over such a system names its timing per step and lists every acceptable outcome. Paths only a deterministic model can reach (a return during the answer, the merged line) belong to the mock-backed browser tests, and the spec should say so.
- **The check-in invites stopping.** The first live check-in ended in `stopped_by_agent` about 2 minutes in, because the agent judged the thinking model too slow. The check-in text offers wait, stop or carry on with equal weight. At the 900 s default this would be rarer. The evals did not test the "slow but progressing" decision.
- **A process-wide singleton bound to one event loop turns test leaks into hangs.** The defect lay dormant until new code awaited the connection from a resume path.
- **A rule the Executor is told twice and breaks twice needs a mechanism, not a third reminder.**

## Methodology Observations

Plugin version 1.2.6 for all of these.

1. **behavior-test, spec authoring (AUTHORING.md): nothing prompts the author to name timing per step when model speed picks the path.**
   - What happened: `subagents-background-wake` named `{provider B model}` for every step. The step-2 model outlasted the 120 s check-in, the check-in turn absorbed both returns, and step 6 had nothing to judge. The Orchestrator resolved the placeholders per step during the run (slow model, then fast model with a sized task, then slow model for Stop all).
   - Expected: the authoring guide to ask, for a step whose outcome depends on a race between real processes, which timing the step needs and what every acceptable outcome is.
   - Cost: one rerun of steps 2 to 6 (about 3 minutes of run time plus Executor and Validator turns), and three spec gaps in the Validator's closing notes.
2. **behavior-test, run rules: the no-pattern-kill rule was broken for the second run in a row.**
   - What happened: in step 8 the Executor wrapped its send-and-sample script in a `timeout` shorter than the script's runtime, then ended the leftover with `pkill` on its own script's name. Flight 2's run broke the same rule with `pkill -f`. The rule was in the Executor's prompt both times, and the prompt this time added "(The last run of a sibling spec breached this rule with `pkill -f`; do not.)".
   - Expected: a written rule to hold, or the methodology to recommend enforcing it mechanically (a hook that refuses `pkill`, `killall` and `pgrep -f`).
   - Cost: an Orchestrator check that nothing else was hit. This is the third recorded case of an Executor or Developer breaking a written process rule in Mission 41 (Flight 1 observation 6, Flight 2 observation 4).
3. **behavior-test, Phase 4: grouping time-coupled checkpoints and rerunning a group worked, but the skill names neither.**
   - What happened: as in Flight 2, steps 2 to 5 were sent as one Executor turn with per-step report files. The rerun reused the pattern with `-a2` file names, so attempt 1's evidence stayed as history.
   - Expected: the skill to name both as options, with the file-naming rule for a rerun.
   - Cost: none extra; the choices were argued in the run log.
4. **agentic-workflow, Phase 2d: a final-gate hang revealed a defect that two earlier gates had shown as "all passed, never exited".**
   - What happened: leg 5's Developer saw two gates that passed every test and never exited, recorded them, and moved on. The flight review's final gate was killed at 1200 s. Two fix passes and two re-reviews followed before the commit.
   - Expected: the Developer's Implement prompt or the crew file to treat a gate that does not exit as a failed gate.
   - Cost: two fix passes, two Haiku re-reviews and three gates (about 30 minutes of host time).
5. **flight, Phase 5b: two Architect cycles on a six-leg flight, the first needing rework.**
   - What happened: cycle 1 found nine high issues, most about how the turn ends (a pause returning normally, wake during a pause, untainted wake writes, two `done` frames in one hold). The flight spec centralized them in DD1, and cycle 2 had four high.
   - Expected: what happened. Recorded so a sweep can see the cost of a lifecycle-heavy flight against the review cap. The cap of two cycles was reached on the flight and on leg 5, and both held without escalation.
   - Cost: two Opus Architect spawns and the Flight Director's rewrite between them.
6. **flight, HAT guidance: pieces with no board reached the HAT unreviewed.**
   - What happened: the operator chose to review the check-in line, header, badge and cap line in the HAT ("we can just review the screens in the hat"). The HAT's one change came from a piece that did have a board (the returned line), and the behavior spec's copy had to be re-authored mid-HAT.
   - Expected: the flight skill's HAT guidance ("record the contract they depend on") to also say that copy in a behavior spec is part of that contract, so a HAT copy change is a spec re-author by design.
   - Cost: one spec edit during a gate, which moved the tree fingerprint. A partial fingerprint check was needed before the commit.

## Recommendations

1. **Enforce the no-pattern-kill rule mechanically.** Add a hook beside `.claude/hooks/block_shell_writes.py` that refuses `pkill`, `killall` and `pgrep -f` in Claude's Bash calls and points to stopping by recorded PID. Also add one line to the behavior-test Executor prompt: a `timeout` wrapper must exceed its script's runtime. (Squawk candidate; it decides which commands to block.)
2. **Re-author `subagents-background-wake` with the run's lessons before Flight 4 uses it.** Name the model and timing per step: fast for steps 2 and 7, slow for step 8 and step 9's click window. List step 8's third outcome (`stopped_by_agent`) and step 10's. Say step 9 is judged from the status text. Mention the `continue` call after the reply. Name the mock-backed browser tests as the coverage for a return during the answer and for the merged line.
3. **Flight 4 (alignment) should take the check-in's wording as a design question.** Should stop read as a last resort while a run is within its expected time? Add an eval cell for a slow but progressing run at check-in (platform prompt text, so an eval run against `m41-subagents.json`). Also see the cap line once live with the mock provider and a short check-in, and decide the twice-deferred error kind: build it in Flight 4 or drop it.
4. **Fix the test-isolation debt the hang exposed, then make the guard fail.** Close the db singleton in the 83 tests the guard names, starting with `test_mcp_pool.py`. Find why `--timeout 120` did not interrupt the hung test (likely `timeout_method`). At the mission's maintenance, take up the process-wide connection singleton as a design item (loop-scoped or injected, or an explicit reset seam).
5. **Plan an `app.py` extraction before the next flight that hooks the turn bodies.** Move the session-payload builders and the turn bodies (`_process_and_broadcast`, `_locked_message_processing`) out. The file is at its ceiling, and the next feature there would raise it again. This belongs at the mission's routine maintenance or its own sortie, not a squawk.

## Action Items

- [ ] Squawk 0527: remove the duplicate `app.py` ceiling pin in `tests/test_tool_images_types.py` (servicing, routine).
- [ ] Squawk 0528: the unit tier's per-test timeout does not interrupt a loop blocked on a dead aiosqlite future (defect, routine).
- [ ] Squawk 0529: close the db singleton in the 83 tests the guard names, then make the guard fail (servicing, routine).
- [ ] Squawk 0530: a test that `_resume_paused_session` calls `record_resume` (defect, test gap, routine).
- [ ] Squawk 0531: `clip_name` keeps double quotes inside the quoted name in wake texts (defect, routine).
- [ ] Squawk 0532: block pattern kills (`pkill`, `killall`, `pgrep -f`) with a hook, and add the `timeout` line to the Executor prompt (servicing, routine).
- [ ] Squawk 0533: re-author `tests/behavior/subagents-background-wake.md` per recommendation 2 (servicing, routine).
- [ ] Flight 4 design input: the check-in's stop offer, the cap line seen live, the error kind, the live-model gap on a merged wake.
- [ ] Mission 41 routine maintenance: the `app.py` extraction and the db connection singleton as design items.
- [ ] End of Mission 41 (operator-deferred): `make test-map`, `make test-map-per-test`, `make gate-release` and v1.6.0.
- [ ] Observation only, no action: Haiku calls `continue` after its "running" line and ends with an empty message (one extra model call). Reopen only if an eval shows a loop or a token cost.
- [ ] Carried from Flight 2, still open: a constraint refusal's tool result is stored with `is_error` false; the plan-token provider lists models the plan refuses (Haiku 5.5). Both were deferred at Flight 2's debrief; log them at the mission debrief if still live.
