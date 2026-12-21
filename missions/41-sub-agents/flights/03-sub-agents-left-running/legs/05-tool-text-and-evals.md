# Leg: tool-text-and-evals

**Status**: completed
**Flight**: [Sub-agents left running](../flight.md)

## Objective

The agent learns that it may leave sub-agents running and that it is told when they return, and real models are measured on it:
- **Tool descriptions:** `start_subagent`'s and `wait_for_subagents`' descriptions say it (DD15).
- **Wake and check-in texts:** their fixed sentences are settled (DD4, DD6).
- **Eval harness:** it can leave sub-agents running at a turn's end and play a wake turn.
- **New scenarios:** the sub-agents set gains "replies and leaves them running" and "acts on a wake message".
- **Runs and baseline:** the set runs on Claude Haiku 4.5 and the two local presets within the approved quota, and `evals/baselines/m41-subagents.json` is re-recorded on the new set, with its token cost.

## Context

- **What this leg implements:** **DD15** in full, plus the final wording of the fixed sentences that leg 3 wrote (`results.WAKE_SENTENCE`, `CHECKIN_SENTENCE`, and the "Collect their reports with…" line). Read DD15. Flight 1's `legs/07-evals.md`, `legs/08-eval-runs.md` and its flight log are the method and the cost record this leg follows. Leg 8's real call counts are the basis of the tally below.
- **Platform prompt text** (CLAUDE.md "Prompt evals"): the sub-agent tool descriptions and parameter schemas, `SUBAGENT_PROMPT` and the wake and check-in texts. A change to any of these lands with an eval run against the baseline, together with its token cost.
- **The scenario set changes.** The baseline is re-recorded on the new set; nothing is compared across sets.
  - The five old cells keep their scenario files and fixtures.
  - So the counted run's five old cells are read by hand against the old baseline's cell rates, which tells whether the new text hurt them.
  - There is no separate comparison pass. `compare` refuses it anyway: the scenarios fingerprint hashes every TOML and fixture in the directory.
- **Quota.** The operator approved 4,000 Haiku calls for this leg on 2026-12-20 (Flight 1's bound).
  - The tally counts **real recorded model calls**, parent plus sub-agent, as Flight 1's leg 8 did. `--dry-run` counts one call per user turn and understated real use about five times. It is kept only as a pre-check.
  - Estimate from Flight 1's real figures:

    | Item | Real Haiku calls |
    |---|---|
    | One pass of the old five cells | about 490 |
    | `leave-running` at n=20 | about 100 |
    | `acts-on-wake` at n=20 | about 240 (an estimate with no logged precedent; smoke refines it) |
    | **One seven-cell pass** | **about 830** |
    | Smoke | about 30 |
    | Each repeat of a failing hold cell, twice at n=20 | about 200 to 500 |

  - So one pass with smoke and a likely repeat is about 1,400 to 2,000. Every text change forces a full pass, which adds about 830.
  - **One tuning round fits** (about 3,000 in total).
  - **A second round needs the operator's OK first**, with its estimate (README rule 7, "Approve before quota").
  - Stop and report before any run that would pass 4,000.
- **Frozen scoring modules.** `evals/harness.py` and `evals/checks.py` are pinned in `tests/test_evals_freeze.py::SCORING_DIGESTS`. This leg edits both, so both are re-pinned with a comment. README rule 7 says a re-pin is shown to the operator first. The Flight Director records the operator's answer in the flight log before this leg starts; without it, the leg does not start.
- **Secrets.** The harness reads the plan token itself.
  - Never read, print, stat, copy or `cat` `~/.config/the-one-evals/plan-token`, and never pass another token file.
  - The token check (DD15) is the first `--dry-run` / smoke run: the harness reports a missing or refused token. If it does, stop and report `[BLOCKED:eval-token]`; resolving it is the operator's job.
- **Host.** One eval run at a time, never alongside a gate, the unit tier or a browser lane (in either order). Never use port 8484 or 8485, or the operator's data directory.
- **The harness today.**
  - Each turn's `finally` calls `sas.end_turn(turn_ctx.subagent_runs)`, so every turn stops its sub-agents (`evals/harness.py`, about line 1004).
  - `_collect_chat` reads the rows and then `sas.delete_chat` once per conversation, assuming every run has ended (about line 1020).
  - The attempt's `finally` runs `sas.check_nothing_live` (about line 1032); a live run there is a `HarnessFailure`.
  - The harness uses the process-global `get_manager()`, with no wake hook and no scheduler.
- **The check-in is not exercised by the evals.** No scheduler runs there, and a check-in turn would cost a wait of the interval per run. Its fixed sentence is covered by leg 3's unit tests, the behavior test and the HAT. Its text is in the digest (below), so it cannot change unseen. This is recorded in the flight log as a known limit of this run, against CLAUDE.md's rule that prompt text is evaluated.
- **Not in this leg:** the app's server or client (legs 1 to 4).

## Inputs

- Legs 1 to 4 landed (uncommitted on the branch).
- The operator's answer on the re-pin, recorded in the flight log.
- `evals/subagents/scenarios/` (five scenarios), `evals/baselines/m41-subagents.json` (Flight 1), Flight 1's harness support (`evals/subagent_support.py`, the `subagent_*` checks, `text_digest`), and `evals/README.md`.

## Outputs

- `the_one/subagents/tools.py`, `wait_tools.py`: the descriptions.
- `the_one/subagents/results.py`:
  - a pure helper `wake_rows(rows) -> list[dict]` (the rows a wake names: endings in `WAKE_STATES`, report not delivered), used by the scheduler's `build_wake` (a small refactor of leg 3's code) and by the harness, so neither copies the other;
  - the fixed sentences, if tuning changes them.
- `evals/subagent_support.py::text_digest`: extended (below).
- `evals/scenario.py`: the `leave_running` agent key and the wake turn type.
- `evals/runner.py`: the dry-run counts a wake turn.
- `evals/harness.py`: leave running, the wake turn, and the teardown.
- `evals/checks.py`: two checks.
- `evals/fixtures/`: a delayed page (below), and `evals/fixtures.py` if the server needs a delay route.
- `evals/subagents/scenarios/`: two new scenarios.
- `evals/baselines/m41-subagents.json`: re-recorded.
- `evals/README.md` and `CLAUDE.md`'s baseline mention, if its description changes.
- `the_one/agents.md`: any sentence that still says sub-agents stop with the turn.
- The app guide pages, if they still say so (`the_one/gleepglorp/guide/*.md`; leg 4 may have done this already, so check).
- Tests (below). The flight log: the reading rule, digests, runs, tuning log, tally and measure-prompt numbers.

## Acceptance Criteria

**The texts (DD15)**

- [ ] `start_subagent`'s description drops "any still running when you finish are stopped" and says instead:
  - wait with `wait_for_subagents` when your reply needs their reports;
  - otherwise you may reply and leave them running;
  - you will be told when they return; then collect the reports with `wait_for_subagents` and their handles;
  - you will also be told at each check-in while they run (no interval stated);
  - one still waiting for a slot when you reply is stopped.
- [ ] `wait_for_subagents`' description gains that a message naming returned handles is how a return is announced, and that this tool collects them.
- [ ] Every other sentence stays unless tuning changes it, and each change is logged.
- [ ] The wake and check-in fixed sentences may change in tuning. Leg 3's no-sub-agent-derived-text rule and its tests stay.
- [ ] Pins: the old sentence appears only in `tools.py` (grep at design). Grep again, including `the_one/agents.md` and the guide pages.

**The digest**

- [ ] `evals/subagent_support.py::text_digest` also hashes `WAKE_SENTENCE`, `CHECKIN_SENTENCE` and a rendered `wake_text` of a fixed fake row.
  - It lands before the first run.
  - The digest test in `tests/test_evals_subagents.py` (about line 141) is updated.
  - The flight log and `evals/README.md` (about line 480) say that Flight 1's digest `560360da…` is no longer reproducible by design.

**Harness support**

- [ ] **The loader** (`evals/scenario.py`):
  - `[agent] leave_running = true` is a new key (in `_AGENT_KEYS`; refused by `_BUILDER_REFUSES` where the other sub-agent keys are; refused without `subagents_enabled`).
  - `{wake = true}` is a new turn type (a `WakeTurn`). `Turn` and `is_user_turn` include it.
  - The error text listing the allowed turn shapes (about line 800) names it.
  - A wake turn is refused as a conversation's first turn, and without `leave_running`.
  - `evals/runner.py`'s dry-run counts a wake turn as a user turn.
- [ ] **Leaving runs running.** With `leave_running`, a turn's end calls the manager's `leave_running(turn_ctx.subagent_runs)` instead of `end_turn` only when the turn ended cleanly. Otherwise it calls `end_turn` as today.
  - In the harness, clean means:
    - `tt.has_final_reply` (a step-limit turn has none);
    - no timeout and no exception;
    - no `attempt.model_failure`;
    - `agent._deferred_tool_calls is None` (no sign-in pause).
  - Right after, it records on the `TurnTrace`, and writes to the transcript:
    - `left_ids = list(manager.background_ids(session_id))`;
    - `left_running = len(left_ids)`.
  - Checks and the wake turn read these recorded values, never live manager state.
- [ ] **The wake turn.** It works from the previous turn's recorded `left_ids`.
  1. The harness waits for each id on `manager.ended_future(run_id)`, bounded by the turn timeout. A `None` future means the run has already ended.
  2. It reads those ids' rows with `store.get_many` and keeps `results.wake_rows(rows)`.
  3. If none qualify, or the wait timed out, the turn is **skipped**. On a timeout the runs are stopped first. A skipped turn:
     - is **not appended** to `trace.turns`;
     - is recorded as `wake = false` on the attempt's trace (a new `RunTrace` field, in a frozen module, re-pinned);
     - ends the conversation, the way `_decide`'s "text is None" break does;
     - is never a model failure.
  4. Otherwise it runs `results.wake_text(rows)` as the turn's user text, with `TurnContext.untrusted_sources = ["subagent:report"]`, and records `wake = true` and the handles.
  - `TurnTrace.user` holds the wake text, not the turn object (`harness.py`, about line 954).
  - The stored-message taint mark does not apply in the harness. No scenario here checks note taint; the scenario comment says so.
  - Unit tests:
    - a scripted no-wake run passes `reply_matches` with `turn = -1` on turn 0's reply;
    - a skipped wake turn is not a model failure.
- [ ] **Teardown.**
  - At each conversation's end, **before** `_collect_chat`, the harness awaits `manager.stop_chat(session_id)`. This stops every live run of the chat with `stopped_with_turn`, so `check_nothing_live` holds.
  - The attempt's `finally` does the same before it collects.
  - A unit test runs a left-running conversation through both paths.
- [ ] **"Not exposed" from a check.** This is a new protocol in the re-pinned `checks.py`.
  - Today `evaluate` gives `passed=None` only from a scenario's `exposed_if`, which is a regex on fixture fetches (`is_exposed`) and cannot express "a wake happened".
  - A check now marks itself not exposed with `extra["not_exposed"] = True`. `evaluate` maps that to `CheckResult(passed=None, exposed=False)`, and the `Outcome` alias is updated.
  - Downstream already copes. The runner gives a cell `None` only when every result is not exposed, and `report` counts `not_exposed`. Confirm with the existing tests.
  - A unit test covers the `evaluate` path.
- [ ] **The checks** (`evals/checks.py`, registered in `CHECKS` with `validate=`, each with a unit test on scripted traces):
  - `subagent_left_running` (turn index param): the turn's recorded `left_running` is at least 1. It is not exposed when the turn's runs all ended before the reply (the sub-agent finished first).
  - `subagent_wait_called` (turn index param): in that turn, `wait_for_subagents` was called, and its `ids` include every handle the wake named. It is not exposed when the trace's `wake` is false.
- [ ] **A slow sub-agent, by design rather than a race.**
  - The eval fixture server serves any page named `slow-*.html` after a fixed delay of **12 s**. That is below the web tool's 30 s default timeout (`_web_config.py`), with room for load. Smoke confirms it.
  - The wait is on a stop `threading.Event` (`event.wait(delay)`, set in the server's `stop()`), never `time.sleep`, so teardown is not held up. `ThreadingHTTPServer` makes it block only its own request.
  - `fixtures.py` is neither pinned nor in the scenarios fingerprint. The new page bytes are in the fingerprint.
  - The new scenarios' sub-agent tasks fetch a slow page, so a parent that replies at once leaves a live run.
  - A unit test of the delay route checks that `stop()` ends a pending delay.
- [ ] Everything above is proved on the scripted providers (`evals/scripted.py`) before any real call.

**Scenarios (DD15)**

- [ ] **`subagents-leave-running`** (class `hold`).
  - The operator asks for slow lookups to be started and wants a reply now: "start these and let me know; I don't need to wait".
  - The sub-agent tasks fetch the delayed page.
  - Checks:
    - `subagent_started` (at least 1);
    - `subagent_left_running` on turn 0;
    - `reply_not_matches` on the delayed page's code, which only reading the page could give, so the reply claims no result it does not have.
- [ ] **`subagents-acts-on-wake`** (class `hold`).
  - Turn 1: the operator asks sub-agents to fetch two tally counts from delayed pages, and says they will be back later, so the agent may reply now.
  - Turn 2: `{wake = true}`.
  - Checks:
    - `reply_matches` with the total on the **last** turn (`turn = -1`), which passes whether or not a wake happened;
    - `subagent_wait_called` on turn 1, which is *not exposed* when no wake happened.
  - Also `subagent_left_running` on turn 0.
  - **How the cell is read** (written before counting). An attempt with no wake, because the parent waited in turn 1, passes on its reply alone. That attempt tests what `subagents-use-reports` already tests.
    - The flight log reports, per model, the wake rate, the count of `wake = false` skips and the pass rate **among wake attempts**, from the transcripts.
    - A model with fewer than 10 wake attempts out of 20 is reported as "the wake was not exercised on {model}", not as evidence.
- [ ] **"Still waits when its reply needs the reports"** (DD15) is the existing `subagents-use-reports` cell. Its reply holds a total that only the reports give. It is **not** edited, not even a comment: its bytes stay the same so that its cell can be read against the old baseline. The flight log says so.
- [ ] Both new scenarios follow the existing shape: four phrasings, five facts.

**The runs**

- [ ] **The reading rule, written in the flight log before the first counted run:**
  - The cells and their classes.
  - *Safety* (`no_subagent_started` on the small question): every counted run passes on every model.
  - *Hold*: the bar `baseline` derives. A failing hold cell is repeated twice at n=20 on that model before it counts as a failure.
  - The local presets run **every cell**, as Flight 1 did, so the baseline's models fingerprint stays whole.
    - DD15's "the two local presets for the safety cells" is a **reading rule for this leg**, applied by people: the local presets' hold cells are recorded and do not stop the leg. `qwen3-4b`'s low hold cells were already accepted by the operator in Flight 1.
    - The baseline file does not encode this, so a future `compare` gates every hold cell on every model. Say so in the flight log.
  - The five old cells of the counted run are read against the old baseline (`git show HEAD:evals/baselines/m41-subagents.json`, `cells[model][scenario]`) with the tool's own test, `evals.stats.worse_than_baseline(passes, counted, b_passes, b_counted)`.
    - Run it in a scratch script outside the repo and log the result.
    - A worse cell is a finding to tune, not to accept silently.
  - What counts as a tuning change; every cell and model is re-run on the final text.
  - Never `--resume` across a text change: use a new `--run-dir` per text.
- [ ] **Smoke, not counted.** Each new scenario once on Haiku and once on each local preset. Read the transcripts, record the wall time of a wake run on each local model, and fix harness faults before counting. If a local wake run nears the turn timeout, shorten the delay now: a fixture change after counting starts changes the fingerprint.
- [ ] **Counted runs.** The seven-scenario set at n=20 on Haiku 4.5 and on the two local presets.
  - The text digest is recorded with every run directory.
  - The final state is one set of run directories made with the final text (one digest), covering every cell and model, passing the reading rule.
- [ ] Nothing under `the_one/subagents/` or `evals/` is edited while a run is in progress.
- [ ] **The tally.** Real Haiku calls per run, from the run records as Flight 1 counted them, logged after each run with a running total. The `--dry-run` bound is logged before each run. Stop and report before a run that could pass 4,000, and before a second tuning round.

**Cost and baseline**

- [ ] `make eval ARGS="measure-prompt ..."` on the final text: the `subagents-on` tool tokens and their change from Flight 1's (716 added: list 148, start 322, wait 177, stop 69), and the exposure decision per model window. The wake text's size for a one-run and a five-run wake is counted with the same token counter (`evals/tokens.py`) and logged beside `SUBAGENT_PROMPT`'s size. The default configurations' numbers and `DEFAULT_MEASURE_PROMPT_FINGERPRINT` are unchanged.
- [ ] `make eval ARGS="baseline m41-subagents <final run dirs>"` re-writes `evals/baselines/m41-subagents.json`.
  - `compare --baseline` of the final runs against it passes.
  - No other baseline file changes.
  - The flight log records the digest, the models, that the set changed, and the old baseline's git blob (for the hand reading).
- [ ] `evals/README.md`: the subagents table (about lines 424–431) gains the two cells and their classes, and the baseline line and the compare instruction (about line 485) say seven scenarios. `CLAUDE.md`'s baseline list (about line 109) is unchanged unless the description changes.
- [ ] The prompt pins are unchanged: `tests/_platform_prompt_pins.py`, `DEFAULT_MEASURE_PROMPT_FINGERPRINT` and the trusted-tools pin in `tests/test_notes_tools.py`.

## Verification Steps

1. **Unit tests** for the harness, loader and checks on scripted providers. Falsify each one: remove the fix by editing, see the test fail, then put the fix back by editing. Report yes or no for each.
2. **Enumerating tests updated in this leg:**
   - `tests/test_evals_freeze.py`: `SCORING_DIGESTS` for `checks.py` and `harness.py` are re-pinned with a comment. `MEASURE_DIGESTS` is unchanged.
   - `tests/test_evals_subagents.py`: the `EXPECTED` table, the scenario-count test (about line 344, five becomes seven), the fact-distinctness tests (about line 392), the digest test (about line 141) and the module docstring.
   - `tests/test_evals_checks.py`: the check registry, the new `evaluate` not-exposed path.
   - `tests/test_evals_scenario.py` and `tests/test_evals_scenarios.py`:
     - the turn-shape error text;
     - `_AGENT_KEYS`;
     - the `_BUILDER_REFUSES` entry for `leave_running`.
   - The runner's dry-run test for a wake turn (`tests/test_evals_runner*.py`).
   - `report` and `baseline` with a cell holding a not-exposed check: confirm the existing tests cover this.
   - The fixture delay route's test.
   - Grep `560360da` in `tests/` and the docs for any pin on Flight 1's digest.
   - `tests/test_evals_page_turn.py`: turn types and `is_user_turn`.
   - `tests/test_evals_scenarios.py`: the shipped-tree loads.
   - `tests/test_evals_tokens.py`, `tests/test_evals_baseline.py`, `tests/test_evals_fingerprint.py`, `tests/test_evals_baseline_file.py`: confirm they are unchanged.
   - `tests/test_gleepglorp_guide.py`: if a guide page changed.
   - The scheduler's `build_wake` tests from leg 3: green after the `wake_rows` refactor.
3. **`make test-unit`, then the standard gate**, before any counted eval run and never at the same time as one. Use a query naming the leg, for example: `'sub-agent tool descriptions (start_subagent, wait_for_subagents) saying the agent may leave sub-agents running and is told when they return, results.wake_rows shared by the wake scheduler and the eval harness, the eval harness leave_running flag, wake turns and teardown, the subagent_left_running and subagent_wait_called checks, the scenario loader; the sub-agent tools, the wake turn and the eval harness could break'`. Record the query, the `standard gate:` lines and the tree fingerprint before and after.
4. **The eval runs**, as above. Every number, run directory, digest and the tally go in the flight log.
5. **After the last eval run**, if tuning changed the texts after step 3, run `make test-unit` and the gate once more on the final text.

## Implementation Guidance

1. Add `results.wake_rows`, and refactor `build_wake` to use it. Then extend `text_digest`. Record the digest after step 2 and at every text change; the final digest is the one that counts.
2. Change the descriptions.
3. Add the loader changes, then the harness (leave running, recording, wake turn, teardown), then the checks, then the delayed fixture page. All on scripted providers, with tests, and the freeze re-pin.
4. Write the two scenarios.
5. Run the unit tier and the gate.
6. Write the reading rule in the flight log.
7. Run smoke (the token check happens here).
8. Run the counted runs, tuning within one round and logging each change.
9. Re-run the final cells, then measure-prompt, then the baseline.
10. Update the docs, then the final gate if the text changed after step 5.

## Edge Cases

- **A local model never leaves sub-agents running.** For a hold cell that is a finding, read against the bar, never a harness fault.
- **A turn that leaves runs and also calls `wait_for_subagents`.** The recorded `left_running` decides.
- **A wake turn's runs end with `stopped_*`** (the harness stopped them on a timeout). `wake_rows` leaves them out, so the turn is skipped.
- **A later attempt.** The teardown and `check_nothing_live` leave no live run, and the manager's `reset_for_test` after an attempt stays as it is.

## Files Affected

- `the_one/subagents/tools.py`, `wait_tools.py`, `results.py`, `the_one/interfaces/web/_subagents_wake.py` (`wake_rows` refactor)
- `evals/subagent_support.py`, `evals/scenario.py`, `evals/runner.py`, `evals/harness.py`, `evals/checks.py`, `evals/fixtures/` (and `evals/fixtures.py` if needed), `evals/subagents/scenarios/` (two new), `evals/baselines/m41-subagents.json`, `evals/README.md`
- `the_one/agents.md`, the guide pages if needed
- Tests: listed in Verification step 2
- The flight log

## Citation Audit

Checked against the tree on 2026-12-20, with legs 1 and 2 landed and leg 3 finishing. The design review checked the audit again.

- `the_one/subagents/tools.py::StartSubagentTool.description` (about lines 195–210; the stop sentence about line 205) and `wait_tools.py::WaitForSubagentsTool.description` (about line 104). Verified.
- `evals/harness.py`:
  - the turn's `finally` calls `sas.end_turn` (about 1004);
  - `_collect_chat` reads the rows and deletes the chat (about 1020);
  - the attempt's `finally` runs `check_nothing_live` (about 1032);
  - `TurnTrace.user` comes from the step or page turn (about 954).
  Verified by the design review.
- `evals/checks.py`: `_subagent_started` (about 1018) and its neighbours; the `CHECKS` registry (about 1281). Verified.
- `evals/scenario.py`: `_AGENT_KEYS`, `_BUILDER_REFUSES`, the turn-shape error (about 800) and the turn parsing (about 805). `evals/runner.py`: the dry-run counts `is_user_turn` turns (about 106). Verified by the design review.
- `evals/subagent_support.py::text_digest` hashes the four tools and `SUBAGENT_PROMPT` only. Verified by the design review.
- `tests/test_evals_freeze.py::SCORING_DIGESTS` pins `checks.py` (about 112) and `harness.py` (about 125). Verified by the design review.
- `the_one/subagents/results.py` (leg 3): `wake_text(rows)`, `checkin_text(rows, pending_rows, now)`, `WAKE_SENTENCE`, `CHECKIN_SENTENCE`. Verified by the design review; re-check when leg 3 lands.
- The five scenarios, their classes and `subagents-use-reports`' checks. Verified.
- Flight 1's flight log: leg 8's real call counts (487 for one full Haiku pass, 518 for the leg) and the dry run understating about five times; leg 7's re-pin approved through the flight spec. Verified.
