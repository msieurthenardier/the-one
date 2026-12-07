# Squawk 0476: The flight commit step runs the CI lint commands before committing

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
The flight commit relies on the pre-commit hook for lint. On this host the hook was not
installed, so Mission 38 Flight 2's commit `fdd4c405` carried two files that fail
`ruff format --check`; a push to `main` would have failed CI lint (fixed in `22a20de8`). Add a
line to the crew's Commit protocol: before committing, run `ruff format --check` and
`ruff check` over `the_one/ tests/ scripts/ evals/` (the CI commands) and stop on a failure;
report whether `.git/hooks/pre-commit` exists.

## Evidence
- `.flightops/agent-crews/leg-execution.md:67` — "### Commit (once per flight)"; no lint step.
- `ls .git/hooks/pre-commit` — absent (2026-12-07); `.pre-commit-config.yaml` pins ruff v0.15.15.
- `ci/tasks/lint.yml` — the CI commands.

## Corrective Action
*(written at completion)*

## Verification
The Commit protocol (and the commit prompt, if it has one) names both commands and the stop
rule; the next flight commit's report includes their results.

## Sign-Off
*(written at completion)*
