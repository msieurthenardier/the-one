# Squawk 0543: The crew prompts isolate only browser runs and gates

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
The Developer and Reviewer prompts, and `CLAUDE.md`, ask for `THE_ONE_TEST_NETNS=1` on browser runs and gates. They say nothing about unit files, iteration runs or falsification runs. Both sortie 33 breaches happened in that gap: requests aimed at ports 8484 and 8485, and four dummy-key requests to `openrouter.ai`.

## Evidence
- `.flightops/agent-crews/leg-execution.md`, "Developer: Implement" - "On this WSL host every browser run and gate also needs `THE_ONE_TEST_NETNS=1`"; its example unit command omits the variable.
- `CLAUDE.md`, Testing - "every browser run and gate needs `THE_ONE_TEST_NETNS=1`".
- `scripts/run-tests.sh` - isolates only when the variable is `1`.

## Corrective Action
*(written at completion)*
Suggested: say "every test run, unit files and falsification included" in the Implement, Fix Review Issues and Review prompts and in `CLAUDE.md`, and add the variable to the example commands. If isolation later becomes the default in `run-tests.sh`, this wording is simplified again.

Done as suggested, wording only. The Implement, Fix Review Issues and Review prompts say every test run on this WSL host uses `THE_ONE_TEST_NETNS=1` through `scripts/run-tests.sh`, why, and that a bare `pytest` ignores the variable; the example `run-tests.sh` and `make test-unit` commands carry it, including batch mode step 1. `CLAUDE.md` Testing says the same, and its "ad-hoc runs with `python -m pytest` are fine" clause, which contradicted it, now points to `run-tests.sh`; the Commands block's "Tests" comment notes it. `the_one/agents.md` gains one sentence in the WSL2 paragraph. After review, four more places in `the_one/agents.md` that told a reader to run bare `pytest` here were reworded: the "tests run host-native" sentence under the app-runs-host-native section, the raw-invocation debugging note, the contrast-token re-run command and the pixel-snapshot first-run command. `README.md` and `.flightops/` had no other such sentence. Descriptions of what bare `pytest` does, and marker names, are left as they were. `scripts/run-tests.sh` and the `Makefile` are unchanged.

Files: `.flightops/agent-crews/leg-execution.md`, `CLAUDE.md`, `the_one/agents.md`.

## Verification
Read the prompts; the doc-pin tests pass.

Read back, and the unit tier passed in the gate below. This gate also covers squawks 0541 and 0542.

This is the final gate, run after the review fixes. `THE_ONE_TEST_NETNS=1 DOODLEBUG_RUN_LABEL=agent:developer make gate`, exit 0, 1-minute load before it 1.01. Unit tier: 14806 passed, 17 skipped, in 250.69 s. No browser lanes ran, so there is no `PARALLEL_RESULT` line.

```
standard gate: capped: 0 item(s) of at most 100 (floor 0, edited 0, ranked 0)
standard gate: engines: chromium
standard gate: query: Review fixes: the OpenRouter factory test now stubs the sync as well as the async httpx and httpx2 transports, and agents.md test commands now use run-tests.sh with network isolation: a transport stub leaking into other tests or a doc pin on agents.md failing
standard gate: ranked: none (no browser-relevant change)
standard gate: no browser tests selected (no browser-relevant change)
```

Tree fingerprint before and after the gate: `f3fbb3ad2ff09c0a178bae347624b5dc233af02fb2cafe95827f6dd45c16d08c`.

## Sign-Off
**Reviewer**: independent Reviewer (Haiku tier: wording only). The bare `pytest` sentences the Reviewer found in `the_one/agents.md` were reworded after the review; the Flight Director read that change, and it was not re-reviewed. Accepted as is: descriptions of `make gate-release` in the crew file without the variable.
**Verdict**: confirmed
**Commit**: branch `squawk/turnaround-2026-12-23`
