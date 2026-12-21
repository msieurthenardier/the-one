# Squawk 0532: Block pattern kills in Claude's shell calls with a hook

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
The behavior-test run rules forbid stopping processes by pattern (`pkill`, `pkill -f`, `killall`): a pattern can match the agent's own shell, another run's browser, a running gate, or the operator's production instance on port 8484. Stopping is by a PID recorded at launch only. The Executor broke the rule in Mission 41 Flight 2's run (`pkill -f`) and again in Flight 3's (`pkill` on its own script's name, after its own `timeout` wrapper, shorter than the script's runtime, cut the script off), although the prompt named the earlier breach. `pgrep -f` wait loops have the same flaw (squawk 0501: one held a debrief about 70 minutes). A written rule is not holding; the project already enforces another shell rule with a hook. Found at the Mission 41 Flight 3 debrief; the operator asked whether the rule makes sense.

## Evidence
- `.flightops/agent-crews/behavior-tests-execution.md` run rules, "PIDS: … Never `pkill -f`, `pkill` or `killall` with a pattern".
- `tests/behavior/subagents-watch-and-stop/runs/2026-12-20-13-14-07.md` and `tests/behavior/subagents-background-wake/runs/2026-12-21-14-04-12.md`, Orchestrator Notes.
- The existing pattern: `.claude/hooks/block_shell_writes.py` with `tests/test_shell_write_hook.py`.

## Corrective Action
*(written at completion)*

Suggested: a PreToolUse hook beside `block_shell_writes.py` that refuses a Bash command running `pkill`, `killall` or `pgrep -f`, with a message pointing to `kill <recorded PID>`, plus its tests. Add one line to the Executor prompt in `behavior-tests-execution.md`: a `timeout` wrapper must be longer than its script's runtime. If the scope question (which commands to block, an exact-PID exception) needs the operator, ask before implementing.

## Verification
Hook tests: each blocked form is refused with the message; `kill 12345`, `pgrep` without `-f` and text that merely mentions `pkill` inside a quoted string are allowed (as the shell-write hook treats its cases).

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
