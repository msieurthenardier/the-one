# Leg: make-room

**Status**: completed
**Flight**: [Unread that lasts](../flight.md)

## Objective

Move about 320 lines out of `the_one/db/schema.py` and about 140 out of
`the_one/interfaces/web/app.py` into new modules, with no change in behavior, and lower both
size ceilings to the new count plus this flight's reserve.

## Context

- Flight DD10. Both modules sit exactly at their `ALLOWANCE` ceilings
  (`tests/test_python_module_size.py`: `db/schema.py` 3778 of 3778, `interfaces/web/app.py`
  4171 of 4171). Legs 2-4 add the v60 migration (about 60 lines) and the WS `viewing` branch,
  the *shows* calls, the `/reset` clears, the sign-in resume record, the hook registration and
  the payload keys (about 60-80 lines) to them.
- This leg is a pure move: no route path, response shape, SQL, migration step, log text or
  timing changes. Every existing test passes unchanged, except the two lookups named below
  that must follow a moved name.
- Project rule (`the_one/agents.md` "Web route modules (M37 F2 L1)", and the desktop
  test-patch rule): a moved name is patched, imported or called in its defining module. A
  test that patches a name on the old module after a move silently patches nothing, so every
  test consumer is repointed or covered by a deliberate re-export.
- First leg of the flight; no prior leg outcomes.

## Inputs

- Branch `flight/01-unread-that-lasts` at `144b7479` (planning commit) or later.
- `the_one/db/schema.py` at 3778 lines, `CURRENT_VERSION = 59`.
- `the_one/interfaces/web/app.py` at 4171 lines.

## Outputs

- New `the_one/db/_migrations_v48_v49.py`: the frozen v48 and v49 migration helpers.
- New `the_one/interfaces/web/window_api.py`: the five `/api/window/*` routes and their two
  body models, as a prefix-less `APIRouter`.
- New `the_one/interfaces/web/_sessions_push.py`: `_SessionsPushListener`.
- `schema.py` and `app.py` import from them; `ALLOWANCE` ceilings lowered.
- `the_one/agents.md` names the new modules.

## Acceptance Criteria

- [ ] `the_one/db/_migrations_v48_v49.py` holds, byte-for-byte in body, everything now at
  `schema.py` lines 106-433: the `# ── v48 ...` banner comment, `_V48_UPGRADE_FAILED`,
  `_V48_UPGRADE_FAILED_TEXT`, every `_v48_*` function, the v49 constants
  (`_V49_ROUTINE_COLUMNS`, `_V49_BASE_KEYS`) and `_v49_drop_columns`, `_v49_strip_proposals`.
  Names are unchanged.
- [ ] `schema.py` no longer defines any `_v48_*`/`_V48_*`/`_v49_*`/`_V49_*` name; it imports
  exactly the three it calls (`_v48_rewrite_routines`, `_v49_drop_columns`,
  `_v49_strip_proposals`) from the new module. The two migration-step comments that say "the
  frozen converter above" / "the frozen helpers above" name the new module instead. Imports
  that become unused in `schema.py` are removed (`ruff check` clean).
- [ ] `schema.py` is at least 250 lines shorter than 3778.
- [ ] `the_one/interfaces/web/window_api.py` defines `router = APIRouter()` and, in the current
  order, `WindowFocusBody`, `window_focus` (`POST /api/window/focus`), `window_state_get`
  (`GET /api/window/state`), `window_quit` (`POST /api/window/quit`), `WindowChromeBody`,
  `window_chrome_post` (`POST /api/window/chrome`), `window_chrome_get`
  (`GET /api/window/chrome`), with unchanged paths, signatures (plain `def`), docstrings,
  lazy desktop imports, log messages (its own `logger = logging.getLogger(__name__)`) and
  return values.
- [ ] `app.py` includes that router with `app.include_router(...)` at the spot where the routes
  were (after `POST /api/session/handoff`, before `GET /api/selftest`). `app.py` does not
  re-export the route functions; `tests/test_window_routes.py::test_routes_are_plain_defs`
  reads them from `the_one.interfaces.web.window_api` instead.
- [ ] `the_one/interfaces/web/_sessions_push.py` defines `_SessionsPushListener` with an
  unchanged body except the two app-module lookups in `_push`: it reads `_chat_repo` and
  `_session_to_list_payload` through a function-local `from the_one.interfaces.web import app`
  at call time (never a top-level import of `app`, so there is no import cycle and
  `tests/test_session_changes.py`'s `patch.object(app_module, "_chat_repo", ...)` still takes
  effect). `all_sockets` and `broadcast_to_all` come from `the_one.sessions` as today.
- [ ] `app.py` imports `_SessionsPushListener` from `_sessions_push` (a deliberate re-export:
  the lifespan uses it and `tests/test_session_changes.py:301` reads `app_module._SessionsPushListener`).
  Imports that become unused in `app.py` are removed (`ruff check` clean, no `# noqa` added to
  keep an unused import other than this re-export if ruff flags it).
- [ ] `app.py` is at least 120 lines shorter than 4171.
- [ ] `tests/test_python_module_size.py` `ALLOWANCE`: `db/schema.py` is set to its new line
  count + 120 and `interfaces/web/app.py` to its new line count + 100, each with a one-line
  reason in the existing comment style, e.g. `# ... Lowered 3778 -> N (M38 F1 L1: v48/v49
  helpers moved out; +120 reserved for the v60 migration, trimmed at flight end).` The new
  modules are under 800 lines and need no entry.
- [ ] `the_one/agents.md`: the "Web route modules" paragraph (line 22) gains one sentence naming
  `window_api.py` (a router `app.py` includes; the five `/api/window/*` routes), the
  coalescing-listener bullet (around line 1759, "`app.py::_SessionsPushListener`") names
  `interfaces/web/_sessions_push.py` and the lazy app-module lookups, and wherever the module
  map or the migration notes name where the v48/v49 helpers live, it names
  `db/_migrations_v48_v49.py`. No other doc changes.
- [ ] No behavior change: `ruff check the_one/ tests/ scripts/ evals/` and
  `ruff format --check` clean; `THE_ONE_TEST_NETNS=1 make test-unit` green with the usual skip
  count; the files named under Verification pass.

## Verification Steps

- `wc -l the_one/db/schema.py the_one/interfaces/web/app.py` and compare with 3778 and 4171.
- `git diff -M` (or `git diff --color-moved=zebra`) shows the moved blocks as moves, the only
  in-body edits being the two lazy lookups in `_push`, the `router` decorators
  (`@router.post`/`@router.get` in place of `@app.post`/`@app.get`) and the two comment
  updates in `schema.py`.
- `grep -n "_v48_\|_v49_\|_V48_\|_V49_" the_one/db/schema.py` shows only the import line and
  the three call sites.
- `grep -rn "^from the_one.interfaces.web.app\|^import the_one.interfaces.web.app\|^from the_one.interfaces.web import app" the_one/interfaces/web/_sessions_push.py the_one/interfaces/web/window_api.py`
  prints nothing (no top-level import of the app module).
- Targeted runs (each with `-x --timeout 60`, host-native through
  `PYTHON=.venv/bin/python bash scripts/run-tests.sh <files>`):
  `tests/test_python_module_size.py`, `tests/test_db_migration.py`,
  `tests/test_routine_tools.py`, `tests/test_session_changes.py`,
  `tests/test_window_routes.py`, `tests/test_window_focus.py`,
  `tests/test_api_window_chrome.py`, `tests/test_credential_gate.py`,
  `tests/test_api_name_rule.py`, `tests/test_desktop_shell.py`,
  `tests/test_gleepglorp_fill_store.py`, `tests/test_schema_template.py`.
- Then the whole unit tier once: `THE_ONE_TEST_NETNS=1 make test-unit` (run in the background,
  wait for its completion notification). Report the pass/skip counts.
- Browser: one lane that exercises the moved code end to end:
  `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh -m browser
  tests/browser/test_flow_chat_live_updates.py tests/browser/test_flow_settings_window_chrome_signal.py -x --timeout 120`
  (the `sessions_changed` push and the `/api/window/chrome` route through a real server).

## Implementation Guidance

1. **Schema helpers.**
   - Create `the_one/db/_migrations_v48_v49.py` with a module docstring saying it holds the
     frozen v48 (Mission 33 F3 DD6) and v49 (Mission 33 F4) migration helpers, moved out of
     `schema.py` in Mission 38 Flight 1 (DD10) so the schema module has room, and that schema
     history is append-only: these never change.
   - Move `schema.py` lines 106-433 (from the `# ── v48 (Mission 33 F3 DD6)` banner through the
     end of `_v49_strip_proposals`) into it verbatim. Give it the imports those bodies need
     (`json`, `logging`, `re`, `datetime`/`timedelta`/`timezone`/`tzinfo`, `ZoneInfo`,
     `aiosqlite`, and any other the bodies use: let `ruff check` confirm) and its own
     `logger = logging.getLogger(__name__)`. Keep every lazy import inside a function body
     (for example `from the_one import time_zones` in `_v49_strip_proposals`) exactly where it is.
   - Note the module logger's name changes from `the_one.db.schema` to
     `the_one.db._migrations_v48_v49`. Grep `tests/` for `caplog` assertions filtering on the
     `the_one.db.schema` logger name around v48/v49 messages
     (`grep -n "db.schema" tests/test_db_migration.py tests/test_routine_tools.py`); if one
     filters by logger name, pass `logger` in, or use `logging.getLogger("the_one.db.schema")`
     in the new module, so log records are unchanged. State which you did.
   - In `schema.py`, add `from the_one.db._migrations_v48_v49 import (_v48_rewrite_routines,
     _v49_drop_columns, _v49_strip_proposals)` beside the `_provider_types` import, and update
     the two step comments at the `if version < 48:` / `if version < 49:` blocks.
   - Remove the imports `schema.py` no longer uses.

2. **Window routes.**
   - Create `the_one/interfaces/web/window_api.py`: module docstring (the desktop window routes,
     moved out of `app.py` in Mission 38 Flight 1, DD10; plain `def`s so FastAPI runs them in its
     threadpool; desktop modules imported lazily so the web app imports without the GUI stack),
     `router = APIRouter()`, then `app.py` lines 3583-3664 (from `class WindowFocusBody` through
     `window_chrome_get`) with `@app.` replaced by `@router.` and nothing else changed.
   - In `app.py`, replace those lines with
     `from the_one.interfaces.web.window_api import router as _window_router` (top-level imports
     block) and `app.include_router(_window_router)` at the old spot.
   - Repoint `tests/test_window_routes.py::test_routes_are_plain_defs` to import
     `the_one.interfaces.web.window_api` and read the three functions from it. Grep `tests/` for
     any other `app.window_*`, `appmod.window_*`, `WindowFocusBody` or `WindowChromeBody` lookups
     through the app module and repoint them the same way.

3. **Push listener.**
   - Create `the_one/interfaces/web/_sessions_push.py` with `_SessionsPushListener` (lines
     140-203) and the imports it needs (`asyncio`, `contextlib`, `logging`,
     `all_sockets`/`broadcast_to_all` from `the_one.sessions`). In `_push`, add
     `from the_one.interfaces.web import app as _app` as the first statement after the sleep's
     early returns (or at the top of the function), then call `await (await _app._chat_repo()).list_summaries()`
     and `_app._session_to_list_payload(r)`.
   - Its `logger` keeps the old name if a test asserts on `the_one.interfaces.web.app` for the
     "sessions_changed read failed" warning (`grep -rn "sessions_changed read failed" tests/`);
     otherwise use `__name__`. State which.
   - In `app.py`, `from the_one.interfaces.web._sessions_push import _SessionsPushListener` and
     delete the class.

4. **Ceilings, docs, checks.** Lower the two `ALLOWANCE` entries as in the criteria; update
   `the_one/agents.md` as in the criteria; run `ruff format` on the new files and the changed
   ones; run the Verification steps.

## Edge Cases

- **Import cycle.** `app.py` imports `_sessions_push`, which must not import `app` at module
  level. The lookup inside `_push` runs only after the lifespan has started, when `app` is fully
  imported.
- **Route order.** No other route matches `/api/window/*` (no catch-all precedes it), so
  including the router at the old spot keeps matching identical. Confirm with
  `grep -n '"/{' the_one/interfaces/web/app.py the_one/interfaces/web/api.py` that no catch-all
  path route exists before it.
- **Credential gate.** The gate is middleware over every route except `GET /api/live`; a router
  included in `app` is covered the same. `tests/test_window_routes.py` already asserts 401s on
  these routes without a credential, and `tests/test_credential_gate.py` /
  `tests/test_api_name_rule.py` enumerate `app.routes`, which still contain them.
- **Test databases.** Nothing here may call `ensure_schema(`/`init_db(` from a new test; no new
  tests are expected (this is a move).
- **Shared working tree.** The planning files are committed; the only uncommitted Flight
  Control edit is `flight.md` (status `in-flight`) and this leg file. Untracked `env.sh` and
  `ev*ls/` belong to the operator: never touch or stage them.

## Files Affected

- `the_one/db/schema.py` - helpers removed, one import added, two comments updated.
- `the_one/db/_migrations_v48_v49.py` - new.
- `the_one/interfaces/web/app.py` - window routes and listener removed, two imports and one
  `include_router` added, unused imports removed.
- `the_one/interfaces/web/window_api.py` - new.
- `the_one/interfaces/web/_sessions_push.py` - new.
- `tests/test_window_routes.py` - `test_routes_are_plain_defs` reads from `window_api`.
- `tests/test_python_module_size.py` - two ceilings lowered with reasons.
- `the_one/agents.md` - module names.
- `missions/38-chats-you-can-keep-up-with/flights/01-unread-that-lasts/flight-log.md` - leg
  progress entry.

## Citation Audit

Checked against the working tree at `144b7479` on 2026-12-05.

- `the_one/db/schema.py` 3778 lines; `CURRENT_VERSION = 59` (line 18) - verified.
- `schema.py:106-433` — the v48 banner (`# ── v48 (Mission 33 F3 DD6): the frozen schedule
  converter`) through `_v49_strip_proposals`; `_v48_*` at 117-227, `_v49_*` at 374-387 -
  verified.
- `schema.py:3361` `await _v48_rewrite_routines(conn)`, `:3370-3371` `_v49_drop_columns`,
  `_v49_strip_proposals` are the only uses outside the block - verified (grep).
- No module outside `schema.py` imports a `_v48_`/`_v49_` name; `tests/test_db_migration.py`'s
  `_v48_db`, `_v48_routine`, `_v48_proposal`, `_V48_ROUTINES_DDL`, `_V48_RUNS_DDL`,
  `_V49_TARGET_COLS` are the test file's own - verified (grep).
- `the_one/interfaces/web/app.py` 4171 lines - verified.
- `app.py:140` `class _SessionsPushListener` through `close()` ending at line 203 (`STATIC_DIR` follows at 206); `_push` calls
  `_chat_repo()` and `_session_to_list_payload` by bare name - verified.
- `app.py:600-601, 634-635` — the lifespan constructs the listener and registers/removes
  `notify` - verified.
- `app.py:1933` `async def _chat_repo`, `:2344` `def _session_to_list_payload` stay in `app.py`
  - verified.
- `app.py:3583-3664` — `WindowFocusBody` through `window_chrome_get`, five routes, all plain
  `def`, lazy desktop imports, `logger.warning(... exc_info=True)` in state and quit - verified.
- `app.py:846` `app.include_router(api_router)`; window routes are declared on `app` directly -
  verified.
- `tests/test_window_routes.py:88` reads `appmod.window_state_get`, `window_quit`,
  `window_focus` - verified.
- `tests/test_session_changes.py:296-301` patches `app_module._chat_repo` and constructs
  `app_module._SessionsPushListener` - verified.
- `tests/test_python_module_size.py:33,37` — `"interfaces/web/app.py": 4171`,
  `"db/schema.py": 3778`; a ceiling above the count is allowed (`api.py` 5040 vs 5019) -
  verified.
- `the_one/agents.md:22` "Web route modules (M37 F2 L1)", `:1759` the coalescing-listener
  bullet naming `app.py::_SessionsPushListener` - verified.
