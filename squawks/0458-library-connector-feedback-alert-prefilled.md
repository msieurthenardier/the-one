# Squawk 0458: The Library connector page's feedback alert appears pre-filled

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29 (no defect found; regression test added)

## Report
On a connector's Library page, the Paired people and Channels feedback nodes are `role=alert` regions. The sortie 23 accessibility reviewer found that the alert appears pre-filled: it holds text before the action it reports, or keeps text after it, so an alert can fire for stale content. Expected: each alert is empty and hidden until a delete or add fails, and is cleared on the next success. A one-read pass of the show/clear path should confirm the exact trigger. The reviewer accepted it as non-blocking.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/connector-entries.js:110-115` — `ui.status({ led: false, role: 'alert', testid: 'connector-peers-error' })` and the channels twin, hidden at creation. Shown at `:186`.
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".

## Corrective Action
No defect found; no source change. One read of `connector-entries.js` and `ui/feedback.js`: the two `ui.status` alerts are created with an empty label (`set('idle', undefined)` gives empty text) and `hidden = true` before they enter the DOM. `showError` unhides and fills them in the same task and only on a failed delete (the add path reports on the add box's status, not these alerts). Every delete and add calls `showError(kind, '')` first, which empties and hides the node, so a success never leaves stale text. The global `[hidden]` rule in `css/base.css` (`display: none !important`) beats `.ui-status { display: flex }`, so the hidden attribute does hide it. The reviewer's "pre-filled" is most likely the `role=alert` being present (empty) at creation, which does not announce. A regression test now pins the behaviour.

## Verification
- New test `test_the_list_alerts_are_empty_and_hidden_until_a_failure_and_clear_on_success` (`tests/browser/test_flow_connectors_library.py`): both alerts empty and hidden at load; a failed unpair shows the text with the node unhidden at the time its text changed; the next success empties and hides it. Passes against the unchanged source.
- Falsified: yes, against the test itself: changing `showError` to `f.el.hidden = false` makes it fail (restored). A Playwright `to_be_hidden` check passes on an empty unhidden node, so the test asserts the `hidden` attribute.
- `scripts/run-tests.sh -m browser <the three new tests>` with `THE_ONE_TEST_NETNS=1`: 3 passed.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet) and Accessibility Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Both confirmed the no-defect finding and that the test pins the hidden-before-fill order and the clear-on-success behaviour.
**Verdict**: confirmed (no defect; test only)
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
