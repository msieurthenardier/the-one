# Squawk 0479: Prompt boxes are too short (agent system prompt and routine prompt)

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-07
**Completed**: 2026-12-07

## Report

Prompts are usually long, but their boxes are small: "too small, which makes it hard to type
in". The two prompt fields also behave differently. The operator's fix (2026-12-07):
- **Agent General tab, System prompt (edit)**: 8 rows (about 158px) → a fixed 20 rows.
- **Routine form, Prompt (edit)**: 5 rows (about 107px) → a fixed 20 rows.
- **Routine row details, Prompt (read-only)**: keeps shrinking to fit a short prompt. Its cap
  rises from 18rem (about 15 lines) to 20 lines of its text, then it scrolls.

Both edit boxes keep vertical drag-resize. No other textarea or code block changes.

Briefly escalated to a sortie while the view cap looked like it needed a new `App.ui.codeBlock`
preset. The operator then capped it at 20 lines of text, which the existing `'tall'` preset
already gives, so this is back to a squawk (operator, 2026-12-07).

## Evidence

- `the_one/interfaces/web/static/js/areas/studio/general-tab.js`: `studio-system-prompt`
  textarea, `rows: 8`.
- `the_one/interfaces/web/static/js/areas/studio/routines-form.js`: `routine-form-prompt`
  textarea, `rows: 5`.
- `the_one/interfaces/web/static/js/areas/studio/routines-row-details.js`: prompt
  `App.ui.codeBlock({..., maxHeight: 'short', label: 'Prompt', testid: 'routine-details-prompt'})`.
- `App.ui.textarea` (`js/ui/field.js`) applies `rows`; `.field-textarea` sets no height,
  `resize: vertical`. `.ui-code-block--tall` is `max-height: 24rem`: 12px mono at an 18px line
  height, with 12px padding and 1px borders, leaves 358px, which is 19.9 lines.
- Measured in Chromium on a scratch capture instance: 20-row textarea 362px, `'tall'` cap
  384px.

## Corrective Action

- `general-tab.js`: `studio-system-prompt` `rows: 8` -> `20`.
- `routines-form.js`: `routine-form-prompt` `rows: 5` -> `20`.
- `routines-row-details.js`: prompt `App.ui.codeBlock` `maxHeight: 'short'` -> `'tall'` (existing
  24rem preset; short prompts still shrink to fit). No CSS or App.ui change.
- Found while testing: `App.ui.codeBlock` measures overflow only in `set()` and one animation
  frame, and the details card body is collapsed (no layout) at that point, so a long prompt never
  got `tabindex=0`/`role=region` and was not keyboard-scrollable (a latent defect, also under
  `'short'`). `setOpen(true)` in `routines-row-details.js` now calls `promptBlock.refresh()` (and
  once more on the next frame) so the overflow is measured once the body is visible.
- Why this fix: it is the operator's approved one, using fixed `rows` (no auto-grow, drag-resize
  kept) and an existing preset.

## Verification

Browser tests that pin the behavior:
- `tests/browser/test_flow_agent_general_tab.py` (lane `agents`): `#studio-system-prompt` has
  `rows == 20`, and its height is the same with an empty prompt and a 60-line one.
- `tests/browser/test_flow_agent_routines_form.py` (lane `agent-routines`):
  `routine-form-prompt` has `rows == 20`.
- `tests/browser/test_flow_agent_routines.py` (lane `agent-routines`):
  `routine-details-prompt` with a one-line prompt is shorter than the cap and not focusable. With
  a 40-line prompt it stops at the 24rem cap and has `tabindex=0` and `role=region`.

Run lanes `agents`, `agent-routines` and `layout` (`THE_ONE_REQUIRE_WEBKIT=1`; the
narrow-window flows), plus `make test-unit`. Per squawk 0334, grep `tests/` for assertions on
these boxes' rows, height or `ui-code-block--short` and run any lane that matches.

### Results (Developer run)

- New tests, each falsified by reverting its fix and seeing it fail: general tab (rows 8 -> fails
  on `rows == 20`; the no-auto-grow height half would pass either way, as it guards against
  growth), routines form (fails), routine details (fails: max-height 288 vs 384). Fixes restored.
- The details test first failed after the fix on `tabindex` (see Corrective Action); it passes
  with the `setOpen` refresh.
- Static guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`): 400 passed.
- `THE_ONE_TEST_NETNS=1 make test-unit`: 12942 passed, 15 skipped.
- `scripts/run-tests.sh --lane agents`: 199 passed. `--lane agent-routines`: 86 passed (rerun
  after the refresh fix). `--lane layout` with `THE_ONE_REQUIRE_WEBKIT=1`: 132 passed (WebKit
  available, run before the `setOpen` edit, which does not touch narrow-window code).
- Squawk 0334 grep of `tests/`, `scripts/`, `tests/behavior/`: no assertion on these boxes' rows,
  height or `ui-code-block--short`; `scripts/ui_capture.py` only references the ids.
- `ruff check` and `ruff format --check`: clean.

## Sign-Off
**Reviewer**: Reviewer crew agent (Haiku tier: no security-sensitive surface), plus the
Accessibility Reviewer (Sonnet) for the UI change
**Verdict**: confirmed (both `[HANDOFF:confirmed]`, no blocking issues). The Reviewer re-ran the
static guards (402 passed) and the three changed browser files (75 passed).
- Non-blocking, accepted: the short-prompt check asserts only "below the cap". The rAF refresh
  in `setOpen` is mostly redundant (the tile expands before `onExpand`) but harmless.
- Noted, not logged: a collapsed `App.ui.codeBlock` anywhere measures no overflow until
  something refreshes it. A generic fix belongs in the shared control and would be a sortie,
  not a squawk.
- Developer's call accepted by the Flight Director: the `setOpen` refresh, needed for this
  squawk's own keyboard-scroll check.

**Commit**: the `squawk/0479` commit on branch `squawk/0479-system-prompt-textarea-too-short`
