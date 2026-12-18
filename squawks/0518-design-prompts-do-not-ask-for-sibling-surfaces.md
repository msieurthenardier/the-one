# Squawk 0518: The design review prompts do not ask where a new thing's siblings are shown or tested

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-18
**Completed**: —

## Report
Mission 41 Flight 1 added a per-agent setting (sub-agents) and a piece of platform text (the sub-agent prompt). Its design covered one surface, the Tools tab. Three other surfaces list the existing settings and prompt layers and were missed: the Chats agent drawer and Settings › Prompts (both found by the operator in the HAT and built there), and GleepGlorp's agent view (found at the debrief, still open). In the same flight, two legs changed a page whose sections other tests enumerate and did not name those tests: leg 3 broke `tests/browser/test_studio_mcps_tab.py::test_tools_tab_holds_built_in_and_mcp_sections_in_order` and the capped gate did not select it; HAT change 2 found three unlisted pins in `tests/browser/test_flow_admin_encryption_page.py`. Neither design review prompt asks for either list.

## Evidence
- `.flightops/agent-crews/flight-design.md` — "Architect: Review Flight Design": no item asks where existing things of the same kind are listed, shown or summarized.
- `.flightops/agent-crews/leg-execution.md` — "Developer: Review Leg Design", "Evaluate" items 1 to 6: none asks which existing tests enumerate a page or list the leg adds to.
- `missions/41-sub-agents/flights/01-the-engine/flight-debrief.md` — "What Could Be Improved" (Process) and Methodology Observation 1.

## Corrective Action
*(written at completion)*

Suggested direction: two short items, one per prompt.
- Flight design review: "For anything the flight adds beside existing things of its kind (a per-agent setting, a prompt layer, a tool group, a page section), name the nearest existing sibling and list every surface that shows it (search for the sibling's field name, label and test id). Each surface is either in the flight or left out by a recorded decision."
- Leg design review: "If the leg adds to a page or list that other tests enumerate (headings, sections, block counts, title lists), the leg names those test files in its verification (search the tests for the page's existing headings and test ids)."

Both are project crew prompts, not plugin files. Keep each addition to a few lines.

## Verification
Both prompts carry the new item; `.flightops/` has no other consumer of the changed text (search for the prompt headings). No test covers crew prompt wording, so the Reviewer reads the two additions against this report.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
