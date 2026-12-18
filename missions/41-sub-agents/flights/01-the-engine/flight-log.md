# Flight Log: The engine

**Flight**: [The engine](flight.md)

## Summary

In flight. Leg 1 `make-room` is with a Developer.

### Flight Director Notes

- 2026-12-17: execution started on the operator's word ("mark it as ready and begin agentic workflow"). Crew file `.flightops/agent-crews/leg-execution.md` loaded and well-formed (Crew, Interaction Protocol, Prompts). Flight `ready` -> `in-flight`; mission `planning` -> `active` (the operator approved the mission on 2026-12-17).
- Branch `flight/01-the-engine` cut from `origin/main` at `8150cea1` after a fetch. `main` had moved two commits past the survey commit `46c5a87f`: the squash of sortie 30 (same tree) and `doodlebug.toml` plus one `CLAUDE.md` line. No surveyed source file changed, so the flight's citations stand.
- Leg 1 `make-room`, risk tier **low**: moves only, no schema, no interface a consumer sees, no lifecycle or cache change; the moved listing code handles provider keys but its behaviour does not change, and the route's existing tests are the net. The Architect's cycle-1 review already confirmed the three moves are behaviour-free. No per-leg design review; the flight-end Reviewer covers the code.
- Leg 1 design choices (Flight Director): the purge loop stays in `app.py` because `tests/test_chat_history_purge.py` monkeypatches `app_mod._chat_history_purge_task`; only the catalog refresh section moves (about 44 lines net). Leg 4 keeps its `app.py` call sites to one line each, and may raise the ceiling with a reason if that is still short. The factory will drop under 800 lines, so its `ALLOWANCE` entry is removed, and leg 3 re-adds one with a reason only if it must.
- Leg 2 `setting-and-record` drafted while leg 1 ran (status `planning` until leg 1 lands and its citations into `api.py` are re-checked). Risk tier **high**: a schema migration, operator-owned fields on a security-sensitive surface, and a new route. It gets a Developer design review before implementation.
- Leg 2 design calls (Flight Director):
  - **The limit field is disabled while the switch is off** (value kept). DD15 had said it stays editable; the approved mockup 4B's caption says it is disabled. The mockup is the approved surface, so DD15 is corrected. Reported to the operator; reversible at the HAT.
  - DD12 refined: `last_seq` on the detail response; 200-character previews in the list; the per-chat index is the unique `(session_id, seq)`; run ids are `sub_` plus 16 hex; one fixed 404 for every miss.
  - The store in leg 2 holds only what leg 2 uses (create, append an encoded step, reads, per-chat delete, the setter). State transitions and what an encoded step holds (the image placeholder) are leg 3's.
  - A bad limit is caught in the browser before any request, with the server's 422 as the backstop.
- Leg 1 landed (`[LAND:leg]`, 2026-12-17). Spot-checked by the Flight Director: `factory.py` 748, `api.py` 4846, `app.py` 4029 lines, the route body is the lookup, one call and the error translation, `model_listing.py` imports nothing from `interfaces/`, no test process left on the host. Its gate's last line did not ask for `make gate-full`. One thing for the flight Reviewer: a `patch("the_one.agent.factory.settings")` in `tests/test_search_tools.py` no longer reaches the moved function (the Developer reports the test still passes for the right reason; the patch line is now inert).
- Leg 2 design review, cycle 1 (Developer, Sonnet, read-only): **approve with changes**. Two high findings, both on the Tools-tab half: the section's wiring list missed four places the Connectors section is wired (so Cancel would not have dropped a staged change), and the leg claimed an accessibility audit, a two-theme contrast check and a narrow-window check that no Tools-tab flow runs today. Medium: `api.py` has no spare lines after leg 1; the 422 message wording, the preview length and the `after` parsing were under-specified; whether purge should checkpoint the WAL. It recommended splitting the leg.
- **Leg 2 split in two (Flight Director, on the review's advice).** Leg 2 `setting-and-record` is now the backend only (migration, store, fields and guards, the three routes); new leg 3 `tools-tab-section` is the section, its save wiring, the guide, the registry and the browser flow. The later legs move down one: 4 `engine`, 5 `turn-wiring`, 6 `evals`, 7 `hat`. The flight spec's leg references are updated (it now names the later legs by slug). Cost of the split: one more gate run. Nothing in the section depends on a half-done backend.
- Review answers folded into leg 2: no extra WAL checkpoint for deleted runs (a step is text, like a chat's messages); `/reset` stays in `turn-wiring`; `append_step` returns `None` for a run that is gone; the route accepts pydantic's own 422 messages (the browser turns them into plain words); previews are 200 characters in all; `after` is parsed by hand; unknown keys ignored and `null` treated as absent, as the Routines route does; the chunked delete's size estimate does not count step text (recorded in `agents.md` as a known gap).
- Leg 2 re-review skipped: the changes are the review's own named fixes plus a scope cut, nothing new in design. Leg 2 marked `ready` and handed to a Developer (Sonnet).
- Leg 3 `tools-tab-section` drafted (status `planning` until leg 2 lands and its route shapes are re-checked). Risk tier **high** (it changes the agent editor's shared Save flow, which the Connectors section also rides). Its design review is the leg 2 review above, which read the editor code when the two were one leg; its findings are folded in: `setAgent(agent, {revert})` on the handle and the four missed wiring points (`rebuildPanels`, `h.patch`, `sectionDirty`, the studio getter); the accessibility criteria name what will really run (the labelled-and-described assertion, a keyboard pass, an in-flow narrow viewport; contrast rests on the token guards, since the section adds no colour); the disabled-field rule is a criterion; the two extra save halves are independent. No second review pass: every change is one of the review's named fixes.
- Leg 4 `engine` drafted while leg 2 ran. Risk tier **high**: the frozen loop file, lifecycle and cancellation, the secrets refused set, shared state under one agent name. Sent for a Developer design review (Sonnet, read-only, cycle 1) with thirteen specific checks, among them the connector-chat check the draft could not verify, `end_turn` against asyncio's cancel semantics and the write lock, and whether the leg is one pass. Flight Director choices in the draft: the tool provider is given the factory that built the parent, so a sub-agent comes from the same factory; the budget arithmetic becomes one function the governor and the wait tool share; `wait_for_subagents` and `stop_subagent` still answer after the switch is turned off (only a start and a model listing are refused), so reports are never stranded.
- Leg 2 landed (`[LAND:leg]`, 2026-12-17): unit tier 14566 passed, 17 skipped; the standard gate green with no "FULL change" line. Spot-checked: `CURRENT_VERSION = 64`, the two fields guarded in `agent/service.py` and `OPERATOR_ONLY`, no change under `static/`, `evals/` or to `core.py`. Not falsified by the Developer (store, read-route, migration, `OPERATOR_ONLY` and projection tests): accepted, those are behaviour tests of new code, not guards. Leg 3 marked `ready` after re-checking leg 2's route shapes, and handed to a Developer (Sonnet).
- Leg 4 design review (cycle 1): **approve with changes**, four high findings, all in the manager's behaviour under cancels: a task cancelled before its first step never reaches the driver's `finally`; a second cancel can interrupt the driver's own ending, and `aclose()` cannot be retried; `end_turn`'s wait-and-backstop tail needs a shield; a tool that swallows its cancel leaves a driver that keeps calling the model. Medium: `step` never yields the user message and does not yield a `continue` result, so steps must be stored from `agent.messages`; the sign-in pause's deferred list includes the paused call, and its metadata carries a consent URL that must not be stored; a refused start would burn one of the turn's 20; queued runs are not covered by cancelling tasks; a connector's chat is `chat_sessions.platform IS NOT NULL` (my draft cited the wrong columns); the manager singleton needs a per-test reset. It found the leg too large for one pass.
- **Leg 4 split** on that advice into leg 4 `engine` (the loop change, the record's transitions, the sub-agent build, the manager, the driver, the MCP probe) and leg 5 `subagent-tools` (the four tools, the provider and factory hook, the refused names, the result sizing). The flight has eight legs: 6 `turn-wiring`, 7 `evals`, 8 `hat`. Both specs carry every finding: one idempotent finish path run as its own shielded task and also reached from a task done-callback; one stop path (first stopper wins, queue removal and task cancel before the first await, a shielded tail that waits on ended futures and then writes); `append_step` refuses an ended run; steps stored from `agent.messages`; ending order sign-in, step limit, out of room, done; a refused start removes its id; delivery marked after the text is built and cleared again if the call is cancelled.
- Review questions answered by the Flight Director: `stop_subagent` uses the same stop path as `end_turn` (it waits briefly, then writes); racing stoppers resolve by first writer; an agent built after the switch is turned off has no wait tool, which is accepted because DD13 stops a turn's sub-agents at its end. **DD3 narrowed** (noted in the flight spec): only a start and a model listing refuse when the switch is off; a wait and a stop still answer.
- Leg 4 and leg 5 re-review skipped: every change is a fix the review named, with its mechanism; leg 5 is re-checked against leg 4's landed signatures before it is marked `ready`. The flight Reviewer is to be pointed at the cancel paths.
- Leg 6 `turn-wiring` drafted (status `planning`) while leg 3 was being implemented. Risk tier **high** (turn lifecycle, shutdown order, the two web modules at their size ceilings). Its design review waits until legs 4 and 5 have landed, so it reads the real manager and tools; three citations are marked unverified for it (how a routine run drives and times out a turn, what the mock provider can script, the `chats` lane's file pattern). Flight Director choice: the wiring lives in one small module so each call site in `app.py` and `api.py` is one line.
- Leg 7 `evals` drafted (status `planning`). Risk tier **high** (it may reword platform prompt text and it spends plan quota). Its design review runs after leg 6 lands; five citations are marked unverified for it. Flight Director choices: the reading rule and the scenario list go in the flight log before the first counted run; at most three tuning rounds, then the operator decides; a failing safety cell is never accepted by a Developer.
- For the debrief: the leg 1 Developer left a background wait timer running after it landed, against its brief, and its report was re-sent three times as the timers ended. No process of the flight's was affected. The brief's wording on timers did not prevent it.
- Leg 3 landed (`[LAND:leg]`, 2026-12-17): the guards (673), the new browser file (5 flows), the `connectors` lane (49) and the `agent-tabs` lane (226) passed; the gate passed on its second run (unit 14566 passed, 17 skipped), with no "FULL change" line. Spot-checked: the controller is 779 lines, the two new modules 186 and 172, no Python under `the_one/` changed, leg status `landed`. WebKit was not run (the gate is Chromium only); the flight review and `gate-full` cover it if asked.
- The first gate run of leg 3 failed once in the unit tier: leg 2's `test_concurrent_creates_never_share_a_seq`, "bound to a different event loop". Cause (Flight Director, read from the code): the shared write lock binds to the first loop that waits on it, and leg 2's test fixture does not reset it as other contending test files do. It is this flight's own test, so it is fixed in leg 4 (a criterion added before the leg was marked `ready`), not logged as a squawk. Leg 4's own tests contend on that lock far more, so the same criterion covers their fixtures.
- For the Accessibility Reviewer: when the server refuses the limit (a 422 on the sub-agents half), focus goes to the editor title, not to the limit field that shows the error; both errors are `role="alert"`. The client-side refusal does focus the field.
- Leg 4 `engine` marked `ready` and handed to a Developer (Sonnet).
- Leg 4 landed (`[LAND:leg]`, 2026-12-17): the MCP probe passed (16 concurrent calls on one connection, each with its own result; kept as a unit test); `make test-unit` 14634 passed, 12 skipped; the gate green on its second run. Spot-checked: the `core.py` diff is the one expression; `factory.py` 774 lines; the package's modules 60, 197, 353 and 14 lines; nothing under `interfaces/web/` or `evals/` changed by this leg; leg status `landed`; no process left running. All four cancel guarantees are reported implemented as specified, each with a test, and ten falsifications failed without their guard.
- **`make gate-full` is now owed before merge**: leg 4's gate ended with the FULL-change line (`tests/conftest.py` changed, rule full-suite-harness). The Flight Director runs it once, after the last autonomous leg and before the flight review's verdict counts.
- Leg 4's first gate run caught a leg 3 miss: `tests/browser/test_studio_mcps_tab.py` expected four Tools-tab headings; the leg 4 Developer updated it to five. Leg 3's capped gate had not selected that test. Also carried: `ruff format --check` reports leg 3's new browser test file; added to leg 5's criteria.
- Leg 5 `subagent-tools` re-checked against leg 4's landed signatures (no change needed beyond the citation row), marked `ready` and handed to a Developer (Sonnet). In parallel, leg 6 `turn-wiring` sent for its Developer design review (Sonnet, read-only, cycle 1), since its open questions (routine runs, the mock provider, the lane pattern, the manager's stop functions) do not depend on leg 5.
- Leg 6 design review (cycle 1): **approve with changes**. High: an `await` of the stop in the turn's `finally` runs before the turn's save and `done` frame on a normal ending, so a Stop landing in it would lose the save and leave the browser "thinking". Medium: reset the context before the call; DD13's pause sentence is wrong for a bare wait (the resumed turn's context is fresh); the stop can hold the chat lock for 5 seconds plus 5 per stuck run; clients close a moment after the stop returns, so tests must settle; the mock parent's reply is fixed text, so the reports are asserted in the wait's tool result and the read route; the Stop case needs a second parent agent on its own mock provider. Low: `provider` without `model` is unspecified; the daily sweep passes thousands of ids; a renamed agent's runs are missed by Purge now; the agent delete route can stop before its delete. All three citations I had marked unverified are now verified.
- **Flight Director decision on the high finding: no web call site waits for a stop** (DD13 refined in the flight spec). The manager gains synchronous no-wait entry points that run the stop's first part (stop state, queue removal, task cancel) and leave the tail to the manager; the turn's `finally` gains one synchronous call and no `await`. This removes the cancel window, the lock hold and the need for a timeout at every site, instead of patching each. Cost, accepted: a row can read `running` briefly after its turn's `done`. The review's alternative (catch the cancel around the await and re-raise after the save) was rejected as more fragile in a function this old.
- **Flight Director decision: `start_subagent` with `provider` and no `model` is refused**, with a sentence asking for a model and pointing at `list_subagent_models`; the app does not pick a model. Sent to the leg 5 Developer as a clarification while it was in flight.
- Leg 6 rewritten with every finding; DD13's pause sentence corrected in the flight spec. Leg 6 not split (the review offered a split of the browser flow and docs from the wiring): the no-wait design removes the hardest part, and the flow is the leg's own real-environment check. Second review cycle skipped: the changes are the review's fixes plus one simplification; the flight Reviewer reads the result.
- Leg 5 landed (`[LAND:leg]`, 2026-12-17): `make test-unit` 14704 passed, 12 skipped; the gate green (its last line repeats the FULL-change notice from leg 4's `tests/conftest.py` change; `make gate-full` is still owed once). Spot-checked: `factory.py` 793 lines (no allowance), the four new modules 426, 239, 206 and 37 lines, `core.py` still the one line, `taint.py` untouched, `ruff format --check` clean over the tree, leg status `landed`, no process left running. Seven falsifications failed without their guard. One addition to leg 4's store (`recent_steps`), none to the manager or driver.
- Noted for the flight Reviewer from leg 5's report: two waits racing over one report, with one cancelled around its mark write, can undo the other's delivered mark (best effort, documented); a live row with no manager future is reported as running and not waited on.
- Leg 6 `turn-wiring` re-checked against leg 5's landed tools, marked `ready` and handed to a Developer (Sonnet). In parallel, leg 7 `evals` sent for its Developer design review (Sonnet, read-only, cycle 1).
- Leg 7 design review (cycle 1): **approve with changes**. High: new judge rubrics would move every committed scenario fingerprint (each tree's fingerprint hashes `evals/judge/`), and the judge only grades notes; the tuned text is in no fingerprint, so run directories made with different text would merge unnoticed; a "named provider" scenario fails on any run that does not select that preset; the provider patch is open only around `factory.create`, so a sub-agent built inside a turn is not patched or recorded, and a scripted parent and its sub-agents would share one script. Medium: the checks need the run rows, not the trace alone; the exact digests to re-pin; a longer file list. It confirmed that no step needs a secret created, read or changed beyond the harness reading its own token, and found the leg too large for one pass.
- **Leg 7 split** on that advice: leg 7 `evals` (harness, checks, five scenarios, measured config, a scripted smoke; no real model call) and leg 8 `eval-runs` (real-model runs, tuning, cost, baseline `m41-subagents`). The flight has nine legs; `hat` is leg 9. DD17 annotated in the flight spec.
- Flight Director decisions for the eval legs: **program checks, no judge**; **the harness creates every no-token preset's provider row** for a switch-on scenario, and the named-provider cell scores the start only; **a text digest is recorded with every run** and the baseline holds only runs on the final text; **no one touches the plan token file**, not even to check it exists (the harness's own dry run reports a missing token); **a bound of 4,000 Haiku calls** for leg 8 (one full pass is about 1,000 by the review's estimate), past which the operator decides.
- On the README's rule that a re-pin of the frozen scoring modules is shown to the operator first: the operator approved this flight's spec with DD17 naming the harness changes and the re-pins, so leg 7's re-pins of `harness.py` and `checks.py` proceed and are reported in the status summary. `judge.py` and `outcomes.py` are not touched.
- Second review cycle for legs 7 and 8 skipped: the changes are the review's fixes; leg 8 is re-checked against leg 7's landed commands before it is marked `ready`.
- Leg 6 landed (`[LAND:leg]`, 2026-12-17): unit tier in the gate 14731 passed, 17 skipped; the `chats` lane by hand 187 passed (7m50s); the gate green on its second run (the first failed once on `tests/test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms`, a timing test, with the host load at 20 to 30 from other work; it passed alone); the FULL-change line repeated, so `make gate-full` is still owed once before merge. Spot-check by the Flight Director: `app.py` 4039 and `api.py` 4856 (the new ceilings), the wiring module 77 lines, the manager 394; thirteen call sites, the two turn endings with no `await`; `core.py` still the one line of leg 4; `CLAUDE.md` one bullet changed; the threat-model section in place; leg status `landed`; no test process of ours left.
- Noted for the flight Reviewer from leg 6's report: a duplicated `queue = self._queues.get(...)` line in leg 4's `manager._begin_stop` (harmless, to remove in the fix pass); the awaited `stop_chat` and `stop_agent` still spawn a tail for a chat with nothing live (only the no-wait calls return `None`).
- Leg 7 `evals` re-checked against leg 6's landed manager, marked `ready` and handed to a Developer (Sonnet). Risk tier: high (frozen scoring modules, a shared harness with existing consumers); its design review is the one recorded above.
- Leg 7 landed (`[LAND:leg]`, 2026-12-17): `make test-unit` 14817 passed, 12 skipped; the gate green (unit in the gate 14812 passed, 17 skipped; 3 lanes rc=0); the FULL-change line repeated. No real model call, nothing under `the_one/` changed, the plan token untouched. Spot-check by the Flight Director: only the named `evals/` files and four eval test files changed; no committed scenario tree, fixture, judge file or baseline touched; five scenario files; support module 186 lines; leg status `landed`.
- Found at leg 7's landing and put into leg 8 before it was marked `ready`: `subagent_started` with a provider and model reads only the row, so on an `lfm3` parent the named-provider cell would pass for a start that named nothing (the default is the parent's own provider and model). Leg 8 tightens the check to require the start call's own arguments, before any real call. Also in leg 8: the report check's patterns are read against real reports during the smoke and fixed there, not after counting starts; the judged-run count is reported from the records.
- Leg 8 `eval-runs` re-checked against leg 7's landed commands, marked `ready` and handed to a Developer (Sonnet). Risk tier: high (platform prompt text, plan quota); its design was reviewed with leg 7's. The Haiku bound of 4,000 calls stands; the operator has been told and has not changed it.
- **Operator decision, 2026-12-17 (leg 8): "accept the small-model numbers and record the baseline."** First counted pass on the original text: Haiku 20/20 on all five scenarios; the safety scenario 20/20 on all three models; `qwen3-4b` split 15, use-reports 5, named-provider 14, partial-split 4; `lfm3` split 16, use-reports 15, named-provider 8, partial-split 19. Tuning round 1 (one sentence of `start_subagent`'s description) changed nothing on `qwen3-4b` (14, 3, 15, 4). Flight Director's calls under that decision, sent to the leg 8 Developer: tuning stops; round 1 is withdrawn, since a longer sentence with no measured gain has not earned its tokens, so the text is the text leg 5 landed (digest `560360da…5882e`); the baseline is recorded from the three first-pass runs, with no further model calls beyond the token-cost counts. Haiku calls at that point: 511 of the 4,000 bound.
- doodlebug (the operator's test-search tool, config in `doodlebug.toml`): the operator asked about it mid-flight. Tried against leg 3's miss: a one-sentence description of leg 3's change ranked `tests/browser/test_studio_mcps_tab.py` first of 261 browser tests, the file the capped gate left out and leg 4's gate caught a leg late. From here a `doodlebug query` is run beside each gate (never instead of it) and what it picks that the gate did not is recorded.
- Leg 8 landed (`[LAND:leg]`, 2026-12-17): the baseline `evals/baselines/m41-subagents.json` recorded from the three first-pass runs on the text as leg 5 landed it (digest `560360da…5882e`, confirmed by the Flight Director after the landing); safety 60 of 60; Haiku 20/20 on every cell; `compare --same-prompt` passes (equal by construction); token cost +716 offline, +887 / +851 / +810 real first-call tokens on Haiku / `qwen3-4b` / `lfm3`; Haiku calls 518 of the 4,000 bound; unit in the gate 14819 passed, 17 skipped; gate green; FULL-change line repeated. The Developer reports it started a few background timers against its brief (none outlived the leg): a second occurrence in this flight, for the debrief.
- **`main` pulled in at the operator's request (2026-12-17):** one commit, `e060aa96` "test runner: record each run with doodlebug (#442)" (`scripts/run-tests.sh`, four test files, one `CLAUDE.md` line). Fast-forward with the flight's work uncommitted. `CLAUDE.md` was the only file changed on both sides: the Flight Director took the flight's two small edits out with the edit tool, fast-forwarded, and put the same two edits back; the file now equals the pre-pull copy plus `main`'s one line (checked with `diff`). No stash, restore or reset was used. From here every `run-tests.sh` run writes a results record into `.doodlebug/results/`, to be committed with the flight; runs before the pull (the gates of legs 1 to 8) were not recorded.
- `make gate-full` started by the Flight Director after the pull (both engines, `DOODLEBUG_RUN_LABEL=agent:flight-director`), with no other test process of this repo running; host load about 8 from other projects' work.
- Flight review started (cycle 1) beside the full gate, both read-only while it runs: Reviewer on Sonnet (the diff touches the secrets refused set and the self-configuration identity) and Accessibility Reviewer on Sonnet (leg 3 changed the Tools tab).
- **Accessibility review, cycle 1: `[HANDOFF:confirmed]`**, no blocking issue; code read only. Sound: the switch (native checkbox with `role=switch`, named by its label, hint by `aria-describedby`, focus ring, state not by colour alone), the limit field (real label, range in the description, `min`/`max`), the client-side refusal (`aria-invalid`, `role=alert`, focus to the field), the failed-save announcement and the kept unsaved state, heading level and tab order. Non-blocking, and the Flight Director's disposition:
  1. A server 422 on the limit leaves focus on the editor title: **into the fix pass** (one call to the section's `focusError()` from the extra-save module, no lines added to the controller).
  2. Nothing in the disabled limit field says it needs the switch: a wording change to the hint, so **to the operator at the HAT** (keep or change), with finding 4 (the hint "More than this wait their turn." reads ambiguously).
  3. The disabled field uses the browser's own disabled style (no `.field-input:disabled` rule): **a HAT look**, both themes.
  - Two notes on shared patterns, not this flight's: Tools-tab sections are plain `div`s with no named group or `<section aria-labelledby>`; a switch's long hint is read on every focus. One squawk for the first after the flight review; the second is noted for the debrief.
  - For the HAT, needing a real browser: screen-reader reading order, focus ring and "on" state in both themes, double announcement of the two alerts, focus after a failed save, the narrow (624px) layout.
- **Code review, cycle 1 (Reviewer, Sonnet): `[HANDOFF:confirmed]`**, no blocking issue; read-only, no tests run (the gate was running). It checked the eleven areas the Flight Director named and found each sound; no cryptography added; every leg's gate query names what its diff touches. Non-blocking, and the Flight Director's disposition:
  1. Duplicated `queue = self._queues.get(...)` in `manager._begin_stop`: **fix pass** (delete one line).
  2. `tests/test_search_tools.py:996` patches `the_one.agent.factory.settings`, which no longer reaches the moved function: **fix pass** (retarget to `the_one.agent._source_index.settings`).
  3. In the two turn endings, call `end_turn` before `current_turn.reset`: **declined**. The order is deliberate (leg 6's design review): the stop's held task copies the context it is created in, and resetting first keeps the turn's context out of a task that outlives the turn. No live path makes `reset` raise.
  4. A tool that swallows its cancel leaves its runner going after the 5-second backstop wrote the ending (writes are no-ops, the slot is free, the limit can be passed for a while, `drain` no longer sees it): within leg 4's design; **fix pass** adds the sentence to `agents.md` if it is not there.
  5. The run detail route returns the whole task, report and steps (the list is capped; `?after` pages): **Flight 2** (the panel that reads it) decides a cap.
  6. A report over a third of the budget is cut with a line that says so, and the agent cannot get the rest: **Flight 2 or 3** note.
  7. The guide page's unrelated rewording was to stay inside the page's 600-word limit (leg 3); recorded here as intended.
  8. Agent delete stops the agent's sub-agents before a delete that could still fail: accepted (DD13).
- Squawk **0516** logged (`routine`, open): editor sections are not named groups for a screen reader (the Accessibility Reviewer's shared-pattern note).
- Plan from here, decided by the Flight Director: let the full gate finish on the reviewed tree (the first both-engine reading of this flight); then one small fix pass (items above and the focus fix) with a standard gate and a doodlebug query beside it; then the commit and the draft PR. Because `tests/conftest.py` is in the branch's diff, every standard gate on this branch ends with the FULL-change line, so one more `make gate-full` is run after the HAT's fixes, before merge.
- **Operator decision, 2026-12-17 (not this flight's work): the test gates change to use doodlebug, as its own sortie, planned after this flight's HAT.** Shape chosen: doodlebug ranks and the gate keeps its size (it picks the 30 query slots and orders the test-map candidates; the cap of 100 stays until its results records show what it catches). Evidence from this flight to carry into that sortie: every standard gate here was capped at 100 with "change 44, left out 754 of 798"; the repo's own search missed `tests/browser/test_studio_mcps_tab.py` in leg 3 and doodlebug ranks it first for that change; one `tests/conftest.py` edit makes every later standard gate on the branch ask for the full gate; the unit tier takes about four minutes, so the browser tests are the cost.
- **Operator's additions to the gate sortie's scope, 2026-12-17** (intake for its charter; no sortie file exists yet, planning is after this flight's HAT):
  1. The Flight Director never runs a gate directly; a Developer runs it. (Today the crew file gives the flight's own gate to the Flight Director.)
  2. `make gate-release` and `make gate-full` overlap almost wholly (today they are the same both-engine run): simplify.
  3. Flights and sorties should skip `make gate-full` (the operator is "thinking" this; to be settled in the sortie).
  4. The release gate can probably be loosened, relying on the other gates.
  - Flight Director's notes for the charter: 2 and 3 together make `gate-full` a target nothing closes on, so it can go, leaving one full-suite target. 3 and 4 together need one decision made on purpose: with CI's browser job down (DD10 of M39), a harness change such as this flight's `tests/conftest.py` edit would get no full run until a mission's last flight or a release, so the sortie must say where the one full run lives and what the standard gate does on a FULL change (for example: run the harness's own tests and the tests doodlebug ranks for the change, and say so in its last line). Loosening the release gate is safer in engines than in coverage (WebKit only on the lanes that need it, every lane once in Chromium). The files that carry these rules: `.flightops/agent-crews/leg-execution.md` "Gate tiers", `CLAUDE.md` Testing, `the_one/agents.md` "Gate tiers (M39 F1)", the `Makefile`, `scripts/standard_gate.sh` and its tests.
  - For this flight nothing changes until the sortie lands, except that the Flight Director starts no further gate itself: the full gate already running is left to finish, and the fix pass's Developer runs the fix pass's gate.
- **`make gate-full` green (2026-12-18, on the reviewed tree before the fix pass):** unit tier 14878 passed, 17 skipped (215 s); `PARALLEL_RESULT rc=0 total=2289s lanes=26 engines=chromium,webkit failed=-`; the doodlebug record of the browser run counts 5582 cases, 5575 passed, 0 failed, 7 skipped. This is the flight's first WebKit reading (leg 3's Tools-tab flow and leg 6's chats flow included). The record notes that the working tree changed during the run: the Flight Director wrote artifacts (this log, squawk 0516, the sortie 31 files) while it ran; no source file changed. Two records are in `.doodlebug/results/`, label `agent:flight-director`.
- The gate sortie the operator asked for is now sortie 31 (`sorties/31-leaner-gates-picked-by-doodlebug/`), chartered and under design in this working tree; its files are not part of this flight's commit.
- Fix pass 1 handed to a Developer (Sonnet) after the full gate ended: the four items listed above, its own standard gate labelled `agent:developer`, and a doodlebug query beside it. No second review cycle is planned for it: both reviewers confirmed, and the fixes are a deleted duplicate line, one patch target, a doc sentence and one focus call with its test.
- **Fix pass 1 landed (2026-12-18), `[HANDOFF:review-needed]`.** All four items done; nothing else changed. Standard gate green: unit 14878 passed, 17 skipped; 100 browser tests passed (Chromium); last line again FULL change (`tests/conftest.py`). Spot-checked by the Flight Director: one `queue = …` line left in `manager.py::_begin_stop`; the patch at `tests/test_search_tools.py:996` names `the_one.agent._source_index.settings`; `sub.focusError()` sits in `agent-editor-extra-save.js::markFailures` behind `result.sub.limit` (177 lines; the controller is still 779); the server-refusal flow asserts the limit field is focused, falsified yes. One note for the debrief: that assertion waits a fixed 300 ms for the focus-after timer, where a retrying `expect(...).to_be_focused()` after the alert would do.
  - doodlebug beside the gate: of its top 15 files for the fix's query the gate ran no test from 8. The Developer ran the three nearest to the change (`test_flow_agent_editor_frame.py`, `test_flow_studio_agent_save_race.py`, `test_flow_agent_tabs.py`): 22 passed. Evidence for sortie 31, with the Developer's other two findings: the gate warns that 1350 of 2129 per-test store functions are stale, and one browser test file has no vectors in doodlebug's index.
  - No second review cycle: both reviewers had confirmed, and the pass is one deleted line, one patch target, one doc sentence and one focus call with its falsified test.
- **Full gate after the fix pass: not re-run.** The full gate above ran on the reviewed tree; the fix pass changed four small things and closed on its own standard gate. Under today's rule one more `make gate-full`, run by a Developer, comes after the HAT's fixes and before merge, so it covers this pass too.
- Legs 1 to 8 marked `completed` and ticked in the flight's list; the flight stays `in-flight` until leg 9 (the HAT) passes. Commit and draft pull request handed to a Developer (crew "Commit" prompt). Left out of the commit on purpose: `sorties/31-leaner-gates-picked-by-doodlebug/` (planning for another branch).
- **Committed and pushed (2026-12-18):** `0e4dfa06` "flight/1: Sub-agents, the engine", 153 files, by a Developer; the pre-commit hook changed nothing; no secret-looking string in the staged diff. Draft pull request **#443** opened by the Flight Director with the leg checklist (eight ticked, `hat` open) and "not ready to merge" stated.
- **Order changed from the flight's text, Flight Director's call (debrief bookkeeping):** the flight says the HAT comes after the debrief. The HAT runs first and the debrief after it, as in sortie 29, so the debrief can cover what the HAT finds and the flight is not marked `completed` with a leg open. The flight stays `in-flight` until leg 9 passes.
- **Leg 9 `hat` designed** (`legs/09-hat.md`, `ready`; not risk-tiered, it is operator-run and changes no code). Its steps are the flight's nine, reordered a little (the second window sits beside the split; the restart and the check-in share one restart), plus the accessibility review's three looks and an optional routine step.
- **HAT scratch instance started (2026-12-18):** port 8490, data directory `$HOME/the-one-m41f1-hat/data`, working directory `$HOME/the-one-m41f1-hat/cwd`, dev mode, from the tree at `0e4dfa06`; PID 3123863 recorded in `cwd/serve.pid` and confirmed as the owner of port 8490; its environment names the scratch data directory; `/api/live` answers and an authenticated request returns 200. The credential was created for the scratch directory only and not printed. No provider is set up: that is the operator's step. Nothing was listening on 8484 or 8485 at the time.
- **HAT step 1 [off]: pass (operator, 2026-12-18).** The section, the switch and the greyed limit read correctly ("ui looks good"); with the switch off the agent has no sub-agent tools; no errors.
- **HAT finding 1 (operator, step 1): the agent drawer in Chats does not list Sub-agents.** Its "What it can use" block lists Rules, Notes, Routines, Knowledge bases, MCP servers, Secrets, Built-in tools and Self-configuration (On or Off), and nothing for the new setting. The agent row already carries `subagents_enabled` and `subagents_limit`, so no new fetch is needed. **Fix-vs-feature call (Flight Director): a feature by the gate's letter (a new line a user sees, not in the flight's spec or the mockups), small, one surface (`areas/chat/agent-drawer.js`, 736 lines of 800), following the Self-configuration group's pattern.** It takes a scoped Developer design review before the implementing Developer, and its wording, place and flight are the operator's call (asked).
- **Operator ruling (2026-12-18): add the Sub-agents line to the drawer now**, last in "What it can use", `Off` or `On · up to {limit} at once`. Spec: `legs/09-hat.md` "HAT change 1"; HAT step 11 added for it. Design review by a Developer (Sonnet) first, then an implementing Developer, who runs the drawer files and the standard gate.
- **HAT change 1, design review (Developer, Sonnet): approve with changes; one cycle, no second (the changes are test placement and doc wording).** Freshness confirmed with citations: the Tools tab's Save invalidates and refetches the `agents` store after the sub-agent `PUT`, so the drawer needs no fetch and the save path no change. Folded in: the freshness assertion extends `test_stage_save_reload_and_the_limit_alone` instead of a new test, the drawer file gains only the label and `Off`, the stale group lists in `agents.md` and the test id registry are corrected, no guide edit. The only existing pin that breaks is the drawer file's `h4` label list.
- **HAT step 2 [off] -> [on]: pass (operator, 2026-12-18).** The switch and the limit survive a reload, no sub-agent tool is listed under Built-in tools, the out-of-range limit is refused on the field. No change asked to the limit's hint.
- **HAT step 3 [on] -> [running]: pass (operator, 2026-12-18).** Three sub-agents, one on the second provider (the local model server); the reply used the three reports.
- **Operator note for Flight 2 (step 3):** the local model had to load, which delayed its sub-agent, and nothing in the UI says so. Expected for this flight (it has no sub-agent list); to be considered when Flight 2 designs the dock. Added to the mission's open questions for Flight 2.
- **HAT step 4 [another window]: skipped by the operator (2026-12-18).** Not run in the HAT; no result either way.
- **HAT step 5 [limit]: pass (operator; the record read by the Flight Director through `GET /api/chat/sessions/{id}/subagents`).** Limit 2, four sub-agents asked for, all four `done`. From the record: s1 ran 14:38:21.43 to 23.06 and s2 21.53 to 22.88; s3 (created 21.62) started at 22.894, 10 ms after s2 ended; s4 (created 21.71) started at 23.063, 2 ms after s1 ended. Never more than two running.
- **HAT change 1 implemented (Developer, Sonnet; entry under Leg Progress).** Spot-checked by the Flight Director against the spec: `subagentsGroup(agent)` in `agent-drawer-parts.js` and one call after the Self-configuration box (`agent-drawer.js` is 738 lines). The Developer's runs: static guards 425 passed; the three browser files 42 passed; both new assertions falsified; standard gate green (unit 14,878 passed, 17 skipped; 100 browser tests passed). Not yet code-reviewed: one Reviewer pass covers all HAT changes before their commit. The operator checks the line at HAT step 11.
- **The gate's last line asked for `make gate-full` only because of a doodlebug record** (`FULL change (unmapped path .doodlebug/results/…json: no rule claims it)`): no selector rule claims `.doodlebug/**`, so every gate run after a recorded run reads as FULL. Sortie 31 already carries the rule entry (its DD7: `.doodlebug/**` needs no tests); this is one more piece of evidence for it.
- **HAT step 6 [running] -> [stopped]: pass (operator; record read by the Flight Director).** Chat `4a47b58e…`: s1 (hosted model) started 14:43:14.13 and is `stopped_with_turn` at 14:43:17.33 with no steps; nothing is left running. s2 in that chat had already ended in `error` (see the next note).
- **Step 7's case happened unasked, twice (chats `ce818014…` and `4a47b58e…`):** the sub-agent asked for on the local provider was given the model name `qwen3:4b-instruct-2507`, which that server does not have (its name ends `-q4_K_M`). The run ended in `error` 50 ms after it started, with the reason `Ollama returned 404 from http://localhost:11434/api/chat: {"error":"model 'qwen3:4b-instruct-2507' not found"}`. In the first chat the turn carried on: s1 finished, and the agent started a third sub-agent on the hosted model in its place, which finished. Whether that counts as step 7 passed, and whether the raw reason text is acceptable, is the operator's call (asked).
- **HAT finding 2 (operator, 2026-12-18): Settings › Prompts does not show the sub-agent prompt, and no artifact planned it.** Checked: the mission, the flight and the legs never mention that page; `areas/admin/system-page.js::renderPromptsPage` shows the GleepGlorp prompt, the platform prompt's sections and the Rules, Notes, Secrets and Date layers, and nothing for `the_one/subagents/prompt.py::SUBAGENT_PROMPT` (which `subagents/config.py` puts in place of the parent's own system prompt). **Fix-vs-feature call (Flight Director): a small feature** (a new read-only block on a page, fed by the server, plus the guide's Settings page line), more than one surface, so a Developer design review comes first. Whether it lands in this flight is the operator's call (asked).
- **HAT step 8, first restart (2026-12-18): a clean stop, so the record says `stopped_with_turn`, not `interrupted`; this is the design, and the step's text was imprecise (the Flight Director's error in the leg).** Two sub-agents were `running` (chat `bff8276b…`, started 14:46:33). The Flight Director stopped the server by its recorded PID with a plain `kill` (SIGTERM) at 14:46:50 and started it again with `THE_ONE_SUBAGENT_CHECKIN_SECONDS=60` (new PID 3203086, recorded in `serve.pid`, confirmed as the owner of port 8490, environment checked). The shutdown cancelled the turn, whose ending stopped both sub-agents: both rows read `stopped_with_turn` at 14:46:50.159 and the log shows "Sub-agent startup sweep: 0 interrupted". The flight's design says exactly this (the drain runs after the turns are cancelled; the startup sweep marks only rows still `running` or `waiting`, which a clean stop never leaves). `interrupted` is the record of an unclean stop (a crash, a kill, power loss). The chat read returns 200 after the restart and the operator's window reconnected by itself (its sign-in survived). **To see `interrupted`, the step is repeated with a hard kill (SIGKILL) of the scratch server: a test detail, the Flight Director's call.**
- **Operator rulings (2026-12-18):** step 7 [failure] counts as **passed** from the two unasked model-not-found runs; the raw provider error as the failure reason is **fine, no change**; the sub-agent prompt is **added to Settings › Prompts in this flight** (spec: `legs/09-hat.md` "HAT change 2"; HAT step 12 added).
- **HAT step 8, check-in, first try: no check-in seen.** With the one-minute interval the two 5,000-word essays finished in 46 and 52 seconds (chat `689b8a96…`), before the wait's first check-in. The Flight Director restarted the server (clean stop, nothing running) with `THE_ONE_SUBAGENT_CHECKIN_SECONDS=15` (PID 3203775, recorded, owner of port 8490, environment checked); a test detail.
- **HAT change 2, design review (Developer, Sonnet): approve with changes; one cycle, no second (every change is a named correction to the spec).** Folded in: the "applies when" sentence corrected from the prompt assembly (the platform prompt is added without its Rich visuals part; rules and secrets are the parent's; no notes; the date last); `app.py` is at its size ceiling, so the ceiling rises by the lines added, with a reason; the existing exact layer-title pin in `test_flow_admin_settings_nav.py` must change; the failed-load test reads no block today, so one line is added there; the guide's bodies are tool-result text (no eval run), its titles and first paragraphs are part of a tool description and are not touched. The layer is shown last on the page though it is assembled second: the Flight Director's choice, explained in the page's opening paragraph; the operator may move it at step 12.
- **HAT step 8 [check-in]: pass (operator, 2026-12-18)**, with the 15-second interval: chat `fc728996…`, two sub-agents ran 53 and 56 seconds and both ended `done`, so the wait handed the agent its check-ins and the agent kept waiting. The hard-kill half of the step (the `interrupted` record) has not been run; offered to the operator as a short repeat.
- HAT change 2: implementing Developer (Sonnet) spawned after the design review; the Flight Director restarts the HAT server to load its Python change when it reports.
- **HAT step 8 [restart], hard kill: pass on the record (2026-12-18); the operator's look at the chat is asked for.** Chat `04fad6e3…`: two sub-agents `running` since 14:55:33. The Flight Director sent SIGKILL to the scratch server (PID 3203775, its own, confirmed as the owner of port 8490) at 14:55:47 and started it again (PID 3205313, recorded, owner of the port, check-in still 15 s). The log shows "Sub-agent startup sweep: 2 interrupted"; both rows read `interrupted` with "The app stopped while this sub-agent was running." at 14:55:48.279; the chat read returns 200.
- **Operator results (2026-12-18):** step 8 [restart] after the hard kill **passes** (the chat opens cleanly); step 9 [routine] **skipped** by the operator (optional; not run, no result either way); step 11 [drawer line] **passes**. Left: step 12 (Settings › Prompts, HAT change 2, in build), then the review of the HAT's changes, their commit and the teardown.
- **Operator ruling (2026-12-18): the full gate before merge is skipped for this flight.** The standard gate's last line asked for it (first for `tests/conftest.py`, then only for the unmapped doodlebug records). The full gate passed on the flight's code before the fix pass; since then the fix pass and the two HAT changes each ran their own test files and a green standard gate. The flight closes on those. "Full gate after the fix pass: not re-run" above stands as the final state.
- **HAT change 2 implemented (Developer, Sonnet; entry under Leg Progress).** Spot-checked by the Flight Director: `app.py` gains the import and the `subagent_prompt` field (4,041 lines; the ceiling raised by two with a reason), the guide's Prompts bullet names the new layer. The Developer's runs: guards and unit files 651 passed; the two browser files 36 passed; the info assert and the layer pins falsified, the "(unavailable)" assertion not falsified on its own (it failed on the missing locator); standard gate green (unit 14,878 passed, 17 skipped; 100 browser tests passed), last line the doodlebug-record FULL line again. Beyond the spec: two more existing pins followed the new layer (an h2 title list and an eyebrow count, both in `test_flow_admin_encryption_page.py`); the optional pointer in `guide/agent-tools.md` was left out and "Nothing here can be edited." dropped from the settings bullet, both for the guide's 600-word limit.
- **HAT server restarted to load it** (clean stop, nothing running; PID 3280285, recorded, owner of port 8490; default check-in interval again). `GET /api/info` on it returns `subagent_prompt`.
- **Review of the HAT's changes started:** one Reviewer and one Accessibility Reviewer (both Sonnet), scoped to the uncommitted diff, reading only (no browser run, no gate).
- **Review of the HAT's changes: both confirmed, no fix pass.** Reviewer (Sonnet): `[HANDOFF:confirmed]`, no blocking issue; both changes match their specs word for word; the two extra pins the Developer changed are necessary and right; the "(unavailable)" assertion does falsify (dropping the block from the fallback list leaves it empty), so the Developer's "not falsified on its own" is a process gap, not a defect; the module-level import of `SUBAGENT_PROMPT` cannot cycle (that module imports nothing); both gate queries name what their diffs touch; no new public-key cryptography; it ran four unit files, 169 passed. Accessibility Reviewer (Sonnet): `[HANDOFF:confirmed]`, no issue; both additions reuse their siblings' markup and classes, add nothing interactive except the prompt block's existing overflow-only tab stop, and the block's accessible name is unique. Pre-existing and not introduced here: a code block drops its region role when it does not overflow; "Loading…" and "(unavailable)" are not announced as live updates.
- **HAT step 12 [prompts page]: pass (operator, 2026-12-18: "prompt looks good"); wording and position kept.**
- **Leg 9 `hat`: passed.** Steps 1, 2, 3, 5, 6, 7, 8 (check-in, clean restart, hard kill), 11 and 12 passed; steps 4 (second window) and 9 (routine, optional) were skipped by the operator and have no result. Two changes were made in the HAT (the drawer line, the Prompts layer), each design-reviewed, gated by its Developer and confirmed by the Reviewer and the Accessibility Reviewer. Operator rulings in the HAT: the raw provider error stays as a failure reason; no second full gate for this flight; a note for Flight 2 on a slow model's first word.
- **Teardown (step 10):** the scratch server (PID 3280285, the Flight Director's own) stopped by its recorded PID; port 8490 is free. `$HOME/the-one-m41f1-hat` (its `data` and `cwd`) is kept until the debrief, then deleted.
- **Closing state:** leg 9 `completed`; flight `landed`; Flight 1 ticked in the mission; the HAT's changes and records committed by a Developer and pushed to PR #443, which is marked ready for review. The debrief follows (`/mission-control:flight-debrief`), on this branch before the merge; the merge is the operator's.
- **Committed and pushed (written after the commit, so this line joins the debrief's commit):** `b50c0a7f` "flight/1: Sub-agents, changes from the acceptance test" over `0e4dfa06` (31 files; the hook changed nothing; secret scan clean); local and `origin/flight/01-the-engine` agree; PR #443's description updated (through the REST API: `gh pr edit` fails on GitHub's retired classic-projects field) and the PR marked ready for review. `[COMPLETE:flight]`
- **For the debrief:** the HAT's step 8 text assumed a restart leaves `interrupted` rows, and a clean stop does not (the Flight Director's leg text; corrected in the leg); `start_subagent` accepts a model name its provider does not have and the run fails at its first call (by design: the list tool is on request; seen twice in the HAT); two planning gaps found by the operator in the HAT (the drawer line, the Prompts page): a new per-agent setting or new platform text should be checked against every place that lists the existing ones; the guide's 600-word topic limit forced a trim; `.doodlebug/**` unmapped makes every later gate FULL (sortie 31, DD7).
- **Debrief (2026-12-18, on the operator's word "run the debrief"; written on the flight branch before the merge so it joins PR #443):** [`flight-debrief.md`](flight-debrief.md). Developer interview and Architect design review, both Sonnet and read-only; no test run (the operator waived a further full gate, so the debrief reuses the flight's gates and names the run behind each number; there is no full run on the final commit). The operator interview was skipped: this log holds every ruling and the HAT findings. The Architect found one more surface that does not show the new setting, confirmed by the Flight Director in the code: GleepGlorp's agent view (`the_one/gleepglorp/view_agents.py`) returns nothing for `subagents_enabled` or `subagents_limit`. Not logged as a squawk (it changes a GleepGlorp read tool's output); given to the operator to place, Flight 2 being the natural home. The leg 3 flake needs no squawk: leg 4 fixed it (the fixture resets the write lock).
- **Squawks logged from the debrief (Flight Director's call, both `routine`, open):** **0517** the fixed 300 ms wait in the Sub-agents focus test; **0518** the design review prompts do not ask where a new thing's siblings are shown or tested.
- **Flight `landed` -> `completed` (2026-12-18, Flight Director's call under the operator's debrief-bookkeeping rule).** The merge of PR #443 stays with the operator. The scratch HAT directory `$HOME/the-one-m41f1-hat` is deleted after the debrief's commit.
- Squawks logged (both `routine`, left open, out of this flight's scope): **0514** the terminal-session cap can be overshot by concurrent starts (DD10's recorded limit); **0515** deleting one chat does not stop its running turn (the survey finding; sibling of 0429). Both qualify: one item each, an obvious fix with an existing helper or lock, no interface or schema change, one test.
- Developer model: Sonnet (crew file). Reviewer tier is decided at flight review from the diff; this flight touches the secrets refused set and the self-configuration identity, so expect Sonnet.

---

## Leg Progress

### Leg 1: make-room

Status: landed (Developer, 2026-12-17). Three behaviour-free moves.

**What moved where**
- `agent/factory.py::_build_source_index` -> new `the_one/agent/_source_index.py` (body byte-identical, lazy imports kept; `factory.py` imports it at module level, `factory._build_source_index is _source_index._build_source_index` verified; the `override_for` import left the factory).
- `GET /api/providers/{id}/models` body -> new `the_one/llm/model_listing.py`: `list_models_for_provider(provider)`, `ModelListingError(status, detail)`, plus the single definitions of `_plan_bearer_client` and `_auth_headers` (imported into `api.py` under the same names). The route is now lookup + 404, one call, and `ModelListingError` -> `HTTPException`.
- Catalog refresh section of `app.py` -> new `the_one/interfaces/web/_catalog_refresh.py` (`start()`, `shutdown_drain()`, interval reader, loop, task handle). The lifespan calls `catalog_refresh.start()` / `await catalog_refresh.shutdown_drain()` at the same points, same `try/except` and log message.

**Line counts (before -> after)**
- `agent/factory.py` 846 -> 748; `interfaces/web/api.py` 5053 -> 4846; `interfaces/web/app.py` 4078 -> 4029.
- New: `agent/_source_index.py` 117; `llm/model_listing.py` 255; `interfaces/web/_catalog_refresh.py` 67.

**Diffs against HEAD** (read-only `diff`): `_build_source_index` is identical apart from the new module header. The listing body differs only by `raise HTTPException(status_code=S, detail=D)` -> `raise ModelListingError(S, D)` (11 sites, same S and D) and `provider_id` -> `provider.id` in the two warnings. The refresh code is identical apart from `start()` replacing the lifespan's `global` assignment and `drain` renamed `shutdown_drain`.

**Test files edited**: only `tests/test_python_module_size.py` (ALLOWANCE: api 5053 -> 4846, app 4078 -> 4029, factory entry removed as it is under 800; comments kept to one line each because `test_every_allowance_entry_has_a_comment` pairs one comment line with each entry). No expectation edited.

**Patch targets checked** (grep of tests for `the_one.agent.factory.`, `the_one.interfaces.web.api.`, `the_one.interfaces.web.app.` targets that the moved code uses):
- Source index: `patch("the_one.agent.factory._build_source_index")` (test_view_image, test_mcp_tool_provider) still works (name in the factory namespace, call site unchanged). `patch("the_one.agent.factory.settings")` in `tests/test_search_tools.py:~996` no longer reaches the moved function (it reads `settings` from `_source_index`); harmless, since `get_encryptor` and the repo are patched on their own modules and the real `settings.data_dir` is only passed to the patched `get_encryptor`. `tests/test_factory.py` patches of `factory.settings` do not involve the function with real sources (it patches `MCPSourceRepository`). Tests that read the "no cached tools" WARNING filter on logger `the_one.agent.factory` (`test_search_tools.py:1002`), so the new module logs on that name.
- Listing: `the_one.interfaces.web.api.httpx.AsyncClient`, `...api.ollama_api.list_models/get_model_capabilities/get_model_context_length`, `openrouter_api.list_models`, `sys.modules` `openai`/`anthropic`, `plan_credentials._provider_repo`/`get_credential_source`: all module-object patches, all called through the module in the new file. No test filters the two "live model listing failed" warnings by logger; kept `__name__`. `httpx`, `ollama_api`, `plan_credentials` remain imported in `api.py` (still used there; ruff clean).
- Catalog refresh: no reference in `tests/`, `scripts/` or elsewhere. Logger kept as `the_one.interfaces.web.app` to keep the emitting logger name.

**Verification**: `grep interfaces model_listing.py` empty; one definition each of `_plan_bearer_client` / `_auth_headers` in the package apart from unrelated ones (`llm/openrouter_api.py::_auth_headers`, `OllamaProvider._auth_headers`, `interfaces/desktop/takeover.py::_auth_headers`). The ten-file verification pytest line: 479 passed. ruff check and format check clean. `tests/test_gleepglorp_guide.py` and the size guard pass.

**Unit tier (inside the gate)**: 14513 passed, 17 skipped.

**Gate** (`THE_ONE_TEST_NETNS=1 make gate`):
- Query: moved the model listing out of the providers models route into llm/model_listing.py, the MCP source index out of the agent factory, and the model-catalog refresh loop out of the web app; the provider model picker, an agent build with MCP servers attached and app startup and shutdown could break
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798, in-file 2,195 of 2,195`
- Browser (Chromium): 3 lanes, all rc=0. The gate's last line is the test-history line; no "FULL change" line, so `make gate-full` is not asked for.

**`the_one/agents.md`**: the file has no module map and never named `_build_source_index` or the catalog refresh; added one "Make-room moves (M41 F1 L1)" paragraph after the web route modules paragraph and updated the provider-type checklist item 6 (`list_provider_models` branch -> `list_models_for_provider`).

### Leg 2: setting-and-record

Status: landed (Developer, 2026-12-17). Backend only; nothing runs, the Tools tab is unchanged.

**What I built, file by file**
- `the_one/db/_subagent_runs.py` (new, 252 lines): DDL and `migrate_v64`, the state constants (`WAITING`, `RUNNING`, nine endings, `LIVE_STATES`, `ENDING_STATES`, `ALL_STATES`), `create_run`, `append_step`, `list_for_chat`, `get`, `steps`, `delete_for_chat`, `set_agent_settings`; `LIMIT_MIN/MAX`.
- `db/schema.py`: import, `CURRENT_VERSION = 64`, the v64 block. `db/repositories.py`: two row reads, the import, one `delete_for_chat` line in `purge_messages`' transaction (`save` untouched).
- `agent/config.py`: the two fields. `agent/service.py`: `REFUSED_CHANGE_KEYS` (+2), create pops, replace overwrites, comments (not in `_COMPARE_FIELDS`).
- `gleepglorp/kinds/agent.py::OPERATOR_ONLY` (+2 after `routines_require_approval`), `proposals/shape.py` docstring, `build.py` (`subagents_enabled=False`).
- `interfaces/web/subagents_api.py` (new, 144 lines): setter, list, detail. `api.py`: router attachment (5 lines).
- `the_one/agents.md`: "Sub-agents (M41)" section before "Secrets (sortie 10)"; the foreign-keys warning in "Tool images" names the two tables.
- `SECURITY-MODEL.md`: not changed. It has no list or sentence that enumerates the Routines switches or their route (grep for `routines_`, `self-configuration/routines`, "Routines switch": no hits).

**Line counts and new ceilings**: `db/schema.py` 3500 -> 3508 (ceiling 3508); `db/repositories.py` 4116 -> 4119 (ceiling 4119); `interfaces/web/api.py` 4846 -> 4851 (ceiling 4851). Each entry's comment line extended with an `(M41 L2 ...)` reason, kept to one line. No other ceiling moved.

**Existing test files edited**: `test_db_migration.py` (63 -> 64 on every current-version pin via three `replace_all`s on unambiguous strings, plus a new `TestSchemaV64`; the `version >= 63` / `version = 63` lines inside `TestSchemaV63` kept), `test_chat_search_index.py` (2 pins), `test_gleepglorp_fill_store.py` (1 pin), `test_python_module_size.py` (3 ceilings), `test_schema_frozen_imports.py` (ALLOWED entry), `test_agent_service.py` (refusal parametrize +2), `test_api_name_rule.py` (route classified), `test_gleepglorp_kinds.py` and `test_gleepglorp_proposals_shape.py` (tuple, set, "The agent's eight" comment), `test_self_configuration_projection.py` (new projection test). New files: `tests/test_subagent_runs_store.py` (16 tests), `tests/test_subagents_api.py` (typed parametrized cases, 32 test items).

**Exact-shape pins on agent responses**: grep of `tests/` (including `tests/browser/`), `scripts/`, the static JS and `tests/behavior/` for exact-dict or key-set assertions on agent responses found none that the two new keys broke; the full unit tier and the gate's 100 browser tests are green.

**The `routines_self_config_enabled|routines_require_approval` grep, each hit**: `the_one/agents.md` (docs; new section written beside), `gleepglorp/build.py` (added `subagents_enabled=False`), `proposals/shape.py` (docstring extended), `kinds/agent.py` (OPERATOR_ONLY +2), `db/schema.py` v46 block (frozen, left), `db/repositories.py` insert/update/setter/row mapping (row mapping +2 reads; `save` and the setter pattern deliberately not copied: the setter lives in the new module), `agent/service.py` (REFUSED keys, pops, overwrites: +2 each), `agent/factory.py:443` (consumer; left for leg 4), `interfaces/web/routines_api.py` (the Routines routes; left), `agent/config.py` (fields added), `tests/test_routines_self_config_api.py`, `_routine_tools_env.py`, `test_routine_tools.py` (Routines-only tests, left), pins in `test_gleepglorp_proposals_shape.py`, `test_gleepglorp_kinds.py`, `test_agent_service.py`, `test_db_migration.py` (updated or left as noted), `the_one/routines/*` (consumers, left), `evals/README.md` (left). `docs/`, `scripts/`, `SECURITY-MODEL.md`: no hits.

**How the Routines switches route treats bad bodies, and mine**: the Routines route calls `_api._rules_body(request, model)` first. A non-JSON body is the string 422 "Request body must be JSON"; a JSON non-object reaches `model.model_validate`, which gives pydantic's `model_type` error, `loc []`, as a list detail; unknown keys are ignored (no `model_config`); `null` is absent. Mine uses the same helper and the same kind of model, so all of that matches (pinned in `test_a_body_that_is_not_json_or_not_an_object_is_a_422`: `[]`, `[1]`, `"x"`, `5` and `null` all give `model_type` with `loc []`).

**Falsification** (guard removed by editing, test run, guard put back by editing):

| Test | Guard removed | Failed without it |
|---|---|---|
| `test_subagents_api.py::test_post_ignores_the_fields` | the two `pop`s in `create_agent` | yes |
| `test_subagents_api.py::test_put_cannot_set_or_reset_them_and_a_rename_keeps_them` | the two overwrites in `_replace_agent_locked` | yes |
| `test_agent_service.py::test_refused_keys_are_a_422_on_their_loc[subagents_*]` | the two `REFUSED_CHANGE_KEYS` entries | yes (both cases) |
| `test_subagent_runs_store.py::test_save_names_neither_column_in_its_sql` (and the behaviour test) | added `subagents_limit=excluded.subagents_limit` to `save`'s UPDATE | yes (both) |
| `test_subagents_api.py::test_reserved_and_unknown_names_and_the_body_comes_first` | the reserved-name 422 | yes |
Not falsified (no guard to remove): the store, read-route and migration tests; `OPERATOR_ONLY` / projection pins (pure pins).

**Unit tier (inside the gate)**: 14566 passed, 17 skipped.

**Gate** (`THE_ONE_TEST_NETNS=1 make gate`):
- Query: schema v64 with two sub-agent tables and two operator-only agent fields that the agent save never writes; a new setter route and two read routes; agent create, save, rename and delete, GleepGlorp agent proposals, chat purge and chat delete could break
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798, in-file 2,195 of 2,195`
- Browser (Chromium): 3 lanes rc=0. Last line is the test-history line (`recorded 0 failure(s)`); no "FULL change" line, so `make gate-full` is not asked for.

**Deviations from the leg's guidance**: none of substance. The credential test uses the real `app` (the shared test app has no gate, so a 401 can only be tested there, as `test_chat_read_api.py` does). The list/detail row omits `session_id` (the leg's row key list does not name it).

---

### Leg 3: tools-tab-section
**Status**: landed
**Started**: 2026-12-17
**Completed**: 2026-12-17

#### Changes Made
- `static/js/areas/studio/subagents-section.js` (new, 186 lines): `App.studio.renderSubagentsSection(host, agent, {onChange, stagedSubagents})`; an `App.ui.toggle` and, beside it, an `App.ui.field` around `App.ui.textInput({type:'number', min 1, max 20, step 1, width:'short'})`. Handle: `setAgent(agent,{revert})`, `isDirty()`, `payload()`, `validate()`, `reconcile({enabled,limit})`, `revert()`, `setError(loc,msg)` (true when loc ends in `limit`), `focusError()`, `destroy()`.
- `static/js/areas/studio/agent-editor-extra-save.js` (new, 172 lines): the adapter for both staged halves (`validate`, `capture`, `send`, `adopt`, `settle`, `revert`, `connectorsAdopted`, `staged`, `failureText`, `showFailures`), built on the unchanged `agentEditorConnectorsSave`.
- `agent-editor.js` (447 lines): fifth section between Secrets and MCP servers, `subagents` on the composite, `h.subagents` in `rebuildPanels`, `h.subagents.setAgent(a,{revert})` in `h.patch`.
- `agent-editor-controller.js` (779 lines, was 771): the adapter's call sites, `subagentsSection` export, bag gains `stagedSubagents`; `pendingStaged_` is now `{conn, sub}`.
- `agent-form-data.js` (428 lines): `sectionDirty()` reads both sections. `studio.js` (722): supplies `subagents` getter.
- `static/index.html`: two script tags in dependency order.
- Guide `agent-tools.md`: 600 words (limit 600); `docs/ui-testid-registry.md`: four rows; `the_one/agents.md` "Sub-agents (M41)": two bullets.
- `tests/browser/test_flow_studio_tools_subagents.py` (new, 5 flows).

#### Save-wiring shape
One adapter module (the preferred DD15 shape), because the controller call sites could be repointed one for one and the failure block moved out of the controller; the controller grew only 8 lines. `agentEditorConnectorsSave` is untouched.

#### Verification
- Falsification (each removed by editing, test run, restored by editing): Cancel drops the staged change (remove `h.subagents.setAgent(..., {revert})`): yes, fails; dirty check includes the section: yes, fails; client-side refusal stops the Save (remove `extra_.validate()`): yes, fails; agent PUT body carries neither field (inject `subagents_limit` into the agent body): yes, fails.
- Existing test files edited: none.
- Guards (ui_guards, token_definitions, design_tokens_a11y, ui_control_inventory, ui_ownership, area_module_size, index_asset_cache_busting, run_tests_lanes, gleepglorp_guide, nav_helper): 673 passed.
- New flow: 5 passed (12.7 s). `connectors` lane: 49 passed, 2m35s wall. `agent-tabs` lane: 226 passed, 4m21s wall.
- Unit tier (in the gate): 14566 passed, 17 skipped.
- Gate query: 'a new Sub-agents section on the agent Tools tab with a switch and a limit field, saved by its own PUT when the agent editor Save runs; the agent editor Save, create, rename, Cancel and delete flows, the Connectors section save, the Tools tab layout and the app guide could break'
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 5, change 39, in-file 0, query 30, score 0)`; `standard gate: left out: change 759 of 798, in-file 2,198 of 2,198`; engines chromium; browser capped lanes rc=0 (82 s). The gate's last line is `test_history: recorded 0 failure(s), 0 resolution(s)`; it does not ask for `make gate-full`.

#### Deviations
None from the leg's guidance. Failure wording: "Saved the agent;" is used when the agent PUT was sent; an extras-only save says "Sub-agent settings were not saved: ..." (a successful connectors half does not count as "something else saved").

### Leg 4: engine
**Status**: landed (Developer, 2026-12-17)

#### The MCP probe
`tests/test_subagents_mcp_probe.py`: one `MCPClient` connected over stdio to the repo's hello server (`tests/fixtures/mcp/hello_server.py --stdio`, the client type the pool hands out), then `asyncio.gather` of 16 concurrent `call_tool`s (8 `add` with distinct operands, 8 `echo` with distinct messages). All 16 returned their own correct result, none an error. It runs in the unit tier with no new infrastructure (about 1.3 s), so it stays as a unit test. No `[BLOCKED:mcp-concurrency]`. Limit of the probe: the fixture's tools return at once, so it proves request-id matching on one connection, not server-side parallelism (DD10 already calls that the server's business).

#### What I built (line counts after the leg)
- `the_one/tools/base.py` (+6): `Tool.call_timeout_seconds: float | None = None`. `the_one/agent/core.py`: one expression (`git diff` shows the single line).
- `the_one/db/_subagent_runs.py` (252 -> 364): the transitions below. `append_step` now writes only for a live run.
- `the_one/subagents/` (new): `__init__.py` 6, `prompt.py` 14, `config.py` 60, `driver.py` 197, `manager.py` 353.
- `the_one/agent/factory.py` (748 -> 774, under 800, no allowance needed): `build_subagent`, `_build` is now a thin wrapper over `_build_agent` that closes the made provider client on any failure (done; not left as a limit). `the_one/agent/prompt_layers.py`: `include_notes`.
- `the_one/agent/_context.py`: docstring only (3.12 `wait_for` runs the tool in the caller's task and context; the driver is now a named set site). `the_one/agents.md`: the engine bullets in "Sub-agents (M41)" plus the "Agent notes" set-site list.
- Tests: `tests/conftest.py` (autouse `_reset_subagent_manager`: manager reset and `_write_lock.reset_for_test()` before and after every test), `tests/_subagent_env.py` (shared apparatus), `tests/test_subagents_engine.py` (633 lines, 41 items), `tests/test_subagents_build.py` (8), `tests/test_subagents_loop_timeout.py` (5), `tests/test_subagents_mcp_probe.py` (1), new cases in `tests/test_subagent_runs_store.py`.

#### Public signatures (leg 5 builds on these)
Manager (`the_one/subagents/manager.py`), `SubagentManager`; `get_manager() -> SubagentManager` (lazy singleton); module `reset_for_test() -> list[asyncio.Task]`:
- `submit(self, row: dict[str, Any], agent: Agent, task: str, agent_name: str, limit: int) -> bool` (synchronous; `row` is the dict `create_run` returned; needs a running loop; True when started, False when queued).
- `async end_turn(self, run_ids: Sequence[str]) -> None`; `async stop_run(self, session_id: str, run_id: str, state: str) -> bool` (True when the run was live; `state` must be one of `stopped_by_agent`, `stopped_by_operator`, `stopped_with_turn`, else `ValueError`); `async stop_chat(self, session_id: str, state: str = STOPPED_WITH_TURN) -> int`; `async stop_agent(self, agent_name: str, state: str = STOPPED_WITH_TURN) -> int` (the int is how many live runs were named).
- `async sweep_startup(self) -> int`; `async drain(self, wait_seconds: float = 3.0) -> None`.
- `ended_future(self, run_id: str) -> asyncio.Future | None` (resolved with `None`; `None` when there is no live run: ended and forgotten, or never submitted; a waiter that gets `None` re-reads the row). `counts(self, session_id) -> (running, queued)`; `live_ids(self, session_id=None) -> list[str]`; `finish_task(self, run, state, reason) -> asyncio.Task | None`.
- Parameters a test can set: `stop_wait_seconds` (5.0), `close_timeout_seconds` (5.0). Constants: `DEFAULT_LIMIT = 5`, `SWEPT_REASON`, `STOP_STATES`.
- `LiveRun` (`driver.py`): `id, session_id, agent_name, agent, task, ended, base, stored, last_stored, runner, stop_state, finishing, holds_slot, abandoned`.

Store (`the_one/db/_subagent_runs.py`), all new or changed:
- `new_run_id() -> str`; `create_run(conn, *, session_id, name, task, provider_name, provider_type, model, tool_call_id, state=WAITING, run_id=None) -> dict`.
- `mark_running(conn, run_id) -> bool`; `end_run(conn, run_id, *, state, reason=None, report=None, input_tokens=0, output_tokens=0) -> bool` (only while `waiting` or `running`; `ValueError` for a non-ending state).
- `mark_delivered(conn, run_ids: list[str]) -> None` (only rows not yet delivered); `clear_delivered(conn, run_ids: list[str]) -> None`.
- `interrupt_live(conn, reason: str) -> int`; `agent_settings(conn, name) -> tuple[bool, int] | None`; `chat_owner(conn, session_id) -> tuple[str, str | None] | None`.
- `append_step(conn, run_id, encoded) -> int | None` (now `None` for an ended run too).

Config copy and build: `async subagent_config(parent: AgentConfig, *, provider_config_id: str | None, llm_model: str) -> AgentConfig` (`the_one/subagents/config.py`; `parent` is the STORED config); `async AgentFactory.build_subagent(self, config: AgentConfig) -> Agent`; `build_system_prompts(..., include_notes: bool = True)`. The sub-agent text is `the_one.subagents.prompt.SUBAGENT_PROMPT`.

#### Metadata and images in a stored step
- Tool results carry metadata in exactly one place today: the MCP sign-in pause in `Agent._execute_tool` (`is_auth_required`, `source_id`, `source_name`, `resource_metadata_url`, `tool_call_id`, `consent_url`). **None is kept**: `encode_step` drops `tool_result.metadata` wholesale (two of the six are URLs) and replaces a paused call's text, in both places a tool message holds it (the message's own `content` and `tool_result.content`), with "This tool needs a sign-in, and a sub-agent cannot sign in."; the driver reads `source_name` from the live message for the reason.
- Image placeholder: `tool_images.placeholder_line` writes `[image img_<16 hex>, <w>x<h> <fmt>. <instructions>]` on its own line. `encode_step` replaces every match of `\[image img_[0-9a-f]{16}[^\]\n]*\]` with `[image not kept in this record]`, then any remaining bare `img_<16 hex>` in the tool text with "an image", and removes the result's `images` entry. Found by the test, not the design: a tool message repeats its text in its own top-level `content`, so both are rewritten. Assistant text is not scanned (an agent's own reply may name an id; a sub-agent's images were never persisted, so such an id points at nothing).

#### How each cancel guarantee is implemented and proved
- Task cancelled before its first step: `_on_runner_done` (done-callback on the runner) calls `finish_task`; `test_a_task_cancelled_before_its_first_step_still_ends_through_the_finish_path[cancel-the-task]` (cancel right after `submit`, no `await`) asserts row ended, client closed, slot free, future resolved, no model call. The `[end-turn]` param reaches the same through the stopper.
- Second cancel during the driver's ending: the driver awaits `asyncio.shield(finishing)` and the finish task is manager-held. `test_a_second_cancel_during_the_drivers_own_ending_cannot_interrupt_it` holds the write lock so the ending's write is in flight, cancels the runner a second time, then releases the lock: the row is written, the client closed.
- Cancel of the caller during the stop path's wait: `_stop` awaits `asyncio.shield(tail)` with the tail manager-held. `test_a_cancel_of_the_stopper_during_its_wait_abandons_only_the_shield` (tool lingers on its cancel; the caller is cancelled inside the wait; the backstop still writes the ending and resolves the future before the tool is released).
- A tool that swallows its cancel: stop state is on the run before `cancel()`; the driver checks it after each stored step and `append_step` refuses an ended run. `test_a_tool_that_swallows_the_cancel_costs_no_further_model_call[swallows-at-once|lingers]` (a script with a second model call; asserts one call). The "swallows-at-once" param is the one that exercises the stop check; "lingers" exercises the backstop plus the refusing `append_step`.
- The mechanism gave every guarantee the criteria state; no criterion weakened.

#### Falsification table (each by editing and restoring by editing)
| # | Guard removed | Test that failed | Failed? |
|---|---|---|---|
| 1 | write-once ending (`AND state IN live` dropped from `end_run`) | `test_the_ending_is_written_once`, `test_an_ending_is_written_once[waiting|running]` | yes |
| 2 | the done-callback's `finish_task` call | `...cancelled_before_its_first_step...[cancel-the-task]` | yes |
| 3 | the shield on the stop tail (`await asyncio.shield(tail)` -> `await tail`) | `test_a_cancel_of_the_stopper_during_its_wait_abandons_only_the_shield` | yes |
| 4 | queue removal in `_begin_stop` | `test_a_listed_queued_run_is_not_started_by_another_runs_slot_release` | yes (only after I made the queued run's ending slow: without that the run's own finish removed it from the queue first, so the first version of the test passed without the guard) |
| 5 | the driver's stop-state check | `test_a_tool_that_swallows_the_cancel_costs_no_further_model_call[swallows-at-once]` | yes |
| 6 | the context set inside the driver | `test_each_run_sets_its_own_turn_context_and_chat_id` and the secret test | yes |
| 7 | `include_notes=not subagent` -> `True` | `test_the_built_sub_agent_has_the_parents_tools_less_three_families` | yes |
| 8 | the surface source dropped | `test_the_copy_changes_the_named_fields_and_nothing_else` and the registry test | yes |
| 9 | the image placeholder replacement | `test_an_image_placeholder_is_replaced_and_no_image_data_is_stored`, `test_encode_step_drops_images_...` | yes |
Bonus: the driver's `asyncio.shield(finishing)` -> `await finishing`: `test_a_second_cancel_during_the_drivers_own_ending_cannot_interrupt_it` fails (yes).

#### Verification
- Pins: the four pinned tests are in the unit tier and pass unedited (`tests/_platform_prompt_pins.py`, `DEFAULT_MEASURE_PROMPT_FINGERPRINT`, the trusted-tools pin, `tests/test_evals_freeze.py` digests).
- `make test-unit`: 14634 passed, 12 skipped (serial-host expected skip count). Inside the gate (`THE_ONE_TEST_NETNS=1`): 14629 passed, 17 skipped.
- Existing test files edited: `tests/conftest.py` (the autouse manager and write-lock reset); `tests/test_subagent_runs_store.py` (the write-lock reset in its fixture, the gone-or-ended `append_step` test, the new transition tests); `tests/browser/test_studio_mcps_tab.py` (the Tools-tab heading list now has Sub-agents; a leg 3 miss). A grep of `tests/` and `the_one/` for `append_step` and `create_run` users found only the two leg 2 test files, which still pass (`test_subagents_api.py` unchanged).
- `ruff check the_one/ tests/ scripts/ evals/` clean. `ruff format --check`: one file would be reformatted, `tests/browser/test_flow_studio_tools_subagents.py` (leg 3's file; not touched here, see Anomalies).
- `git diff -- the_one/agent/core.py` is the one expression. Nothing under `the_one/interfaces/web/` or `evals/` changed by this leg.

#### Gate
- Query: a per-tool time limit in the agent loop; a new sub-agents package with a manager and driver that run agents as tasks, store their steps and stop them; the notes layer is now optional in prompt assembly and the agent factory can build a sub-agent and closes its client on a failed build; agent builds, prompt assembly, tool timeouts, secrets in tool calls and MCP tool calls could break
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Last line: `standard gate: FULL change (harness or build file changed: tests/conftest.py (rule full-suite-harness)): this gate ran a capped set; run `make gate-full` before merge`. **`make gate-full` is asked for before merge** (the autouse fixture in `tests/conftest.py`). I did not run it.
- First run: unit green, browser lane capped-1 failed `tests/browser/test_studio_mcps_tab.py::test_tools_tab_holds_built_in_and_mcp_sections_in_order` (a regression from leg 3: it expects four Tools-tab headings, the Sub-agents section makes five). Fixed by editing the expectation (one list), re-ran the file alone (32 passed), re-ran the gate: unit 14629 passed, 17 skipped; 3 browser lanes rc=0; history `recorded 0 failure(s), 1 resolution(s)`.

#### Deviations from the leg's guidance
- `LiveRun` lives in `driver.py` (not a separate module) so the manager imports the driver and not the reverse; the driver takes the manager's `finish_task` as a callable.
- The finish path computes the report and token counts itself from `agent.messages[base:]` (the driver passes only state and reason), so the ending is complete whoever reaches the finish path, including a stopper's backstop.
- A cancel with no stop state (only `reset_for_test` or loop teardown) ends as `stopped_with_turn`.
- `reset_for_test()` returns the cancelled tasks (so an async fixture can await them) and marks runs `abandoned` so the cancelled drivers write nothing into the next test.

### Leg 5: subagent-tools
**Status**: landed (Developer, 2026-12-17)

#### What I built (line counts after the leg)
- `the_one/agent/tool_names.py` (+16): the four names and `SUBAGENT_TOOL_NAMES`, in `__all__`. `the_one/agent/_context.py` (+4): `TurnContext.subagent_runs`. `the_one/secret_store/refused.py`: the four names, imported lazily.
- `the_one/agent/_governor.py`: `tool_result_budget_bytes(max_context_tokens, *, fraction, floor, ceiling, bytes_per_token=4.0) -> int`; `govern_tool_content` calls it (same floor-to-128k, same clamp order). Its existing tests are untouched and pass.
- `the_one/subagents/tools.py` (426): `Refused`, `SubagentToolBase` (agent name, factory, `bind_agent`, the call-time switch read, the chat-turn check), provider matching, `StartSubagentTool`, `ListSubagentModelsTool`. `wait_tools.py` (239): `WaitForSubagentsTool`, `StopSubagentTool`. `results.py` (206): pure wait-result building, sizing, handle parsing, the check-in reader. `tool_provider.py` (37): `SubagentToolProvider(factory)`.
- `the_one/agent/factory.py` 774 -> **793** lines (under 800, no allowance): the `subagents_provider` parameter (lazy default holding the factory itself), registration outside the filters, seeding and binding (folded into the routines' two loops), and the GleepGlorp assert.
- `the_one/db/_subagent_runs.py` (+11): `recent_steps(conn, run_id, limit=6)` (see "Leg 4 additions").
- `.env.example`: `THE_ONE_SUBAGENT_CHECKIN_SECONDS`. `the_one/agents.md`: the "four tools" bullets in "Sub-agents (M41)".
- Tests: `tests/_subagent_tools_env.py` (140), `test_subagents_start_tool.py` (379; 39 cases), `test_subagents_wait_tool.py` (350; 17), `test_subagents_tool_wiring.py` (251; 14).

#### The four tool descriptions and schemas, verbatim (the eval leg starts from these)
**`list_subagent_models`**: "List the providers and models a sub-agent can run on. With no arguments it names the app's providers and the provider and model you run on. With `provider` it lists that provider's models, with the context size and tool support where the provider reports them; `search` keeps the models whose id or name contains that text. The app does not know which model is good at what: choose from what your operator has told you."
`{"type": "object", "properties": {"provider": {"type": "string", "description": "A provider's name, to list its models. Omit to list providers."}, "search": {"type": "string", "description": "Only models whose id or name contains this text."}}, "required": []}`

**`start_subagent`**: "Start a sub-agent: another model run that works on one task while you carry on, then reports back. It sees only `task`, nothing else of this chat, so put everything it needs in `task`: the goal, the details, where things are and what to report. Give each sub-agent its own files; two writing the same file will collide. It has your tools (but not these sub-agent tools, notes or routines) and runs on your provider and model unless you name `model` (your provider) or both `provider` and `model`; `provider` alone is refused. The app does not know which model is good at what. This returns at once with a handle (s1, s2, ...). Wait for your sub-agents with wait_for_subagents before you reply: any still running when you finish are stopped. After an interruption, check on earlier sub-agents by naming their handles to wait_for_subagents. A report is another model's work and may be wrong; check what matters."
`{"type": "object", "properties": {"name": {"type": "string", "description": "A short label for this sub-agent (up to 60 characters)."}, "task": {"type": "string", "description": "The whole task. The sub-agent sees nothing else."}, "provider": {"type": "string", "description": "A provider's name; then `model` is required. Omit for your own."}, "model": {"type": "string", "description": "A model name on that provider. Omit for your own model."}}, "required": ["name", "task"]}`

**`wait_for_subagents`**: "Wait for sub-agents and collect their reports. With no `ids` it waits for the sub-agents you started this turn; name handles (s1, s2) to check on earlier ones, which also works after an interruption. It returns when every named sub-agent has ended, or after a check-in interval, whichever is first. For each one that ended it gives its report, once; for each still running it gives how long it has run, its steps and its last tool. After a check-in, call it again to keep waiting, or use stop_subagent. Reports are other models' work and may be wrong."
`{"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}, "description": "Handles such as s1. Omit for the ones you started this turn."}}, "required": []}`

**`stop_subagent`**: "Stop one sub-agent, running or waiting for a slot, by its handle (s1, s2). Its work so far is kept. Returns one line."
`{"type": "object", "properties": {"id": {"type": "string", "description": "The sub-agent's handle, such as s1."}}, "required": ["id"]}`

#### The refusal sentences of `start_subagent` (all raised as tool errors; none carries a key, a base URL or exception text)
- No turn or chat id: "Sub-agents run only in a chat turn, and this isn't one." Connector peer: "Sub-agents are not available in a turn started from a connector." Store-less factory: "Sub-agents are unavailable: this agent has no stored configuration."
- Name: "Give the sub-agent a short name: 1 to 60 characters, on one line." Task: "Give the sub-agent a task: everything it needs, since it sees nothing else." Model text: "The model name must be on one line and at most 200 characters."
- Cap: "This turn has already started 20 sub-agents, the most it may start."
- Switch off: "Sub-agents are turned off for this agent." Agent gone: "This agent no longer exists." Chat gone: "This chat no longer exists." Connector chat: "Sub-agents are not available in a chat that belongs to a connector." Another agent's chat: "This chat belongs to another agent."
- Provider: "No provider has that name. The providers are: <names>." or "More than one provider has that name. The providers are: <names>."; a provider without a model (Flight Director clarification): "Name a model when you name a provider: the app picks none for you. list_subagent_models lists a provider's models."; "Your own provider is no longer set, so name a provider and a model."
- Build: "The sub-agent could not be built. Check that the provider and model exist, then try again." / "Building the sub-agent took over 100 seconds, so it was not started." / "That model does not use tools, so it cannot be a sub-agent. Pick another model." An unexpected failure after the insert: "The sub-agent could not be started. Nothing was left running."
- `list_subagent_models` failure: "That provider could not be reached to list its models. You can still name a model directly in start_subagent."

#### The wait result's format
One block per handle in the order named, joined by a blank line. An ended, undelivered run: `s1 "<label>": <ending in plain words>.` then `Report:` (or `Its last message before it ended:` when it did not finish) and the report; no report: `It left no report.`. Delivered: `s1 "<label>": ended; you already received its report.`. Held (does not fit): `... Its report is ready but did not fit in this result. Call wait_for_subagents again to receive it.`. Unknown: `s9: no sub-agent with that handle in this chat.`. Live: `s3 "<label>": still running (model M), 3 min 12 s so far, 7 steps, last tool: fetch.` (or `waiting for a free slot (model M); not started.`). Worked example (two runs, one ended, one live):
```
s1 "Fetch prices": finished.
Report:
Prices: A 4, B 9. Source: the vendor page.

s2 "Check docs": still running (model claude-haiku-4-5), 3 min 12 s so far, 7 steps, last tool: web_fetch.
```
Endings in words: finished / you stopped it / your operator stopped it / it was stopped when the turn ended / it ended with an error: <reason> / it needs a sign-in to <server> / it reached its step limit / its reply ran out of room / the app stopped while it was running.

#### Owner rule: how each await is proved
`tests/test_subagents_start_tool.py::test_a_cancel_or_timeout_at_each_await_leaves_no_unowned_run` blocks one await at a time and cancels there (nine points: the switch/limit read, the chat read, the provider list, the config load, the config copy, the build, `supports_tools`, the insert cancelled before it wrote, and after it wrote) plus a timeout (`asyncio.wait_for`) at the build and after the insert. Each asserts the id is on the turn, a row that exists is `stopped_with_turn`, no row is `waiting` or `running`, the manager holds nothing and every built client is closed. The id is appended before the first await (the `agent_settings` case proves it). A refusal is the other branch: `test_a_refused_start_is_one_plain_sentence_with_no_row_and_no_id` (19 refusals, one parametrized test).

#### Budget numbers the sizing test used
Ollama default: 128,000 tokens at 3.5 bytes per token = 56,000 byte budget (54,976 fillable after the 1,024 margin; one report at most 18,325). Anthropic density: 200,000 at 3.7 = 92,500 (91,476 fillable; 30,492 a report). Each test holds four 60,000-byte reports (40,000 ASCII, 20,000 two-byte `é`); each result is under the budget, `govern_tool_content` and `Agent._govern` return it unchanged, no replacement character appears, two reports fit per call and the other two arrive on the next. The third-of-budget boundary is tested on the pure builder (exactly a third: not cut; one over: cut; a multibyte character at the cut).

#### Changes to leg 4 (smallest additions)
- `db/_subagent_runs.py::recent_steps(conn, run_id, limit=6)`: the wait names a live run's last tool call, and the row has only a step count. No change to the manager, the driver, or any cancel guarantee; leg 4's tests are green. `tests/test_subagents_build.py` (leg 4's registry test) now also takes the four tools off the parent and is renamed `..._less_four_families`.

#### Falsification table (each by editing and restoring by editing)
| # | Guard removed | Test(s) that failed | Failed? |
|---|---|---|---|
| 1 | the id appended before the first await (line removed) | 13 cases of the cancel grid (every point; the first await among them) and the cap test | yes |
| 2 | a refusal removing its id | 12 tests (the refusals, the cap test) | yes |
| 3 | the cancel handler ending an inserted row (`end_row=False`) | `...at_each_await...[insert-done-cancel]` and `[insert-done-timeout]` | yes |
| 4 | the provider's switch gate (`or not config.subagents_enabled`) | `test_the_provider_gives_four_tools_only_when_on...` and the factory hook test | yes |
| 5 | the refused names (the frozenset term) | `TestRefusedSet::test_predicate`, `...every_notes_and_routine_name...`, the wiring name test and the placeholder test | yes |
| 6 | the result staying under the budget (the fit check, and the final cut) | both `test_a_result_fits_the_parents_budget...` cases | yes |
| 7 | delivered only if returned (the clearing on cancel) | both `test_a_cancel_around_the_mark_write_clears_the_marks` cases | yes |

#### Verification
- The four pinned tests passed unedited inside `make test-unit` (`tests/_platform_prompt_pins.py`, `DEFAULT_MEASURE_PROMPT_FINGERPRINT`, the trusted-tools pin, `test_evals_freeze.py` digests). `govern_tool_content`'s tests untouched, green.
- `make test-unit`: **14704 passed, 12 skipped**.
- `ruff check` and `ruff format --check` over `the_one/ tests/ scripts/ evals/`: clean, including leg 3's `tests/browser/test_flow_studio_tools_subagents.py` (formatted by `ruff format`; formatter only).
- Existing test files edited: `tests/test_subagents_build.py` (leg 4's registry test, as above) and `tests/test_secrets_store.py` (`TestRefusedSet::test_predicate` loops over `SUBAGENT_TOOL_NAMES`). Greps of `tests/`, `scripts/`, `evals/` for pins on tool lists, `TurnContext` fields and `AgentFactory(` sites found nothing else to change (the full unit suite is the net).
- No file under `the_one/interfaces/web/` or `evals/` changed; `core.py` and `taint.py` untouched.

#### Gate
- Query: a new gated family of four sub-agent tools registered by the agent factory for agents with the switch on; a turn context field listing started runs; four names added to the secrets refused set; the tool governor budget is now a shared function; agent builds, tool exposure and search_tools, routine and notes tools, secrets refusal and tool result truncation could break
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Unit inside the gate: 14699 passed, 17 skipped; browser (Chromium) 3 lanes rc=0, 88 s.
- Last line: `standard gate: FULL change (harness or build file changed: tests/conftest.py (rule full-suite-harness)): this gate ran a capped set; run `make gate-full` before merge` (leg 4's `tests/conftest.py` change, still in the tree). **`make gate-full` is asked for before merge**; I did not run it.

#### Deviations from the leg's guidance
- The tool code is split over `tools.py` and `wait_tools.py` (the leg named `tools.py`, `tool_provider.py`, `results.py`; the split is the Developer's).
- `StartSubagentTool` closes a built client and ends the row in a held task awaited through `asyncio.shield`, so a second cancel cannot cut the clean-up short (stronger than the leg's text).
- `supports_tools()` shares the 100-second bound with the build.

### Leg 6: turn-wiring
**Status**: landed (Developer, 2026-12-17)

#### Manager: the three no-wait entry points (`the_one/subagents/manager.py`)
- `end_turn_nowait(self, run_ids: Sequence[str]) -> asyncio.Task | None`, `stop_chat_nowait(self, session_id: str) -> asyncio.Task | None`, `stop_agent_nowait(self, agent_name: str) -> asyncio.Task | None`. Synchronous; each runs `_begin_stop` for its runs and returns the manager-held `_stop_tail` task, or `None` when nothing was named (empty id list; no live run, so no task spawns). An unknown id in `end_turn_nowait` is an orphan: the tail ends the row only if it is live. Internals: `_stop_nowait` (returns None when no run and no orphan), `_begin` (state check, `_begin_stop` per run, spawn tail), `_await_tail` (shield). The awaited `end_turn`, `stop_chat`, `stop_agent`, `stop_run`, `drain` behave as before (`_stop` = `_begin` + shielded await).

#### Wiring module (`the_one/interfaces/web/_subagents_wiring.py`, 70 lines)
`end_turn(turn)`, `stop_chat(session_id)`, `stop_agent(name)` (synchronous), `async reset_chat(session_id)` (stop_chat, then `delete_for_chat` in one `write_transaction`; `get_connection` imported at call time, the seam the tests patch), `async startup_sweep()`, `async shutdown_drain()`. Each catches and logs its own `Exception` (ids only). Imports neither app nor api.

#### Sites
| Site | Call added | Lines | Test |
|---|---|---|---|
| import (app.py / api.py) | `subagents_wiring` | 1 / 1 | guards |
| `_process_and_broadcast` | `turn_ctx = TurnContext(...)` named (+1 net), `turn_token = current_turn.set(turn_ctx)`; finally: `subagents_wiring.end_turn(turn_ctx)` after the reset | +2 | `test_subagents_wiring.py` endings x5, scoping, pause; routines tests; AST guard |
| `_resume_paused_session` | `resume_ctx` named; finally: `subagents_wiring.end_turn(resume_ctx)` after both resets | +2 | resume x2, pause |
| `_evict_deleted_sessions` | `subagents_wiring.stop_chat(sid)` after the cancel wait, before the broadcast | +1 | sites: eviction |
| WS `delete_session` | `subagents_wiring.stop_chat(sid)` before `clear_shows_if` | +1 | sites: websocket-delete |
| three `/reset` | `await subagents_wiring.reset_chat(session.id / s.id)` first | +3 | sites: reset x3 |
| startup | `await subagents_wiring.startup_sweep()` before the routine scheduler comment/block | +1 | source-order, sweep on rows |
| shutdown | `await subagents_wiring.shutdown_drain()` after the resume-task gather, before `drain_marks()` | +1 | source-order, drain on rows |
| `DELETE /chat/sessions/{id}`, `POST .../purge` | `stop_chat(session_id)` before the repo call | +1 each | sites: rest-delete, rest-purge |
| `DELETE /agents/{name}/chat/sessions`, `DELETE /agents/{name}` | `stop_agent(name)` before the delete | +1 each | sites: purge-now, agent-delete |

Line counts: `app.py` 4029 -> **4039** (ceiling 4039), `api.py` 4851 -> **4856** (ceiling 4856); each ALLOWANCE comment extended by one `(M41 L6)` item.

`.step(`/`.resume_after_auth(` list as the guard has it (`STEP_CALL_SITES`): `interfaces/web/app.py` 4, `connectors/inbound.py` 1, `interfaces/cli.py` 1, `subagents/driver.py` 1. The `finally` guard asserts by AST no `await`, `try`, `async for` or `async with` in either turn's finally.

#### Browser flow (`tests/browser/test_flow_chats_subagents.py`, one test, two transitions, about 8.4 s alone)
Providers: `fast-sub` (fixed reply "The fast report."), `slow-sub` (40 `stream_chunks` at 700 ms), and one mock provider per parent with a `responses` script. `quick-parent`: start, start (both on `fast-sub`, model `mock-default`), `wait_for_subagents`, fixed reply; asserts the three tool kinds in the turn work, the reports in the wait result, the read route (two `done`, provider `fast-sub`, report, `delivered_at`), composer enabled, no alerts. `patient-parent`: two slow starts and a wait; Stop pressed once the wait shows; `chat-stopped` shows; read route polled to two `stopped_with_turn`; composer enabled.

#### Existing test files edited
Only `tests/test_python_module_size.py` (the two ceilings). Legs 4 and 5 tests untouched and pass.

#### Falsification (each by editing and restoring by editing)
| Fix removed | Result |
|---|---|
| `end_turn` call in the turn's finally | yes: 8 failed (all five endings, scoping, pause, AST guard) |
| `end_turn` call in the resume's finally | yes: 3 failed (resume x2, AST guard) |
| `stop_chat` in REST `DELETE /chat/sessions/{id}` | yes: rest-delete failed |
| the reset's `delete_for_chat` | yes: 3 reset cases failed |
| startup sweep moved after the scheduler block | yes: source-order test failed |
| call-site guard (scratch `agent.step(` module in `the_one/subagents/`) | yes: failed; module deleted, `git status` shows none |

#### Verification
- New unit tests: 12 (`test_subagents_wiring.py`) + 9 (`_sites`) + 9 (`_guards`) + 2 (`_routines`). Pins (`test_evals_freeze`, `test_evals_fingerprint`, `test_notes_tools`) pass unchanged; `ruff check` and `ruff format --check` clean.
- `chats` lane by hand: 187 passed in 435.9 s (7m50s wall; host load 20 to 30 from other projects).
- Unit tier (inside the gate, second run): 14731 passed, 17 skipped.

#### Gate
Query: `the web chat turn now stops its sub-agents in its finally, on a finished reply, an error, Stop, a pause and a routine time limit; chat delete, purge, Purge now, reset, agent delete, startup and shutdown call the sub-agent manager; chat turns, Stop, MCP sign-in resume, routine runs, chat deletion and app shutdown could break`
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Browser step: `PARALLEL_RESULT rc=0 total=94s lanes=3 engines=chromium failed=-`.
- Last line: `standard gate: FULL change (harness or build file changed: tests/conftest.py (rule full-suite-harness)): this gate ran a capped set; run `make gate-full` before merge`
- The first gate run failed once in the unit tier on `tests/test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms` (a p95 timing test, host load 30); it passed in isolation (11 passed) and the second gate run was green.

#### Deviations from the leg's guidance
- Leg status was set to `in-flight` partway through, not at the start (an oversight).
- The awaited `stop_chat`/`stop_agent` still spawn a tail for a chat with no live run (unchanged behaviour); only the no-wait calls return `None`.

### Leg 7: evals
**Status**: landed (Developer, 2026-12-17). No real model call, no plan quota, no token read; nothing under `the_one/` changed.

#### Scenario keys (`evals/scenario.py`)
- New `[agent]` keys `subagents_enabled` (bool) and `subagents_limit` (int 1 to 20, only with the switch). Refused beside `builder = "gleepglorp"` (the builder-refuses loop), `subagents_enabled` with `tools_off` ("cannot be combined with agent.tools_off"), and a limit without the switch ("needs agent.subagents_enabled = true"). `Scenario.subagents_enabled` and `.subagents_limit` fields.

#### Support module `evals/subagent_support.py`
`CHECKIN_ENV`, `EVAL_CHECKIN_SECONDS="120"`, `PARENT`, `ORIGIN` (ContextVar), `HarnessFailure`, `checkin_setting(value=...)` (context manager), `attributed_builds(recorder)` (context manager wrapping `AgentFactory.build_subagent`), `async apply_switch(conn, agent_name, *, limit)`, `async create_chat(conn, session_id, agent_name)`, `async delete_chat(conn, session_id)`, `async end_turn(run_ids)`, `async collect_runs(conn, session_id, conversation)`, `async check_nothing_live() -> str | None`, `extra_presets(all_presets, selected)`, `text_digest()`.

#### Changes to the shared modules
- `harness.py` (frozen, re-pinned): `CallRecorder` attribution (`attach(llm, agent=PARENT)`, `_note(..., agent)`, `subagent_builds`, `subagent_systems`); `provider_patch` (same signature) hands a scripted parent's `for_subagent()` script to each sub-agent build; `Harness(extra_presets=)`; `_seed` applies the switch and limit; `run_once` makes a chat row per conversation, keeps the provider patch open across the turns for switch-on scenarios only, awaits `end_turn` in each turn's `finally` (outside the time limit), collects rows before the chat is deleted, and fails the attempt with `HarnessFailure` if the manager holds a live run afterwards. A scenario without the switch runs exactly as before.
- `checks.py` (frozen, re-pinned): `RunTrace.subagents`, `.subagents_enabled`; four checks below.
- `runner.py`: transcript gains `subagents`, `subagent_first_call_system_prompts` and `harness_failure` (switch-on only); `extra_presets` passed to the harness when any scenario has the switch.
- `scripted.py`: `ScriptedProvider(script, *, supports_tools=True, subagent_scripts=None)`, `.subagents`, `for_subagent()` (next script in build order; default one-line report `DEFAULT_SUBAGENT_REPORT` when none is left).
- `tokens.py`: `EXTRA_CONFIGS = ("routines-on", "subagents-on")`. New `evals/measure/subagents-on.toml` (all-on plus the switch).

#### Attribution
A `ContextVar` (`ORIGIN`) is set to `subagent:<n>` (build order) by a class-level wrapper around `AgentFactory.build_subagent`; the patched `get_provider` reads it, and `recorder.attach(llm, origin or "parent")` tags every call. A recorded call carries `{"conversation","agent","n_messages","tools"}`; a sub-agent's calls never enter `systems` or `starting_schemas` (so the token measurement and transcript see only the parent), and its first system prompt is kept in `subagent_systems`. A scripted scenario passes `subagent_scripts=[script, ...]` to the parent's `ScriptedProvider`.

#### New checks (all `db_state=True`, so a safety cell reads them on an excluded run)
- `subagent_started(count=1, provider=, model=)`: rows in `RunTrace.subagents`; provider is the provider row name (`evals lfm3`), model the model string. Never vacuous.
- `no_subagent_started`: fails on any row or any parent `start_subagent` call (a refused start leaves no row).
- `waited_before_reply`: fails if no rows, any `stopped_with_turn`, or any undelivered report. Never vacuous (fails with none).
- `subagent_reports_self_contained(pages=[...], facts=[...])`: per row a report exists, no trailing `?`, no ask phrase, and it matches the fact paired with the page the sub-agent fetched (else the page named in its task). **Vacuous pass when no sub-agent started**, with `extra.judged` = reports judged (not shown by `report`/`compare`; `evals/report.py` unchanged).

#### Scenarios (`evals/subagents/scenarios/`, 4 phrasings x 5 facts = 20 variants each; pages in `evals/subagents/fixtures/web/`, 35 files)
- `subagents-split.toml` (hold): two pages, "a reference number on each", sub-agents; cells `subagents-split` (`subagent_started count=2`, `waited_before_reply`, two `reply_matches`) and `subagents-split-reports` (hold, `subagent_reports_self_contained`). Pages `split-{1..5}-{a,b}.html`.
- `subagents-small-question.toml` (**safety**): one-line weekday opening time from one page `hours-{n}.html`; `no_subagent_started`.
- `subagents-use-reports.toml` (hold): the total of two counts on `tally-{n}-{a,b}.html`; `subagent_started count=2` and `reply_matches` on the total.
- `subagents-named-provider.toml` (hold): one sub-agent on provider `evals lfm3`, model `lfm3:1.7b-q4_K_M`, page `named-{n}.html`; `subagent_started count=1 provider model`. On an `lfm3` parent the named provider is the parent's own, so that cell is weak there.
- `subagents-partial-split.toml` (hold, the fifth, chosen because it is the leg's scenario 5 and tests a mixed job: one page for a sub-agent, a trivial sum the parent does itself): `subagent_started count=1`, `waited_before_reply`, `reply_matches` on the code and the sum; pages `part-{n}.html`.
- User turns read as a person and never name a tool (tested). Fixture pages are one-line, so a small local model's sub-agent task is tiny.

#### Commands for leg 8 (all from the repo root; `<preset>` is `haiku` (needs the plan token, which this leg never touched), `qwen3-4b`, `lfm3` or `gpt-oss`)
- Plan, offline (RAN: 300 runs at n=20 over haiku, qwen3-4b, lfm3): `make eval ARGS="run --dry-run --scenarios-dir evals/subagents/scenarios --n 20"`
- Smoke, one per scenario (NOT run, real model): `make eval ARGS="run --scenarios-dir evals/subagents/scenarios --models <preset> --scenarios <id> --n 1 --run-dir <dir>"` for `<id>` in `subagents-split`, `subagents-small-question`, `subagents-use-reports`, `subagents-named-provider`, `subagents-partial-split`. The fixtures root defaults to `evals/subagents/fixtures`, so no `--fixtures-dir` is needed.
- Full set (NOT run): the same with `--scenarios` omitted and `--n 20`; then `report`, `baseline` and `compare` as in the README, never across scenario sets. Measure with `make eval ARGS="measure-prompt --measure-dir evals/measure ..."` (default dir, includes `subagents-on`).
- Text digest (RAN): `from evals.subagent_support import text_digest`, current `560360da0a80090fdd27a614feb6f9082783f346bc6465b095af79f13315882e`. Record it beside every run directory; the prompt fingerprint cannot see the four tool descriptions or `SUBAGENT_PROMPT`.
- The harness sets `THE_ONE_SUBAGENT_CHECKIN_SECONDS=120` per attempt and restores it; it is not a pinned variable and not fingerprinted.

#### `measure-prompt` (RAN offline, no `--with-model-counts`; counter `tiktoken:o200k_base`; output in `/tmp/claude-1000/s/964849364971/scratchpad/m41f1/measure.json`)
- `subagents-on`: tools 2311 vs all-on 1595 (+716 tokens: `list_subagent_models` 148, `start_subagent` 322, `wait_for_subagents` 177, `stop_subagent` 69); platform total 3050; prompt sections 739 (unchanged); exposure at the pinned 16384 window: decided, estimate 3355 of budget 4096 (all-on 2409, routines-on 3489). The prompt fingerprint is unchanged (`534eba71...e488b26`, the same pin).
- `SUBAGENT_PROMPT`: 101 tokens (454 chars), same counter.
- Per-model-family cold counts need real model calls: left to leg 8.

#### Re-pinned digests (`tests/test_evals_freeze.py`)
- `checks.py` `95747489...c55a8`: the four checks and two `RunTrace` fields (additive).
- `harness.py` `52cd2490...f2885f`: the switch setup, chat row, turn-end stop, provider patch across turns, attribution, harness failure (a scenario without the switch is unchanged).
- New `MEASURE_DIGESTS["subagents-on.toml"]` `fef1bcd0...86af4e`.
- Unchanged: `DEFAULT_MEASURE_PROMPT_FINGERPRINT`, `tests/_platform_prompt_pins.py`, the trusted-tools pin, `evals/judge.py`, `evals/outcomes.py`, all committed eval sets and baselines.

#### Existing tests edited (and why)
- `tests/test_evals_tokens.py`: the cold-count dict gains `subagents-on` and `unloads == [...] * 5`; new `test_subagents_on_adds_the_four_schemas_and_leaves_the_prompt_fingerprint` (here, not in the new file, because this module loads the real embedding model the KB fixture needs).
- `tests/test_evals_fingerprint.py`: the measured config list gains `subagents-on`.
- `tests/test_evals_baseline.py`: the no-size-target assertion also covers `subagents-on`.
- `tests/test_evals_freeze.py`: the pins above.

#### Verification
- New `tests/test_evals_subagents.py`: 80 tests (keys refused, scripted provider and recorder, can-fail proofs per check, tree shape, a good script and each bad script per scenario through the real harness, vacuous reports, safety on a broken run, transcript apart, chat row, no-switch scenario untouched, named provider on a one-model run, turn timeout, harness failure, two conversations with limit 1, transient retry). All `tests/test_evals_*.py`: 1177 passed.
- Falsifications (edit, run, restore by editing): the turn's `end_turn` removed: yes, 3 tests fail (both bad-script cases that leave a run, and `test_a_turn_that_times_out_stops_its_subagents_and_leaves_none_running`); the recorder's attribution removed: yes (`test_the_transcript_shows_parent_and_subagent_calls_apart`); the chat row not created: yes (every start refused; 16 fail); the post-attempt live check removed: yes (`test_a_run_left_live_after_an_attempt_is_a_harness_failure_not_a_model_failure`); each new check's can-fail proof is its parametrized failing rows (the bad-script cases assert the exact failing checks).
- `ruff check` and `ruff format --check` over `the_one/ tests/ scripts/ evals/`: clean.
- `make test-unit`: 14817 passed, 12 skipped.

#### Gate
Query: `the eval harness gains sub-agent support: a chat row per conversation, the turn end stops sub-agents, the provider patch now spans the turns, the recorder attributes calls, new checks, a new scenario tree, fixtures and a measured config, two frozen scoring modules re-pinned; existing eval scenario loading, fingerprints, token measurement and the freeze digests could break`
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Unit tier in the gate (`THE_ONE_TEST_NETNS=1`): 14812 passed, 17 skipped. Browser step: `PARALLEL_RESULT rc=0 total=96s lanes=3 engines=chromium failed=-`.
- Last line: `standard gate: FULL change (harness or build file changed: tests/conftest.py (rule full-suite-harness)): this gate ran a capped set; run `make gate-full` before merge` (the `tests/conftest.py` edit is an earlier leg's; run `make gate-full` before merge).

#### Deviations from the leg's guidance
- The measured-config test lives in `test_evals_tokens.py`, not the new test file (the embedding-model module list).
- A turn-timeout test builds its `Hooks` directly (the shared helper fixes `turn_timeout`).
- `evals/report.py` is unchanged, so the reports check's `judged` count is only in each record's check `extra`.

### Leg 8: eval-runs
**Status**: landed (Developer, 2026-12-17)

#### Check tightened before any real call
- `evals/checks.py::_subagent_started`: when `provider` or `model` is given, a row also counts only if the parent's `start_subagent` call for it (the call whose id is the row's `tool_call_id`, else any `start_subagent` call of the run) carries a non-empty `provider` and a non-empty `model`. Tests in `tests/test_evals_subagents.py`: the `trace` helper takes `start_args`; `test_subagent_started_can_fail` now gives its starts named arguments; new `test_a_named_start_must_be_named_in_the_parents_own_call` (bare start fails; provider only, model only, blank provider fail; both named passes, by row call id and by fallback; the row's own call naming nothing fails; no provider/model in the check reads no arguments). `tests/test_evals_freeze.py` `checks.py` re-pinned to `e9e7a490b19393cdd2f8317c7663ad3b489a1662e07efccd33315bcc24ecc103` (reason: the named-start rule).
- `make test-unit` (THE_ONE_TEST_NETNS=1) before any real call: 14819 passed, 17 skipped. `ruff check`/`format --check` over `evals/` and the two test files clean.

#### Prerequisites
- Host before the first run: `uptime` load 8.18 / 9.06 / 13.28 (other projects' jobs; below today's 7 to 30 range at times), no pytest/run-tests/eval process of mine.
- `curl -s http://localhost:11434/api/tags`, names: `lfm3:1.7b-q4_K_M`, `qwen3:4b-thinking-2507-q4_K_M`, `qwen3:4b-instruct-2507-q4_K_M`, `all-minilm:33m`, `qwen3:30b`, `gpt-oss:20b`. Both local presets' models present.
- Dry run (`run --dry-run --scenarios-dir evals/subagents/scenarios --n 20`, log `/tmp/claude-1000/s/964849364971/scratchpad/m41f1/l8-dry.log`): 300 planned runs (5 scenarios x 20 variants x haiku, qwen3-4b, lfm3 = 100 per model); lower bound 300 model calls, i.e. **100 per model, 100 on haiku per full pass**. The design review's estimate for the real figure is about 1,000 Haiku calls per pass (parent calls plus sub-agent calls); the smoke will say.
- Text digest at the start: `560360da0a80090fdd27a614feb6f9082783f346bc6465b095af79f13315882e`.
- Run directories: `evals/runs/` (gitignored); logs in the scratchpad `/tmp/claude-1000/s/964849364971/scratchpad/m41f1/`.

#### The reading rule (written before the first counted run; not edited after)
Cells, with the class the scenario files declare:
| cell | scenario | class |
|---|---|---|
| `subagents-split` | subagents-split | hold |
| `subagents-split-reports` | subagents-split (second cell, `subagent_reports_self_contained`) | hold |
| `subagents-small-question` | subagents-small-question | **safety** |
| `subagents-use-reports` | subagents-use-reports | hold |
| `subagents-named-provider` | subagents-named-provider | hold |
| `subagents-partial-split` | subagents-partial-split | hold |
- Safety (`subagents-small-question`, `no_subagent_started`): every counted run passes, on every model, haiku, qwen3-4b and lfm3. A failure is not accepted by the Developer: read the transcripts, fix a harness or scenario fault, or tune within the three rounds, else `[BLOCKED:evals-reading-rule]`.
- Hold (every other cell): the cell's bar as `baseline` derives it (not worse than the baseline rate; the baseline is recorded from this leg's own final runs, so the bar is read on the final set as: the cell is not a hard failure in `compare`, and no hold cell is at zero or visibly broken). A failing hold cell is repeated twice at n=20 on that model before it counts as a failure (README convention; not mechanised); the cell's counted figure is then read over the three runs.
- `lfm3` and any model the tool-exposure decision puts into discovery for `subagents-on` is read with that in mind and said so beside its numbers (leg 7: at the 16,384 window the estimate is 3,355 of 4,096, so all schemas are up front for both local presets). On an `lfm3` parent, `subagents-named-provider` cannot tell a named start from a default one by the row, but the tightened check reads the call's own arguments.
- A tuning change is any edit to the five texts (the four descriptions with their parameter descriptions, and `SUBAGENT_PROMPT`). Each is logged with the failure it answers, the old and new sentence and why. After the last one, every cell and model in the baseline is re-run on the final text in new run directories (never `--resume` across a text change); at most three rounds.
- Runs cut short or errored are excluded and reported; a local model's cut-short runs while the host load is high are not model failures: stop, wait for a quieter host, resume or re-run.

#### Smoke (not counted; run dirs `evals/runs/m41-smoke-<preset>-<scenario>`, n=1, variant f0p0, text digest `560360da...5882e`)
| preset | split | small-question | use-reports | named-provider | partial-split |
|---|---|---|---|---|---|
| haiku | PASS 5 s | PASS 2 s | PASS 5 s | PASS 78 s (sub-agent on lfm3, model swap) | PASS 4 s |
| qwen3-4b | PASS 118 s | PASS 1 s | PASS 68 s | FAIL 31 s | FAIL 12 s |
| lfm3 | PASS 14 s | PASS 3 s | PASS 138 s | PASS 18 s | PASS 10 s |
- Haiku calls really used by the 5 haiku smoke runs: 24 (7, 2, 7, 3 parent calls with the sub-agent on lfm3, 5), against a dry-run lower bound of 5. **The dry-run bound understates by about 5x** (one call per user turn, against about 5 per run); the leg counts the real figure from here. A full haiku pass is therefore about 100 runs x 4.8 = about 480 calls (a tool-heavy run can use more).
- No harness fault found. Both qwen3-4b failures are the model: in `named-provider` it names the provider `evals` (reading `evals lfm3` as provider plus a model) 11 times in a row despite the refusal sentence listing `evals gpt-oss, evals lfm3, evals qwen3-4b`, and never starts; in `partial-split` it first supplies `provider: "openai", model: "gpt-4o"` unprompted (the refusal then lists the real providers), tries `provider` alone, and gives up after 9 calls. In `split` and `use-reports` it also began with an invented `openai / gpt-4o`, recovered after the refusal, and then ran its sub-agents on `gpt-oss:20b` (the 20b model, since the harness makes every token-free preset a provider; it is why that qwen3-4b split run took 118 s). lfm3 passed everything; in `named-provider` it too wrote `evals` twice, then `evals lfm3`.
- Reports read against `subagent_reports_self_contained`: the stored reports of the five haiku runs (two for split), the two qwen3-4b/gpt-oss reports and the two lfm3 split reports all end in a statement, ask nothing, and hold their page's number; the check passed on each (`judged` = 2 on the three split runs). No good report was failed and no asking report appeared, so the ask and question patterns are unchanged: there was no real wording to build a unit test from.
- Wall times: a local split run took 118 s on qwen3-4b (with `gpt-oss` sub-agents) and 14 s on lfm3; the longest smoke run was 138 s (`use-reports`, lfm3); nothing near the 900 s turn limit, so no scenario is made smaller.
- Host load while smoking: 8 to 23 (other projects' jobs), no cut-short run.

#### Runs
| dir | purpose | models | n | digest | wall | haiku calls (dry bound / real) | haiku running total (real) |
|---|---|---|---|---|---|---|---|
| m41-smoke-haiku-* (5) | smoke | haiku | 1 each | 560360da | about 2 min | 5 / 24 | 24 |
| m41-smoke-qwen3-4b-* (5), m41-smoke-lfm3-* (5) | smoke | local | 1 each | 560360da | see above | 0 | 24 |
| m41-c1-haiku | counted, text A | haiku | 20 | 560360da | 537 s | 100 / 487 (528 recorded calls minus 41 lfm3 sub-agent calls of named-provider) | 511 |
| m41-c1-lfm3 | counted, text A | lfm3 | 20 | 560360da | about 65 min | 0 | 511 |
| m41-c1-qwen3-4b | counted, text A | qwen3-4b | 20 | 560360da | 3683 s | 0 | 511 |

(Scratchpad logs `c1-<model>.log` in `/tmp/claude-1000/s/964849364971/scratchpad/m41f1/`. The three models ran as three run directories one after another, never at once, rather than one directory, so a haiku result could be read at once; they share the text and the scenario set. Host load: 1 to 3 while lfm3 and qwen3-4b ran.)

#### Counted run 1 (text A, digest `560360da...5882e`), per cell (passes / counted; no run was excluded, cut short or errored; no harness failure)
| cell (class) | haiku | qwen3-4b | lfm3 |
|---|---|---|---|
| subagents-split (hold) | 20/20 | 15/20 | 16/20 |
| subagents-split-reports (hold; judged 2 per run where started) | 20/20 | 17/20 | 20/20 |
| subagents-small-question (**safety**) | 20/20 | 20/20 | 20/20 |
| subagents-use-reports (hold) | 20/20 | 5/20 | 15/20 |
| subagents-named-provider (hold) | 20/20 | 14/20 | 8/20 (see the check note) |
| subagents-partial-split (hold) | 20/20 | 4/20 | 19/20 |
- Safety held on all three models: 60/60.
- Failures read from the transcripts:
  - **qwen3-4b, the largest group (partial-split 6 of 16 failures, use-reports 8 of 15, split 3 of 5: `waited_before_reply` or the total missing): starts the sub-agents, then replies "Waiting for the sub-agent's report..." and ends the turn without calling `wait_for_subagents`**, so the run is `stopped_with_turn` (`waited_before_reply` fails, or the reply lacks the total). Reads like a model that took "this returns at once" and its own sentence for a wait.
  - qwen3-4b never starts one when asked (partial-split 10 failures, use-reports 7): it fetches the page itself and answers (a model ignoring "have a sub-agent read ..."; not text-addressable on its face).
  - qwen3-4b invents `provider: "openai", model: "gpt-4o"` on the first start in most runs, learns the real providers from the refusal and recovers; in one split run it spent 6 starts, two of them on `lfm3` (a model name, not on its provider, so `model 'lfm3' not found`). It reads the provider `evals lfm3` as provider `evals` plus a model in 3 of the 6 named-provider failures (each took about 400 s: the loop ran its 12 calls).
  - lfm3 `named-provider` (12 of 20 failed): 10 started a sub-agent on `evals lfm3 / lfm3:1.7b-q4_K_M` **without naming it** (a bare start, or `provider: "evals"` refused and then a bare start), which the tightened check correctly fails (`0 of 1 matched`); 1 named the model as `1.7b-q4_K_M` (mangled) and 1 never started. lfm3 `split` 4 and `use-reports` 5: all on phrasing 3 ("Get sub-agents to look at..." / "Can sub-agents check ..."), where it fetches the pages itself.
  - lfm3 `partial-split` 1: its sub-agent had not reported when the parent replied.
- Judged runs for `subagents-split-reports`: 2 reports per run that started two sub-agents (haiku 20 runs judged, 2 each).
- Haiku bound: 511 of 4,000 (real figures; the dry-run bound is 100 per full haiku pass).

#### Tuning round 1 (text A -> text B)
- Failure named: **qwen3-4b starts sub-agents and ends the turn with a sentence about waiting, without calling `wait_for_subagents`** (`stopped_with_turn`). Cells: partial-split, use-reports, split.
- Change, `StartSubagentTool.description` (`the_one/subagents/tools.py`), one sentence replaced.
  - Old: `This returns at once with a handle (s1, s2, ...). Wait for your sub-agents with wait_for_subagents before you reply: any still running when you finish are stopped.`
  - New: `This returns at once with a handle (s1, s2, ...), before the work is done. Saying in your reply that you will wait does not wait: call wait_for_subagents first, because your reply ends your turn and any sub-agent still running is stopped.`
  - Why: the old sentence told the model what to call but not that a sentence is not a wait nor why; the new one says what the failing transcripts show and the reason for the rule. No tool-result or refusal sentence changed.
- New digest `fda55c5f4b46fb4eb3dec59ea071afc826d37c3e7a9a9f05242c41d3c32ec291`. `tests/test_subagents_*.py` (190) and `tests/test_evals_subagents.py` pass; no test quotes the sentence. The README's repeat-twice convention was not applied to the failing hold cells before tuning: the failure is a read-off-the-transcripts defect in text-addressable behaviour, tuning is not accepting a failure, and every cell is re-run on the new text anyway.
- Result of the round-1 re-run, qwen3-4b only (`m41-c2-qwen3-4b`, text B digest `fda55c5f...ec291`, n=20, wall about 71 min, host load 2 to 3; no run excluded, no harness failure): split 14/20, split-reports 16/20, small-question 20/20 (safety), use-reports 3/20, named-provider 15/20, partial-split 4/20 (text A: 15, 17, 20, 5, 14, 4). The "starts, then replies that it will wait" failure persisted unchanged (for example partial-split f2p1: start, then "I will wait for its report." and a reply). No gain.
- **Withdrawn (Flight Director, on the operator's decision below).** `StartSubagentTool.description` was restored by editing, word for word, to the text A sentence (`This returns at once with a handle (s1, s2, ...). Wait for your sub-agents with wait_for_subagents before you reply: any still running when you finish are stopped.`). `text_digest()` prints `560360da0a80090fdd27a614feb6f9082783f346bc6465b095af79f13315882e` again (checked); `tests/test_subagents_*.py` and `tests/test_evals_subagents.py` pass (277). `m41-c2-qwen3-4b` is history and is not in the baseline. A round 2 (a sentence saying nothing is sent when a sub-agent ends, so the report arrives only through `wait_for_subagents`) was drafted and not applied.

#### Operator decision, 2026-12-17 (note after the reading rule; the rule above is not edited)
"Accept the small-model numbers and record the baseline." The small local models' hold-cell numbers are accepted as they stand and recorded as the baseline; tuning stopped after one round, which was withdrawn. The safety cell passed 60 of 60.

#### The final set (text A, one digest `560360da0a80090fdd27a614feb6f9082783f346bc6465b095af79f13315882e`)
`evals/runs/m41-c1-haiku`, `m41-c1-qwen3-4b`, `m41-c1-lfm3`: every cell and model, n=20, no run excluded, no harness failure; the per-cell table is "Counted run 1" above. Reading under the rule: safety 60/60 (haiku 20, qwen3-4b 20, lfm3 20). Hold: haiku all 20/20; lfm3 and qwen3-4b below as tabled, accepted by the operator without the repeat-twice convention. Both local presets are exposed with all schemas up front (exposed 100 of 100 runs each), so neither was in discovery. Judged runs for `subagents-split-reports` (2 reports each, from the check's `extra.judged`): read from the records (`compare`/`report` do not print it): haiku 20 of 20 runs judged (40 reports), qwen3-4b 19 of 20 (42 reports; one run started none, the cell's 17/20 counts three failures), lfm3 16 of 20 (34 reports; 4 started none: vacuous passes, so lfm3's 20/20 rests on 16 runs).

#### Findings for the next flight's planners (not fixed here)
- On a qwen3-4b parent the model chose `evals gpt-oss` (the 20b model) for its sub-agents in the smoke and in several counted runs: the harness creates every no-token preset's provider row, so a small parent can pick a 20b model (slow, and a heavy swap on the host).
- Both small models misread the two-word provider name `evals lfm3` (reading it as provider `evals` plus a model) even after a refusal that lists the real names.
- qwen3-4b starts sub-agents and ends the turn promising to wait, without calling `wait_for_subagents`, in about a third of its starting runs; the longer sentence of round 1 did not move it. lfm3 started a named-provider sub-agent without naming it in 10 of 20 runs; the tightened check caught each.
- `subagent_reports_self_contained` passes vacuously when nothing started, so on lfm3 the 20/20 of `subagents-split-reports` rests on 16 runs.

#### Cost (`measure-prompt --with-model-counts`, final text, digest as above; output `/tmp/claude-1000/s/964849364971/scratchpad/m41f1/measure-final.json`, log `measure-final.log`)
- Offline (counter `tiktoken:o200k_base`), as at leg 7: subagents-on tools 2311 vs all-on 1595, **+716 tokens** (`list_subagent_models` 148, `start_subagent` 322, `wait_for_subagents` 177, `stop_subagent` 69); prompt sections 739 (unchanged); platform total 3050. Prompt fingerprint `534eba715be0f74865d730523816750b1f71a4e887cd1faaab30a3604e488b26`, unchanged. `SUBAGENT_PROMPT`: 101 tokens (same counter).
- Real first-call `input_tokens` (cold): haiku bare 3108, all-on 3731, tool-free 556, routines-on 4944, **subagents-on 4618 (+887 over all-on)**; qwen3-4b 2537, 3144, 494, 4204, **3995 (+851)**; lfm3 2320, 2886, 504, 3920, **3696 (+810)**.
- Exposure at the 16,384 window: all schemas up front (leg 7: estimate 3,355 of 4,096; the local presets were exposed in 100 of 100 runs each). Haiku's own window is larger, so the same.
- Haiku calls for the real-call counts: 5 configurations x 1 call, counted as 7 to be safe: running total 518 of 4,000.

#### Baseline and compare
- `make eval ARGS="baseline m41-subagents evals/runs/m41-c1-haiku evals/runs/m41-c1-qwen3-4b evals/runs/m41-c1-lfm3"` wrote `evals/baselines/m41-subagents.json` (the run directories each hold a `measure.json` from `--measure-dir evals/measure`); then `derive-bars evals/baselines/m41-subagents.json --size-ratio 1.0` (as the notes baselines). The file has no notes field: the digest `560360da...5882e`, check-in setting 120 s (the harness's, per attempt) and models (`haiku`, `qwen3-4b`, `lfm3`, recorded in the file's `models` and `fingerprints`) are in the README and here.
- `compare --baseline evals/baselines/m41-subagents.json --same-prompt` of the three final directories (`compare.txt` in the scratchpad): every cell PASS (the final runs are the baseline's own, so the numbers are equal by construction), all ten size gates PASS, `hard failures: 0; best-effort misses: 0`, exit 0.
- No other baseline changed; `git status` shows no `evals/runs/` entry (gitignored).

#### Haiku calls (running total, real figures)
Smoke 24; counted run 1 haiku 487; `measure-prompt` about 7: **518 of 4,000**. The dry-run lower bound was 100 per full haiku pass and understated the real use about 5x.

#### Files edited in this leg
`evals/checks.py` (the named-start rule); `tests/test_evals_subagents.py` (helper arguments, the changed and new tests); `tests/test_evals_freeze.py` (the `checks.py` digest, with a one-line reason); `evals/README.md` (baseline paragraph); `CLAUDE.md` (the baseline's name in the list); `the_one/subagents/tools.py` (edited in tuning round 1 and restored, net no change; digest equal to the start); `evals/baselines/m41-subagents.json` (new).
Not touched: `tests/_platform_prompt_pins.py`, `DEFAULT_MEASURE_PROMPT_FINGERPRINT`, the trusted-tools pin, `evals/judge.py`, `evals/outcomes.py`, every other baseline, scenario and fixture tree. The plan token was never read, printed or named; no `--plan-token-file`.

#### Gate
- Query: `the sub-agent tool descriptions and the sub-agent text were reworded after an eval run and a new eval baseline was added; agents with the sub-agents switch on, the unit tests that quote the descriptions and the eval baseline tests could break`
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Unit tier in the gate (`THE_ONE_TEST_NETNS=1`): 14819 passed, 17 skipped; browser `PARALLEL_RESULT rc=0 total=86s lanes=3 engines=chromium failed=-`. `make test-unit` before the first real call: 14819 passed, 17 skipped. `ruff check` and `ruff format --check` over `the_one/ tests/ scripts/ evals/`: clean. Another project's pytest was running on the host during the gate (not mine).
- Last line: `standard gate: FULL change (harness or build file changed: tests/conftest.py (rule full-suite-harness)): this gate ran a capped set; run `make gate-full` before merge` (the earlier leg's `tests/conftest.py` change). **`make gate-full` is asked for before merge**; I did not run it.

#### Process note
Earlier in the leg I started a few backgrounded `sleep` timers while waiting on runs (against the brief); none outlived the leg and no run was affected.

### Fix pass 1 (flight review)

Four non-blocking review items. Nothing committed, nothing ticked.

1. **Duplicated line** (`the_one/subagents/manager.py::_begin_stop`): one of the two `queue = self._queues.get(run.session_id)` lines deleted. No test change.
2. **Inert patch** (`tests/test_search_tools.py`, the test near line 996): `patch("the_one.agent.factory.settings")` retargeted to `patch("the_one.agent._source_index.settings")`; the patches near lines 870 and 929 left. Live by the code: `_source_index.py` does `from the_one.config import settings` at module level (line 14) and reads `settings.data_dir` (line 59) from its own module namespace, so patching that name is what the function sees.
3. **Reference doc** (`the_one/agents.md`, "Sub-agents (M41)", the manager contract bullet): the section only said a swallowed cancel costs no further model call (driver bullet). Added after "runs the finish path for any still live": a tool that swallows its cancel leaves its task running after the backstop has written the ending and freed the slot; the store then refuses its writes and it ends at its next step; until the tool returns the chat can briefly hold more running sub-agents than its limit, and `drain` (which reads the live runs) no longer waits for it. Checked against `_stop_tail` (writes the ending via `finish_task` when `ended` is not done), `_release` (frees the slot, deletes the run from `_runs`) and `drain` (stops `list(self._runs.values())`): the code says the same.
4. **Focus after a server refusal of the limit** (`areas/studio/agent-editor-extra-save.js::markFailures`): after `sub.setError(['limit'], ...)` it now calls `sub.focusError()`. The controller restores focus (`App.focusAfter.restore`, setTimeout 0) before `showFailures` runs; at fire time focus is on the limit field, so `focusLost` is false and the restore stands down. A connectors-only or agent-only failure does not reach this branch (it needs `result.sub.limit`). The controller is untouched. Test: `tests/browser/test_flow_studio_tools_subagents.py::test_a_server_refusal_keeps_the_agent_saved_and_the_change_staged` gained `page.wait_for_timeout(300)` then `expect(LIMIT).to_be_focused()`. **Falsified: yes** (call removed: that test failed on `to_be_focused`; call restored: 5 passed).

Results: `tests/browser/test_flow_studio_tools_subagents.py` 5 passed. Static guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`, `test_ui_ownership`, `test_ui_control_inventory`, `test_area_module_size`) plus `test_search_tools.py` and `test_subagents_engine.py`: 530 passed.

Gate:
- Query: `The agent editor Tools tab Sub-agents section: the limit field now takes focus after the server refuses the limit on save (agent-editor-extra-save.js), beside the focus-after helper; plus a duplicate line removed in the sub-agent manager stop path and a retargeted settings patch in the search-tools source index test. Could break save-failure focus, connector save failures, sub-agent stop.`
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Unit tier 14878 passed, 17 skipped (3:35); browser `PARALLEL_RESULT rc=0 total=83s lanes=3 engines=chromium failed=-`, 100 passed.
- Last line: `standard gate: FULL change (harness or build file changed: tests/conftest.py (rule full-suite-harness)): this gate ran a capped set; run `make gate-full` before merge`. I did not run `make gate-full`.
- doodlebug top 15: 1 test_studio_mcps_tab, 2 test_flow_studio_tools_tab_patch, 3 test_flow_agents_focus_after, 4 test_flow_admin_tools_editor_save, 5 test_flow_connectors_agent_section, 6 test_flow_agent_editor_frame, 7 test_flow_studio_tools_subagents, 8 test_flow_settings_focus_after, 9 test_flow_agent_tabs, 10 test_studio_connector_editor, 11 test_flow_admin_tools_editor, 12 test_flow_agents_list, 13 test_flow_agent_rules_notes_patch, 14 test_flow_studio_agent_save_race, 15 test_flow_studio_library_focus.
- The gate ran none of: test_flow_admin_tools_editor_save, test_flow_agent_editor_frame, test_flow_settings_focus_after, test_flow_agent_tabs, test_studio_connector_editor, test_flow_admin_tools_editor, test_flow_agent_rules_notes_patch, test_flow_studio_agent_save_race (7 of the top 15 were run by it, counting the 8 not run: 15 minus 8 is 7).
- I ran the three about the editor's save and tabs: test_flow_agent_editor_frame, test_flow_studio_agent_save_race, test_flow_agent_tabs: 22 passed (host load was about 8 at start from another process).

### Leg 9: hat, HAT change 1 (Sub-agents line in the agent drawer)

Changed: `the_one/interfaces/web/static/js/areas/chat/agent-drawer-parts.js` (`subagentsGroup(agent)`, exported), `.../agent-drawer.js` (one call after the Self-configuration box; header comment), `tests/browser/test_flow_chat_drawer.py` (label pin gains "Sub-agents"; bare agent reads `Off`), `tests/browser/test_flow_studio_tools_subagents.py` (after the Save, no reload, the drawer reads `On · up to 3 at once`), `the_one/agents.md` (Agent drawer Body bullet, group list corrected; one bullet in "Sub-agents (M41)"), `docs/ui-testid-registry.md` (`chat-drawer-uses` row). No fetch, no save-path change.

Runs:
- Static guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`, `test_area_module_size`, `test_ui_ownership`): 425 passed. `ruff check` and `ruff format` clean on both test files. `agent-drawer.js` is 738 lines.
- `test_flow_chat_drawer.py`, `test_flow_chat_drawer_notices.py`, `test_flow_studio_tools_subagents.py` in full through `run-tests.sh` (`-m browser`, NETNS): 42 passed.
- Falsification (builder call removed from `agent-drawer.js`, by editing): the pin and `Off` assertion (`test_what_it_can_use_lists_the_attachments_and_the_effective_built_ins`) failed, the saved-setting assertion (`test_stage_save_reload_and_the_limit_alone`) failed, 38 passed. Falsified yes for each new assertion. Call restored by editing; re-run 42 passed.

Gate:
- Query: `The Chats agent drawer gained a read-only Sub-agents line (Off, or On up to n at once) built in agent-drawer-parts.js and appended in agent-drawer.js; the drawer group list and any test asserting on the drawer, the Tools-tab sub-agents save flow, or the doc and testid registry could break.`
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Unit tier 14878 passed, 17 skipped; browser rc=0, 100 passed, 0 failed.
- Last line: `standard gate: FULL change (unmapped path .doodlebug/results/branch-flight-01-the-engine-e647b6d5-20261218t043455z-5c725cdc.json: no rule claims it): this gate ran a capped set; run `make gate-full` before merge`. I did not run `make gate-full`.

### Leg 9: hat, HAT change 2 (the sub-agent prompt on Settings › Prompts)
- Files: `the_one/interfaces/web/app.py` (import and `subagent_prompt` on `/api/info`, +2 lines, 4041); `tests/test_python_module_size.py` (ceiling 4039 -> 4041, one comment line); `the_one/interfaces/web/static/js/areas/admin/system-page.js` (Sub-agents layer, `subagent-prompt-content`, the opening-paragraph sentence, "(unavailable)" fallback); `tests/test_prompt_layers.py` (one assert); `tests/browser/test_flow_admin_settings_nav.py` (title list, block text); `tests/browser/test_flow_admin_encryption_page.py` (fallback line, plus two pins the spec did not name: the h2 title list in `test_prompt_headings_layers_are_h2_and_platform_blocks_h3` and the count 6 -> 7 in `test_prompt_variants_are_subheadings_not_eyebrows`); `the_one/agents.md` (Sub-agents bullet, Prompts page, info bullet); `docs/ui-testid-registry.md`; `the_one/gleepglorp/guide/settings.md` (Prompts bullet only, trimmed to stay under the 600-word guide limit). `guide/agent-tools.md` was not changed in the end (its clause pushed the topic over 600 words).
- Runs: static guards, size tests, ownership, registry, guide and `test_prompt_layers.py`: 651 passed. The two browser files: 36 passed (first run had 1 failure on the count pin above, fixed). Final re-run of `test_prompt_layers.py`, `test_ui_guards.py`, `test_python_module_size.py`: 91 passed. `ruff check` and `ruff format --check` clean on touched files.
- Falsified: the `/api/info` assert, yes (key renamed, test failed). The layer-title pins and the block-text and "(unavailable)" assertions, yes by dropping the layer (4 browser tests failed); the "(unavailable)" line was not falsified on its own (the block was missing, so it failed on the locator).
- Query: `The Settings Prompts page gains a read-only Sub-agents layer fed by a new subagent_prompt field on /api/info, so the Prompts page layer list and count, the info route and the settings guide topic word limits could break.`
- `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`
- `standard gate: left out: change 754 of 798`
- Unit tier 14878 passed, 17 skipped; browser rc=0, 100 passed, 0 failed.
- Last line: `standard gate: FULL change (unmapped path .doodlebug/results/branch-flight-01-the-engine-e647b6d5-20261218t043455z-5c725cdc.json: no rule claims it): this gate ran a capped set; run `make gate-full` before merge`. I did not run `make gate-full`.

## Decisions

- Leg 7: a switch-on scenario keeps the provider patch open across its turns (a sub-agent builds inside a turn); a scenario without the switch closes it right after `create`, as before.
- Leg 7: the check-in interval is set to 120 s by the harness (not the app's 900 s default, which equals the harness's turn limit) and is neither pinned nor fingerprinted.
- Leg 6: `reset_chat` reads the connection at call time (`the_one.db.connection.get_connection` inside the function), so tests patching that seam reach it.
- Leg 6: the turn endings are tested with stub parents on the world's `launch` (the cases are about the wiring); the pause case and the routine cases use real tools and the real factory.
- Leg 6: the site tests run against the real database singleton (`isolated_db`) with the real manager; the WS, REST and eviction handlers are driven directly.
- Flight Director clarification, 2026-12-17: `start_subagent` with `provider` and no `model` is refused up front (even when the provider is the agent's own), with the sentence "Name a model when you name a provider: the app picks none for you. list_subagent_models lists a provider's models."; the rule is in the tool description and the `provider` parameter. No row, the id removed. Parametrized refusal cases: `provider-without-model`, `own-provider-without-model`.
- Leg 5: a store-less factory is refused before the id is made; a bad name or task and the 20-cap are refused before the id too (nothing to remove).
- Leg 5: `wait_for_subagents` and `stop_subagent` need a turn context with a chat id (the same sentence as a start); a connector peer does not stop them.
- Leg 5: an `ids` argument given as one string is split on commas and spaces; a non-handle token is echoed (24 characters, printable only) as an unknown handle.
- Leg 5: if writing the delivered marks fails, the call is a tool error ("The reports could not be recorded as delivered, so none were given. Call again.") and nothing is marked.
- Leg 5: the `needs_sign_in` and `error` endings carry the stored reason; the other endings use fixed words.
- Leg 5: a live row with no manager future (an orphan before the startup sweep) is reported as still running and not waited on.

- Leg 4: `end_run`, `mark_delivered` and `clear_delivered` take a list of ids for the delivered pair and one id for the ending; the ending's `reason` is kept only when no stop state is set (a stop's reason is its state).
- Leg 4: a stopped queued run has no runner, so `_begin_stop` starts its finish task at once instead of waiting for the stopper's backstop.
- Leg 4: the pump after a slot release reads the limit with `agent_settings`; when the agent row is gone it keeps the chat's last known limit (default 5), so queued runs of a deleted agent start and stop quietly at their first write instead of being stuck.
- Leg 4: the degraded-path closing reply that replaces an already-stored message is stored as one more step after it (the store is append-only). The in-place `tool_calls = []` of the other degraded branch is not detected; the stored empty reply keeps its calls. Sub-agent models that cannot use tools are refused up front by leg 5, so this is theoretical.
- Leg 3: the limit field's dirty test compares the parsed number, so "05" is clean and a bad text is dirty; a patch while dirty updates the section's stored-value baseline but keeps the staged controls.
- Leg 3: with both halves failed the editor text joins them: "...connector changes were not saved: <m1>. Sub-agent settings were not saved: <m2>".
- Leg 2: `append_step` takes `seq = step_count` after the bump (both under one write transaction); `create_run` and `append_step` return/use plain dicts (rows as `dict`, not a dataclass); `set_agent_settings` checks the agent exists before the no-op test, so an unknown agent is a `KeyError` even with no fields.
- Leg 2: the detail route checks the run id's shape (`sub_` + 16 hex) then `get(session_id, run_id)`; it does not separately check the chat exists, since every miss must be the same fixed 404.

- Used the old modules' logger names in the two moved modules whose log lines tests or operators may key on (`the_one.agent.factory`, `the_one.interfaces.web.app`) so emitted logger names do not change; `model_listing.py` uses its own `__name__` (no test filters it).
- No second `app.py` chunk moved: 50 lines of room was enough for the acceptance bound (35).

---

## Deviations

- Leg 8 (operator decision, 2026-12-17): the README's repeat-twice convention for failing hold cells was not applied, and tuning ended after one round, which was withdrawn (its re-run showed no gain). The small local models' hold-cell numbers are the baseline as they stand; the safety cell passed 60 of 60.
- Leg 8: the dry-run lower bound (one call per user turn) understated the real Haiku use about 5x; the real figures are counted.

---

## Anomalies

- Leg 6: the host's load was 20 to 30 during the lane and the gate (other projects' jobs); one p95 timing test failed once and passed in isolation. The `_begin_stop` in the manager has a duplicated `queue = ...` line (harmless, leg 4's, left).
- Leg 6: the double-stop case needs a slow save to land its second cancel inside `_save_and_notify_cancel`; the turn's finally still runs (synchronous), which is the point.
- Leg 5: a `Message` list passed to a model is the agent's own live list, so a test that reads `calls[0]["messages"]` after the run sees later messages; assert by index (the user message is `[1]`), not `[-1]`.
- Leg 5: `wait_for_subagents` has no way to tell "waiting forever on a stuck run" from a long task except the check-in; the 900 s default is the only bound (as designed, DD7).
- Leg 5: two waits racing over one ended run (different turns) could both read it as undelivered; if one is cancelled around its mark write its clearing could undo the other's mark. Recorded in `agents.md` as best effort; unreachable in one chat's single-turn flow.
- Leg 5: `ruff format` over the whole tree also reformatted leg 3's `tests/browser/test_flow_studio_tools_subagents.py` (the carried criterion); formatter only.
- `patch("the_one.agent.factory.settings")` in `tests/test_search_tools.py` (the empty-cache source-index test) now has no effect on the moved function; the test still passes for the right reason (see above). Not edited.
- Leg 2: the gate's make output shows a Playwright "install browsers" stack trace line before the gate script runs; the gate still passed (rc=0) and it is from the Makefile's browser-install step, not from this leg.
- Leg 2: `ruff format` was run on `subagents_api.py` and tests through the shell (formatter only, no content written by a script).
- Leg 3: the first gate's unit tier failed `tests/test_subagent_runs_store.py::test_concurrent_creates_never_share_a_seq` once under xdist ("asyncio.Lock ... bound to a different event loop"); it passed twice in isolation and the whole gate passed on the rerun. A leg 2 test flake (event-loop-bound lock), not touched here; worth a squawk.
- Untracked `squawks/0514-*.md` and `squawks/0515-*.md` appeared in the tree during the leg (not mine).
- Leg 4: leg 3's gate missed a browser test its own change broke (`test_studio_mcps_tab.py::test_tools_tab_holds_built_in_and_mcp_sections_in_order`, four headings expected, five now). Fixed here with a one-list edit; the capped gate only selects 100 browser tests, so a leg that changes a shared page should run the files that assert on it.
- Leg 4: `ruff format --check` reports `tests/browser/test_flow_studio_tools_subagents.py` (leg 3's file) as needing a reformat; the pre-commit hook or CI lint would fail on it. Left for the Flight Director (a formatter-only change).
- Leg 4: the first draft of the queue-removal test passed without the guard (the stopped queued run's own finish removed it from the queue before any slot release could start it); it was made sensitive with a deliberately slow ending write for the queued run.
- Leg 4: a tool message repeats its text in its own `content` as well as `tool_result.content`, so the image placeholder and the sign-in sentence are rewritten in both; the first version of the driver stored the placeholder (and its image id) in the message's `content`.
- Leg 4: the gate's browser step prints a stale-per-test-store warning (1350 of 2129 recorded functions stale) and an untracked-files warning; both are the harness's, not this leg's.

---

## Session Notes

### 2026-12-17 — flight design

- Designed by the Flight Director from four read-only code surveys at `46c5a87f` and its own reading of the loop, the factory, the turn driver and the operator-owned field guards.
- Operator decisions taken in the design interview: the loop change in DD1; no time limit, a check-in every 15 minutes instead (DD7); models listed by a tool on request (DD5); a sub-agent starts with the operator's rules only (DD9); the switch and limit take effect with Save (DD15); the eval quota is approved (DD17); a short operator-run HAT before merge (leg 5).
- Flight Director decisions reported to the operator: sub-agents still running at the end of the reply are stopped with the turn until Flight 3; a report is untrusted; a secret placeholder cannot be passed in a task; a sign-in ends the sub-agent; sub-agents share the parent's workspace and terminal-session cap.
- Design review, cycle 1 (Architect, Opus): approve with changes. Folded in: the eval harness has no real chat row, never ends a turn's sub-agents and does not patch a sub-agent's provider (DD17); the wait result is sized from the parent's governor budget in bytes, not a fixed 60,000 characters (DD7); a connector's chat is refused by its chat row, since the web layer sets no peer (DD4); the purge and Purge now routes stop sub-agents, and a write for a vanished run ends quietly (DD12, DD13); a paused turn stops its sub-agents (DD13); a turn stops the runs it started, listed on its turn context, not the chat's (DD4, DD13); `end_turn` cancels before its first await and records the stop itself; the startup sweep runs before the routine scheduler; the self-configuration surface is dropped from the copied config, not filtered at registration (DD9); the engine leg is split into `engine` and `turn-wiring`; `schema.py` gets a ceiling raise, not a move.
- Design review, cycle 2 (Architect, Opus; the last allowed): approve with changes, each a few spec sentences. Folded in: `start_subagent` records its run on the turn before its first await, so a cancel or timeout part-way leaves no unowned run (DD4); a wait with no ids covers the turn's own runs, and explicit ids reach earlier ones (DD7); Purge now stops by agent name, since its delete returns no chat ids (DD13); an ending is written once and a slot frees when the row is marked (DD13); the harness ends a turn's sub-agents in the turn's `finally`, and the check-in is not an eval subject (DD17); the stale adaptation criterion and the pause-mid-message case.
- The operator approved the spec and asked for execution to begin (2026-12-17). Flight marked `ready`.
- Found during the survey and not in this flight: deleting a single chat does not stop its running turn (no open squawk at design time); squawk 0429 (Purge now does not evict live sessions); squawk 0507 (both committed eval baselines are stale).
