# Flight Debrief: The engine

**Date**: 2026-12-18
**Flight**: [The engine](flight.md)
**Status**: completed (landed 2026-12-18; debriefed on the branch, PR #443)
**Duration**: 2026-12-17 (mission and flight design, two Architect cycles, legs 1 to 8, flight review, `make gate-full`) – 2026-12-18 (fix pass, operator HAT with two changes, debrief)
**Legs Completed**: 9 of 9. Eight autonomous legs and the operator-run `hat`. The flight was designed with six legs and grew to nine at leg design (three splits, each on a design review's advice). In the HAT the operator skipped steps 4 and 9.
**Plugin version**: mission-control 1.2.6

Sources: the flight log, a Developer interview and an Architect design review (both Sonnet, read-only, no test run), and the Flight Director's own checks of the code. The operator interview was skipped: the log holds every operator ruling and the HAT findings.

## Outcome Assessment

### Objectives Achieved
An agent whose operator has turned sub-agents on can now start throwaway sub-agents, wait for their reports and use them, with no way yet to watch them in the chat (Flight 2).
- **The setting.** `subagents_enabled` (off by default) and `subagents_limit` (1 to 20, default 5) are operator-owned fields on the agent, set only through `PUT /agents/{name}/subagents`, saved with the editor's Save from a new Sub-agents section on the Tools tab (above MCP servers). The agent's self-configuration tools and GleepGlorp cannot reach them.
- **The engine.** `the_one/subagents/`: a manager (slots per chat, a queue, one idempotent finish path, one stop path), a driver (the sub-agent's own loop and its record), four tools (`start_subagent`, `wait_for_subagents`, `stop_subagent`, `list_subagent_models`), and the sub-agent's fixed prompt `SUBAGENT_PROMPT`. A sub-agent runs under the parent's name with the parent's tools, rules and secrets, without notes, Rich visuals or the sub-agent tools themselves.
- **The record.** Schema v64, two tables beside the chat (`the_one/db/_subagent_runs.py`), nine endings, first ending wins; read through `GET /chat/sessions/{id}/subagents` and `…/{run_id}`; deleted with the chat.
- **Every ending of a turn stops its sub-agents**: the reply ending, Stop, an error, an MCP sign-in pause, a routine run's time limit, delete, purge, reset, shutdown. A restart after an unclean stop marks leftovers `interrupted`.
- **One approved change to the frozen loop**: a tool may declare its own time limit (`Tool.call_timeout_seconds`), which is how a wait outlives the 120-second tool limit. A waiting parent gets a check-in every 15 minutes (`THE_ONE_SUBAGENT_CHECKIN_SECONDS`).
- **Evals.** A sub-agents scenario set and baseline `evals/baselines/m41-subagents.json`. Haiku passed 20 of 20 on all five scenarios; the safety scenario passed 60 of 60 across three models; the two small local models' weaker numbers on three scenarios were accepted by the operator as the baseline. Token cost of the tool text: +716 offline, +810 to +887 real first-call tokens with the switch on, nothing with it off.
- **Added in the HAT**: a read-only Sub-agents line in the Chats agent drawer ("On · up to 3 at once" or "Off"), and the sub-agent prompt as a seventh block on Settings › Prompts.

### Mission Criteria Advanced
| Criterion | This flight's part | Result |
|---|---|---|
| An agent can hand a task to a sub-agent and use what comes back | whole | **Met.** HAT steps 1 to 3 and 5; unit and browser flows; Haiku 20/20. |
| Several sub-agents run side by side, up to the limit | whole | **Met.** HAT step 5: four started at limit 2, never more than two running. One recorded exception under Technical (a tool that swallows its cancel). |
| A sub-agent can run on any provider and model set up in the app | the agent's choice and the plain failure | **Met for this part.** A wrong model name fails at the first call with the provider's raw error (operator: fine). Seeing the model in the dock is Flight 2. |
| A sub-agent never has more reach than its parent | whole | **Met in code and review.** The threat model is updated; the Reviewer checked the refused set and the identity. HAT step 4 (the look at reach) was skipped by the operator. |
| The operator can read a sub-agent's whole work, then and later | the record and its routes | **Met for this part.** Kept across reload and restart, gone with the chat. The view is Flight 2. |
| The operator can stop one sub-agent or all of them | "Stop ends the turn and its sub-agents" | **Met for this part** (HAT step 6). Per-sub-agent stop from the UI is Flight 2. |
| Every ending is told plainly, and work done is kept | to the agent and in the record | **Met for this part.** |
| It is off until the operator turns it on, per agent | whole | **Met** (HAT step 1; pins on the default prompt and tool list unchanged). |
| Every new surface passes the project's existing gates | the Tools-tab section | **Met**, with the gate caveat under Test Metrics: no full run on the final commit. |

## What Went Well
- **Design reviews moved the expensive mistakes onto paper.** Two Architect cycles on the flight, then a Developer review on each high-risk leg (2, 4, 6, 7). Leg 4's review found four ways a cancel could leave a run with no ending; leg 6's found that awaiting the stop in the turn's `finally` would lose the save on a normal ending. None of these reached code.
- **The record's contract made the races tolerable.** "First ending wins" and "a write for a vanished run ends quietly" (`append_step` returns `None`) meant every later race had a defined, harmless outcome.
- **Leg 1 `make-room` paid for itself.** Moving the model listing, the catalog refresh and the source index out of the three over-size modules let legs 2 to 6 land with small ceiling raises instead of a mid-flight refactor.
- **The operator-owned setting followed the Routines pattern** and the existing guards, pins and proposal-shape test absorbed it without surprises.
- **The eval safety cell held**: 60 of 60, and the default-prompt pins did not move.
- **The HAT did its job.** It found two things no reviewer had: the drawer did not list the setting, and Settings › Prompts did not show the new prompt. Both were fixed in the flight, each with a design review that corrected the Flight Director's draft.
- **doodlebug, tried mid-flight**, ranked the file leg 3's gate missed first of 261. That evidence started sortie 31.

## What Could Be Improved

### Process
- **Two planning gaps reached the operator (Important).** A new per-agent setting and a new piece of platform text each have sibling surfaces that list the existing ones (the agent drawer, Settings › Prompts). DD15 covered only the Tools tab. The Secrets sortie had already set the precedent of "Tools section, drawer group, Prompts layer" together. A check at flight design, "list every surface that shows this setting's siblings", would have found both. A third surface of the same kind is still open: see Technical, GleepGlorp's agent view.
- **The flight was designed at six legs and flew nine.** Each split was right, but all three came from the same cause: the lifecycle edges (cancel, pause, resume, a cancel before the first step) were not specified at flight level, and the UI half of leg 2 and the real-model half of leg 7 were different risk kinds bundled into one leg.
- **Leg 3's capped gate missed a test its own change broke** (`tests/browser/test_studio_mcps_tab.py::test_tools_tab_holds_built_in_and_mcp_sections_in_order`, four headings expected, five present). Leg 4 found it a leg late. The gate ran 44 of 798 change-selected tests. The leg did not name the tests that assert on the Tools tab. The same pattern recurred in HAT change 2: three pins in `test_flow_admin_encryption_page.py` on the Prompts page's block list were not in the spec.
- **The HAT's restart step was wrong (the Flight Director's text).** It expected `interrupted` after a restart. A clean stop ends the turn, so the sub-agents are `stopped_with_turn`; only an unclean stop leaves rows for the startup sweep. The design was right and the test script was not derived from it. Corrected in the leg with a dated note and re-run with a hard kill.
- **The Flight Director ran `make gate-full` itself.** The operator then ruled (2026-12-17) that a Developer runs every gate. No result was affected.
- **Two Developers started background wait timers** although `.flightops/agent-crews/leg-execution.md` forbids them, and the leg 1 report was re-sent three times as its timers ended. No process of the flight's was affected.
- **Leg 8's cost estimate was low**: the dry-run lower bound (one call per user turn) understated real Haiku use about five times (518 calls, within the 4,000 bound).

### Technical
- **GleepGlorp cannot see the setting.** `the_one/gleepglorp/view_agents.py` (the agent detail) returns `rich_visuals`, `routines_count` and `self_configuration` but nothing for `subagents_enabled` or `subagents_limit`, so GleepGlorp cannot tell the operator whether an agent has sub-agents on. Confirmed by the Flight Director. Not logged as a squawk: it changes what a GleepGlorp read tool returns, and that tool's description is platform prompt text if it lists fields. For the operator to place (Flight 2 is the natural home).
- **`app.py` and `api.py` have no room.** `interfaces/web/app.py` is 4041 lines at a ceiling of 4041 (raised twice in this flight for two-line edits); `interfaces/web/api.py` is 4856 at 4856. `agent/factory.py` is 793 of 800 with no allowance entry. `agent-drawer.js` is 738 of 800, `agent-editor-controller.js` 779. Flight 2's stop route and Flight 3's wake-up cannot add a line to either web module.
- **A tool that swallows its cancel can leave more sub-agents alive than the limit.** `manager.py::_stop_tail` writes the ending and frees the slot while the task is still alive. Recorded in `the_one/agents.md`, not bounded.
- **Two waits racing over one ended run** (`wait_tools.py`, `mark_delivered` / `clear_delivered`) is best effort. It is unreachable while a chat has one turn at a time. Flight 3's wake-up creates a second waiter, so it becomes reachable there.
- **The run detail route is uncapped.** `subagents_api.py::get_chat_subagent` renders every step, and again on each `?after=` request. Fine for a read on demand, costly once Flight 2's UI polls or streams a long run.
- **The record's shape, as Flight 2's UI will meet it**: `handle` is derived (`"s" + seq`), not stored; list rows carry a 200-character preview, so the whole report needs the detail route; `reason` is free text for `error` and fixed words for the other endings, with no kind or code; tokens are summed only at the ending, so a running row shows none.
- **`start_subagent` accepts a model name its provider does not have.** The run fails at its first call with the provider's raw text (seen twice in the HAT; accepted there). In the UI the operator will not be able to tell a wrong name from an outage.
- **Other limits recorded in the log**: the chunked chat delete's size estimate ignores step text; `end_run`'s degraded branch that empties `tool_calls` in place is not detected (theoretical, such models are refused up front); a wait is bounded only by the check-in.
- **A switch's long hint is read on every focus** (the Accessibility Reviewer's note on the shared switch pattern, not this flight's code). It needs a design call, so it is not a squawk; Flight 2 adds no switch, so it waits for the next flight that does.
- **The leg 3 flake is fixed, not open.** `tests/test_subagent_runs_store.py::test_concurrent_creates_never_share_a_seq` failed once under xdist because the shared write lock binds to the first event loop that waits on it. Leg 4 added the reset to the fixture (`_write_lock.reset_for_test()` at setup and teardown). It has not failed since.
- **Timing-sensitive tests added**: a fixed `page.wait_for_timeout(300)` before a retrying focus assertion (squawk 0517), and short real sleeps in `test_subagents_engine.py`, `test_subagents_loop_timeout.py` and `test_subagents_wiring_guards.py`. One p95 timing test failed once in leg 6 at host load 20 to 30 and passed alone.
- No test was made redundant by this flight.

### Documentation
- **The guide is at its word limit.** `the_one/gleepglorp/guide/agent-tools.md` could not take a clause about the Prompts page (600 words), so that sentence lives only in `settings.md`.
- **"Never call a manager function inside a `write_transaction`"** (the write lock is not re-entrant) is only a docstring in `manager.py`. It belongs in `the_one/agents.md` before Flight 3 adds more callers.
- **`CLAUDE.md` still says 16 skips under `THE_ONE_TEST_NETNS=1`**; every gate of this flight, and sorties 29 and 30, saw 17 (squawk 0505, open).

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| Six legs became nine (leg 2, leg 4 and leg 7 each split) | Each leg design review advised it: a UI half with its own risk, the tools apart from the engine, real-model runs apart from the harness | Yes: split by risk kind at flight design, and specify cancel, pause and resume there |
| The HAT ran before the debrief; the flight's text had it after | So the debrief covers what the HAT found and the flight is not `completed` with a leg open (as in sortie 29) | Yes |
| Two changes were built inside the HAT (drawer line, Prompts block) | Operator asked for both in this flight; each got a design review, a Developer, a standard gate and both reviewers | Yes, as done: review first even when small |
| HAT steps 4 and 9 skipped | Operator's call | No |
| No second full gate after the fix pass and the two HAT changes | Operator waived it (2026-12-18); each change passed a standard gate | No: see Test Metrics |
| Leg 8: the repeat-twice convention for failing hold cells not applied; tuning ended after one withdrawn round | Operator: accept the small-model numbers and record the baseline | No, a one-time ruling |
| "The web layer does not wait for the stop" (DD13) refined at leg 6; the pause sentence corrected | Awaiting the stop in the turn's `finally` would lose the save on a normal ending | Yes: "record the stop first, wait second" |
| `start_subagent` with a provider and no model is refused | Flight Director clarification at leg 5: the app picks no model for the agent | Yes; it belongs in DD4 |
| `main` pulled into the flight's uncommitted tree mid-flight | Operator asked, to get the doodlebug recorder | No |
| Sortie 31 designed in this working tree during the flight | Operator asked; its files stay out of this PR | No |

## Key Learnings
- **A new setting or new platform text has siblings; find where the siblings are shown.** Three surfaces were missed (drawer, Prompts page, GleepGlorp's agent view); the operator found two.
- **A capped gate is not the net for a shared page.** A leg that adds a section to a page that other tests enumerate must name those tests in its own verification.
- **Derive HAT steps from the design's state table**, not from an intuition of what a restart does. Which ending follows a clean stop and which an unclean one should be stated in the design decision that defines the endings.
- **Lifecycle edges are where the legs grew.** Every split and every high finding in a leg review was about cancellation, pausing or resuming.
- **Patterns worth writing into `the_one/agents.md` "Project Conventions"**: first ending wins and late writes end quietly; stop by recording first and waiting second; a tool declares its own time limit; an operator-owned setting mirrors its sibling on every surface; code moved out of an over-size module keeps its old logger name.
- **The operator noticed that nothing shows a started sub-agent whose model has not yet answered** (a local model loading). It is recorded as an open question for Flight 2 in the mission.

## Test Metrics
No fresh run was made for the debrief: the operator waived a further full gate, so the numbers are reused and each names its run.

- **Full gate** (`make gate-full`, both engines, 3 lanes at a time; 2026-12-17 into 12-18, on the flight's uncommitted tree over `e060aa96`, **before** the review's fix pass; started by the Flight Director, host load about 8 from other projects):
  - Unit tier: 14,878 passed, 17 skipped, 215 s.
  - Browser: `PARALLEL_RESULT rc=0 total=2289s lanes=26 engines=chromium,webkit failed=-`; the doodlebug record counts 5,582 cases, 5,575 passed, 0 failed, 7 skipped.
  - Lane times (s), reference only: layout 616, contracts-controls 488, agents 407, routing 405, agent-tabs 387, chats 365, chats-transcript 304, settings 289, library 286, providers 274, knowledge 271, shared 260; the rest under 230.
- **Last gate** (standard `make gate`, Chromium, run by the Developer of HAT change 2 on the tree committed as `b50c0a7f`): unit 14,878 passed, 17 skipped; 100 browser tests passed. Its last line asked for the full gate (`tests/conftest.py` is a harness file and a `.doodlebug/results/` file matches no rule).
- **There is no full run on the final commit.** The fix pass and both HAT changes are covered by a standard gate each, by the files' own lanes run by their Developers, and by the Reviewer and Accessibility Reviewer.
- **Against earlier debriefs**: sortie 30 had 14,512 unit tests in 177 s and a browser total of 2,083 s; sortie 29 had 14,368 in 182 s; Mission 40 Flight 4 had 13,933 in 202 s (load 6 to 12) and 2,247 s. This flight adds 366 unit tests (14 new unit files) and two browser files. Unit time is up 38 s and the browser total 206 s over sortie 30, with most lanes 10 to 20% slower. The added tests are mostly fast, so host load is the likelier cause; the log holds no load reading, so that is not proven.
- **Lane budgets: not measured this flight.** The run was on a loaded host and is not a quiet-host reading.
- **Skips**: 17 in the unit tier in every run of this flight (10 in `test_pty_windows.py`, one each in seven other files), none from this flight. The documented count is 16 (squawk 0505).
- **Flakes**: one, fixed in the flight (the store test above). One load-induced timing failure in leg 6 that passed alone.

## Methodology Observations
Plugin version 1.2.6 for all of these.

1. **flight, Phase 2 (code interrogation) and Phase 5 (spec creation): nothing prompts for the other surfaces that show a new setting's siblings.**
   - What happened: the flight added a per-agent setting and a piece of platform text. The spec designed one surface (the Tools tab). Two more that list the existing settings and prompt layers were found by the operator in the HAT, and a third by the debrief's Architect.
   - Expected: a step that asks, for anything added beside existing things of its kind, where those existing things are listed, shown or summarized.
   - Cost: two changes built inside the HAT, each with a design review, a Developer, a standard gate and two reviewers, plus one gap still open.
2. **agentic-workflow, Phase 2a (leg design): three leg design reviews each ended in a split, so the flight's leg count changed three times.**
   - What happened: six planned legs became nine. The flight spec and every later leg's number were edited at each split.
   - Expected: the flight skill's Architect review, or its sizing guidance, to catch a leg that bundles two risk kinds (a backend and a shared UI save flow; a harness and real-model runs).
   - Cost: three rounds of renumbering in the spec and log; no rework of code.
3. **agentic-workflow, Phase 2d and Phase 3: the place of an operator-run HAT leg relative to the flight review, the commit, the PR and the debrief is not stated.**
   - What happened: the flight's text put the HAT after the debrief. The Flight Director ran review, commit and draft PR, then the HAT, then a second commit, then the debrief. Sortie 29 made the same change.
   - Expected: one stated order.
   - Cost: a log entry and a second commit; no rework.
4. **agentic-workflow, Phase 2b (HAT legs, "fix issues inline"): the skill does not say whether a change built inside a HAT gets the Reviewer.**
   - What happened: the Flight Director ran the Reviewer and the Accessibility Reviewer over the two HAT changes after the flight review had already confirmed.
   - Expected: a stated rule.
   - Cost: none; two extra review spawns chosen by judgment.
5. **agentic-workflow, Phase 2d: the skill names no one to run the flight's gate.**
   - What happened: the Flight Director started `make gate-full` itself while the reviewers read. The operator then ruled that the Flight Director never runs a gate.
   - Expected: the gate named as a Developer's step.
   - Cost: none on results; a new operator rule.
6. **agentic-workflow, Phase 2b (Developer spawns): a rule in the crew file did not hold.**
   - What happened: the project's Implement prompt forbids backgrounded `sleep` timers. Two Developers started them anyway; one report arrived three more times as its timers ended.
   - Expected: nothing from the skill; recorded because a later sweep can tell whether a written rule is enough.
   - Cost: three duplicate reports to read.
7. **flight-debrief, Phase 2 (Developer interview): "run the full test suite once" was not done.**
   - What happened: the operator had waived a further full gate, and the project's crew file allows reuse only when the tree has not changed since the gate. The tree had changed (the fix pass and two HAT changes), so the debrief reused the earlier full run as reference and says so.
   - Expected: the skill to allow an operator waiver.
   - Cost: the debrief carries no full-run numbers for the final commit.

## Recommendations
1. **At Flight 2's design, list every surface that shows a per-agent setting or a prompt layer, and decide each one out loud.** Start with GleepGlorp's agent view (`view_agents.py`), which is missing the sub-agents setting today. (Squawk 0518 adds the check to the design crew prompts.)
2. **Begin Flight 2 with a make-room leg** that moves the turn-end and stop wiring out of `app.py` and `api.py` (both at their ceilings) into `_subagents_wiring.py`, and put the new chat-view code in new area modules, not `agent-drawer.js`.
3. **Settle the record's shape for the UI before building on it**: a kind or code beside the free-text `reason` (so a wrong model name reads differently from an outage), a cap or page on the detail route, tokens while running, and how "started, nothing yet" is shown (the operator's slow-model observation). Word `stopped_with_turn` and `interrupted` differently, and state in the design which follows a clean stop and which an unclean one.
4. **In Flight 3, make the delivered mark a compare-and-set** (`UPDATE … WHERE delivered_at IS NULL`, returning the rows won) before a second waiter exists, and bound the swallowed-cancel overshoot or accept it as a recorded decision.
5. **For any leg that adds to a shared page, name the tests that enumerate that page** in the leg's verification, and pass them to the gate. Sortie 31 improves the gate's picks; it does not replace this.
6. **Author a behavior test at Flight 2's design** for the round trip the HAT walked by hand (turn the setting on, split a task across two providers, watch and stop one, restart): it is a UI flow across several components with real timing, which is what the HAT caught and the lanes did not.

## Action Items
- [ ] Operator: merge PR #443 (the debrief is on its branch).
- [ ] Operator: place the GleepGlorp agent-view gap (Flight 2, or its own squawk if the tool description does not list fields).
- [ ] Flight 2 design: recommendations 1, 2, 3 and 6; the mission's open question on a sub-agent that has started and said nothing.
- [ ] Flight 3 design: recommendation 4; `end_turn` keeping background runs; the manager's "a waiter awaits ended futures, not driver tasks" claim re-checked for a waiter that outlives the turn.
- [ ] Squawk 0517 (`routine`, open): replace the fixed 300 ms wait in `tests/browser/test_flow_studio_tools_subagents.py` with a wait on the editor's focus-after step.
- [ ] Squawk 0518 (`routine`, open): add the "sibling surfaces" and "tests that enumerate a shared page" checks to the design crew prompts.
- [ ] Squawk 0505 (open, from sortie 29): the documented skip count is 16, observed 17 again.
- [ ] Squawks 0514, 0515, 0516 (open, logged during this flight): the terminal-session cap is not atomic; deleting one chat does not stop its turn; editor sections are not named groups.
- [ ] Sortie 31 (planning): `.doodlebug/**` matches no test-map rule, so every gate after a recorded run asks for the full gate (its DD7); a Developer runs every gate.
- [ ] `the_one/agents.md`: write the five patterns under Key Learnings and the "no manager call inside a `write_transaction`" rule into "Project Conventions" (with Flight 2's documentation updates).
- [x] Scratch HAT instance stopped; its directory `$HOME/the-one-m41f1-hat` deleted after this debrief.
