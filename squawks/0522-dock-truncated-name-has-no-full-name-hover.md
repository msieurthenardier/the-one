# Squawk 0522: The dock's truncated sub-agent name has no full-name hover

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-20
**Completed**: —

## Report
A long sub-agent name is cut with an ellipsis on its dock line, and nothing shows the whole name on hover. A sighted mouse user cannot read it without opening the view. The accessible name ("Open sub-agent {name}") and the view's heading carry the full name, so screen readers are unaffected. Found by Mission 41 Flight 2's Accessibility Reviewer (non-blocking note 1).

## Evidence
- `the_one/interfaces/web/static/css/components.css` `.ui-subagent-dock-line .ui-subagent-dock-name`: ellipsis truncation.
- `the_one/interfaces/web/static/js/ui/subagent-dock.js` (the `App.ui.button` built for `subagent-dock-name`, about line 132): no `title`.

## Corrective Action
*(written at completion)*

Suggested: set the name button's `title` to the full name when the line is built and when it is updated in place, in `ui/subagent-dock.js` only.

## Verification
`tests/browser/test_ui_subagent_dock_contract.py` gains one case: a line whose name is longer than the line shows that name in its `title`, and the title follows an in-place update.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
