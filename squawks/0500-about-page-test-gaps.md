# Squawk 0500: Two About page behaviours have no automated test

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
Two behaviours of the About page were checked only by hand in sortie 26's HAT:
- **Copy details text.** The browser test asserts the button reports "Copied", but not what lands on the clipboard: one `Label: value` line per fact, the data folder included, the links left out (charter criterion 3).
- **Focus across a time-zone change.** The review fix rewrites only the Started value, so a focused link keeps focus. No test asserts it.

## Evidence
- `tests/browser/test_flow_settings_about.py` — the Copy details test checks the button state only.
- `the_one/interfaces/web/static/js/areas/admin/about-page.js` — the `App.time.onChange` handler updates `about-started` only (the sortie 26 accessibility fix, WCAG 2.4.3).
- Sortie 26 flight log: "Focus kept on a time-zone change (item 7) has no test; the HAT covers it."

## Corrective Action

## Verification
Both new assertions are in the About browser test and are falsified: they fail when the fix is edited out.

## Sign-Off
