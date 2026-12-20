# Flight Debrief: Seeing and stopping them

**Date**: 2026-12-20
**Flight**: [Seeing and stopping them](flight.md)
**Status**: landed (flight marked `completed` at this debrief)
**Duration**: 2026-12-19 (design) - 2026-12-20 (landed)
**Legs Completed**: 5 of 5 (four autonomous legs and the optional HAT)
**Plugin version**: 1.2.6

## Outcome Assessment

### Objectives Achieved

The operator can now watch a chat's sub-agents while they run, read any sub-agent's whole work, and stop one or all of them, in every window of the chat.

- **The live record (leg 1).** A content-free `subagents_changed` frame tells the chat's windows to re-read. The list route gained `?current=1` (the latest turn's runs, from the manager's `_turn_runs` record, with `activity`, running tokens, the per-run tool-call count and the limit), and the detail route gained `?after=` (new steps only, numbered by seq). Two stop routes were added (one run, all of a chat's runs), with a fix for the race where a stop met a run that was already finishing. A clean SIGTERM drains running sub-agents to `stopped_with_turn` (DD12). No line was added to `app.py` or `api.py`.
- **The dock (leg 2).** `App.ui.subagentDock` sits above the composer while any sub-agent of the latest turn is waiting or running. Each line shows the name, `model · Provider`, the state words with what it is doing and the elapsed time, and a Stop. The dock also has Stop all and a polite status node that announces endings.
- **The view (leg 3).** A read-only view takes over the chat pane, with Back to chat. It has its own transcript and turn-work renderer over a view-only context, follows the run live, offers Stop, and shows "This sub-agent is no longer available." for a deleted run.
- **The tool line and the header (leg 4).** The name on a `start_subagent` result line is a button that opens the view, matched by the handle in the result text and never by tool-call id. The turn's work header counts the turn's sub-agents ("· 3 sub-agents · 1 stopped"). The guide's `agents.md` and `overview.md` cover the new surfaces.
- **The HAT (leg 5).**
  - The operator walked the surfaces on a scratch instance with Claude Oauth and Ollama, and kept all of them.
  - The behavior test `subagents-watch-and-stop` passed 12 of 12 (run `2026-12-20-13-14-07`; steps 2 to 5 were rerun once after an Executor timing error).
  - Real providers confirmed: the running-at-once limit, Stop reaching two windows in under a second, a clean restart ending runs as "Stopped with the turn", and Back returning focus every time.

### Mission Criteria Advanced

- **The operator can see every sub-agent while it runs.** Met for a turn's sub-agents: the dock shows name, model, state, activity and time in every window, a window opened mid-run catches up, and "working" in the Chats list stays live.
- **The operator can read a sub-agent's whole work, then and later.** Met: the view shows task, steps, report and tokens, live and after a reload or restart, from the dock or the tool line.
- **The operator can stop one sub-agent or all of them.** Met: per-line Stop and Stop all; the agent carries on with what it has.
- **A sub-agent can run on any provider and model set up in the app.** Advanced: each line and the view name the model and provider. The HAT ran Claude Oauth and Ollama side by side.
- **Every ending is told plainly, and work done is kept.** Met for this flight's endings. The view shows the reason text when there is one. The HAT exercised a real `error` ending (a plan refusal), `stopped_by_operator` and `stopped_with_turn`.
- **Every new surface passes the project's existing gates.** Met: the static guards, inventory, ownership and area-size tests, a standard gate per leg plus a flight-level gate, the code Reviewer and the Accessibility Reviewer.

Flight 1's debrief recommendations, as carried into this flight:
- **Rec 1 (sibling surfaces):** done. GleepGlorp's agent view gained the setting (leg 1, DD13).
- **Rec 2 (make-room leg):** not needed. DD10 kept every line out of `app.py` and `api.py`.
- **Rec 3 (the record's shape):**
  - Done: running tokens and "Waiting for the model" (DD5), and the wording of the endings (DD6).
  - Deferred: the error kind (DD9).
- **Rec 5 (enumerating tests):** done (DD14).
- **Rec 6 (a behavior test):** done.

## What Went Well

- **Design reviews found the real problems early.**
  - **Architect cycles.** The two cycles found that tool-call ids repeat, so matching has to be by handle, and that the dock's set of runs was undefined. Cycle 2 then found that the manager forgets a run at `_release`, which led to the `_turn_runs` record.
  - **Leg 1's design review:** an explicit `message_indices` codec seam, and the rule that Stop all keeps the record.
  - **Leg 3's design review** changed seven things:
    - hiding by a class, not by `hidden`;
    - the `noContinue` and `reply:false` replay options;
    - the attribution `suffix` option;
    - the real close hooks;
    - an inert view root;
    - `_NOT_DRAWER`;
    - replay-all live with focus kept.

  The flight-end reviewers then found nothing blocking in one cycle, so no fix pass was needed.
- **Falsification was asked for and done.** Leg 1 falsified the race fix (×3) and the `?after=` equivalence (×2). Leg 3 falsified no Continue, no promoted report and the untouched parent turn. Leg 4 falsified the handle match: matching by tool-call id made the second button open the first run.
- **The enumerating tests named at design (DD14, squawk 0518's check) held.** Leg 3 changed one pin (the chrome-children list). Every other listed test, including the strict page-wide `[role='log']` and `.chat-chrome` queries, passed unchanged.
- **The content-free frame was safe to ship ahead of its reader.** Leg 1 sent frames that nothing read yet, and leg 2 read them, so the legs split cleanly with no flag.
- **The HAT earned its place.** The mock provider cannot fail, so run 1's plan refusal was the first real `error` ending anywhere: it closed one of leg 3's two test gaps, and the operator judged the error handling good. The behavior test confirmed DD12 on real providers.
- **Screenshot approval for the pieces with no board** was one round, both themes, in one artifact, with no changes requested.

## What Could Be Improved

### Process

- **The last leg's gate carried a leg-level query.** "Gate tiers" item 3 asks the last gate to carry a flight-level sentence written by the Flight Director. The Flight Director wrote leg 4's spawn prompt without one, and caught the omission only at commit time. Cost: one extra standard gate (about 6 minutes) before the commit.
- **The behavior test's first attempt at steps 2 to 5 failed on timing, not on the product.**
  - **Light task.** The step-2 task let the Ollama run finish in about 30 s, before window 2 could join or Stop could be pressed.
  - **Window 2 sent to the wrong page.** The Executor read the chat id while the URL still read `~new`.
  - **Cost.** One rerun of four checkpoints in a new chat.
  - **The fix, now in the spec:** a heavier task, window 2 joining on the chat id, steps 2 to 5 and 9 to 10 performed as continuous groups, and the last dock capture before the kill.
- **The HAT prompt used bare file names.** File tools resolve a bare name against the server's working directory, not the workspace, so run 1's two Ollama sub-agents were refused by the allowlist. The refusal itself was correct behaviour. The behavior spec now gives full paths, and the plan-token model limit is a precondition.
- **The Executor broke a run rule.** It stopped its own helper script with `pkill -f` (rule 8). Nothing outside the script was hit; the Orchestrator checked. It also deleted one evidence file after a naming slip.
- **Leg 4's dependency on leg 3's data was found only at the citation re-check.** The current-set map is rebuilt per read, so tool lines from older turns needed a history map. The re-check before `ready` caught it, as designed. Naming the data dependency in both legs at design would have caught it a step earlier.

### Technical

- **Read-only mode is spread over four flags.** `turnWork.replay` gained `noContinue`, `reply`, `replyTs` and `replySuffix` (`static/js/areas/chat/turn-work.js`). They are backward compatible. If a third consumer appears, fold them into one `mode: 'readonly'`.
- **The view's stub context is the most likely home of a latent bug.** The `chatState` stub answers the parent chat's id (`static/js/areas/chat/subagent-view.js`). Anything that later keys behaviour on `chatState` (copy, search, widget keys) will silently serve the parent's state to the view. Images and widget keys under the parent id were accepted at leg 3.
- **Two renderers must stay in step.** The chat and the view now drive `turn-work.js` and `transcript.js` through two wirings. A change to the chat's turn work needs a check in the view. The view's flow tests are the guard today; there is no shared-render contract test.
- **`_turn_runs` is in memory.** It keeps one record per chat and is cleared only by delete, reset, agent stop and the test reset, so it grows by chat, bounded per chat. After a restart it is empty, so the dock shows nothing (correct today). Flight 3 breaks its premise that a turn owns its runs.
- **The client keeps two maps.** `subagents.js` holds the current set `byHandle` and the history `all`, and every lookup consults both. Consider one map.
- **Stop all's count can overstate by one.** It returns the live runs snapshotted before the stop (`manager.py` `stop_chat`; `subagents_api.py`), so a run already finishing is counted. The UI does not show the number. Squawk 0523.
- **The dock's truncated name has no full-name hover** (Accessibility Reviewer, non-blocking). The full name is in the accessible name and the view's heading. Squawk 0522.
- **Endings are announced only by the dock's status node, even while the view is open.** That works because the dock keeps re-reading. The coupling is not commented or pinned.
- **Shutdown timing.** `drain` waits 3 s while a close may take up to 5 s (`manager.py` `drain(wait_seconds=3.0)`, `close_timeout_seconds = 5.0`). The stop path writes each ending before the close, so an ending is not lost; only a slow `aclose()` may be cut by exit. It matters more once runs outlive the reply (Flight 3).
- **Two older defects seen in the HAT, not this flight's code:**
  - **The error flag on refused tool calls.** A tool that returns its refusal as a string is stored with `is_error: false` (`the_one/agent/core.py`, the normal `ToolResult` path; "tools return strings" is the convention). Changing this touches how every tool's errors render and reach the model, so it needs a design call.
  - **The plan-token provider's model list** offers models the plan then refuses (Haiku 5.5).
- **Area module sizes.**
  - `areas/chat/turn-work.js` 606 (+64), `transcript.js` 576, `instance.js` 560, `subagent-view.js` 522, `subagents.js` 352, `ui/subagent-dock.js` 257.
  - `subagents/manager.py` 448, `db/_subagent_runs.py` 468 (+104), `subagents_api.py` 260.
  - All under 800. `turn-work.js` has the least room.

### Documentation

- `the_one/agents.md` gained the dock, view and tool-line sections and the "no manager call or frame inside a `write_transaction`" convention. Not yet written down:
  - the "content-free frame, then a re-read" pattern, with the rule that **every** path that changes runs, deletes and resets included, sends the frame after its transaction (leg 1 omitted `reset_chat`; leg 3 added it);
  - "hide by a class on a container whose children rewrite their own `hidden`";
  - "re-render by replay with focus kept by index" (`subagent-view.js`);
  - the view-only context's field list.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| DD8 amended: a same-id re-join and the parent's turn ending do not close the view | Leg 3 design review; the operator's "does not persist" was about navigation | Yes: write a close list as "leaves the chat" against "the chat's connection or turn changes" |
| `reset_chat` gained `notify_changed` in leg 3 | Leg 1's call-site list named endings, undo and orphans but not deleted rows | Yes: "every path that changes runs sends the frame" |
| Leg 4 kept a client history map | The current-set map is rebuilt per read and holds only the latest turn | Yes: name cross-leg data dependencies in both legs |
| `?after=` numbering by an explicit per-message index, not an offset | Leg 1 design review: an offset mis-numbered a slice with a gap | No (a one-off correction) |
| Flight-level gate run separately before the commit | The last leg's gate carried a leg-level query | No (an omission; see Methodology Observations) |
| No fix pass after the flight review | Both reviewers confirmed in one cycle; non-blocking items deferred to squawks | Yes, when the items are squawk-sized: the reviewed diff stays the committed diff |
| Behavior-test checkpoints grouped (2-5, 6-8, 9-10) and the step-5 wait observed by the Executor | Live runs end while a verdict is pending; the Validator may not drive the Executor's windows | Yes for this spec (now in it) |
| A scratch sign-in link printed at the operator's request | The operator asked for a link; a single-use, minutes-long handoff on a scratch instance | No: offer a command the operator runs in their own terminal first |

## Key Learnings

- **A design review on a high-risk leg found more than the flight-end reviewers.** Leg 3's review changed seven things; the flight review found nothing blocking. Keep per-leg reviews for legs that touch the live chat or a lifecycle.
- **A content-free frame plus a re-read keeps the server simple and the safety argument short:** the frame tells a window nothing it could not read with its own credential. The cost moves to completeness: every path that changes runs must send it.
- **Match by an id derived from content you control (the handle), never by an id a provider assigns.** Falsification showed the bug that tool-call ids would have caused.
- **The mock provider cannot produce an `error` ending,** so the error path had only a mocked-detail test until the HAT. Squawk 0525 adds a mock option for it.
- **Real-provider behavior tests need slow work on purpose.** A fast local model finishes before a second window or a Stop can act. Write the task so the run outlasts the setup, and act on the chat id as soon as it exists.

## Test Metrics

Source: the flight's last gate, reused per `.flightops/agent-crews/flight-debrief.md` "Test metrics: reuse the flight's gate". The gated tree is commit `b682c669` (fingerprint `bf678d2f…`, equal before and after). The later commit `a3d8e4b4` touched only `missions/` and `tests/behavior/*.md`, which no test reads.

- **Flight-level standard gate** (Chromium, load 0.43 before):
  - Unit tier: 15,032 passed, 17 skipped, 226.99 s.
  - Browser: `PARALLEL_RESULT rc=0 total=65s lanes=3 engines=chromium failed=-`; 100 of 100 cases passed (the capped set).
- **Per-leg gates:**
  - Unit: 15,027, 15,030, 15,031 and 15,032 passed, 17 skipped each. Browser: 100 of 100 each.
  - Leg 3's first gate failed on a raw `#chats/` hash in its new test (`tests/test_nav_helper.py`).
  - Leg 4's first gate failed on a tool name in a static JS comment (`tests/test_subagents_tool_wiring.py`).
  - Both were guards doing their job; each cost one extra gate run.
- **Against Flight 1** (its debrief):
  - Unit: 14,878 passed, 17 skipped, 215 s → 15,032, 17 skipped, 227 s (+154 tests, +12 s). This flight added about 38 unit test functions (two new files with 33, plus a few in existing files). The rest of the delta came from parametrized cases and from work merged to `main` between the flights.
  - Skips: 17 in both, the expected count under `THE_ONE_TEST_NETNS=1`.
- **Added this flight:** 6 new test files.
  - Unit: `test_subagents_live_api.py`, `test_subagents_live_record.py`.
  - Browser: `test_ui_subagent_dock_contract.py`, `test_flow_chats_subagents_dock.py`, `test_flow_chats_subagent_view.py`, `test_flow_chats_subagent_tool_line.py`.
  - Cases in existing files: the message and turn-work contracts, the store, and the start tool.
  - The dock's contract file (DOM shape) and flow file (behavior) overlap in intent but not in what they assert. No test was made redundant.
- **Flakes:** none observed in this flight's gates.
- **Full-suite metrics and lane budgets:** not measured this flight (no release gate), as with Flight 1. The next both-engine reading is the `make gate-release` before Mission 41's release tag.
- **Selector warnings:**
  - The test map does not hold Flight 1's files (`_subagent_runs.py`, `_subagents_wiring.py`, `subagents_api.py`, `driver.py`, `manager.py`).
  - The per-test store has 2,089 of 2,129 functions stale.
  - A `make test-map` on `main` after this merges needs the operator's OK (about an hour of load).

## Methodology Observations

Plugin version 1.2.6 for all of these.

1. **agentic-workflow, Phase 2b (Developer spawn for the last leg): nothing in the skill prompts the flight-level gate sentence.**
   - What happened: the project's "Gate tiers" item 3 says the last leg's gate carries a flight-level query written by the Flight Director. The Flight Director wrote leg 4's spawn prompt from the standard Implement adaptations and gave it a leg-level query. The miss was noticed only at the commit step.
   - Expected: the skill's 2b (or 2c on "if this was the last autonomous leg") to say that the last leg's spawn carries the project's flight-level gate requirement, when the project defines one.
   - Cost: one extra Developer spawn and one standard gate (about 6 minutes) before the commit.
2. **behavior-test, Phase 4 (checkpoint loop): "judge before advancing" conflicts with checkpoints that act on the same live runs.**
   - What happened: steps 2 to 5 act on sub-agents that finish within seconds to minutes. Waiting for the Validator between them would let the runs end before steps 3 and 4 could act. The Orchestrator grouped the checkpoints into one Executor turn, with a report per step judged separately, and recorded why.
   - Expected: the skill to allow grouping time-coupled checkpoints, with per-step reports, as a named option.
   - Cost: none extra (the rerun was caused by Executor timing, not by the grouping), but the deviation from the skill's loop had to be argued in the run log.
3. **behavior-test, Phase 4 and the crew file's wait-point rows: the Validator observes a wait point, but its fresh observations must not touch the Executor's windows.**
   - What happened: step 5 needed "the dock goes away in both windows", which only the Executor's two browser contexts can show. The Orchestrator had the Executor watch the wait read-only and the Validator judge from that evidence.
   - Expected: the skill to say who watches a wait point when the observable lives in the Executor's apparatus.
   - Cost: a judgment call recorded in the run log.
4. **behavior-test, run rules: rule 8 ("PIDs, stopped by PID only") was broken despite being in the Executor's prompt.**
   - What happened: the Executor stopped its own helper script with `pkill -f`.
   - Expected: nothing from the skill. This is recorded so a later sweep can count how often a written rule is not enough (Flight 1's observation 6 was the same shape: backgrounded `sleep` timers despite a written rule).
   - Cost: an Orchestrator check that the server and browsers survived.
5. **agentic-workflow, Phase 2a (leg design): the citation re-check before `ready` caught a cross-leg data dependency, as designed.**
   - What happened: leg 4 was drafted while leg 3 ran. Its re-check against the landed code showed the handle map is rebuilt per read, so leg 4 needed a history map.
   - Expected: what happened. Recorded as a working instance of the rule, with one gap: the dependency could have been named in both legs at design.
   - Cost: none.
6. **Squawk 0518's design-review checks (sibling surfaces, enumerating tests), given by prompt while PR #450 is unmerged, worked.**
   - What happened: DD13 listed every sibling surface, and DD14 named the enumerating tests. Only one pin changed in the flight.
   - Cost: none.

## Recommendations

1. **Flight 3 should redefine "the chat's runs" before building on it.** `_turn_runs` assumes a turn owns its runs, and Flight 3 breaks that (runs left running after the reply, the wake turn, the Background badge). Decide:
   - what the dock shows when a self-started turn replaces the record;
   - whether "working" in the Chats list means a turn or a background run (DD12's browser test is written to break when this changes; change it on purpose);
   - whether the 3 s drain against the 5 s close needs widening;
   - whether a restart needs a stored read for the badge.
2. **Write the two client patterns into `the_one/agents.md` Project Conventions.** "A content-free frame, then a re-read; every path that changes runs, deletes and resets included, sends it after its transaction", and "hide by a class on a container whose children rewrite their own `hidden`". Also record the view-only context's field list, with a test that pins it (the most likely home of a latent bug).
3. **Add an error kind beside the free-text reason** (DD9, deferred twice now) when Flight 3 or 4 next touches endings. The HAT's plan refusal read only "Ended with an error" in the dock. Squawk 0525 (a mock that can fail) makes it testable.
4. **If a third consumer of read-only turn rendering appears, fold the four `replay` flags into one mode,** and add a contract test that renders the same events through the chat's and the view's paths.
5. **Rebuild the test map on `main` after this flight merges** (the operator's OK; about an hour of load), so the standard gate can pick tests for Flight 1's and Flight 2's server files.

## Action Items

- [ ] Operator: merge PR #451 (this debrief is on its branch) and PR #450 (squawk 0518).
- [ ] Operator: approve `make test-map` on `main` after the merge (recommendation 5).
- [ ] Squawk 0522 (`routine`, open): the dock's truncated sub-agent name has no full-name hover.
- [ ] Squawk 0523 (`routine`, open): Stop all's `stopped` count includes a run that was already finishing.
- [ ] Squawk 0524 (`routine`, open): no test covers Back's last focus fallback (the view's log).
- [ ] Squawk 0525 (`routine`, open): the mock provider cannot end a run with an error.
- [ ] Flight 3 design: recommendation 1; recommendation 3; squawk 0515 (left for its deleted-chat question).
- [ ] Next touch of tool errors (needs a design call, not a squawk): a tool's returned refusal stored with `is_error: false`.
- [ ] Next touch of the plan-token provider: its model list offers models the plan refuses.
- [ ] Documentation (with Flight 3, or a servicing squawk): recommendation 2.
- [ ] Stop the scratch instance on port 8491 (PID 2451795) and delete `$HOME/the-one-m41f2-hat` once the debrief is merged.
