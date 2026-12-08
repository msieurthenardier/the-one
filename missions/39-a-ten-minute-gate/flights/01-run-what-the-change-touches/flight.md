# Flight: Run What the Change Touches

**Status**: completed
**Mission**: [A Ten-Minute Gate](../../mission.md)

## Contributing to Criteria
- [x] **The standard gate picks its own tests.**
- [x] **Selection is checked against history before it is trusted.**
- [ ] **The standard gate finishes in about 10 minutes for ordinary changes.** This flight
  takes the first readings; Flights 2 and 3 move them. First readings: 37% of the last 30
  changes estimate at most 10 min (median 46.0); real runs took 5.8, 2.7 and 21.7 min.
- [x] **The gate tiers are written down where crews read them.**

---

## Pre-Flight

### Objective

Give the project a standard gate that runs the tests the change touches, chosen by tooling.
A recording run captures which Python lines and JS functions each browser test file executes.
A selector turns a change (a branch against `main`, plus uncommitted work) into a list of
browser test files, with a reason printed for each file. The rest of the selection comes from
hand rules for what coverage cannot see, a smoke set from every lane, and full-suite fallbacks
where the selector is unsure. The unit tier still runs in full. The selector is replayed
against recorded cross-lane failures and the last 20 to 30 merged PRs, and the operator
approves the rule from that report. The gate tiers then go into `make`, CLAUDE.md and the crew
files, and the automated selection replaces squawk 0334's manual grep rule.

### Open Questions
- [x] How does the selector know which tests use what changed? → DD1 (recorded usage plus rules)
- [x] Where does the usage map live? → DD2 (local, gitignored)
- [x] What is the smoke set? → DD5 (one or two marked tests per lane)
- [x] Selection granularity? → DD3 (test files, grouped by lane)
- [x] Does the unit tier get selected too? → DD4 (no, it always runs in full)
- [x] HAT leg? → no (operator, 2026-12-07); the backtest report is the human checkpoint
- [x] Which engines does the standard gate run? → DD8 (each selected lane keeps its engines)
- [ ] Recording overhead and whether the full gate can record the map as a side effect →
  measured in Leg 1 (DD7)

### Design Decisions

**DD1: Selection comes from recorded usage, plus hand rules** (operator, 2026-12-07)

**Recording.** A recording run is a full browser suite run with recording on. It writes, for
each test file:
- **(a) Server lines.** The Python lines the test server executed: coverage.py wraps
  uvicorn in `_spawn_app` (`python -m coverage run -m uvicorn …`).
- **(b) Test-process lines.** The Python lines the pytest process itself executed. 22 browser
  files import `the_one` in-process; for example, the chart parity check in
  `test_ui_chart_contract.py` runs `the_one.visuals.chart_spec`. Each lane's pytest runs under
  coverage with a per-test-file context.
- **(c) JS functions.** Every JS function's source range and whether it ran, for every
  Chromium page: CDP `Profiler.startPreciseCoverage` (DD1a).

**Resolving a changed line** (Python and JS alike):
- A changed, inserted or deleted line resolves, at the map's commit, to its **innermost
  enclosing function**. Python uses an AST of the file at the map commit; JS uses the recorded
  function ranges, innermost first, since every file is an IIFE.
- The line selects every test file that ran any part of that function's body.
- A `def` line, a decorator and a signature count as part of the function. Only the body tells
  who called it.
- A line outside any function (imports, module-level statements, class bodies, the IIFE's own
  top level) selects every test file that ran that module. This is the accepted cost of
  module-level edits.
- A function no recorded test ran selects nothing beyond the smoke set (DD5). No existing test
  reaches it, and a new or changed test for it is always selected (DD6).
- The map records every source file it measured, including files no test ran (coverage
  `source=the_one`, plus every `static/js` script seen). A measured file that no test ran
  (e.g. `cli.py`) selects the smoke set.
- A new source file, absent at the map commit, selects the smoke set. The import that wires it
  into an existing module is a module-level change and selects that module's users.
- JS function ranges are the union across every recorded page. Leg 1 checks whether V8 leaves
  out inner functions that never ran. If it does, the builder takes ranges from a static
  parse; the leg picks the parser. Until then, a line in an unrecorded inner function resolves
  to the next enclosing recorded function, which selects more, never less.

**Hand rules.** What recording cannot see. Each rule names what it selects, and Leg 3's
backtest tunes it:

| Changed path | Selects |
|---|---|
| `static/css/components.css`, `base.css`, `tokens.css`, `fonts.css` | smoke + the contracts lanes + `layout` |
| `static/css/{chat,studio,admin,gleepglorp-drawer}.css` | smoke + every test file that ran any function in the matching JS area |
| `static/index.html` | smoke + `routing` + `layout` |
| `static/js/ui/widget-frame.js` (its iframe prelude string runs in other CDP targets) | its recorded users + `chats-widgets`, `contracts-widget`, `contracts-widget-lifecycle` |
| `the_one/gleepglorp/guide/*.md` | smoke |
| docs, `missions/`, `sorties/`, `squawks/`, `maintenance/`, `.flightops/`, `.claude/`, root `*.md`, `evals/` | no browser tests |
| `packaging/`, `ci/`, `.github/`, `.pre-commit-config.yaml`, `.env.example` | no browser tests (CI on `main` runs the full suite) |
| `static/fonts/`, `static/brand/` | smoke + `layout` |
| `the_one/visuals/fonts/` | smoke + every test file that ran any line of `the_one/visuals/` |
| `the_one/embeddings/data/` | smoke + `knowledge` |
| `tests/browser/_*.py`, `tests/browser/seeders.py`, `tests/_*.py` (helpers) | the test files that import them (static import scan, transitive) |
| `tests/fixtures/**` | the test files that reference the path (grep) |
| `tests/` unit-tier files | no browser tests (the unit tier always runs in full) |

**Full suite.** These select the full suite:
- the harness (`tests/browser/conftest.py`, `tests/conftest.py`, `tests/browser/_ui_engines.py`,
  `scripts/run-tests.sh`, `Makefile`, the selector and the map builder);
- `pyproject.toml` and `uv.lock`.

**Precedence.** The full-suite list is checked first, then the table rows top to bottom, then
recorded usage; the first match decides. So `_ui_engines.py` is harness, not a helper.
**Unmapped** means a path matched by none of these and absent from the map's measured file
set; it selects the full suite (DD6).

**Rationale.** Most recent flight-sized changes touch shared files (`api.py`, `app.py`,
`ui/*.js`, `components.css`), and every page loads all 199 scripts. File-level usage would
select everything; function-level usage is the only signal finer than that.

**Trade-off:**
- a new dev dependency (`coverage`, pinned in `uv.lock`);
- a recording run about as long as a full gate;
- module-level edits select every test that ran the module.

**DD1a: JS recording covers every Chromium page, including the contracts harness**
- In recording mode, every new page gets a CDP session with `Profiler.startPreciseCoverage`
  before its first navigation, wherever it is created.
  - The sites: 42 `new_page(` calls in 27 files, `credentialed_context(...).new_page()`, and
    `tests/browser/_ui_engines.py::engine_page`, the contracts harness used by 69 test files.
  - The mechanism: hook page creation where it cannot be bypassed. `browser.new_page()`
    (`_ui_engines.py:127`) creates its context inside Playwright's implementation layer, so
    patching the sync `Browser.new_context` alone misses it. Wrap `Browser.new_page` too, or
    patch the implementation layer.
- Coverage is taken before anything that ends a page's scripts:
  - closing: wrap `Page.close`, `BrowserContext.close` and `Browser.close`. `engine_page`
    closes only its context, and the module-scoped browser teardown (conftest :399) closes
    everything at once;
  - navigating: if the reload probe shows V8 drops coverage on navigation, wrap `Page.goto` and
    `Page.reload` to take coverage first. Any other full navigation is then a known gap.
- Known gap: pages opened by `window.open` arrive after their navigation has started; their
  early code may be missed (listed beside the widget-frame rule).
- **Script identity.** Scripts are identified through `Debugger.scriptParsed`:
  - a URL under `/static/` has its `?v=` query stripped;
  - a script injected by `add_script_tag(path=…)` carries Playwright's appended
    `/*# sourceURL=<absolute path>*/`. The builder turns that path, which may be a worktree
    path, into a repo-relative one.
- CDP offsets are UTF-16 code units; the builder converts them to file lines with that in mind.
- **Not instrumented:** only the WebKit-only tests (e.g. `test_flow_agents_scale.py`) and the
  standalone launch in `test_flow_chat_widgets_isolated.py`.
- Leg 1 probes:
  - a function that runs before `page.reload()` still appears in the map;
  - an `engine_page` contract test records `ui/` functions.

**DD2: The map is local and never committed** (operator, 2026-12-07)
- `make test-map` builds the map under the repository's git common directory
  (`$(git rev-parse --git-common-dir)/the-one-test-map/`). Every worktree of the checkout,
  including `.claude/worktrees/`, sees the same map, and git never tracks it.
- The map records the commit it was built at, a schema version, and per-file wall times. The
  times come from the latest plain `--parallel` run's junit files if one is given; otherwise
  they are the recording times, marked as inflated.
- The map is replaced only after a recording run that passed.
- `make test-map` refuses when the recorded sources (`the_one/`, tracked or untracked) differ
  from `HEAD`, so the recorded lines always match the map's commit. Harness changes (`tests/`,
  `scripts/`, `pyproject.toml`, `uv.lock`, `Makefile`) are allowed and listed in the map header
  (narrowed at Leg 1 design review, 2026-12-07; see the flight log's Decisions).
- No baseline is committed (user-global rule).
- On a clone with no map, or a map the selector cannot read, the standard gate runs the full
  suite and says why.
- Trade-off: each machine pays one recording run before its first short gate.

**DD3: Selection is by test file, grouped and scheduled by lane**
- The selector outputs test files. `scripts/run-tests.sh` gains a selection mode: each lane runs
  only its selected files, lanes with no selected files are skipped, at most 3 lanes at once
  (host policy), and the longest selected lane runs first.
- The lane partition (`tests/test_run_tests_lanes.py`) is unchanged.
- Rationale: lane-level selection would run a whole 600 s lane for one touched file.
- Trade-off: `run-tests.sh` grows a mode. Budget warnings do not apply to partial lanes.

**DD4: The unit tier always runs in full**
- About 3 minutes with xdist; selecting it would save little and risk more.
- The standard gate is the unit tier, then the selected browser files (never concurrent), as
  `make gate` is today.

**DD5: The smoke set is one or two marked tests per lane** (operator, 2026-12-07)
- A new `smoke` pytest marker is put on one or two fast, broad tests in each canonical lane.
  `tests/browser/test_smoke.py` is a Playwright sanity check on a `data:` URL and does not
  count.
- **When smoke runs.** Any change to a Python file under `the_one/`, a JS or CSS file under
  `static/`, `index.html` or the guide adds the smoke set (as the DD1 rules say).
- **How smoke runs.** As one pseudo-lane, `-m "browser and smoke"` over the smoke-marked
  files, not by starting 26 lanes. `THE_ONE_REQUIRE_WEBKIT=1` is set when it includes contracts
  or `layout` files.
- The pseudo-lane leaves out smoke tests whose files are already selected in full.
- A unit-tier guard fails if any canonical lane has no smoke test, or the set grows past about
  60 tests.

**DD6: The selector fails safe where it is unsure**
- These always select the full suite: an unmapped path, a harness path, a missing, unreadable
  or schema-mismatched map, and a rule error.
- These are always selected:
  - a changed or new test file;
  - a test file the map has no record for;
  - a test file the map marks incomplete. Its server was killed after the 10 s SIGTERM window,
    so its coverage was lost; the builder counts these and Leg 1 reports the count.
  - a test file the recording could not instrument for JS (DD1a's short list) whenever any JS
    changes.
- **What counts as the change.** The working tree against the merge-base with the newer of
  `main` and `origin/main`, plus untracked files under `the_one/`, `tests/` and `scripts/`.
  Other untracked files (this checkout has `env.sh` and `ev*ls/`) are listed in a warning and
  ignored.
- **Staleness.** Changed lines are translated to the map's commit through `git diff`. A line it
  cannot translate (its region changed between the two commits) selects every test file that
  ran that source file.
- Every selected file carries a reason (the rule or the source line that selected it). A
  `--explain` flag prints them.
- Trade-off: an old map drifts toward larger selections. The selector warns when the map is
  more than N commits behind on the touched files (N set in Leg 2).

**DD7: Recording is its own target until its overhead is measured**
- `make test-map` runs the full browser suite with recording on. The full gate stays unchanged,
  so budget readings are not inflated.
- Pinned recording environment:
  - `COVERAGE_CORE=sysmon` (Python 3.12.3 here; the default tracer depends on the version and
    environment);
  - `[run] sigterm = true`;
  - the coverage version locked in `uv.lock`.
  The overhead measurement and every recording run use the same pins.
- Leg 1 probes whether `sysmon` supports the per-test-file contexts DD1 (b) needs. If it does
  not, the pytest process writes one data file per test file instead of using contexts, or uses
  the default tracer for that process only. The server processes keep `sysmon`.
- Why `sigterm` matters: uvicorn restores the original SIGTERM handler after a graceful
  shutdown and raises the signal again (`uvicorn/server.py`, `capture_signals`). Without it,
  atexit never runs and the data is lost.
- Leg 1 measures the overhead on a quiet host.
- Acceptable variation: if it is under about 5%, the full gate may record as a side effect
  (keeping the map fresh at every mission end). Otherwise it stays separate.

**DD8: Each selected lane keeps its engines**
- `run-tests.sh` sets `THE_ONE_REQUIRE_WEBKIT=1` per lane for the contracts lanes and `layout`.
  This applies in selection mode and in the full `--parallel` mode, so the standard and full
  gates run those lanes the same way.
- The JS map is recorded in Chromium only. WebKit-only test code counts as "not instrumented
  for JS" (DD6).

**DD9: Gate tiers and their `make` targets**
- `make gate` becomes the **standard gate**: unit in full, then the selected browser files. It
  escalates to the full suite when the selector says so.
- `make gate-full` is the **full gate**. It is used:
  - at a mission's end;
  - before a release;
  - for harness changes;
  - for budget readings (squawk 0259).
- CI on `main` runs the full suite as today (unchanged in this flight).
- The crew files and CLAUDE.md say which tier closes a leg, a flight, a HAT fix, a squawk, a
  mission and a release. Squawk 0478's "owning lanes plus unit" rule for HAT fixes becomes "the
  standard gate".
- Trade-off: `make gate` changes meaning. It is the habit crews already use, so the short gate
  becomes the default and the full gate is asked for by name.

**DD10: The backtest is the human checkpoint**
- Leg 3 replays the selector against two sets.
  - **(a) Recorded cross-lane failures**, assembled from Mission 36 to 38 flight logs, sortie
    logs and squawks (sortie 10 leg 3 part A's 12 pins first). Each case's failed tests must be
    selected.
  - **(b) The last 20 to 30 merged PRs.** For each: selected files and lanes, estimated gate
    time (from the map's per-file durations, scheduled 3-wide, plus unit), and the share under
    10 minutes.
- Historical diffs are translated forward to the map's commit (DD6). A historical failing test
  is matched by file through git's rename tracking; a case that cannot be matched is reported,
  not dropped.

**DD11: New tooling keeps the 800-line rule**
- `tests/test_python_module_size.py` checks only `the_one/`. The selector and map builder are
  split into modules under 800 lines, and Leg 2 extends the guard to cover them.
- Every miss in (a) is fixed in the rules or reported with a reason.
- The operator approves the rule from this report before Leg 4 makes it the default `make gate`.

### Citation Audit

Verified against the working tree at `73ee740a`:

| Citation | Status |
|---|---|
| `tests/browser/conftest.py::_spawn_app` (:220) — the one spawn path; launches `sys.executable -m uvicorn the_one.interfaces.web.app:app` via `subprocess.Popen` with an env dict built in the function (DD1: a coverage wrapper goes here) | verified |
| `tests/browser/conftest.py::_teardown_proc` (:329) — stops the server with SIGTERM, then kill after 10 s (DD1: coverage must save on SIGTERM; `[run] sigterm` option) | verified |
| `tests/browser/conftest.py::page` (:470) — creates `browser.new_context()` and `new_page()` before any `goto` (DD1: a CDP coverage session can attach before scripts load) | verified |
| `tests/browser/conftest.py::credentialed_context` (:428); `new_context(` in 4 test files plus `_ui_engines.py` and conftest; 42 `new_page(` sites in 27 files — the page creation surface (DD1a) | verified (corrected at design review) |
| `tests/browser/_ui_engines.py::engine_page` (:177), `_launch` (:120-123), scripts injected by `add_script_tag(path=…)` (:229-231), teardown closes only the context (:189), `browser.new_page()` (:127) — the contracts harness, 69 test files (DD1a) | verified (design review) |
| `tests/browser/conftest.py::browser` (:393) — module-scoped `chromium.launch(headless=True)`; the not-instrumented launches are the WebKit-only tests and `test_flow_chat_widgets_isolated.py:63` (DD1a, DD8) | verified (design review) |
| `the_one/interfaces/web/app.py` — static files served verbatim by `StaticFiles` (:793); `?v=` asset refs (:152-178); no inline `<script>` in `index.html` (DD1a) | verified (design review) |
| uvicorn `server.py` `capture_signals` (:322-339) — restores the handler and re-raises SIGTERM after a graceful shutdown (DD7: `sigterm = true` required) | verified (design review) |
| No other `the_one` server spawn path in `tests/browser/`: `RestartableApp.restart` (:593) and direct callers use `_spawn_app`; the one direct `Popen` (`test_flow_studio_mcp_editor_status.py:1047`) starts an MCP fixture server | verified (design review) |
| `tests/test_python_module_size.py:23` — scope is `the_one/` only (DD11) | verified (design review) |
| `scripts/run-tests.sh::expand_lane` (:182), lane resolution (:326), `--list`, `schedule_lanes` (:378), `--parallel` (:133) — where a selection mode attaches (DD3) | verified |
| `Makefile` `gate` (:244) = `test-unit` then `test-browser` (`--parallel 3`) (DD9) | verified |
| `pyproject.toml` markers (:232-235) — no `smoke` marker yet (DD5) | verified |
| `the_one/interfaces/web/static/index.html` — 199 `<script>` tags, every page loads every script (DD1 rationale) | verified |
| `coverage` not installed in `.venv` (DD1: new dev dependency) | verified |

### Prerequisites
- [x] Mission 39 active (2026-12-07).
- [x] Host: 20 cores, 15 GB RAM, `THE_ONE_TEST_NETNS=1` available; Node 22 present (not
  needed by the design).
- [ ] A quiet host for Leg 1's overhead measurement and the map recording (1-minute load below
  about 1.0; the leg waits for one in the background, up to a bounded time, then records on a
  loaded host and says so).

### Pre-Flight Checklist
- [x] All open questions resolved (Leg 1's overhead measurement is a planned measurement,
  not a design gap)
- [x] Design decisions documented (two Architect review cycles, 2026-12-07; both "approve with
  changes", all issues applied)
- [x] Citation Audit complete
- [ ] Prerequisites verified
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

1. **Recording (Leg 1).** A recording mode, switched on by an env var, applies to the browser
   conftest.
   - `_spawn_app` runs the server under coverage, with one data file per test, SIGTERM-safe
     (DD7).
   - The pytest process runs under coverage with per-test-file contexts (DD1 (b)).
   - Every Chromium page, wherever it is created (DD1a), gets a CDP precise-coverage session
     before its first navigation; results are taken before the page or context closes.
   - Probes: data survives `page.reload()`; an `engine_page` test records `ui/` functions; the
     count of servers killed after the SIGTERM window.
   - A builder merges per-test results into a per-test-file map:
     - Python: executed line ranges per source file;
     - JS: run functions as source ranges, mapped back to file and line;
     - per-file wall time from the junit output;
     - the map's commit and a schema version.
   - `make test-map` runs it all.
   - Overhead is measured against a plain run of the same lanes.
2. **Selector (Leg 2).** A Python script under `scripts/`, with unit tests, takes the change
   (DD6: the merge-base with the newer of `main` and `origin/main` to the working tree, plus
   untracked files under `the_one/`, `tests/` and `scripts/`) and applies:
   - hand rules;
   - line translation to the map commit;
   - a lookup of the test files that ran each changed line;
   - the smoke set and the fail-safes.
   It prints selected files with reasons. `run-tests.sh` gains the selection mode (DD3). The
   `smoke` marker, the per-lane smoke tags and the guard land here. A preview target
   (`make gate-changed`, name set in the leg) runs the standard gate without changing
   `make gate` yet.
3. **Backtest (Leg 3).** Assemble the cross-lane failure cases, replay them and the last 20 to
   30 PRs, write the report into the flight log, tune the rules for any misses, and bring the
   report to the operator. **Checkpoint: the operator approves the rule.**
4. **Tiers and docs (Leg 4).**
   - `make gate` becomes the standard gate and `make gate-full` is added.
   - CLAUDE.md "Testing" and "Commands", the crew files (`leg-execution.md`,
     `flight-debrief.md` and any others that name a gate), `.github/pull_request_template.md`
     (it names `make gate`) and `the_one/agents.md` (the selector and map contract) are
     updated.
   - Squawk 0334's rule is replaced; squawk 0478's wording is aligned.
   - The standard gate is timed on at least three squawk-sized or single-area changes and one
     flight-sized change, with load recorded.

### Checkpoints
- [x] Recording works end to end on two lanes, and its overhead is measured (Leg 1)
- [x] A full map is recorded on this host (Leg 1)
- [x] The selector passes its unit tests and selects correctly on hand-made diffs (Leg 2)
- [x] The backtest report is approved by the operator (Legs 4 and 5)
- [x] `make gate` is the standard gate, the docs say so, and the first timing readings are in
  the flight log (Leg 6)

### Adaptation Criteria

**Divert if**:
- Python or JS recording cannot be made reliable (lost data on SIGTERM, CDP sessions missing
  pages) without changing product code. Fall back to file-level Python usage plus a static
  JS scan, and bring the trade-off to the operator.
- Recording overhead makes `make test-map` take more than about twice a full gate.
- The backtest misses recorded cross-lane failures that no rule can catch without selecting
  most of the suite. The finer rule then doesn't pay off; bring "strict shared rule" back to
  the operator.

**Acceptable variations**:
- Map format, file names, target and script names, and the staleness threshold.
- Recording as a side effect of the full gate if overhead is under about 5% (DD7).
- Merging Legs 1 and 2 if Leg 1 lands small.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `usage-recording` - Recording mode in the browser conftest (server and pytest-process
  Python coverage, Chromium per-function JS coverage on every page, DD1a), the map builder,
  `make test-map` (clean tree only), the store under the git common directory, the pinned
  `coverage` dev dependency, the probes (reload, `engine_page`, `sysmon` contexts, V8 inner
  functions, killed servers), an overhead measurement and a first full map.
- [x] `change-selector` - The selector (hand rules with precedence, line resolution including
  pure insertions, translation, map lookup, smoke node ids, fail-safes, reasons, estimates),
  the module-size guard extension (DD11), and unit tests.
- [x] `selected-runs` - The `run-tests.sh --select` mode with the `selected-smoke` child and
  per-lane WebKit (DD8), the `smoke` marker with per-lane tags and guard, the preview
  `make gate-changed`, and one real selected run. Split from `change-selector` at its design
  review (2026-12-07).
- [x] `backtest` - Cross-lane failure cases assembled and replayed, the last 20 to 30 PRs
  replayed with estimated gate times, rule fixes for misses, and the report. The operator saw
  it (20% at most 10 min, median 46 min, no miss) and chose "tune, re-run, then decide"
  (2026-12-07).
- [x] `selector-tuning` - Close the new-file gap (live and backtest modes agree), and add the
  version-line, import-line, `run-tests.sh` lane-table and `Makefile` non-test-target rules.
  Measure the remaining causes, re-run the backtest with no allowed miss, and bring the
  numbers back. **Operator approval checkpoint.** Added after Leg 4 (2026-12-07).
- [x] `gate-tiers` (Leg 6) - `make gate` becomes the standard gate and `make gate-full` is added;
  CLAUDE.md, the crew files, the PR template and `the_one/agents.md` are updated; squawks 0334 and 0478 are
  aligned; first standard-gate timings on real changes.

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [x] Tests passing (`make test-unit`; the browser lanes whose files the flight touched, plus
  the full gate once, since this flight changes the harness)
- [x] Documentation updated (CLAUDE.md, crew files, `the_one/agents.md`, `docs/` if any)

### Verification
- `make test-map` builds a map on a clean checkout. The standard gate with no map runs the full
  suite and says why.
- On a hand-made one-function change in `api.py`, `ui/menu.js` or one `areas/` file, the
  standard gate selects a small set of files with reasons, plus the smoke set.
- A harness change, an unmapped file and a new test file each select as DD6 says (unit tests
  pin each).
- The backtest report in the flight log shows every recorded cross-lane failure selected (or a
  reasoned exception) and the share of recent PRs under 10 minutes, and carries the operator's
  approval.
- The flight log records standard-gate timings for at least three single-area changes and one
  flight-sized change, with load.
