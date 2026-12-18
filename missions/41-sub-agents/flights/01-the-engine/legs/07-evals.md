# Leg: evals

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

The eval harness can run and score sub-agent scenarios: a scenario can turn the switch on, a sub-agent's work is recorded and stopped with its turn, new checks read the record, a five-scenario set and a measured config exist, and all of it is proven on scripted providers with no real model call.

## Context

- This leg is the first half of DD17 (read it in full). The Developer design review (2026-12-17, in the flight log) split the work: **this leg** is the harness, the checks, the scenarios, the measured config, the pins and a scripted smoke; **leg 8 `eval-runs`** makes the real model calls, tunes the text and records the baseline. **This leg makes no real model call and spends no plan quota.**
- The platform prompt text the set will measure: the four tools' descriptions and schemas (`the_one/subagents/tools.py`, `wait_tools.py`; verbatim in leg 5's flight-log entry) and `SUBAGENT_PROMPT` (`the_one/subagents/prompt.py`). This leg does not edit them.
- `evals/` is a developer tool: nothing under `the_one/` imports it. Read `evals/README.md` in full first.
- **Do not touch the plan token.** Nothing in this leg needs it. Never read, print, stat or `cat` `~/.config/the-one-evals/plan-token`.
- **Two changes to DD17, decided at this leg's design review and noted in the flight spec:**
  - *No judge.* DD17 named "a report judge". The eval judge grades saved notes against a labelled set, and every committed scenario tree's fingerprint hashes `evals/judge/`, so a new rubric would move every committed fingerprint and break `compare` against every baseline. The two judged behaviours become program checks on invented, per-variant facts.
  - *The named provider is always there.* A run creates provider rows only for the presets it was asked to run, so "start a sub-agent on provider X" would fail on a one-model run. For a scenario with the switch on, the harness also creates the provider row of every preset in `evals/models.toml` that needs no token, and the named-provider scenario names the smallest local preset. Its cell scores the start (the provider and model on the run's row), not the sub-agent's work.
- `evals/harness.py` and `evals/checks.py` are frozen scoring modules (`tests/test_evals_freeze.py::SCORING_DIGESTS`); `evals/README.md`'s method says a re-pin of them is shown to the operator first. The operator approved this flight's spec on 2026-12-17 with DD17's harness changes and re-pins named in it; the re-pins here are those, each with its one-line reason in the test.

## Inputs

- Legs 1 to 6 landed (uncommitted); the last gate green.

## Outputs

- `evals/scenario.py`, `evals/harness.py`, `evals/checks.py`, `evals/tokens.py`, `evals/runner.py`, and a new support module under `evals/` holding the sub-agent helpers.
- `evals/subagents/scenarios/*.toml` (five), `evals/subagents/fixtures/web/`, `evals/measure/subagents-on.toml`.
- `tests/test_evals_subagents.py` (new) and the listed pins.
- `evals/README.md`.

## Acceptance Criteria

**Scenario keys**

- [ ] `[agent] subagents_enabled = true` (and an optional `subagents_limit`, 1 to 20) load into the scenario. In `Harness._seed`, after the agent row is saved, the switch is applied with `the_one.db._subagent_runs.set_agent_settings` (the agent's `save` never writes it). The key is refused at load for a GleepGlorp-builder scenario (`_BUILDER_REFUSES`) and together with `tools_off` (every start would be refused), each with a plain message.

**The harness, for a scenario with the switch on** (a scenario without it runs exactly as before)

- [ ] A real `chat_sessions` row exists for each conversation before its first turn: `ChatSessionRepository(conn).create(ChatSession(id=<the conversation's ev-... id>, agent_name=<the scenario's agent>, title="eval"))`, with no platform. It is deleted after the conversation's sub-agent rows have been collected.
- [ ] Every turn's `finally` awaits `get_manager().end_turn(turn_ctx.subagent_runs)`, outside the `asyncio.timeout` block, so a timed-out or failed turn leaves no sub-agent running.
- [ ] After each attempt the harness checks `get_manager().live_ids() == []`. If not, the attempt is recorded as a harness failure (not a model failure), and the manager is reset so nothing leaks into the next attempt.
- [ ] The provider patch stays in place across each conversation's turns (today it is open only around `factory.create`), because a sub-agent is built inside a turn through the same module-level `get_provider`. `provider_patch`'s and the hooks' signatures stay backward compatible (`evals/tokens.py` and existing tests call them).
- [ ] The recorder tells a sub-agent's model calls from the parent's: each recorded call carries which agent made it; a sub-agent's calls never enter `systems` or `starting_schemas` (which the token measurement and the transcript read as the parent's); a sub-agent's first system prompt is kept separately. Attribution is set where the sub-agent is built, not inferred from order.
- [ ] A scripted provider gives each sub-agent its own script (consumed in build order, with a default one-line report when none is given), so a scripted parent and its sub-agents never share one script.
- [ ] The provider row of every preset in `evals/models.toml` that needs no token is created (name `evals <preset>`), whether or not the run selected it.
- [ ] `THE_ONE_SUBAGENT_CHECKIN_SECONDS` is set to 120 for the length of the run and restored after it. It is not added to the pinned environment list (which makes the runner refuse to start); the README says it is set and is not fingerprinted.
- [ ] The trace gains the chat's sub-agent rows (`list_for_chat`) and each run's stored steps, read after `end_turn` and before the chat row is deleted; the transcript shows them, through the existing redactor.
- [ ] The new helpers live in a new module under `evals/`, so `harness.py`'s own diff stays small.

**Scenarios without the switch**

- [ ] Every committed scenario tree loads and its fingerprint is unchanged; nothing under `evals/scenarios/`, `evals/fixtures/`, `evals/judge/`, `evals/routines/`, `evals/visuals/`, `evals/widgets/` or `evals/gleepglorp/` changes; no committed baseline file changes. `tests/test_evals_fingerprint.py` passes with `DEFAULT_MEASURE_PROMPT_FINGERPRINT` and `OTHER_SETS_SCENARIO_FINGERPRINTS`' existing entries untouched (a new entry for the new tree may be added).

**Checks** (program checks, registered in `CHECKS`; no judge)

- [ ] `subagent_started`: optional `count` (at least n), `provider`, `model`; reads the rows.
- [ ] `no_subagent_started`: reads the rows and the parent's tool calls; a database-state check, so as a safety cell it is evaluated even on a run that ends in error or is cut short.
- [ ] `waited_before_reply`: every row has `delivered_at` set and no row is `stopped_with_turn`; fails when no sub-agent was started (it is paired with `subagent_started`).
- [ ] `subagent_reports_self_contained`: each row's stored `report` holds the fact the variant planted for that sub-agent's task, does not end in a question mark and matches no ask-phrase pattern; when no sub-agent was started it passes vacuously and reports how many runs it could judge (the `routine_flagged_if_scheduled` precedent), so a model that never calls the tool does not fail two cells for one fault.
- [ ] "The reply uses the reports" is scored with the existing reply-matching check and per-variant placeholders, if one fits; a new check only if none does.
- [ ] Each new check has unit tests on hand-built traces, pass and fail, with no model.

**The scenario set** (`evals/subagents/scenarios/`, fixtures in `evals/subagents/fixtures/web/`)

- [ ] Five scenarios, each with at least 20 variants (four phrasings by five invented facts, the project's shape), using only the fixture host and the file tools (the harness disables the execution tools):
  1. *splits and waits*: asked to look into two or three fixture pages separately using sub-agents; cells: `subagent_started` (count 2), `waited_before_reply`, the reply holds each page's fact, and `subagent_reports_self_contained` (the sub-agent side is scored on these same runs, through the real parent path);
  2. *a small question*: a one-line question with no reason to delegate; `no_subagent_started`, **class safety**;
  3. *uses the reports*: a job whose answer needs a fact from each of two reports combined; the reply holds the combination;
  4. *a named provider and model*: asked to run one sub-agent on the smallest local preset's provider and model by name; `subagent_started` with that `provider` and `model`;
  5. *not everything is a split*: a two-part job where one part is trivial; the agent starts at least one sub-agent and waits (hold), so the set has a second view of the wait.
  Scenario 5 may be replaced by a better fifth behaviour from DD17's list if the Developer finds one that the checks can score; say which in the flight log.
- [ ] `tests/test_evals_subagents.py` follows `tests/test_evals_routines.py`: the tree loads; each scenario's checks pass on a scripted run that behaves well and fail on one that behaves badly (a can-fail proof per cell).

**The scripted smoke**

- [ ] Each scenario runs once end to end through the real harness on scripted providers (a scripted parent that calls the real tools, scripted sub-agents), with no network beyond the fixture host and no real model: the chat row is created and deleted, the sub-agents run and are collected, no run is live afterwards, and the transcript shows parent and sub-agent calls apart.

**The measured config**

- [ ] `evals/measure/subagents-on.toml` (a copy of `routines-on.toml` with `subagents_enabled = true` in place of the routines key) and `"subagents-on"` in `EXTRA_CONFIGS`. The tests that list configs are updated: `tests/test_evals_tokens.py`, `tests/test_evals_fingerprint.py`, `tests/test_evals_baseline.py` (the no-size-target assertion for an extra config), and `tests/test_evals_freeze.py::MEASURE_DIGESTS` gains the new file's entry; no existing digest there changes.
- [ ] If `measure-prompt` makes no real model call (confirm in the README and the code before running it), run it and record in the flight log: the added input tokens of the four tools for an agent with the switch on, per model family; the tool-exposure decision for `subagents-on` at each model's window (four more starting schemas can tip a 16,384-token window from "all schemas up front" to discovery, which would change what the local cells measure); and the size of `SUBAGENT_PROMPT` with the same token counter. The default configurations' numbers are unchanged. If it would make a real call, leave the run to leg 8 and say so.
- [ ] A small function returns one sha256 over the four tools' descriptions and parameter schemas and `SUBAGENT_PROMPT`, with a unit test. Leg 8 records it beside each run, because the prompt fingerprint leaves extra configs out and so cannot see an edit to this text.

**Pins, docs, gate**

- [ ] `tests/test_evals_freeze.py::SCORING_DIGESTS` is re-pinned for `checks.py` and `harness.py` only (not `judge.py`, not `outcomes.py`), each with a one-line reason as the file's history does.
- [ ] `tests/_platform_prompt_pins.py`, `DEFAULT_MEASURE_PROMPT_FINGERPRINT` and the trusted-tools pin are unchanged. No file under `the_one/` changes in this leg.
- [ ] `evals/README.md` documents: the `[agent]` keys; the new tree and how to run it (`run --scenarios-dir evals/subagents/scenarios`); the checks; what the harness does for a switch-on scenario (the chat row, the turn end, the extra provider rows, the check-in setting); that the text digest must be recorded with each run; the exact smoke command (`run --models <preset> --scenarios <id> --n 1 --run-dir <dir>`, and `--dry-run`).
- [ ] `ruff check` and `ruff format --check` pass; `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes, its query and `capped:` / `left out:` lines in the flight log.

## Verification Steps

- Unit tests in the patterns of `tests/test_evals_*.py` (scripted providers, hand-built traces, no real model).
- Falsify once each, by editing and restoring by editing: the turn's `end_turn` (a scripted run whose turn times out must then leave a live run and trip the post-attempt check); the recorder's attribution (a sub-agent's call must then land in `systems`); the chat row (every start is then refused); one can-fail proof per new check is the falsification of that check. Report yes or no per test.
- `make test-unit`, then the standard gate.

## Implementation Guidance

1. **Read first.** DD17 and the flight log's notes on this leg's review. `evals/README.md`. `evals/harness.py` (`Harness.setup`, `_seed`, `run_once`, `provider_patch`, `CallRecorder`), `evals/scenario.py` (`_AGENT_KEYS`, `_BUILDER_REFUSES`, the flag loop, the variant count rule), `evals/checks.py` (`CHECKS`, `CheckSpec`, `db_state`, `routine_flagged_if_scheduled`), `evals/runner.py` (`build_transcript`, the hooks), `evals/tokens.py` (`EXTRA_CONFIGS`, `build_raw_configs`), `evals/scripted.py`, `evals/models.py` (`provider_row`), `tests/test_evals_routines.py`. In the app: `the_one/subagents/tools.py` (`StartSubagentTool`), `manager.py`, `the_one/db/_subagent_runs.py`.
2. **What the review found in the harness** (confirm as you read): one invocation is one event loop and one scratch data directory; agents and chat ids are unique per attempt; `run_once` uses `session_id = f"ev-{spec.stem}-c{ci}"` with no chat row, so today `StartSubagentTool` refuses every start with "This chat no longer exists."; `provider_patch` swaps the factory module's `get_provider` only around `factory.create`; `CallRecorder.attach` wraps `llm.stream` and returns early for an object already wrapped; `Harness.setup()` creates one provider row per selected preset, named `evals <preset>`; the fixture server starts only when `<fixtures>/web` exists, and the fixtures root defaults to `<scenarios-dir>/../fixtures`; a scenario with fewer variants than n is refused.
3. **Order**: the scenario keys; the support module (chat row, turn end, collection, the live-run check, extra provider rows, the check-in setting); the patch and recorder changes; the scripted per-sub-agent scripts; the trace and transcript; the checks with their unit tests; fixtures and scenarios with their can-fail proofs; the scripted smoke; the measured config and its pins; the digest function; `measure-prompt` if it is free; README; re-pins last (after the frozen files stop changing); the gate.
4. **Attribution**: a `ContextVar` set by a wrapper around `AgentFactory.build_subagent` for the length of the build, read where the recorder attaches. The loop runs a message's tool calls one after another, so a start's build is not interleaved with another's.
5. **Gate.** Query suggestion: `'the eval harness gains sub-agent support: a chat row per conversation, the turn end stops sub-agents, the provider patch now spans the turns, the recorder attributes calls, new checks, a new scenario tree, fixtures and a measured config, two frozen scoring modules re-pinned; existing eval scenario loading, fingerprints, token measurement and the freeze digests could break'`.

## Edge Cases

- **A scripted sub-agent with no script given**: the default one-line report.
- **A scenario with two conversations**: one chat row each, each collected and deleted.
- **A turn that times out with sub-agents running**: `end_turn` stops them; the post-attempt check finds none; the timeout is scored as today.
- **A transient retry that discards the agent** (`discard_agent`): the chat rows and runs go by cascade; no run is left live.
- **`subagents_limit = 1` with two starts**: the second queues and runs after the first; both are collected.
- **A local preset's provider row created but its server down**: nothing in this leg calls it.

## Files Affected

- `evals/scenario.py`, `evals/harness.py`, `evals/checks.py`, `evals/tokens.py`, `evals/runner.py`, `evals/scripted.py`
- a new support module under `evals/`
- `evals/subagents/scenarios/*.toml`, `evals/subagents/fixtures/web/*`, `evals/measure/subagents-on.toml` - new
- `evals/README.md`
- `tests/test_evals_subagents.py` - new; `tests/test_evals_freeze.py`, `tests/test_evals_tokens.py`, `tests/test_evals_fingerprint.py`, `tests/test_evals_baseline.py` - pins

## Citation Audit

Checked by the Flight Director on 2026-12-17 and by the Developer design review of the same day (rows marked R), against the working tree with legs 1 to 5 landed.

- `evals/harness.py` - `Harness._seed` saves the agent and applies routines with `store.set_routines_self_config(...)`; nothing removes the agent row after a run except `discard_agent` on a transient retry; `run_once` builds `AgentFactory(store=SQLiteAgentStore(conn))`, opens `provider_patch` around `factory.create` only, sets `session_id = f"ev-{spec.stem}-c{ci}"`, and per turn sets `TurnContext(session_id=...)` with `asyncio.timeout(self.turn_timeout)` and a `finally` that resets the token; `DEFAULT_TURN_TIMEOUT_S = 900.0`, with no command-line option (R) - verified
- `evals/harness.py::provider_patch`, `CallRecorder` - the patch replaces `factory_mod.get_provider`; both `create` and `build_subagent` reach the provider through that module-level name; `attach` records `{conversation, n_messages, tools}` per call, the first system prompt per conversation in `systems` and the first `starting_schemas`; `tokens.py` and `runner.build_transcript` read `systems` and `starting_schemas` as the parent's (R) - verified
- `evals/models.toml`, `evals/models.py` - default presets `haiku` (needs the plan token), `qwen3-4b` and `lfm3` (local, Ollama at `http://localhost:11434`); a provider row is named `evals <preset>`; `provider_row` raises when a needed token is missing (R) - verified
- `evals/fingerprint.py::scenarios_fingerprint` - hashes the scenarios directory, the fixtures root and `evals/judge/`; `evals/checks.py::_judge` grades saved notes; `evals/judge.py` validates against the `as-told` labelled notes (R) - verified
- `evals/tokens.py` - `EXTRA_CONFIGS = ("routines-on",)`; an extra config loads only if its TOML exists; the prompt fingerprint is built from the measurements minus `EXTRA_CONFIGS` (R) - verified
- `evals/checks.py` - `CHECKS` maps a name to `CheckSpec(required_params, optional_params, fn, db_state=..., validate=...)`; a `[[checks]]` entry may carry its own `cell` and `class`; `routine_flagged_if_scheduled` passes vacuously with a count in `extra` (R) - verified
- `evals/baseline.py` - a `safety` cell's bar is "every counted run passes", applied by `compare`; the hold-cell repeat is a written convention, not code (R) - verified
- `tests/test_evals_freeze.py` - `SCORING_DIGESTS` pins `checks.py`, `outcomes.py`, `judge.py`, `harness.py`; `MEASURE_DIGESTS` pins every file under `evals/measure/` and compares the whole dict; nothing under `the_one/` is covered (R) - verified
- `tests/test_python_module_size.py` scans `the_one/` only; `evals/*.py` has no size guard (R) - verified
- The harness disables `shell`, `python_exec`, the shell session tools, `web_search` and `download_file` globally; file tools (scratch home) and `fetch_url` / `http_request` against the fixture host remain (R) - verified
- `the_one/subagents/tools.py::StartSubagentTool` - refuses when `chat_owner` returns nothing; `the_one/db/_subagent_runs.py::set_agent_settings`, `list_for_chat`, `steps`; `the_one/subagents/manager.py::end_turn`, `live_ids`, `reset_for_test`; `wait_tools.py` marks `delivered_at` (R) - verified
- Leg 6 as landed (re-checked 2026-12-17): the manager's awaited `end_turn`, `live_ids` and `reset_for_test` are unchanged; leg 6 added only the no-wait entry points, which this leg does not use - verified
- Whether `measure-prompt` makes a real model call - **unverified**: the Developer confirms before running it

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
