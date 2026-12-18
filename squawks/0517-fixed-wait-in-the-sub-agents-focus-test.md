# Squawk 0517: A fixed 300 ms wait in the Sub-agents focus test

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-18
**Completed**: —

## Report
The browser flow that checks focus after the server refuses the sub-agents limit waits a fixed 300 ms before its focus assertion. A fixed wait is slow on a quiet host and can still be too short on a loaded one. Added by the Mission 41 Flight 1 fix pass; found by the Developer's debrief interview.

## Evidence
- `tests/browser/test_flow_studio_tools_subagents.py:254` — `page.wait_for_timeout(300)`, under the comment "Focus is on the refused field once the focus-after timer has had its turn (WCAG 3.3.1)", followed by `expect(page.locator(LIMIT)).to_be_focused()`.
- The wait is there on purpose: the editor's focus-after timer moves focus after Save, and a retrying assertion alone could pass on a focus that the timer then takes away. So the wait cannot simply be deleted.

## Corrective Action
*(written at completion)*

Suggested direction: wait on what the timer does instead of on the clock. Read how the editor schedules its focus-after step (the Save flow in `static/js/areas/studio/`), then either wait for the state that marks the step done, or assert that focus is on the limit field and is still there after the step has run (for example a second check after a `page.wait_for_function` on that state). If nothing observable marks the step done and a test seam would be needed, this is no longer a squawk: say so and stop.

## Verification
The flow passes without `wait_for_timeout`. Falsify it: with the fix pass's focus call removed from the section's save handler, the test fails (focus ends on the editor title).

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
