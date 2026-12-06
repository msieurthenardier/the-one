# Leg: rail-count

**Status**: completed
**Flight**: [Unread that lasts](../flight.md)

## Objective

Show the number of unread chats on the Chats rail item on every destination (hidden at 0, "99+"
above 99, part of the link's accessible name), document it in the app guide, finalize the
behavior spec against the shipped build, and lower the two size ceilings to their final counts.

## Context

- Flight DD9 (rail half), DD10 (final ceilings), DD12 (the spec is finalized in this leg), and
  the mission criterion "The Chats rail item shows the unread count". Approved mockup (States
  board: badge at 0, 3, 27, 99+, on another page, both themes):
  <https://claude.ai/artifact/BRJ683KE1Jg7sD11sg7b5P>.
- Legs 1-3 landed uncommitted: every list row (WS and REST) carries `unread`; the client store
  `'sessions'` rows carry `unread` (`toSessionSummary`); a `sessions_changed` push primes the store
  from either chat instance's socket (`areas/chat/socket.js:157-166`); the drawer instance's
  socket connects at page load on every page, and it refetches `'sessions'` on reconnect and on
  first open (Leg 3).
- Last autonomous leg. The flight-end review, the behavior test and the debrief follow.

## Inputs

- `static/js/ui/rail.js` (121 lines): `App.ui.rail(opts)`; items `{id, label, icon, href,
  testid}` validated in `validate(items)`; each item renders `a.ui-rail-item > span.ui-rail-icon +
  span.ui-rail-label` (:74-84); returns `{el, setCurrent, setHref, destroy}` (:119).
- `static/js/app.js:39-77` `mountRail()`: builds `items` from `App.router.destinations`
  (`testid: 'rail-' + id`), mounts the rail, `App.router.onCommit` updates current/href.
- `static/css/components.css:54-135`: `.ui-rail*` (items are 60 px columns, icon over label;
  a `max-height: 479.98px` block tightens them for short windows); forced-colors rail rule at
  ~:2703. Tokens `--accent-fill`, `--fg-on-accent-fill`, `--surface` in `static/css/tokens.css`.
- Tests: `tests/browser/test_ui_rail_contract.py` (contracts-overlay; API/markup, edge rules,
  labelled-and-described, focus ring per theme), `tests/browser/test_shell_rail.py` (shared;
  geometry and colour against the reference spec), the `test_flow_narrow_*.py` files (layout).
- `docs/ui-control-inventory.md:114` (the rail row), `docs/ui-testid-registry.md:826` (the
  `rail-` family).
- `the_one/gleepglorp/guide/overview.md` at 594 of 600 words (`tests/test_gleepglorp_guide.py`
  `MAX_WORDS`); its `## Chats` section starts at line 7.
- Ceilings after Leg 3 (`tests/test_python_module_size.py`): `db/schema.py` 3467 lines (ceiling
  3573), `interfaces/web/app.py` 4057 lines (ceiling 4123).

## Outputs

- `rail.js` badge option and `setBadge`; CSS; `app.js` wiring; inventory and registry rows;
  contract and layout tests; the guide sentence; the behavior spec `ready`; final ceilings.

## Acceptance Criteria

- [ ] **Control.** `App.ui.rail` accepts an optional per-item `badge` (a non-negative integer;
  anything else throws in `validate`, with an edge-rule test) and returns `setBadge(id, n)`
  (unknown id or invalid `n` throws). Each item always contains, inside `.ui-rail-icon`, an
  `aria-hidden="true"` `span.ui-rail-badge` and, in the link, a visually hidden run
  (`span.visually-hidden`) after the label:
  - `n = 0`: the badge is hidden (`hidden` attribute) and the hidden run is empty, so the
    link's accessible name is exactly its label ("Chats");
  - `1 ≤ n ≤ 99`: the badge shows `n`; the name is "Chats, n unread";
  - `n > 99`: the badge shows "99+"; the name is "Chats, 99+ unread".
  The hidden run's text is `", " + text + " unread"` (the item's label provides "Chats"); the
  factory owns the word "unread" via an option on the item (`badgeLabel: 'unread'`, required
  when `badge` is given) so the control stays generic. `setCurrent`, `setHref` and the roving
  keyboard never touch the badge; `setBadge` never moves focus.
- [ ] **Look.** The approved mockup's pill: 18 px tall, min-width 18 px, horizontal padding so
  "99+" fits, border-radius 9 px, `--accent-fill` background, `--fg-on-accent-fill` text at the
  tiny font size, semibold, a 2 px `--surface` ring (`box-shadow: 0 0 0 2px var(--surface)`),
  positioned at the icon's top-right (`.ui-rail-icon { position: relative }`, the badge absolute
  at about top -6 px / right -10 px) so it never changes the item's size or the label's position;
  `tabular-nums`. In forced colors the badge uses `Highlight` / `HighlightText` with a
  `CanvasText` outline. It fits inside the 60 px item in the short-window block without
  clipping (the rail scrolls there; the badge must not be cut by `overflow-x: hidden`).
- [ ] **Wiring.** `app.js` passes `badge: 0, badgeLabel: 'unread'` for the Chats item only,
  subscribes to `App.store` `'sessions'`, and calls `rail.setBadge('chats', n)` with the number of
  rows whose `unread` is true (rows without the key count 0). It calls
  `App.store.get('sessions')` once at boot so the count is right on every destination, Chats
  included, even before any chat socket has listed. No client-side adjustment (DD6: the server
  is the authority).
- [ ] **Docs.** `docs/ui-control-inventory.md` rail row: the `badge`/`badgeLabel` options,
  `setBadge`, the new class `ui-rail-badge`, M38 F1. `docs/ui-testid-registry.md`: add a testid
  only if the tests need one (prefer `rail-chats` plus the class).
- [ ] **Guide.** `overview.md`'s Chats section gains one sentence, e.g. "A dot marks a chat with
  a reply you haven't read yet, and the Chats icon shows how many there are.", with an equal or
  larger trim elsewhere in that topic so it stays at most 600 words. No internal names; the
  wording matches the shipped UI. `tests/test_gleepglorp_guide.py` passes.
- [ ] **Tests.**
  - `tests/browser/test_ui_rail_contract.py` (contracts-overlay): badge markup at 0 / 1 / 99 /
    100; the accessible name at each (Playwright `get_by_role('link', name=...)` or the
    accessibility snapshot); `setBadge` edge rules; `setCurrent`/`setHref`/roving never touch the
    badge; the badge's contrast against its fill and the ring in both themes (the file's
    existing theme parametrization), and the badge visible in forced colors if the file covers
    forced colors.
  - A `chats-list` browser test (`tests/browser/test_flow_chats_list_rail.py`): a reply that lands
    while the operator is on Settings raises the badge to 1 there and on Agents and Library;
    reading the chat hides it; it survives a reload. Through `_nav.py` / `_chats.py`.
  - `layout` (`tests/browser/test_flow_narrow_rail_badge.py` or an existing narrow file): at the
    smallest supported window (the size the existing narrow tests use, e.g. 321 px high and the
    narrow width) with "99+", the badge is fully inside the viewport and not clipped by the
    rail's scroll box, and the item does not wrap or grow.
- [ ] **Behavior spec.** `tests/behavior/chats-unread-lasts.md`: replace the draft's assumed
  selectors and copy with the shipped ones (the badge class, "Chats, 1 unread", the row's
  ", Unread", the seeding calls the scratch instance needs, the `POST /api/chat/sessions/read`
  body); set **Status** to `ready`. No step semantics change.
- [ ] **Final ceilings (DD10).** `tests/test_python_module_size.py`: `db/schema.py` and
  `interfaces/web/app.py` lowered to their final line counts, with reasons noting the M38 F1 L1
  reserve was trimmed at flight end.
- [ ] **Gates.** ruff clean; static guards (`tests/test_ui_guards.py`,
  `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`); the inventory and
  ownership tests (`tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py`);
  `THE_ONE_TEST_NETNS=1 make test-unit`; browser lanes one at a time with `THE_ONE_TEST_NETNS=1`:
  `chats-list`, `shared` (`test_shell_rail.py`), and with `THE_ONE_REQUIRE_WEBKIT=1`
  `contracts-overlay` and `layout`.

## Verification Steps

- The new and changed test files pass; the lanes above pass; report wall times.
- `grep -n "ui-rail-badge" docs/ui-control-inventory.md the_one/interfaces/web/static/css/components.css`.
- `python -m pytest tests/test_gleepglorp_guide.py -q` and the word count of `overview.md`.
- `wc -l the_one/db/schema.py the_one/interfaces/web/app.py` equals the new ceilings.
- Falsification (the operator approved falsification for this flight on 2026-12-05): make
  `setBadge` leave the hidden run empty for `n > 0` → the accessible-name test fails; make the
  count include connector rows or ignore `unread` → the `chats-list` rail test fails. Report
  yes/no per new test.

## Implementation Guidance

1. `rail.js`: validation, markup, `setBadge`, keep the file small; contract tests.
2. CSS in `components.css` beside the rail rules, the short-window block and forced colors.
3. `app.js` wiring.
4. Inventory, registry if needed, guide.
5. The `chats-list` rail test and the narrow check.
6. Behavior spec finalization (read the shipped build: selectors, copy, REST shapes).
7. Final ceilings, then the gates.

## Edge Cases

- **Count source.** Store rows may be REST rows (unmapped, from `get`) or WS rows mapped by
  `toSessionSummary`; both carry `unread`. Count `row.unread === true` only.
- **Drawer-only pages.** On Agents / Library / Settings the Chats instance may never have
  connected; the drawer socket's `sessions_changed` pushes still prime the store, and the boot
  `get` covers the first paint.
- **Store errors.** A failed `get` leaves the badge at its last value (0 at boot); never throw.
- **Destroy.** `rail.destroy()` unsubscribes nothing of the store (the subscription is in
  `app.js`, which lives for the page).

## Files Affected

- `the_one/interfaces/web/static/js/ui/rail.js`, `js/app.js`, `css/components.css`
- `tests/browser/test_ui_rail_contract.py`, `tests/browser/test_flow_chats_list_rail.py` (new), a
  `layout` narrow test
- `docs/ui-control-inventory.md`, `docs/ui-testid-registry.md` (only if a testid is added)
- `the_one/gleepglorp/guide/overview.md`
- `tests/behavior/chats-unread-lasts.md`
- `tests/test_python_module_size.py`
- The flight log

## Citation Audit

Checked by the Flight Director against the working tree (Legs 1-3 uncommitted), 2026-12-05:
`rail.js` 121 lines, item markup :74-84, return :119 - verified; `app.js:39-77` `mountRail` and
its `onCommit` - verified; `.ui-rail-item` (60 px column, icon over label) and the
`max-height: 479.98px` block in `components.css:54-135` - verified; `socket.js:157-166` primes
`'sessions'` on `sessions_changed` - verified; `docs/ui-control-inventory.md:114`,
`docs/ui-testid-registry.md:826` - verified; `overview.md` `## Chats` at line 7, the guide limit
`MAX_WORDS` 600 in `tests/test_gleepglorp_guide.py` - verified; the rail test files and their
lanes (`test_ui_rail*` in contracts-overlay, `test_shell_rail.py` in shared) - verified;
`schema.py` 3467 and `app.py` 4057 lines - verified.
