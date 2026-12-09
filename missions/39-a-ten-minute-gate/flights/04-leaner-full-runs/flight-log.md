# Flight Log: Leaner Full Runs

**Flight**: [Leaner Full Runs](flight.md)

## Summary

*(written at landing)*

## Leg Progress

### engine-tiers

Status: landed (Developer pass; the Flight Director commits at the flight commit).

- **Engines variable (DD1).** `engines_from_env` and `ENGINES` in `tests/browser/_ui_engines.py`;
  `parse_engines` in `scripts/run-tests.sh` (same rules; a parity test pins them over nine
  inputs); `engines:` in `--plan` and the `--parallel` header; `engines=<list>` before `failed=`
  in both `PARALLEL_RESULT` lines (the CI `sed` still extracts `failed=`);
  `THE_ONE_REQUIRE_WEBKIT` and `webkit=required` only when WebKit is among the engines. The
  direct WebKit test in `test_flow_agents_scale.py` skips (reason names the variable) when
  WebKit is not an engine.
- **Make.** `THE_ONE_TEST_ENGINES ?= chromium` (not exported), passed per recipe to
  `test-browser`, `test-map`, `test-map-per-test` and `standard_gate.sh`; new `gate-release`
  (`test-unit`, then `test-browser THE_ONE_TEST_ENGINES=chromium,webkit`); `TEST_MAP_DURATIONS`
  on `test-map` (DD7). `ci/tasks/browser.yml` exports both engines.
- **Selector (DD9).** `rules.ENGINE_HARNESS` and `select._engines`, a path-only pass over the
  unfiltered change after `_select` (the change is reused from `_select`, computed again only
  when `_select` returned before computing it). `engines` and `engines_reason` in `--json`, a
  `# engines:` comment in the selection file's header, a line in `--explain`. On the working
  tree the real selector says `engines: chromium,webkit (engine harness changed: Makefile,
  scripts/run-tests.sh, tests/browser/_ui_engines.py)` and FULL. `standard_gate.sh` prints
  `standard gate: both engines (<reason>)` and runs the runner with both; its crash fallback
  runs both.
- **Squawk 0482 (DD4).** `Pool.take` releases the produced server and re-raises when the refill
  raises. Three tests (claimed, fallback, direct), each falsified (removing the `release` call
  fails all three). Squawk file is `in-progress` with the corrective action and verification;
  the Flight Director completes it at the flight commit.
- **Test hygiene.** One `_clean_env()` in `tests/test_run_tests_lanes.py` (also used by
  `test_smoke_set.py`'s `--list` call) drops `THE_ONE_TEST_ENGINES` and
  `THE_ONE_REQUIRE_WEBKIT`, so `THE_ONE_TEST_ENGINES=chromium make test-unit` is safe.
  `FAKE_PYTHON` records `THE_ONE_TEST_ENGINES`.
- **Docs.** CLAUDE.md (Commands, Testing), `the_one/agents.md` (Gate tiers, lanes and budgets,
  Warm app pool, Release workflow, Which gate closes what), CONTRIBUTING, README, PR template,
  `ci/README.md`, the two crew files.
- **Deferral.** No browser lane ran in this leg and `make gate` was not run (with this diff the
  selector asks for FULL and both engines, which Leg 2's full run covers). Leg 2's
  `make gate-release` and its Chromium-only contracts/layout runs gate this leg's browser
  behavior (the `engine_browser` params, the WebKit skip, the pooled-fixture change).
- **DD10.** Not applied here; the Makefile default stays `chromium`. The closing leg decides
  once it knows whether Concourse runs the browser job.

### combined-harness

Status: landed. The Developer did the code work; the Flight Director ran criterion 8, the
gate.

**Criterion 8 (Flight Director):**
- `make gate-release`, run 2: PASS. Unit 13,268 passed, 15 skipped; browser `rc=0
  total=2990s engines=chromium,webkit`. Run 1 failed on the font fetch; see Flight Director
  Notes.
- Chromium-only `--lane contracts`: 1,380 passed in 559 s, no `[webkit` ids.
- Chromium-only `--lane layout`: 100 passed in 332 s, no `[webkit` ids.
- Load was 27 at start and 12.7 at end (the other project). These are correctness readings
  only.
- None of these runs was quiet, so none doubles as a closing reading (DD6). Leg 3 takes
  them.

- **Builder.** `tests/browser/_harness_doc.py::harness_document(theme)`; owns `INDEX_HTML`,
  `STATIC_DIR` and the three `index_*` helpers (re-exported by `_ui_engines`). Case-insensitive
  `</script`/`</style` escaping, `<!--` raises, per-process cache keyed on mtimes of
  `index.html` and every asset (lists re-derived per call). `load_harness` is one
  `set_content` or one `goto(url?theme=)`, a scoped `pageerror` listener, and one `evaluate`
  asserting the sentinel and `App.ui`. The sink serves `/harness?theme=` (400 on a bad theme,
  never counted) with `text/html; charset=utf-8`. `_harness_doc.py` is in `ENGINE_HARNESS` and
  in `HARNESS` (so it stays FULL; the "subset" pin needs that).
- **Deviations found by the lanes (both DD3 amendments).**
  - Scripts are in `<head>`, not at the start of `<body>`. With scripts executing in `<body>`,
    WebKit fetched `Geist-VF.woff2` at load, and `test_escape_battery_main[webkit]` counts it as
    a stray sink request (bisected: `icons.js` alone triggers it; scripts in `<head>` do not,
    matching the old `add_script_tag` placement). `<body>` holds only `#harness-root`.
  - `<meta charset="utf-8">` plus a `charset` on the sink's Content-Type (a `·` rendered as
    `Â·` over http). The `@layer` style is emitted as `<style>@layer ...</style>` with no
    leading newline (`test_harness_themes_from_tokens` reads `textContent.startswith`).
- **Unit tests** `tests/test_harness_doc.py` (10) and one case in
  `tests/test_test_map_engines.py` (the `future` exception removed). Falsified: no (all pass on
  first correct build; the font and charset defects were found by the lane, not by a unit test).
- **Probe re-check** (real `load_harness`, 40 iterations, scratchpad `f4leg2/probe_new.py`, load
  about 0.5 to 1.0 at the time): Chromium median 85 ms (p90 90; planning probe: 140 to 86),
  WebKit median 159 ms (p90 171; planning probe: 229 to 160). A bare blank-page baseline:
  22 ms and 108 ms. Reference reading, not a closing one.
- **Quick checks, both engines (`THE_ONE_REQUIRE_WEBKIT=1`).** `contracts-widget`: 156 passed,
  2 skipped, 194 s (run before the `@layer` formatting tweak). `contracts-controls`: 1392 passed,
  4 skipped, 267 s (after it). Early failures were the three defects above; each was a real
  difference from the old loader, not load.
- **Not run (Flight Director's):** `make gate-release` and the Chromium-only contracts and
  `layout` runs.

## Decisions

**Operator, at planning (2026-12-08):**
- **WebKit runs in CI and at release.** The standard gate and the local `gate-full` run
  Chromium only; CI on `main`, the release gate and the mission-end gate run both engines.
- **Contracts: a faster harness load.** One combined document, a fresh context per test, no
  page sharing. Kept after the probe measured about 55 s of wall time per both-engine run.
- **CI: measure, then parallelize.**
- **The full-suite bar is restated to 35 minutes** for the both-engine full gate, after the
  quiet planning reading of 34.8 min.
- **While CI is down, `gate-full` keeps WebKit** if Concourse is not back by landing (DD10).
- **Dependency bumps run both engines** on the standard gate (DD9).

## Flight Director Notes

- **Planning start (2026-12-08).** Branch `flight/04-leaner-full-runs` from `main` at
  `1e6f00c7` (PR #423 merged).
- **Quiet planning reading.** The host was at load 0.09 with no other test process. A full
  pool-on `--parallel 3` run on `main`: `PARALLEL_RESULT rc=0 total=2090s`, lane walls summing
  to 6,122 s, 98% packing, `contracts-controls` 589 s. WebKit-parametrized junit time was
  1,008 s, Chromium-parametrized 760 s. Taken during planning because quiet windows are rare; it
  settled the bar question with a real number.
- **Harness probe.** `load_harness` against one combined document, 40 iterations per engine:
  Chromium 138 to 88 ms, WebKit 231 to 163 ms. The saving was smaller than the question put to
  the operator implied (minutes), so the Flight Director brought the measured figure (about
  55 s) back to the operator, who kept the change. The probe's bar was stated in net seconds
  per run, applying Flight 3's Methodology Observation 1.
- **Review fix pass**: reworded the `_harness_doc.py` and `load_harness` docstrings to the
  established font cause (`neutralize_font_urls`, `url(data:,)`); added
  `tests/browser/_widget_sink.py` and `scripts/widget_sink.py` to `rules.ENGINE_HARNESS` (not
  FULL, so they give both engines over an ordinary selection), with a selector pin and the
  `agents.md` list updated. No browser behavior change, so it closes on the unit tier:
  `13269 passed, 15 skipped` (`THE_ONE_TEST_NETNS=1 make test-unit`); ruff check and format clean.
- **Flight rename.** The mission's "A rebalanced suite" became "Leaner full runs": a rebalance
  is retired on the 98% packing evidence (Reconnaissance Report).
- **CI access.** The `fly` token for `the-one` expired on 2026-11-04. Logging in is a
  credential step, so it waits for the operator (CLAUDE.md, ATC's exception).
- **Design review, cycle 1 (Architect, Opus): approve with changes.** Three high-severity
  issues, all taken:
  - **DD3:** inlining broke `widget-frame.js` (a literal `'</script>'` at `:439`), and the
    probe's `!!App.ui` check did not catch it. Fixed in the spec with escaping, a `pageerror`
    listener and a sentinel. The Flight Director re-ran the probe on an escaped document:
    same timings, no page errors.
  - **DD5:** the Concourse workers and Vault have been down for 4 days, and `memory.max`
    cannot measure anything. Revival is now an operator prerequisite (Vault re-seeding is a
    secrets step), memory is measured whole-VM, CI starts at `--parallel 2`, and a trial has
    an abort threshold.
  - **The criterion quantity was ambiguous.** It is now stated as the browser
    `PARALLEL_RESULT total` of a quiet `gate-release`, the quantity the operator compared with
    35 min, and the about 3% margin is written into Adaptation Criteria.

  Medium and low issues, all taken:
  - DD4's fix shape is `try/except` and release, on every branch;
  - like-for-like CI comparison (the lanes phase, a clean export, a before reading if none
    exists);
  - the map records Chromium only, and the closing junit is kept durably;
  - the full docs list and the guard tests are named;
  - `test_flow_agents_scale.py:118` is handled;
  - the budget reset is called deliberate;
  - CI is checked before each reading;
  - Legs 3 and 4 are swapped so the readings don't wait on the operator.

  Question 4 (should an engine-harness change run both engines?) became DD9, automated
  through the selector. Question 5 (close 0470 from the planning reading?): no. The criterion
  wants a post-mission reading, and Leg 3 gives one.
- **Design review, cycle 2 (Architect, Opus): approve with changes.** It confirmed every cycle-1
  fix against the code. Two high-severity issues, both taken:
  - **DD1's global `export`** would leak into `make test-unit` and break the `--plan` and
    `--parallel` pins in `tests/test_run_tests_lanes.py`. Now: per-recipe wiring, the test
    helpers strip the variable, and `gate-release` forces both engines with a command-line
    override.
  - **DD9's mark cannot live in the selector's rule loop,** which returns early. Now: a
    separate path-only pass after `_select`, carried in the JSON and a comment line, with
    `ci/tasks/browser.yml` dropped from the set and the crash fallback running both engines.

  Mediums and lows taken: the file set (`setup-webkit-userland.sh`, `conftest.py`,
  dependencies), `agents.md:3189`, the CONTRIBUTING and PR-template wording, the body and
  `<!--` wording in DD3, the always-true Verification line, and Leg 1's gate stated as an
  exception. That was the second and last review cycle.
- **Operator, during Flight 4 (2026-12-08): a browser suite of at most 100 tests.** It is
  the next mission, after Mission 39; tests leave by deletion from an approved list; the goal
  is time. Recorded in `mission.md` "Next Mission".
- **Operator, 2026-12-08: "land flight 4."** The flight lands with Legs 1 and 2. Leg 3 is
  aborted; Leg 4 (`ci-parallel`) is not flown, because Concourse is down. DD10 is applied
  (see Flight Director Notes): `make gate-full` runs both engines until CI's browser job runs
  again.
  - **Squawk 0483 logged** (routine, open). The DD10 pass's unit run failed once on the chat
    search p95 timing test at load 23-27; the test passed alone on a rerun.
  - **Carried to the mission debrief:**
    - the full-suite criterion: no quiet reading of this flight's code;
    - CI's before and after measurements;
    - lane budgets and squawk 0470;
    - the durable Chromium junit for `TEST_MAP_DURATIONS`;
    - dropping DD10 once CI runs again;
    - squawks 0480, 0481 and 0483.
- **Operator, during Flight 4 (2026-12-08): "abort the readings."** Leg 3 (`closing-readings`)
  is `aborted` before any run started; nothing was running. Consequences:
  - no quiet reading of Flight 4's code exists. The mission's full-suite criterion keeps the
    planning reading (2,090 s, both engines, before Legs 1 and 2) as its latest quiet number;
  - lane budgets are unchanged. `contracts-controls` stays over its 540 s budget;
  - squawk 0470 stays open;
  - the selector's `TEST_MAP_DURATIONS` has no durable Chromium junit yet.

  The mission debrief carries these open items.
  - **The reason** (operator, at the debrief): **host time.** The other project keeps the
    host busy, and two quiet runs of about 35 minutes each were not worth holding it for. An
    earlier version of this note guessed that the coming 100-test mission was the reason; the
    operator corrected that.
- **Operator, after cycle 2 (2026-12-08):**
  - **The WebKit gap while CI is down** (the operator chose "WebKit in CI" before CI was found
    to be down): build the split, and if Concourse is not back by landing, `gate-full` keeps
    WebKit (DD10).
  - **Dependency bumps run both engines** on the standard gate (DD9).
- **Status `ready`.**
- **Execution start (2026-12-08).** `/mission-control:agentic-workflow`, crew file
  `.flightops/agent-crews/leg-execution.md` (Developer Sonnet, Reviewer Haiku or Sonnet).
  Flight status `in-flight`. 4 legs.
- **Leg 1 `engine-tiers` tiered HIGH.** It changes shared interfaces with existing consumers:
  the selector's JSON and selection file (read by `standard_gate.sh`, `run-tests.sh` and the
  backtest), `run-tests.sh`'s plan and `PARALLEL_RESULT` lines (parsed by CI and pinned by
  tests), and the Make targets crews run. It also touches a pool lifecycle path (squawk 0482).
  A Developer design review runs before implementation.
- **Leg 1 design review (Developer, Sonnet): approve with changes.** All taken:
  - squawk 0482's file state and fix shape (try/except and release) are stated;
  - criterion 5's helper list is corrected: only `_run_parallel` stripped anything, so one
    shared `_clean_env()` is used in four helpers plus `test_smoke_set.py`, and `FAKE_PYTHON`
    records the engines;
  - the selector computes the change once (`_select` keeps the unfiltered list), so the backtest
    pays no extra git calls;
  - strict parsing (`chromium,,webkit` and `Chromium` are rejected), with an 8-row parity
    table;
  - the precise Make export semantics;
  - the full doc list;
  - the `run-tests.sh` comments;
  - the engines comment goes in `_header`;
  - a `setup-webkit-userland.sh` pin;
  - a fallback-path pool test;
  - "do not run `make gate`" in this leg.

  The changes clarify the spec without reshaping it, so there was no second cycle. Leg 1 is
  `ready`.
- **Leg 2 designed in parallel with Leg 1's review** (Flight 3 Methodology Observation 4).
  Tiered **HIGH**: a shared helper behind 220 test call sites, plus a cache (freshness).
- **Leg 2 design review (Developer, Sonnet): approve with changes.** No high-severity issues.
  Taken:
  - the re-export of all five index helpers is mandatory (10 importers named), and the rail
    test's own loader is untouched;
  - the sink uses `urlsplit`, a `theme` query parameter and a 400 for a bad theme;
    `load_harness` appends the theme, so `_widget_harness.py` is unchanged;
  - escaping uses a case-insensitive regex;
  - the cache is keyed on `index.html` too, with one theme-independent body and the root
    spliced per call;
  - the guard is `<!--` only;
  - the load assertion also checks `App.ui`;
  - the DOM-dependence audit is recorded in Edge Cases.

  No second cycle. Leg 2 is `ready`, and it runs after Leg 1 lands.
- **Leg 1 landed (2026-12-08, about 18:59).** The Developer reports:
  - unit tier 13,255 passed, 15 skipped; ruff clean;
  - no browser run, as designed.

  The Flight Director checked the tree: 26 files changed plus `tests/test_test_map_engines.py`.
- **Leg 2's gate split.** At Leg 2's start the host was at load 24, from another project's
  docker release self-test (`mymusic`), not ours. The Leg 2 Developer implements and runs the
  unit and quick lane checks. The Flight Director runs criterion 8 (`make test-unit`, then
  `make gate-release`, then the Chromium-only contracts and `layout` lanes) once the load
  settles, so a loaded host doesn't produce false timeouts. Agents cannot wait for a quiet
  host without polling.
- **Leg 2's code work landed in the tree (status still `in-flight`).** Deviations from DD3,
  accepted:
  - scripts go in `<head>`, not `<body>`. This matches where `add_script_tag` put them. The
    Developer first tied it to a WebKit font fetch; gate fix 1 later found the real cause, the
    root-relative font URLs (see below);
  - `<meta charset>` added;
  - `_harness_doc.py` is in `HARNESS` too, so a change to it selects FULL, which is fail-safe.
- **Leg 1 and 2 gate, run 1 (Flight Director, `make gate-release`).**
  - Start load 2.98; the other project's load rose to 27.7 by the end. Not a reading.
  - Unit tier: 13,266 passed, 15 skipped.
  - Browser: `PARALLEL_RESULT rc=1 total=2345s lanes=26 engines=chromium,webkit
    failed=contracts-widget`. 25 lanes passed.
  - `contracts-widget`: 3 WebKit tests (`test_escape_battery_self_navigation_is_a_second_load[webkit-nav-link]`
    and `test_link_route_opens_no_connection[webkit-createElementNS*]`) counted a stray
    `GET /static/fonts/Geist-VF.woff2` on the widget sink.
  - The lane passed in both engines on `main` at planning, so this is Leg 2's regression: the
    font fetch the Developer bisected was narrowed, not removed.
  - A fix Developer (Sonnet) is finding the cause and fixing it without weakening the sink's
    counting. The Flight Director re-runs the full gate after.
  - Logs: `scratchpad/f4leg2/gate/`.
- **Gate fix 1** (Developer, Sonnet; details in "### combined-harness").
  - Cause: the root-relative `@font-face` URLs resolve to the sink's origin under `goto`,
    whereas on `about:blank` they have no base. Not load.
  - Fix: `neutralize_font_urls` rewrites them to `url(data:,)`. The sink's counting is
    untouched.
  - The pinning test was falsified.
- **Leg 1 and 2 gate, run 2 (Flight Director, `make gate-release`): PASS.**
  - Start load 3.24; the other project held it near 30 through the run. Not a reading.
  - Unit tier: 13,268 passed, 15 skipped.
  - Browser: `PARALLEL_RESULT rc=0 total=2990s lanes=26 engines=chromium,webkit failed=-`.
    Every `[app-pool]` line shows 0 fallbacks and 0 kills.
  - Logs: `scratchpad/f4leg2/gate2/`.
- **Chromium-only check:** contracts 1,380 passed, `layout` 100 passed, no WebKit ids. Leg 2
  `landed`.
- **Deviation: a checkpoint review and commit after Legs 1 and 2.** The skill reviews and
  commits once, after the last autonomous leg. Legs 3 (quiet readings) and 4 (CI, waiting on
  the operator's Concourse revival) depend on outside conditions and may be hours or days
  away. The two code legs are reviewed and committed now, and the draft PR is opened. This is
  the crew file's batch-mode checkpoint.
  - Legs 3 and 4 get their own review before their commit.
  - Reviewer tier: Haiku. The diff is test harness, tooling and docs; no security-sensitive
    surface.
- **Gate fix 1 (contracts-widget stray font fetch).** Three WebKit tests counted
  `GET /static/fonts/Geist-VF.woff2` on the widget sink.
  - **Cause (measured, not load).** `css/fonts.css` has root-relative `@font-face` URLs. The
    old loader injected the CSS into `about:blank`, where `/static/fonts/...` has no base and
    never fetches. The combined document is served from the sink's http origin, so the same
    URLs resolve to the sink and WebKit fetches the font at first text layout. A scratch probe
    (WebKit, three loads each, no widget, after setting one text node) gave
    `goto(sink /harness)`: `['GET /static/fonts/Geist-VF.woff2']` every time;
    `about:blank` plus `add_style_tag(path=)`: `[]` every time. Chromium fetched nothing in
    either. So it is deterministic and base-URL driven; load only widened the window, and the
    earlier move of scripts to `<head>` only changed when the layout happened.
  - **Fix.** `_harness_doc._css_tag` runs `neutralize_font_urls`, rewriting
    `url(/static/fonts/...)` to `url(data:,)` (a data URL never touches the network, so the
    family falls back as it did under the old loader). Applied to every variant (the
    `set_content` variant was already `about:blank`, so it is unchanged in behavior) so the
    document is identical in both. No contract test measures text in the Geist face: it never
    loaded in the old loader either. The sink is untouched and still counts every path.
  - **Tests** (`tests/test_harness_doc.py`): `test_font_urls_never_reach_the_document`
    (falsified: fails without the call) and `test_neutralize_font_urls_is_narrow` (not
    falsified separately; it pins the pure function). Two test-hygiene repairs found on the
    way: `_fake_tree` now also isolates the cached `prefix` (a fake prefix outlived its test
    and masked the real document in later tests), and the dark/light test compares only the
    root element (the CSS has its own `data-theme` selectors).
  - **Runs** (`THE_ONE_TEST_NETNS=1 THE_ONE_REQUIRE_WEBKIT=1`, scratchpad `f4fix1/`):
    - `--lane contracts-widget` x2: 156 passed, 2 skipped (199.92 s; 192.82 s); load 17 to 2,
      then 2.0 to 2.0.
    - the three failing node ids plus their siblings in isolation: 38 passed, load 0.7.
    - `--lane contracts-controls`: 1392 passed, 4 skipped (268.99 s); load about 2.
- **DD10 applied at landing**: `make gate-full` now calls `$(MAKE) test-browser
  THE_ONE_TEST_ENGINES=chromium,webkit` (the `gate-release` mechanism) until CI's browser job
  runs again; `THE_ONE_TEST_ENGINES ?= chromium` is unchanged, so `make gate` and a bare
  `make test-browser` stay Chromium-only. The Makefile help and comment, CLAUDE.md, README.md,
  CONTRIBUTING.md, `the_one/agents.md` and `.flightops/agent-crews/leg-execution.md` say so; no
  test pinned gate-full's engines. Unit tier (`THE_ONE_TEST_NETNS=1 make test-unit`): 13268
  passed, 15 skipped, 1 failed
  (`test_search_p95_over_a_thousand_chats_is_under_300_ms`, a timing test, host load about 25
  from other work); it passed alone on rerun (12.9 s). `tests/test_run_tests_lanes.py`,
  `test_standard_gate.py`, `test_test_map_engines.py`: 60 passed. ruff check and format clean.
  No browser lane was run (both-engine runs of this code passed in `make gate-release`).

## Reconnaissance Report

Source items: the Flight 3 debrief's recommendations and action items, the mission's Flight 4
line, and the open squawks it names. Checked against `main` at `1e6f00c7` and the quiet
planning reading.

| Item | Classification | Evidence | Recommendation |
|---|---|---|---|
| Rebalance or split the longest lanes (mission Flight 4 line) | already-satisfied, in effect | Lane walls sum to 6,122 s against 2,041 s if perfectly spread over 3 slots, against 2,090 s actual: 98% packing | Retire; recorded as `[x]` in the flight's Open Questions |
| Rec. 1: cut summed lane time (contracts, layout) | confirmed-live | WebKit 1,008 s junit; `contracts-controls` 589 s quiet | DD1 (engines) and DD3 (harness) |
| Rec. 1: does the pool slow unpooled lanes? | partially-satisfied | Quiet reading: `contracts-controls` 589 s with no outside load, against 582 s loaded | Optional pool-off A/B (DD6) |
| Rec. 2: quiet closing reading and re-budgets (0470, `contracts-controls`) | confirmed-live | `run-tests.sh:71` `chats-list` 480 PROVISIONAL; `:91` `contracts-controls` 540, read 589 | Leg 3 (DD6) |
| Rec. 3: selector durations from a pool-on junit | confirmed-live | `scripts/test_map/__main__.py:189` has `--durations-from`; `make test-map` does not pass it (`Makefile:244`) | DD7 |
| Rec. 4: measure spare RSS before a CI job | confirmed-live | Not measured anywhere | DD5 |
| Rec. 5: squawk 0482 | confirmed-live | `tests/browser/_app_pool.py:123` `take()`: `_claim` then `fill()`, unguarded | DD4 |
| Doc: why the contracts lanes gain nothing from the pool | confirmed-live | agents.md "Warm app pool (M39 F3)" does not say so | Leg 1 docs |
| `baseline-f1.json` survives | already-satisfied | Present in the git common dir `the-one-test-map/` (2026-12-08 03:12) | Prerequisite checked |
| Squawk 0481 (fills stale snapshot) | out of scope | Product-side (DD8, no product change) | Stays open |
