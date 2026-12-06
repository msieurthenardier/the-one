# Leg: list-controls

**Status**: completed
**Flight**: [Search and filter the Chats list](../flight.md)

## Objective

Give the control library (`App.ui`) what the Search and filter panel needs, each extension
general, opt-in, documented and contract-tested on its own, so Leg 4 only wires the panel:
toggle buttons with a live label, a multi-select menu that updates in place, a header note on
the disclosure, and list-pane hooks for a second block, a snippet line, an external filter and
an empty-state action, plus the missing icons.

## Context

- Flight DD9 (the extensions), DD10 and DD11 (how Leg 4 will use them), DD13 (lanes).
- Approved mockup: https://claude.ai/artifact/BRJ683KE1Jg7sD11sg7b5P (`project/Main.dc.html`,
  readable with the claude-artifacts `read_artifact` tool). Match its look within the design
  system; where the mockup and the tokens disagree, the tokens win and the flight log says so.
  **Do not copy the mockup's accessible names**: its Mark read `aria-label` ("Mark the N unread
  chats shown as read") does not contain the visible "Mark N read" (fails WCAG 2.5.3); this
  leg's `setLabel` rule forbids that.
- Every extension is opt-in: existing callers (54 files use `App.ui.button`, 11 call
  `App.ui.disclosure`, 3 `App.ui.menu`, 3 `App.ui.listPane`) must render and behave exactly as
  before. Named existing consumers to keep in the regression set: the agent drawer toggle
  (`js/areas/chat/agent-drawer.js`, a ghost icon-only `App.ui.button` that sets `aria-pressed`
  by hand), the narrow tabs menu, the editor "More actions" menu, the Routines row menu.
- `js/ui/` is ES5 (`tests/test_ui_library_source.py`), has no line limit, uses no HTML-string
  sinks, and every control's inventory row lists its owned classes
  (`tests/test_ui_control_inventory.py`; `tests/test_ui_ownership.py` is a ratchet: an owned
  class named outside `js/ui/` or in `chat.css` / `studio.css` / `admin.css` / `base.css` fails
  it). **Leg 4's code and CSS must not name any class this leg adds.**
- **What `listPane.setItems` reuses** (`list-pane.js`, around 540-560): it clears the body and
  rebuilds every entry; only armed rows (`li.confirm-delete`) are reused, keeping `entry.row`
  and `entry.action`, with `patchActivity(entry)` applied. Non-armed rows are new nodes on every
  call; focus survives through `restoreFocus`. Leg 4 re-calls `setItems` on each search
  response and relies on that.
- **Codebase state**: Legs 1-2 are uncommitted in this tree and do not touch `js/ui/`,
  `css/components.css` or the docs below; `the_one/agents.md` is already modified by them, so
  edit only its "Control library (`App.ui`)" section.

## Inputs

- `the_one/interfaces/web/static/js/ui/button.js` (66 lines): `App.ui.button(opts)`,
  `App.ui.button.setIcon`.
- `ui/menu.js` (266): `ITEM_SELECTOR` / `ALL_ITEMS_SELECTOR` (lines 8-11; `menuitem`,
  `menuitemradio`), `resetTabindex`, `rovingFocus(popup, ITEM_SELECTOR)` (read once at
  construction), `open()` (focuses `[role="menuitemradio"][aria-checked="true"]`, else the
  first), `activate()` (`close(true)` then `item.onSelect(item)`), `itemNodes` (indexes for
  `setItemChecked` / `setItemDisabled`; click handlers close over `item`),
  `setTriggerLabel` (rewrites `.ui-menu-trigger-label` or the first text node; never
  `aria-label`), `.ui-menu-item-check`.
- `ui/disclosure.js` (151): variants `bordered` | `plain`; plain rejects `meta`, `actions`,
  `chevron: true` (line 33); `aria-labelledby` built once from a local `labelIds`.
- `ui/list-pane.js` (720): `block` (around 214), the polite `status` (around 245),
  `patchActivity` (around 283; chats style only, `entry.activityMark`), `applyView` (around
  443), `announce` (around 494; returns early when `query` is empty), `setItems` (around 577),
  `restoreFocus` (ends in `filterInput.focus()` only when `opts.filter` exists), the `empty`
  element (`App.ui.emptyState`, built once without an action).
- `js/icons.js` (Lucide-style, `stroke-width="2"`, `aria-hidden`): has `bot`, `check`, `search`,
  `x`, `chevron-*`; lacks A–Z, double check and a dot.
- `css/components.css`: `.visually-hidden` (line ~35); `.btn-*` block; forced-colours blocks
  (around 891, 2520, 2688); no `[aria-pressed]` rule anywhere. `css/tokens.css`: `--fg-secondary`,
  `--fg-muted`, `--accent-translucent`, `--accent-fill`, `--border-strong`.
- Contract tests: `tests/browser/test_ui_menu_contract.py` (`load_harness(page, theme)`,
  `assert_controls_labelled_and_described`, Chromium and WebKit), `test_ui_disclosure_contract.py`,
  `test_ui_list_pane_chats_contract.py`, `test_ui_list_pane_activity.py`.
- Lanes (`scripts/run-tests.sh` line ~283): `contracts-overlay` takes `test_ui_menu*` and
  `test_ui_list_pane_chats*`; `contracts-controls` takes every other `test_ui_*`.
- `docs/ui-control-inventory.md` rows: Button (line ~40), List pane (~95), Disclosure (~112),
  Menu (~124), Icons; `docs/ui-testid-registry.md`.

## Outputs

- **Icons** (`icons.js`), first: `sort-az` (Lucide `arrow-down-a-z`: `m3 16 4 4 4-4`, `M7 20V4`,
  `M20 8h-5`, `M15 10V6.5a2.5 2.5 0 0 1 5 0V10`, `M15 14h5l-5 6h5`), `check-check` (Lucide:
  `M18 6 7 17l-5-5`, `m22 10-7.5 7.5L13 16`), and `dot` (a small filled circle, for the Unread
  toggle; the mockup's 8px accent dot, drawn as an icon so no hand-built class is needed). The
  existing `bot` serves the agent menu.
- **`App.ui.button`** (`button.js`):
  - `pressed: true | false` (boolean only; anything else throws): sets `aria-pressed` and adds
    the marker class `btn-toggle`. Without `pressed`, no attribute and no class (unchanged; the
    agent drawer toggle, which sets `aria-pressed` itself, is not restyled).
    `App.ui.button.setPressed(btn, on)` flips `aria-pressed`; it throws on a button without
    `btn-toggle`.
  - `App.ui.button.setLabel(btn, text, ariaLabel)`: sets the button's visible text (its one text
    node after the icon, created when absent; an empty `text` removes it). When the button has
    an `aria-label`, `ariaLabel` is required and must contain `text` (case-insensitive; WCAG
    2.5.3), else it throws; it then replaces the `aria-label`. (DD9 says `setLabel(btn, text)`
    updates the `aria-label`; the explicit third argument and the throw are a deliberate,
    stricter departure, recorded in the flight log.)
  - CSS, scoped: `.btn-ghost.btn-toggle[aria-pressed="true"]` and
    `.btn-outlined-primary.btn-toggle[aria-pressed="true"]`. The non-colour cue is a filled
    background plus a 2px inset border (`box-shadow: inset`), so the state reads by shape as
    well as colour; existing tokens preferred (`--accent-translucent` needs a composite pin
    over the surface, as the a11y suite already does for washes; any new token is defined in
    both themes and pinned). The pressed indicator meets 3:1 against the adjacent background in
    light and dark. Forced colours: beside the `.btn-*` forced-colours rule, pressed uses
    `Highlight` / `HighlightText`.
  - The two button shapes Leg 4 will use, both pinned in the contract test:
    - **A–Z toggle**: ghost, `iconOnly` (`sort-az`), `ariaLabel` fixed ("Sort by title"),
      `pressed`; no `setLabel`.
    - **Unread toggle**: ghost `size: 'sm'` (not `iconOnly`, whose square fixed width would
      clip a count), `icon: 'dot'`, `label` = the count digits, `ariaLabel` containing them
      (for example "Unread only, 3"), `pressed`; updated with `setLabel(btn, '3', 'Unread only,
      3')`. A count of 0 shows "0".
- **`App.ui.menu`** (`menu.js`):
  - `multi: true`: requires `popupLabel` (throws without it, so the popup's name stays fixed
    while the trigger's changes; Leg 4 passes "Agents"); every item needs a unique string
    `value` and a boolean `checked`. Items are `role="menuitemcheckbox"` with `aria-checked`;
    an unchecked item shows an empty box and a checked one the check (`.ui-menu-item-check`
    extended), so state is never colour alone. An optional item `count` renders as trailing
    muted text in `.ui-menu-item-count`, preceded by a visually hidden ", " so the name reads
    "Writer, 3".
  - Activation of a `menuitemcheckbox` (click, Enter, Space) has its own branch: it toggles
    `aria-checked`, calls `onSelect(item, checked)` (existing single-argument callers are
    unaffected), keeps the menu open and focus on the item; it never runs `activate()`'s
    close-then-select path. Escape closes and returns focus to the trigger; Tab closes (as
    today); a click outside closes with `close(false)`. A multi menu opens on its first item.
    `ITEM_SELECTOR`, `ALL_ITEMS_SELECTOR` and `resetTabindex` include `menuitemcheckbox`;
    `setItemChecked(index, bool)` accepts `menuitemcheckbox` too.
  - `ctl.setItems(items)` (multi menus; single-select menus keep their current API): validates
    like the constructor (an empty list throws), then updates by `value` in place: labels,
    counts and checked states on the existing nodes; new items inserted at their position; gone
    items removed; `itemNodes` rebuilt in the new order; every node's handler reads its
    CURRENT item (not a closed-over one). The focused node is never moved (reorder by moving
    the others); if focus was on an item, it stays on the same `value`, or goes to the first
    item when that one is gone, never `body`. Works while open.
  - `ctl.setTriggerCount(n)`: a count pill (`.ui-menu-trigger-count`, `aria-hidden`) inserted
    after the trigger's icon and before any chevron; 0 or empty hides it.
  - `ctl.setTriggerAriaLabel(text)`: replaces the trigger's `aria-label`; throws unless `text`
    contains the trigger's visible label text (empty for an icon-only trigger, so any text
    passes). The trigger's name carries the choice ("Filter by agent: Search Probe"); the
    pill's count is not separately announced.
- **`App.ui.disclosure`** (`disclosure.js`): a `note` option (string) and `ctl.setNote(text)`,
  both variants. The note span (`.ui-disclosure-note`) is always created with a stable id that
  is in the summary's `aria-labelledby` from construction (so `setNote` never rewrites the
  attribute); empty text sets it `hidden`. Pushed to the summary's right (`margin-left: auto`
  in the summary's flex row), 12px, `--fg-secondary` (the mockup's secondary text). `setNote`
  is unaffected by an armed summary (`setSummary`'s no-op rule does not apply to it). The plain
  variant still rejects `meta`, `actions` and `chevron: true`.
- **`App.ui.listPane`** (`list-pane.js`):
  - `filterBlock`: a caller node placed after the `block` wrapper (or after the header when
    there is no `block`), in a `.ui-list-pane-filter-block` wrapper.
  - item `snippet` (string; rowStyle `chats` only, ignored otherwise): a span
    (`.ui-list-pane-snippet`, one line, ellipsis, muted) inside the row between its two
    `.ui-list-pane-line` spans, `aria-hidden="true"` (so it is not part of the row's name) and
    referenced by the row's `aria-describedby` (so it is the row's description). A
    `patchSnippet(entry)` beside `patchActivity` creates, updates or removes the span and the
    `aria-describedby` (span id from `util.uid`), called both when a row is built and when an
    armed row is reused.
  - `ctl.setViewFilter(fn | null)`: an external predicate `fn(item) -> bool`, ANDed with the
    built-in filter query inside `applyView()`'s existing single loop (one call per row per
    pass; no second loop). Without `opts.filter` it is the only filter. Setting it re-applies
    the view (rows never rebuilt; the tab stop and the count re-derived). `announce()` writes
    the polite status when a query OR a view filter is active, and only when the shown count
    differs from the last announced count (`lastAnnounced`, reset to none by
    `setViewFilter(null)`; the first call with a filter announces). `setQuery` stays silent.
    **Focus**: when the view hides the row that has focus, focus moves to the first visible
    row (made the stop); when no row is visible, to the empty-state action button; without an
    `emptyAction`, to the empty state's title (made focusable with `tabindex="-1"`). Never
    `body`.
  - `emptyAction: {label, onClick, testid}`: an `App.ui.button` built once at construction
    and placed in the empty state, shown only while the pane has items and the query or view
    filter hides them all (not for a pane with no items). `emptyText` keeps its current
    contract (a function receives the built-in query, `''` for an external filter; the caller
    closes over its own state).
  - Without the new options, the pane is unchanged.
- **Docs**: `docs/ui-control-inventory.md` rows for Button (`pressed`, `setPressed`,
  `setLabel`; owned class `btn-toggle`), Menu (`multi`, `setItems`, `setTriggerCount`,
  `setTriggerAriaLabel`; owned `ui-menu-item-count`, `ui-menu-trigger-count`), Disclosure
  (`note`, `setNote`; owned `ui-disclosure-note`), List pane (`filterBlock`, `snippet`,
  `setViewFilter`, `emptyAction`, the armed-row-only reuse; owned `ui-list-pane-snippet`,
  `ui-list-pane-filter-block`) and Icons (`sort-az`, `check-check`, `dot`); new test ids in
  `docs/ui-testid-registry.md` (including `emptyAction`'s); one line per extension in
  `the_one/agents.md` "Control library (`App.ui`)".
- **Tests** (browser contract files; each runs Chromium and WebKit, light and dark, via
  `load_harness(page, theme)`):
  - `tests/browser/test_ui_button_toggle_contract.py` (contracts-controls): `pressed` /
    `setPressed` / `btn-toggle`; no attribute or class without `pressed`; `setLabel` text and
    `aria-label`, the throw when the label would not contain the text; the two Leg 4 shapes
    (A–Z, Unread) and their names; the pressed style differing from rest in computed
    `box-shadow` or border and background, with 3:1 computed from the computed colours; a
    hand-set `aria-pressed` on a plain ghost button (the drawer toggle's shape) computes the
    same style as before (no `btn-toggle` rule applies).
  - `tests/browser/test_ui_menu_multi_contract.py` (contracts-overlay): the `popupLabel`
    requirement; `menuitemcheckbox` and `aria-checked`; unchecked box and checked mark; the
    count in the name ("Writer, 3"); toggling by click, Enter and Space stays open with focus
    kept and `onSelect(item, checked)` called; Escape to the trigger; an outside click into an
    input keeps focus there; opens on the first item; `setItems` while open keeps focus on the
    same value, falls back to the first item when it is removed, never `body`; labels, counts
    and checks changed on the same node objects; a handler after `setItems` calls the new
    `onSelect`; `setTriggerCount` placement and hiding; `setTriggerAriaLabel` and its throw;
    `assert_controls_labelled_and_described`.
  - `tests/browser/test_ui_disclosure_note_contract.py` (contracts-controls): the note in the
    summary's accessible name, `setNote`, empty hides it, both variants, plain still rejects
    `meta`, an armed summary still takes `setNote`.
  - `tests/browser/test_ui_list_pane_chats_filter_contract.py` (contracts-overlay):
    `filterBlock` placement; a snippet row's accessible name equals the same row's name without
    a snippet, and its description is the snippet; an armed row (`App.ui.confirm`) gets its
    snippet added, changed and removed on the same row node; `setViewFilter` hides rows in one
    pass, combines with a query, updates the count, announces only on change; focus moves to
    the first visible row, then to the empty action, never `body`; `emptyAction` shows only
    when items exist and are all hidden.
  - Every existing contract file passes unchanged.

## Acceptance Criteria

- [ ] **Icons.** `sort-az`, `check-check` and `dot` exist and render through
  `App.ui.util.icon`.
- [ ] **Button.** `pressed` / `setPressed` drive `aria-pressed` and `btn-toggle`; a button
  without `pressed` has neither, and the agent drawer toggle looks and behaves as before.
  `setLabel` changes the visible text without touching the icon, updates the `aria-label` when
  there is one, and throws when the new `aria-label` would not contain the text. The pressed
  state differs by shape as well as colour, meets 3:1 in light and dark, and stays visible in
  forced colours. The A–Z and Unread shapes have the names given above.
- [ ] **Menu.** A `multi` menu requires `popupLabel`; its items are `menuitemcheckbox` with a
  visible box or check; toggling keeps it open with focus on the item; Escape returns focus to
  the trigger; an outside click does not move focus back; it opens on its first item;
  `setItems` while open keeps focus on the same value (or the first item), never `body`,
  updates the same nodes, and handlers use the current items; the count pill and the trigger
  name work as specified. Existing menus are unchanged (`test_ui_menu_contract.py` passes
  unchanged).
- [ ] **Disclosure.** The note shows at the summary's right, is in its accessible name, updates
  with `setNote` (also while armed), and hides when empty; both variants accept it.
- [ ] **List pane.** `filterBlock` sits under the New chat block; the snippet line is the row's
  description and not part of its name, and is patched on reused armed rows; `setViewFilter`
  filters in one pass, combines with the query, announces the count only on change, and never
  drops focus to `body`; the empty action shows only when items exist and all are hidden; a
  pane without the new options is unchanged (the existing list-pane contract files pass
  unchanged).
- [ ] **Library rules.** `js/ui/` stays ES5 with no HTML-string sinks; every new class is in its
  row's owned classes and named nowhere outside `js/ui/` and `components.css`;
  `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py`,
  `tests/test_ui_library_source.py`, `tests/test_ui_guards.py`, `tests/test_token_definitions.py`
  and `tests/test_design_tokens_a11y.py` pass.
- [ ] **Gates.** `THE_ONE_TEST_NETNS=1 make test-unit` passes with the usual skip count. With
  `THE_ONE_TEST_NETNS=1 THE_ONE_REQUIRE_WEBKIT=1`: `contracts-overlay` and `contracts-controls`
  pass; and every lane whose files the grep for `menuitemradio`, `ui-menu`, `aria-pressed`,
  `ui-disclosure`, `ui-list-pane` and `agent-drawer` in `tests/browser/` matches (squawk 0334),
  at least `chats-list`, `chats` and the lanes holding the narrow tabs menu, the editor More
  actions menu and the Routines row menu. At most 3 lanes at once, never with the unit tier.
- [ ] **Docs.** The inventory, registry and agents.md lines describe what shipped; the flight
  log records the `setLabel` departure from DD9 and any token-over-mockup choice.

## Verification Steps

- `THE_ONE_TEST_NETNS=1 THE_ONE_REQUIRE_WEBKIT=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane contracts-overlay`
  and `--lane contracts-controls`; then the grep's lanes, each through `scripts/run-tests.sh`
  (`--parallel 3 --lanes ...` or one at a time).
- `THE_ONE_TEST_NETNS=1 make test-unit` (not concurrently with a browser lane).
- `.venv/bin/python -m pytest tests/test_ui_control_inventory.py tests/test_ui_ownership.py
  tests/test_ui_library_source.py tests/test_ui_guards.py tests/test_token_definitions.py
  tests/test_design_tokens_a11y.py -x --timeout 60`.
- `ruff check` and `ruff format --check` on the four trees.

## Implementation Guidance

1. **Icons and CSS tokens first** (the pressed style, pill, note and snippet depend on them).
2. **Button**: `pressed` / `btn-toggle` / `setPressed`, then `setLabel` (one text node after
   the icon, as the factory builds it).
3. **Menu**: one item-builder used by the constructor and `setItems`, keyed by `value`;
   handlers read the item from a per-node lookup (current item) rather than a closure; the
   `menuitemcheckbox` activation branch; the selectors and `resetTabindex`; `rovingFocus`
   keeps working with the extended selector (it reads it once, so extend the constant before
   construction). Keep "document listeners exist only while open".
4. **Disclosure** `note`: create the span and its id at construction, add it to `labelIds`.
5. **List pane**: `patchSnippet` in the row builder and the armed-row reuse path (chats style
   guard, like `entry.activityMark`); the view predicate inside `applyView()`'s loop;
   `lastAnnounced`; the focus fallback after `applyView` when the focused row was hidden;
   `emptyAction` at construction.
6. **Docs and tests** as each part lands; run each contract file alone first, then the lanes.

## Edge Cases

- `setItems` on an open multi menu while the focused item is removed: focus to the first item.
- A `'sessions'` push (list `setItems`) while a view filter is set: the filter re-applies to the
  rebuilt rows; focus by `restoreFocus`, never `body`.
- `setViewFilter` hiding every row: the empty state with its action, focused if the list had
  focus; the status says the empty text.
- A pane with no items: plain empty state, no action.
- A very long snippet or agent name: one line, ellipsis, no horizontal scroll (Leg 4 checks the
  smallest window in the `layout` lane).
- An Unread count of 0: the toggle shows "0" and its name contains "0".
- Reduced motion and forced colours: no new animation; states visible in forced colours.

## Design Review

Developer (Sonnet), 2026-12-06: approve with changes; five high, five medium, two low, all
applied. The highs: the pressed style is opt-in through `btn-toggle` (a bare `[aria-pressed]`
rule would have restyled the agent drawer toggle); the Unread toggle is a labelled small
button with a `dot` icon (an icon-only button would clip its count) and the mockup's Mark read
name is not copied (it fails label-in-name); the menu trigger name is `setTriggerAriaLabel`
with `popupLabel` required; the snippet reuse is armed-row only, as the code does; the snippet
is `aria-hidden` and referenced by `aria-describedby` (inside the row it would otherwise join
the name). The mediums: `announce` and focus with an external filter, the `menuitemcheckbox`
paths in `menu.js`, the note's id and layout, the pressed-style tokens, the owned classes.
Answers: opt-in pressed style; Unread = labelled `btn-sm` with a `dot` icon; trigger name by
`setTriggerAriaLabel`; focus falls to the first visible row, then the empty action, then the
empty title; no empty action for a pane with no items; a multi menu opens on its first item;
counts are announced through names (the toggle's `aria-label`, the item's hidden ", N"), the
pill is `aria-hidden`. No second cycle: every fix was specified by the reviewer and the leg's
approach is unchanged; the flight-end Reviewer and the Accessibility Reviewer cover the result.

## Citation Audit

Checked against the working tree on `flight/02-search-and-filter` (2026-12-06), corrected after
the design review: `button.js` (66 lines); `menu.js` selectors (lines 8-11), header (13-38),
`open`, `activate`, `itemNodes`, `setTriggerLabel`; `disclosure.js` header (1-35), the plain
throw (33), `labelIds`; `list-pane.js` header (80-175), `block` (~214), `status` (~245),
`patchActivity` (~283), `applyView` (~443), `announce` (~494), armed-row reuse (~540-560),
`setItems` (~577); `icons.js` names; `components.css` `.visually-hidden` (~35) and the
forced-colours blocks; `agent-drawer.js` hand-set `aria-pressed`; `scripts/run-tests.sh`
`contracts_overlay_pat` (~283); inventory rows (Button ~40, List pane ~95, Disclosure ~112,
Menu ~124). Line numbers marked ~ may be off by one or two; the symbols are exact.
