# Squawk 0499: There is no "new Settings page" checklist

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
Adding the About page touched 36 files. The list of places a new Settings page must be registered and pinned exists only in sortie 26's design decisions and diff, and the Architect had to rebuild it from the code. Write it down once in `the_one/agents.md` (near "Settings nav and pages"), so the next page is routine work.

## Evidence
Sortie 26 (`3b405ade`) touched:
- `static/js/settings-pages.js` (page table);
- `static/js/router.js` (`SECTIONS` row);
- `static/js/areas/admin.js` (`GENERAL_SUBS`, `GENERAL_RENDERERS`);
- `the_one/gleepglorp/page.py` (`SETTINGS_LABELS`);
- `evals/checks.py` (`_SETTINGS_SECTIONS`) and its digest in `tests/test_evals_freeze.py`;
- the guide's `settings.md` and `overview.md` (both at the 600-word cap);
- `docs/ui-testid-registry.md`, `docs/ui-control-inventory.md` and `scripts/ui_capture.py`;
- page-list pins in `tests/test_settings_pages_static.py`, `tests/test_nav_helper.py`, and `tests/browser/` (`_lists.py`, `_nav.py`, `test_flow_jump_to.py`, `test_flow_admin_settings_nav.py`, `test_flow_keyboard.py`, `test_flow_narrow_criteria.py`, `test_router_core.py`, `test_flow_gleepglorp_drawer_chat.py`);
- the Jump to empty-list cap (`App.jumpTo.CAP`).

## Corrective Action

## Verification
`the_one/agents.md` has the checklist, and each item names a file that exists.

## Sign-Off
