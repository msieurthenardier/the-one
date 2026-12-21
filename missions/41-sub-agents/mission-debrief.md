# Mission Debrief: Sub-agents

**Date**: 2026-12-21
**Mission**: [Sub-agents](mission.md)
**Status**: completed
**Duration**: 2026-12-17 (mission planned, Flight 1 designed) to 2026-12-21 (Flight 3 merged as #452). Flights merged as #443, #451 and #452.
**Flights Completed**: 3 of 3 planned flights. Optional Flight 4 (alignment) was not flown: the operator skipped it on 2026-12-21 and dropped its inputs (see Overall Outcome).
**Plugin version**: mission-control 1.2.6

Sources:
- the mission, the three flight specs, logs and debriefs, and the three behavior-test run logs;
- an Architect review of `main` at `4b573043` (Sonnet, read-only; claims marked as checked against code or taken from a debrief);
- a short operator interview (2026-12-21);
- the Flight Director's own checks of `main`.

## Outcome Assessment

### Success Criteria Results
| Criterion | Status | Notes |
|-----------|--------|-------|
| An agent can hand a task to a sub-agent and use what comes back | **Met** | Flight 1: HAT steps 1-3 and 5, unit and browser flows, Haiku 20/20 on the sub-agents eval set. |
| Several sub-agents run side by side, up to the limit | **Met, one recorded exception** | Flight 1 HAT step 5: four started at limit 2, never more than two running. A tool that swallows its cancel can briefly leave one more alive than the limit (`manager._stop_tail` frees the slot after its 5 s close). This is recorded in `the_one/agents.md` and not bounded. |
| A sub-agent can run on any provider and model set up in the app | **Met** | Real runs on Claude OAuth and Ollama side by side (Flights 2 and 3). The dock and the view name the model and provider. A wrong model name fails at the first call with the provider's own text. The operator found that plain enough (Flight 1 HAT). |
| A sub-agent never has more reach than its parent | **Met in code and review** | The threat model was updated in Flight 1. The refused set and identity were reviewed, and the eval safety cell scored 60/60 across three models. The HAT's look at reach (Flight 1 step 4) was skipped by the operator. |
| The agent can leave sub-agents running and be woken when they return | **Met** | Flight 3. Behavior test `subagents-background-wake` passed 9/9. A return handed into a turn the operator started is covered by the unit and browser tests; the live run did not reach it. |
| The operator can see every sub-agent while it runs | **Met** | Flight 2: the dock in every window, catch-up on open or reload, and "working" in the Chats list. Flight 3 added background runs to the dock, header and list. |
| The operator can read a sub-agent's whole work, then and later | **Met** | Flight 2's view, live and after reload and restart, opened from the dock or the tool line. Flight 1 deletes the record with the chat. |
| The operator can stop one sub-agent or all of them | **Met** | Stop ends the turn and its runs (Flight 1). Per-line Stop and Stop all (Flight 2). Background runs stop without starting a turn (Flight 3, behavior step 9). |
| Every ending is told plainly, and work done is kept | **Met** | All nine endings are worded for the agent and the operator, and work is kept on every ending. A restart ends runs as `interrupted` (unclean) or `stopped_with_turn` (clean). Seen live: done, both operator stops, by agent, with turn and error. The others are covered by tests only. An error reads "Ended with an error" and the reason text, with no kind; the operator dropped the error kind. |
| It is off until the operator turns it on, per agent | **Met** | Off by default after upgrade. Turned on per agent in a Sub-agents section on the Tools tab, also listed in the agent drawer and GleepGlorp's agent view. Not a built-in tool. |
| Every new surface passes the project's existing gates | **Met at every flight's gate** | Static guards, inventory and ownership tests, a gate per leg and per flight, and the Accessibility Reviewer on each UI leg. The operator checked both themes and the smallest window in the HATs. A both-engine `make gate-release` runs on the release branch before the v1.6.0 tag. |

### Overall Outcome
- **The mission delivered its outcome.** An agent with the setting on can now:
  - split work across throwaway sub-agents on any configured model;
  - wait for them, or leave them running and be woken when they return;
  - be watched, read and stopped by the operator at every stage.

  It took three flights in five days, with no flight added or dropped from the original plan apart from the optional alignment flight.
- **The goal held to the end.** Flight 3's planning took several rounds to settle what "left running" meant. The operator's own restatement ("like Claude Code does it today") settled it, and the shape did not move after that.
- **Flight 4 was not flown, and its inputs were dropped** (operator, 2026-12-21). The three items were:
  - the check-in text offering "stop" as readily as "wait";
  - the twice-deferred error kind;
  - seeing the 20-turn cap line live.

  They are recorded here as considered and dropped, not carried. If a later change to sub-agent endings or the check-in text brings one back, Flight 3's debrief has the evidence.
- **Operator retrospective:** autonomy and check-ins were "About right", and "Nothing major" would change if starting over.

## Flight Summary
| Flight | Status | Key Outcome |
|--------|--------|-------------|
| 1. The engine | completed (#443) | Manager, driver, four tools, the sub-agent prompt, a record beside the chat (schema 64), nine endings, and the per-agent setting. One approved loop change: a tool declares its own time limit. Evals baselined. Grew from 6 to 9 legs. The HAT added the drawer line and the Prompts block. |
| 2. Seeing and stopping them | completed (#451) | Content-free `subagents_changed` frame, `?current=1` and `?after=` reads, the dock, the read-only view, the clickable tool line, and the header count. No line added to `app.py` or `api.py`. Behavior test 12/12. One review cycle with no fix pass. |
| 3. Sub-agents left running | completed (#452) | The hold as the single turn-end decision point, the background set, claim-and-release delivery, the wake scheduler, check-ins, the 20-turn cap, the wake line, the Background badge and list text. Evals re-baselined on seven scenarios. Behavior test 9/9. One HAT look-and-feel fix. |
| 4. Alignment *(optional)* | not flown | Operator's call; inputs dropped. |

**Patterns across flights:**
- **Flight 2 went smoothest.** It had the narrowest risk (UI on a fixed event shape). Flight 1's forward notes were acted on at its design, and its leg 3 design review changed seven things before code.
- **Flights 1 and 3 carried the lifecycle risk** (cancel, pause, resume, turn end). Both drew the heavy review load:
  - Flight 1 split three legs at leg design.
  - Flight 3 needed two Architect cycles, the first with nine high findings.
  - Every high finding in both was about how a turn or run ends.
- **The forward-notes chain worked.** Each flight debrief's recommendations were picked up by the next flight's design and closed or deliberately deferred: sibling surfaces, the record's shape, the compare-and-set delivered mark, and "the chat's runs" redefined.

## What Went Well
- **Design reviews caught the expensive mistakes before code.** Across the mission:
  - leg 4's four cancel holes (Flight 1);
  - matching by handle, not by tool-call id, and `_turn_runs` (Flight 2);
  - the hold's nine high findings (Flight 3).

  The flight-end reviews found little after these.
- **The engine stayed outside the frozen loop.** One approved change to `agent/core.py` (a tool's own time limit). Everything else came in through factory hooks and new modules: `the_one/subagents/`, `_subagents_wiring.py`, `_subagents_wake.py` and `subagents_api.py`, all under 800 lines.
- **Contracts that make races harmless:**
  - first ending wins;
  - a late write for a vanished run ends quietly;
  - record the stop first, wait second;
  - claim by compare-and-set.

  Every race found later had a defined, harmless outcome. Four of these are now in `the_one/agents.md` Project Conventions.
- **Squawk 0518's checks paid off within the mission.** After Flight 1 missed two sibling surfaces, the design crew prompts gained "list the sibling surfaces" and "name the tests that enumerate a shared page". Flights 2 and 3 missed none, and only the pins they named moved.
- **Behavior tests on real providers found what the mock could not.** These were the first real `error` ending (Flight 2), DD12's clean-restart ending on real models, and the first live `stopped_by_agent` (Flight 3).
- **Evals kept the platform text honest.** Each tool-text change landed against `m41-subagents.json` with its token cost (+716 offline in Flight 1, +783 in Flight 3), and the safety cell held at 60/60.
- **Autonomy was well calibrated** (operator: "About right"). The operator made the design calls, board choices and HAT keep-or-change calls. Bookkeeping, squawks and test setup were the Flight Director's.

## What Could Be Improved
- **Lifecycle edges were not specified at flight level.**
  - Flight 1 grew from 6 legs to 9.
  - Flight 3's first Architect cycle needed rework.
  - The cause both times was cancel, pause, resume and turn-end cases first worked out at review.

  A state table of every ending against every path, written at flight design, would have moved this earlier.
- **Written process rules did not hold for spawned crew.** Each of the three flights had at least one breach:
  - background `sleep` timers (Flight 1);
  - `pkill -f` (Flight 2);
  - `pkill` again despite a named warning (Flight 3);
  - a Developer running tests alongside its own gate (Flight 3).

  Squawk 0532 proposes a hook for pattern kills.
- **Gate signals were misread or missing at three points:**
  - The Flight Director ran a full gate itself (Flight 1). The operator then ruled that a Developer runs every gate.
  - The last leg's gate carried a leg-level query (Flight 2).
  - Two "all passed, never exited" gates were recorded and passed over (Flight 3). They were a leaked db singleton that later hung the final gate.
- **Behavior specs over real models named one model for every step.** Twice a fast or slow model sent a step down a path the spec did not expect, and a group of checkpoints was rerun:
  - Flight 2: a light task finished before the second window joined;
  - Flight 3: a slow model outlasted the check-in.
- **Size ceilings were raised flight by flight.**
  - `app.py` went from 4,029 to 4,115 lines, and `api.py` to 4,866. Both are now exactly at their ceilings (`tests/test_python_module_size.py`).
  - Each raise was small and justified, but the mission's growth landed in the two biggest files again.
- **The whole suite was never run on a final commit during the mission.** Flight 1's full gate predates its fix pass and HAT changes. Flights 2 and 3 used standard gates. The release gate is the first both-engine run since Flight 1, and it runs now.

## Lessons Learned
- **Technical:**
  - **Put one decision point at a lifecycle boundary.** Flight 3's hold decides how every web turn ends. It survived five legs, a gate hang and the HAT unchanged, because every later rule hung off it.
  - **Two records answering "which runs belong to this chat" drift.** `_turn_runs` (the dock's display record) and the background set (the lifetime fact) are kept in step by hand from four call sites (Architect, checked against code). Fold them together the next time either changes.
  - **Stored message marks multiply readers.** The wake mark is the third special-cased mark after routine and proposal. It is threaded by hand through the codec, replay, search and the outside reader. A small registry of marks would make the next one cheap.
  - **A process-wide connection bound to one event loop turns a test leak into a hang** once new code awaits it from another loop (Flight 3's scheduler).
- **Process:**
  - **Act on the forward notes.** Each flight's debrief recommendations became the next flight's design inputs, which is why Flights 2 and 3 started with fewer unknowns.
  - **Rules for spawned crew need mechanisms.** A rule that is broken twice after being written down gets a hook or a test, not a stronger sentence.
  - **When a real model's speed picks the path, behavior specs name the timing per step,** list every acceptable outcome, and name the mock-backed tests that cover the paths a live run cannot reliably reach.
- **Domain:**
  - **The check-in invites stopping.** At a short interval a real agent stopped a slow but progressing run. At the 900 s default this is rarer. The operator chose not to pursue it.
  - **A local model that loads slowly looks like a hang** without "Waiting for the model" (Flight 2 DD5). Every new surface that shows a run should keep that state.

## Reusable Patterns
Already in `the_one/agents.md` Project Conventions (Architect, checked against code):
- `first-ending-wins`
- `stop-by-recording-first-then-waiting`
- `tool-declares-its-own-time-limit`
- `operator-owned-setting-mirrors-its-sibling`
- `content-free-frame-then-reread`

Documented only inside the Sub-agents feature section, worth promoting to conventions:
- **The single turn-end decision point (the hold):** the clean flag set last in the `try`, the end called once per hold, and the turn-ended notice sent after the lock.
- **Claim by compare-and-set** for a mark two waiters can race for (`claim_delivered`).
- **"Every path that changes a pushed state sends the frame"**, enumerated at design, including delete, reset and the cap's flips.
- **"A test that opens a process singleton closes it"** (today only in the conftest guard's docstring).

## Documentation Updates
- `the_one/agents.md` Project Conventions: the four patterns above.
- `CLAUDE.md`: the unit skip count under `THE_ONE_TEST_NETNS=1` already reads 17. Squawk 0505, which reported 16, is completed.
- No README change: the release notes (`docs/releases/v1.6.0.md`) describe the feature for users, and the app guide was updated in each flight.

## Methodology Feedback

Plugin 1.2.6 throughout. Each item restates observations already in the flight debriefs; the sweep should count each occurrence once.

### Local fixes (this project's own files)
- **Sibling surfaces and enumerating tests** (Flight 1, observation 1). Fixed in this project's design crew prompts by squawk 0518 (#450). Flight 2 (observation 6) and Flight 3 (DD13, DD14) show it held.
- **The debrief's "run the full suite"** (Flight 1, observation 7). This project's crew file now lets a debrief reuse the flight's last gate when the tree has not changed. Flights 2 and 3 did so at no cost. Squawk 0521 (open) covers the remaining wording.
- **Pattern kills by the behavior-test Executor** (Flight 2, observation 4; Flight 3, observation 2). Squawk 0532 adds a project hook and an Executor prompt line.

### Local lessons
- **Grouping time-coupled checkpoints and rerunning a group** (Flight 2, observation 2; Flight 3, observation 3). Two of three flights did this. It cost nothing beyond arguing it in the run log, so it is not a methodology observation by the cost rule.
- **Who watches a wait point when the observable is in the Executor's apparatus** (Flight 2, observation 3). This was a judgment call, with no cost.
- **The citation re-check before `ready` caught a cross-leg data dependency** (Flight 2, observation 5). The methodology working as designed.

### Methodology observations
1. **Spawned crew break process rules written in their prompts.**
   - Skills and phases:
     - agentic-workflow, Phase 2b (Developer spawns);
     - behavior-test, run rules (Executor).
   - **Recurrence: 3 of 3 flights.**
     - Flight 1, observation 6: background `sleep` timers.
     - Flight 2, observation 4: `pkill -f`.
     - Flight 3, observation 2: `pkill`, after the prompt named the earlier breach.
     - Flight 3 also had a Developer running tests alongside its own gate (Process notes; not numbered as an observation).
   - What happened: each rule was in the crew prompt, and each was broken once in each flight.
   - Expected: the methodology to say which rules need a mechanism (a hook or a guard test) rather than prompt text.
   - Cost:
     - three duplicate reports;
     - two Orchestrator checks that nothing else was hit;
     - one gate whose timing could not be trusted.
2. **Behavior specs over real-model timing do not name timing per step.**
   - Skill and phase: behavior-test authoring (AUTHORING.md), which flight Phase 5 consults.
   - **Recurrence: 2 of 3 flights** (both that ran a real-model behavior test).
     - Flight 2: the light task finished before the second window joined (Process notes).
     - Flight 3, observation 1.
   - Expected: the authoring guide to ask, for a step decided by a race between real processes, which timing it needs and what every acceptable outcome is.
   - Cost: a rerun of a checkpoint group each time (steps 2-5 in Flight 2, steps 2-6 in Flight 3).
3. **The flight's gate is thinly specified in agentic-workflow.**
   - Skill and phase: agentic-workflow, Phases 2b to 2d.
   - **Recurrence: 3 of 3 flights, each a different shape; count each as a single occurrence of its own shape.**
     - Flight 1, observation 5: the skill names no one to run the gate.
     - Flight 2, observation 1: nothing prompts the last leg's flight-level gate query.
     - Flight 3, observation 4: a gate that never exits is not treated as failed.
   - Expected: the skill to say who runs the flight gate, what query or scope the last leg's gate carries when the project defines one, and that a gate that does not exit has failed.
   - Cost:
     - Flight 1: none on results, plus a new operator rule.
     - Flight 2: one extra gate, about 6 minutes.
     - Flight 3: two fix passes, two re-reviews and three gates, about 30 minutes.
4. **Lifecycle-heavy flights are sized and specified too late.**
   - Skill and phase: flight, Phase 4 (design decisions) and Leg Identification.
   - **Recurrence: 2 of 3 flights.**
     - Flight 1, observation 2: six legs became nine.
     - Flight 3, observation 5: two Architect cycles, the first needing rework.
   - What happened: cancel, pause, resume and turn-end cases were first worked out at leg or Architect review, and legs bundled two risk kinds.
   - Expected: the flight skill to ask for a state table of endings against paths, and to split by risk kind, when a flight changes a lifecycle.
   - Cost:
     - three rounds of leg renumbering;
     - a full Architect rework cycle;
     - the Flight Director's rewrite between cycles.
5. **Single occurrences** (see each flight's debrief):
   - an operator-run HAT's place against review, commit and debrief is not stated (Flight 1, observation 3);
   - whether a change built inside a HAT gets the Reviewer is not stated (Flight 1, observation 4);
   - copy in a behavior spec is not named as part of the contract a HAT change can break (Flight 3, observation 6).

## Action Items
- [ ] **Release v1.6.0** (operator-approved order, 2026-12-21):
  - this branch carries the debrief, the version bump and `docs/releases/v1.6.0.md`;
  - a Developer runs `make gate-release` here;
  - the operator merges and pushes the tag `v1.6.0`;
  - a Developer runs `make test-map`, then `make test-map-per-test`, on `main`.
- [ ] **`/mission-control:routine-maintenance`** at this mission boundary, when the operator chooses. Design items to bring:
  - the `app.py` extraction: turn bodies and session payload builders;
  - the db connection singleton: loop-scoped or injected;
  - folding `_turn_runs` and the background set together;
  - a registry of message marks;
  - a retention bound for `subagent_steps`: background runs have no time limit and every step is kept until the chat goes;
  - capping or paging the run detail route.
- [ ] **Squawks open from this mission:** 0514, 0516, 0517, 0522, 0524, 0525, 0526, 0527-0533. Highest value first:
  - 0532 (pattern-kill hook);
  - 0529 and 0528 (test isolation and the timeout);
  - 0533 (behavior spec timing).
- [ ] **`the_one/agents.md` Project Conventions:** the four patterns under Reusable Patterns.
- [ ] **Not logged, need a design call when next touched:**
  - a tool's returned refusal is stored with `is_error: false` (`agent/core.py`; it changes how every tool's errors reach the model);
  - the Claude plan provider lists models the plan then refuses (Haiku 5.5; which models a plan allows is not known from its listing).
- [x] Flight 4 inputs considered and dropped (operator, 2026-12-21).
