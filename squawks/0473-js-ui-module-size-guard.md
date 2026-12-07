# Squawk 0473: Put `static/js/ui/` under the 800-line module guard

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
The 800-line module rule is enforced for JS only under `static/js/areas/`; the control library
in `static/js/ui/` has no guard. Mission 38 Flight 2 grew `ui/list-pane.js` from 720 to 837
lines and nothing failed. `ui/key-value-table.js` (818) was already over. Extend the guard to
`js/ui/` and record the two current sizes as ceilings with a reason, so they can only shrink.

## Evidence
- `tests/test_area_module_size.py` — `AREAS = .../static/js/areas`; `ALLOWANCE: dict[str, int] = {}`.
- `wc -l the_one/interfaces/web/static/js/ui/*.js` at `22a20de8`: `list-pane.js` 837,
  `key-value-table.js` 818; `git show af60ecfa:.../ui/list-pane.js | wc -l` 720.
- Mission 38 Flight 2 debrief, Technical.
- Mission 38 Flight 3 (`185a2548`) added the `emptyAction.variant` pass-through, bringing
  `list-pane.js` to 839 lines. Use the size at completion as the ceiling.

## Corrective Action
*(written at completion)*

## Verification
The guard covers `js/areas/` and `js/ui/`; it passes with the two `ALLOWANCE` entries at their
current sizes; a temporary over-800 file in `js/ui/` (or a lowered ceiling) makes it fail, then
is reverted. `CLAUDE.md`'s Conventions line on the module rule names both trees.

## Sign-Off
*(written at completion)*
