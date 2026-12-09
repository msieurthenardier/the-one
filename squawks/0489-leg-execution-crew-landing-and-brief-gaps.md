# Squawk 0489: the leg-execution crew file's landing step skips acceptance evidence

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 1 debrief. Both legs landed with every acceptance box unticked and
an empty Deviations section. The flight Reviewer had to ask for both, which took two fix-pass
items over review cycles 1 and 2.

The "Developer: Implement" prompt's landing step should add: tick each acceptance criterion
with its evidence (a test name or command), and write any deviation from the leg into the
flight log's Deviations section.

Same file, same flight: the Code Review protocol should add one line saying that review focus
items the Flight Director adds cite the spec's rule rather than paraphrase it. In cycle 3 a
paraphrase stricter than the leg cost the last review cycle and an operator call.

## Evidence
- `.flightops/agent-crews/leg-execution.md:244-245`: "... to landed and report what you
  implemented and how you verified it. Do not commit. Signal [LAND:leg]." There is no tick
  or Deviations step.
- `.flightops/agent-crews/leg-execution.md` "### Code Review (once per flight)" has no rule on
  FD focus items.
- The flight log of Mission 40 Flight 1, review cycles 1 to 3.

## Corrective Action
*(written at completion)*

## Verification
Read-through. This is project configuration, not a plugin file. Keep the structure the
agentic-workflow skill validates (`## Crew`, `## Interaction Protocol`, `## Prompts`, fenced
prompts).

## Sign-Off
*(written at completion)*
