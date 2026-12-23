# Squawk 0543: The crew prompts isolate only browser runs and gates

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: —

## Report
The Developer and Reviewer prompts, and `CLAUDE.md`, ask for `THE_ONE_TEST_NETNS=1` on browser runs and gates. They say nothing about unit files, iteration runs or falsification runs. Both sortie 33 breaches happened in that gap: requests aimed at ports 8484 and 8485, and four dummy-key requests to `openrouter.ai`.

## Evidence
- `.flightops/agent-crews/leg-execution.md`, "Developer: Implement" - "On this WSL host every browser run and gate also needs `THE_ONE_TEST_NETNS=1`"; its example unit command omits the variable.
- `CLAUDE.md`, Testing - "every browser run and gate needs `THE_ONE_TEST_NETNS=1`".
- `scripts/run-tests.sh` - isolates only when the variable is `1`.

## Corrective Action
*(written at completion)*
Suggested: say "every test run, unit files and falsification included" in the Implement, Fix Review Issues and Review prompts and in `CLAUDE.md`, and add the variable to the example commands. If isolation later becomes the default in `run-tests.sh`, this wording is simplified again.

## Verification
Read the prompts; the doc-pin tests pass.

## Sign-Off
*(written at completion)*
