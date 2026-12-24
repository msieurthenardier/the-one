# Squawk 0555: A reconnect browser test fails when it runs across midnight

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-24
**Completed**: 2026-12-24

## Report
`test_a_failed_reconnect_keeps_the_tools_and_survives_reopen` expects "last connected" with a time only. If the day changes between the connection and the check, the page correctly adds the date and the test fails. The app is right; the test is not.

## Evidence
Failed once in sortie 36 at midnight, passed when run again (the sortie's flight log, "Pass 2"). File: `tests/browser/test_flow_studio_mcp_editor_status.py:193`.

With it, a stale comment in `tests/browser/test_flow_studio_mcp_editor_reconnect.py:188`: "Reconnect is held while the sign-in is awaited". It no longer is.

## Corrective Action
**Cause**: the tests seed stamps at "now" (or just before) and expect the line to show a time only, which the page does only while the stamp's day is still today.

**Fix**: `_fix_today(page)` stops the page's clock at one instant and the test seeds that same instant, so the dateless form stays asserted as strictly as before. Used by the failing test and by the three siblings in the same file with the same weakness (cached tools on mount, status line per seeded state, Reconnect ending in the new result). In the Reconnect test the stubbed check now stamps its result with the same instant (`_stub_connect(..., at=)`); it stamped the real time, so the settled line was dated once the day had changed. That test now also re-asserts the line after the check has settled, because the first assertion could pass on the page's own provisional record. No other test pairs the pinned clock with a new stamp that reaches an asserted time (the failed Reconnect shows the seeded `last_updated`). The other dated assertions already accept the date or use no clock time. The stale "Reconnect is held" comment is fixed (that test was later removed by squawk 0557 as a duplicate).

**Files**: `tests/browser/test_flow_studio_mcp_editor_status.py`, `tests/browser/_mcp_editor.py`, `tests/browser/test_flow_studio_mcp_editor_reconnect.py` (comment).

## Verification
With the pinned instant temporarily set to 23:59:58 yesterday and the stub still stamping real time, the three Reconnect cases failed ("Connected · checked Dec 24, 2026, ..."). With the fix, the four affected tests (9 cases) passed with the instant at 23:59:58 yesterday and again at 00:00:01 today; the temporary pin was then removed.

Status and reconnect files after the change: 49 passed (two duplicates gone with squawk 0557). Batch standard gate passed (unit 14952 passed, 17 skipped; 100 browser items), fingerprint `8807b94b0c1a04deab8d93bb06b21eff992bcf6d82ca213ffab0201711876476`.

## Sign-off
Code review (Sonnet): confirmed 2026-12-24, with one remaining gap in the stub, fixed afterwards. The Flight Director read that fix; the reviewer did not see it. Branch `squawk/turnaround-2026-12-24`.
