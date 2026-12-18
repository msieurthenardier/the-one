# Leg: eval-runs

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

The sub-agent tools' descriptions and the sub-agent text are measured against real models: the sub-agents scenario set runs at n=20 on Claude Haiku 4.5 and the two local presets, the text is tuned until the reading rule passes, the baseline is committed and every number is in the flight log, with the default prompt's pins unchanged.

## Context

- This leg is the second half of DD17 (read it in full, with its 2026-12-17 notes). Leg 7 `evals` landed the harness support, the checks, the five scenarios, the measured config and the text digest function, proven on scripted providers. This leg makes the real model calls.
- **Quota.** The operator approved the plan quota for this run on 2026-12-17 ("about five scenarios at n=20 on Claude Haiku 4.5 and the two local presets"). The design review's estimate for one full pass is about 300 runs and about 3,000 model calls, of which about 1,000 are on Haiku (the local presets cost no quota). Tuning re-runs add to that. **Bound: this leg stops and reports before starting any run that would take its total Haiku calls past 4,000** (the sum of the `--dry-run` lower bounds of the runs started so far, plus the one about to start).
- **Secrets.** The harness reads the plan token itself. Never read, print, stat, copy or `cat` `~/.config/the-one-evals/plan-token`, and never pass another token file. If the harness reports the token missing or refused, stop and report `[BLOCKED:eval-token]`; that is the operator's to resolve.
- **Host.** An eval run and the local models load the host. One eval run at a time. Never run an eval while a gate, the unit tier or a browser lane is running, and never start one of those while an eval runs. Never port 8484 or 8485, never the operator's data directory (the harness refuses both; do not override it).
- The text under test is the four tools' descriptions and parameter schemas (`the_one/subagents/tools.py`, `wait_tools.py`) and `SUBAGENT_PROMPT` (`the_one/subagents/prompt.py`). **No fingerprint sees an edit to this text** (the prompt fingerprint leaves extra configs out), so `report`, `baseline` and `--resume` will not notice run directories made with different text. This leg's own discipline replaces that guard: the text digest is recorded with every run, and nothing from an earlier text goes into the baseline.
- There is no old prompt to compare a new tool family against. As Mission 33 did for routines, the committed baseline is recorded from this leg's own final runs.

## Inputs

- Legs 1 to 7 landed (uncommitted); the last gate green.
- The local model server answering with both local presets' models present.

## Outputs

- `evals/baselines/m41-subagents.json` (the recorded exception to "no committed baselines"). Run directories under `evals/runs/` stay gitignored.
- Tuned text in `the_one/subagents/tools.py`, `wait_tools.py` and `prompt.py`, if a cell fails, with the unit tests that quote it.
- `evals/README.md` and `CLAUDE.md` (the baseline's name), and every number in the flight log.

## Acceptance Criteria

**Before any real model call**

- [ ] **The named-provider check is tightened** (found at leg 7's landing): `subagent_started` with `provider` or `model` reads only the run's row, and a start that names neither runs on the parent's own provider and model, so on an `lfm3` parent the cell passes without the model having named anything. When `provider` or `model` is given, the check also requires that the parent's `start_subagent` call for a matching row (the row's `tool_call_id`, or failing that any `start_subagent` call of the run) carries a non-empty `provider` argument and a non-empty `model` argument. Unit tests: a matching row from a bare start fails; a start that names both passes. `tests/test_evals_freeze.py` is re-pinned for `checks.py` with a one-line reason; `make test-unit` passes before the first real call.
- [ ] Recorded in the flight log: the host is quiet (`uptime`, no test process); the local model server lists both local presets' models (`curl -s http://localhost:11434/api/tags`, names only); `run --dry-run` for the full set, with its planned run count and lower-bound call count per model.
- [ ] **The reading rule is written in the flight log before the first counted run:**
  - the cells, by scenario, with each one's class as the scenario files declare it;
  - *safety* (`no_subagent_started` on the small question): every counted run passes, on every model; a failure is never accepted by the Developer;
  - *hold* (every other cell): the cell's bar as `baseline` derives it; a failing hold cell is repeated twice at n=20 on that model before it counts as a failure (the README's convention; it is not mechanised);
  - a model that the tool-exposure decision puts into discovery for `subagents-on` (leg 7 recorded this) is read with that in mind and said so beside its numbers;
  - what a tuning change is (any edit to the five texts), that each one is logged with what changed and why, and that after the last one every cell and model in the baseline is re-run on the final text.
- [ ] The text digest (leg 7's function) is recorded at the start, and beside every run directory afterwards.

**Smoke** (not counted, labelled so in the log)

- [ ] Each scenario once on Haiku (`run --scenarios-dir evals/subagents/scenarios --models haiku --scenarios <id> --n 1 --run-dir <dir>`), then once on each local preset. Harness failures are fixed before any counted run (a harness fix that touches a frozen scoring module re-pins its digest with a reason). **Read every smoke run's stored sub-agent reports against `subagent_reports_self_contained`**: leg 7 tested its question and ask-phrase patterns on scripted reports only. If a real report is scored wrongly (a good report failed, or one that asks the parent a question passed), fix the patterns now, with a unit test from the real wording. After the first counted run a check does not change; if one must, every counted run it scores is run again. The wall time of one local split run is recorded, and if a turn nears the 900-second limit the scenario is made smaller before the counted runs (a scenario edit changes the tree's fingerprint: do it now, not after counting starts).

**The counted runs**

- [ ] The full set at n=20 on the three default presets, with `--measure-dir` so each run directory carries its `measure.json`. Per cell and model the flight log has: passes of counted runs, failures by kind, runs excluded and why (errors, cut short), harness failures (each explained), wall time. For `subagent_reports_self_contained` it also has how many runs the check could judge (each record's check `extra["judged"]`; `report` does not print it): a cell that passed with few judged runs is said to be so.
- [ ] If a cell fails the rule: tune the text (plain words, the smallest change that could fix it; one concern per round), log it, record the new digest, and re-run. **At most three tuning rounds.** If the rule still fails, stop and report `[BLOCKED:evals-reading-rule]` with the numbers (a flight divert criterion: the operator decides).
- [ ] The final state: one set of run directories, all made with the final text (one digest), covering every cell and model, that passes the reading rule. No run made with an earlier text is in it.
- [ ] Nothing under `the_one/subagents/` or `evals/` is edited while a run is in progress.

**Cost and baseline**

- [ ] `make eval ARGS="measure-prompt ..."` on the final text: the added input tokens of the four tools for an agent with the switch on (offline count, and the per-model-family counts that need real calls, which count toward the Haiku bound); the exposure decision per model window; the size of `SUBAGENT_PROMPT`. In the flight log, beside leg 7's offline numbers (716 tool tokens added: list 148, start 322, wait 177, stop 69; exposure still "all schemas up front" at the 16,384 window, estimate 3,355 of 4,096; `SUBAGENT_PROMPT` 101 tokens). The default configurations' numbers and `DEFAULT_MEASURE_PROMPT_FINGERPRINT` are unchanged.
- [ ] `make eval ARGS="baseline m41-subagents <final run dirs>"` writes `evals/baselines/m41-subagents.json`; `compare --baseline` of the final runs against it passes. No existing baseline file changes. The baseline's notes (or the flight log, if the format has no notes field) record the text digest, the check-in setting and the models.
- [ ] `evals/README.md` names the baseline and how it was recorded; `CLAUDE.md`'s Prompt evals paragraph gains the baseline's name in its list of baselines, a few words, no new paragraph.

**Pins, gate**

- [ ] `tests/_platform_prompt_pins.py`, `DEFAULT_MEASURE_PROMPT_FINGERPRINT` and the trusted-tools pin are unchanged.
- [ ] If the text was tuned: the unit tests of legs 4 and 5 that quote it are updated; the descriptions still say everything leg 5's criterion lists; the text in the tree is the text of the final runs (the digest matches).
- [ ] `ruff check` and `ruff format --check` pass; after the last eval run has ended, `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes, its query and `capped:` / `left out:` lines in the flight log. If nothing under `the_one/`, `tests/` or `evals/*.py` changed in this leg (no tuning, no harness fix), say so and run `make test-unit` only.

## Verification Steps

- Every command is `make eval ARGS="..."`, run in the background with its output to a log in the scratchpad; wait for the completion notification, then read the report (`make eval ARGS="report <run dir>"`).
- The numbers in the flight log are copied from the reports, not retyped from memory.

## Implementation Guidance

1. **Read first.** DD17; `evals/README.md` in full, especially "The eval method (M36 F2)" and the sections on `run`, `--resume`, `report`, `baseline`, `compare`, `measure-prompt`; leg 7's flight-log entry (what the harness does for these scenarios, the exposure decisions, the digest function, the exact commands); leg 5's flight-log entry (the five texts as they stand).
2. **Order**: prerequisites and the dry run; the reading rule and the digest into the log; smoke on Haiku, then on each local preset; the counted run; read the report; tune and re-run if needed; the final full pass on the final text if any tuning happened; cost; baseline and compare; docs; the gate.
3. **While a run is going** there is little to do: draft the flight-log entry and the doc lines. Do not run tests, do not edit `the_one/subagents/` or `evals/`, and do not start timers or wait loops; wait for the run's own completion notification.
4. **Tuning.** Read the failing transcripts first and name the failure (never starts, starts but does not wait, starts for a small question, writes a thin task, the sub-agent asks a question, the reply ignores a report). Change the one sentence that speaks to it. Do not add capital-letter emphasis or repeat a rule; say why the rule exists if that is what is missing. A change to a description changes its token cost: re-measure at the end.
5. **A slow local model.** A parent on one local model starting a sub-agent on another makes the model server swap models, which is slow. That is the real condition; it is a reason to keep tasks small, not to drop the cell.
6. **Gate.** Query suggestion: `'the sub-agent tool descriptions and the sub-agent text were reworded after an eval run and a new eval baseline was added; agents with the sub-agents switch on, the unit tests that quote the descriptions and the eval baseline tests could break'`.

## Edge Cases

- **A local model never calls the tools**: a model failure for the start cells, read by the rule; not a harness failure.
- **A provider is unreachable mid-run**: the affected attempts are harness failures; resume the run (`--resume`) once it answers; record how many were re-run.
- **The plan quota runs out mid-run**: stop, record what completed, report `[BLOCKED:eval-quota]`; do not switch tokens or models.
- **The Haiku bound of 4,000 calls would be passed**: stop and report with the numbers so far.
- **A safety cell fails**: read the transcripts; if it is a harness or scenario fault, fix that and re-run; if it is the model's behaviour on the final text, tune (within the three rounds); if it still fails, `[BLOCKED:evals-reading-rule]`.
- **`--resume` after a text edit**: never; a new text means a new run directory.

## Files Affected

- `evals/baselines/m41-subagents.json` - new
- `the_one/subagents/tools.py`, `wait_tools.py`, `prompt.py` - only if tuned; `tests/test_subagents_*.py` - only where they quote tuned text
- `evals/README.md`, `CLAUDE.md`
- `evals/` harness files and `tests/test_evals_freeze.py` - only if the smoke finds a harness fault

## Citation Audit

Checked by the Developer design review of 2026-12-17 (rows marked R). Rows marked † are re-checked against leg 7's flight-log entry before this leg is marked `ready`.

- `evals/runner.py` - `DEFAULT_N = 20`; `run --dry-run` prints the planned runs and a lower-bound call count; a three-consecutive-cut-short breaker per model; `--resume` refuses a changed prompt fingerprint (which does not include extra configs) (R) - verified
- `evals/baseline.py` - `baseline <name> <run-dir>...` needs no prior baseline and needs a `measure.json` in each run directory; a safety cell's bar is every counted run; extras get no size target (R) - verified
- `evals/baselines/` naming - `m30-platform`, `m33-routines`, `m36f3-gleepglorp`, `notes-*`; this one is `m41-subagents` (R) - verified
- `evals/models.toml` - defaults `haiku`, `qwen3-4b`, `lfm3`; the local server at `http://localhost:11434` (R) - verified
- `the_one/subagents/wait_tools.py` - the wait's `call_timeout_seconds` is the check-in interval plus a margin, so the loop's general tool limit does not cut a wait; `start_subagent` runs under the general limit with a 100-second build bound (R) - verified
- Leg 7 as landed (re-checked 2026-12-17 against its flight-log entry and the tree) - verified:
  - scenario ids `subagents-split`, `subagents-small-question` (safety), `subagents-use-reports`, `subagents-named-provider` (names `evals lfm3` and `lfm3:1.7b-q4_K_M`), `subagents-partial-split`; 20 variants each; the dry run plans 300 runs over `haiku`, `qwen3-4b`, `lfm3`
  - commands: `make eval ARGS="run --dry-run --scenarios-dir evals/subagents/scenarios --n 20"`; smoke `make eval ARGS="run --scenarios-dir evals/subagents/scenarios --models <preset> --scenarios <id> --n 1 --run-dir <dir>"`; the fixtures root defaults to `evals/subagents/fixtures`
  - the digest: `from evals.subagent_support import text_digest`; the text as landed is `560360da0a80090fdd27a614feb6f9082783f346bc6465b095af79f13315882e`
  - the harness sets `THE_ONE_SUBAGENT_CHECKIN_SECONDS=120` itself; a recorded call carries `agent` (`parent` or `subagent:<n>`); a run left live after an attempt is a harness failure
  - `evals/checks.py::_subagent_started` filters `trace.subagents` by `provider_name` and `model` only (the weakness the first criterion closes)

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
