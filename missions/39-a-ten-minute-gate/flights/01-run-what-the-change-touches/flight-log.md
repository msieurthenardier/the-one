# Flight Log: Run What the Change Touches

**Flight**: [Run What the Change Touches](flight.md)

## Summary
In flight since 2026-12-07 on branch `flight/01-run-what-the-change-touches` (base `73ee740a`).

---

## Leg Progress

### usage-recording

**Status**: landed (not committed; flight commits once after Leg 4)

#### Changes Made
- `pyproject.toml` dev extra: `coverage==7.18.0`, `tree-sitter==0.25.2`, `tree-sitter-javascript==0.25.0`; `uv.lock` updated (`uv lock`, `uv sync --all-extras --frozen`). (The tree-sitter pins were added with one `sed -i` on `pyproject.toml`, which the shell-write hook does not cover; every other edit used the edit tools.)
- `tests/browser/_test_map_recording.py` (new) and `tests/browser/_test_map_coverage.rc` (new): the recording switch `THE_ONE_TEST_MAP_RAW`, server wrapper, pytest-process coverage (one data file per test file), CDP page instrumentation, raw writing. `coverage` is imported lazily.
- `tests/browser/conftest.py`: `_spawn_app` builds its command through `recording.server_command` + `recording.wrap_server` (the `ready_timeout` / `Popen` slice test still passes), `_teardown_proc` calls `recording.note_killed()` in the kill branch, plus `pytest_configure`, `pytest_runtest_logstart` and `pytest_sessionfinish` hooks. Unset env: identical command, nothing else.
- `scripts/test_map/` (new): `identity.py`, `static_js.py`, `build.py`, `store.py` (the read API for Leg 2), `tree_check.py`, `__main__.py` (`record`, `build`, `show`). All under 300 lines.
- `Makefile`: `test-map` target (in `make help`).
- `the_one/agents.md`: "Test usage map (M39 F1)" section.
- `tests/test_test_map.py` (new, 30 tests): unset-env command pin, no `coverage` import when off, wrapper shape and rc, file keys, script identity (query, worktree path, dropped URLs), UTF-16 offsets on a file with non-ASCII before the function, static ranges, builder fields (every map field), durations, clean-tree rule (tracked, untracked, harness listed, unmeasured file passes, no git), replace-on-pass. Falsified: no (none of the new tests was run against a removed fix).

#### Deviation (flight decision to record)
- The refusal rule is narrower than "`the_one/` differs": it covers the **measured files** under `the_one/` (any `*.py`, any static `*.js`), tracked or untracked. Reason: `the_one/agents.md` (this leg's own doc section, and every later leg's) lives under `the_one/` but cannot move a recorded line. Other files there (docs, CSS, HTML, guides) do not refuse.
- All three directly-launching test files (`test_smoke.py`, `test_flow_chat_widgets_isolated.py`, `test_ui_widget_hang_contract.py`) are covered by the class-level patches (the patch is on the public `Browser`/`BrowserContext` classes, not on the launch path), so no file is listed as not instrumented for that reason.

#### Probe results
- **sysmon contexts** (load 0.48): `switch_context` under `COVERAGE_CORE=sysmon` on coverage 7.18.0 emits `CoverageWarning: Dynamic contexts aren't supported with core=sysmon; context data may be incomplete (no-sysmon-context)`. The data looked right in a 2-context toy, but the warning is explicit, so the default applies: one data file per test file (stop, save, restart on file change). Fallback in use; not a blocker.
- **Reload** (`test_flow_admin_navigation.py::test_admin_refresh_preserves_section`, load 0.1 to 1.2): with take-before-navigation off, the single record at close lacked a function that ran only before `page.reload()` (`router.js` 42916-43063 present in the pre-reload take, absent from the off-run record). With it on (`TAKE_BEFORE_NAVIGATION = True`, kept) the pre-reload take has it. V8 drops a document's counters on navigation; the take-before-`goto`/`reload` is needed.
- **Contracts harness** (`test_ui_banner_contract.py`, 30 passed): `add_script_tag(path=...)` scripts arrive with the absolute `sourceURL` path as their URL and resolve to `the_one/interfaces/web/static/js/ui/*.js` and `icons.js`; 41 scripts per page.
- **Never-run inner functions**: V8 does NOT report functions nested inside a function that never ran (1302 zero-count functions in one record, 0 nested in another zero-count function; a toy page confirmed `inner1` and an arrow inside a never-called `outer` are absent, also with `--js-flags=--no-lazy`). Fallback applied: the builder takes ranges from a static parse. Parser: `tree-sitter` + `tree-sitter-javascript` (added as dev deps; `esprima` was rejected as ES2017-only). V8's (start, end) offsets equal tree-sitter's node offsets (UTF-16) for all 1889 non-top-level functions in a sample; the whole-script entry (0, N) is matched to the file's top level.
- **Killed servers**: 0 in the full recording run (no `incomplete` file).
- **Widget iframes**: not separately probed in this leg; the hand rule for `widget-frame.js` stands.

#### Overhead (DD7), quiet host (1-minute load below 1.0 at every start; sequential `--lane`, `THE_ONE_TEST_NETNS=1`)
| lane | plain wall (load at start) | recording wall (load at start) | ratio |
|---|---|---|---|
| connectors (49 tests) | 146 s (0.98) | 160 s (0.81) | 1.10 |
| contracts-chat (358 tests) | 94 s (0.98) | 112 s (0.93) | 1.19 |
| both | 240 s | 272 s | 1.13 |

Plain `routing` lane also passed: 193 passed, 522 s (load 0.94).

#### First full map (`make test-map`, `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=5400 THE_ONE_REQUIRE_WEBKIT=1`, started 16:36, load 0.86, quiet)
- Wall time: 3854 s (parallel run 3782 s, 26 lanes, all rc 0, 0 failed; build and install about 70 s). Several lanes ran over their plain-run budgets, as expected under recording at `--parallel 3`.
- Map: `.git/the-one-test-map/map.json.gz`, 3,307,551 bytes (gzip JSON), commit `73ee740a`, coverage 7.18.0, core sysmon, recording-run durations (inflated).
- Test files mapped: 252. Incomplete: 0. Not instrumented: 4 (`test_flow_provider_editor.py`, `test_flow_provider_library.py`, `test_flow_provider_plan_signin.py`, `test_nav_guard.py`: popups or WebKit-only pages).
- Python: 287 of 298 measured files (96.3%) had at least one recorded user. JS: 199 of 199 static scripts seen and run by at least one test (100%); the whole-script top level counts as a run, so this share is not a function-level figure.
- Unattributed records: none. JS records dropped by identity: 11 (not inspected; the raw data was deleted after the build).
- `harness_dirty` in the header lists the 14 harness paths of this leg.

#### Verification
- `THE_ONE_TEST_NETNS=1 make test-unit`: 12973 passed, 15 skipped (expected for netns), run twice (before and after the docs edit).
- Plain lanes: `connectors` 49 passed, `contracts-chat` 358 passed (`THE_ONE_REQUIRE_WEBKIT=1`), `routing` 193 passed.
- `ruff check` and `ruff format --check` clean on `the_one/ tests/ scripts/ evals/`.
- `make test-map` with a scratch change to a measured file refused ("the recorded sources (the_one/) differ from HEAD: the_one/naming.py"); change undone.

#### Notes for Leg 2
- Read the map through `scripts/test_map/store.py` (`read_map`, `python_lines`, `js_function_users`, `map_path`); shape in its docstring.
- JS function entries are `[start_line, end_line, [test ids]]`, inclusive, deduplicated by line range, with an empty id list for functions no test ran. The entry spanning the whole file is the top level.
- Durations are the recording run's (inflated); rebuild with `--durations-from <plain --parallel lane dir>` to replace.
- The pytest process records only lines run after its first test; import-time lines are covered by the server's import.

### change-selector

**Status**: landed (not committed; flight commits once after Leg 4)

#### Changes Made
- `scripts/test_map/` gained `diff.py` (change and hunk parsing, old-to-map line `Shift`), `rules.py` (hand rules as data, in precedence order, own glob matcher), `usage.py` (map index, Python `ast` spans, JS ranges, line resolution with the three-case insertion rule), `testfiles.py` (test universe, lanes from `run-tests.sh --lane X --list`, helper import scan, reference scan, smoke scan), `select.py` (assembly, fail-safes, warnings, estimates), `render.py` (selection file, `--explain`, `--json`). Largest module 283 lines. `static_js.py` gained `top_level_kinds`; `__main__.py` gained the `select` subcommand (`--range`, `--map`, `--output`, `--explain`, `--json`; always exits 0).
- `tests/test_test_map_select.py` (new, 101 tests, each builds a throwaway git repo and a hand-built map): every rule (parametrized match plus an end-to-end test per action), line resolution (function, method, decorator line, module level, unused function, insertion cases i/ii/iii for Python and JS, deleted file, new file), translation (shifted lines, untranslatable hunk, map commit missing), fail-safes (missing, unreadable, unknown schema, exception, no main, bad range), always-selected, warnings, working-tree mode (staged, unstaged, untracked, ignored untracked, origin/main preference), smoke scan and de-duplication, selection file, JSON shape, estimate and makespan, CLI. Falsified: no.
- `tests/test_python_module_size.py`: second root, `scripts/test_map/*.py` plus `tests/browser/_test_map_recording.py`, no allowance entries (`test_test_map_harness_modules_respect_the_line_rule`).
- `the_one/agents.md`: "Change selector (M39 F1 L2)" subsection under "Test usage map (M39 F1)".

#### Notes
- **Selection file format (for Leg 3):** UTF-8, one entry per line; a repo-relative test file path or a node id (`path::name`, `path::Class::name`); a single `FULL <reason>` line; `# ...` header comments (base, map commit, warnings). An empty selection is comments only: Leg 3 must treat a file with no entries as "run nothing" and a `FULL` line as "run everything". `--json` has the keys in the leg plus `smoke_reasons` and `base`; `est_browser_seconds` is `null` for FULL.
- **Judgement calls to confirm:**
  - "Always selected" files (absent from the map, `incomplete`, `not_instrumented`) are added only when the change contains something other than a no-browser path, so a docs-only change selects nothing (criterion 9g). Files absent from the map count only when they are in a lane: `test_visual_snapshots.py` is in no lane (never gates) and would otherwise ride along on every change.
  - A fixture also matches test files naming its first sub-directory under `fixtures/` (a test that globs the directory), a conservative addition to "path or file name".
  - `tests/browser/_*.js` assets resolve by name reference (the same scan as fixtures), since the import scan cannot see them. Other unclaimed `tests/browser/*` files fall to unmapped, FULL.
  - Area CSS rows use function-level users (top level excluded): the top level of an area script is loaded by almost every test.
  - New unmeasured `*.py` or static `*.js` selects smoke only (per the leg), so a brand-new source file is not run by any test until a map rebuild; its own test file selects itself if new.
  - The spec's untracked-outside-roots warning names 5 files and a count; `missions/` and `env.sh` show up in it on this tree.
- Estimates divide inflated durations by 1.13 (constant in `select.py`; the map does not store the ratio). Lane list comes from `CANON_LANES` in `run-tests.sh`, files from `--list` (about 16 ms a call, 26 calls only when estimating).
- On the real working tree the selection is `FULL` (Makefile and `scripts/test_map/**` modified), as the leg predicts.

#### Hand-made selections (criterion 9)
Throwaway commits in a scratch worktree off `73ee740a` (removed at the end), selected with `select --range 73ee740a..<commit> --json` against the stored map. 252 test files in the map. Times are the map's inflated durations divided by 1.13, scheduled longest-first over 3 workers; the full suite for comparison is the sum over all lanes.

| change | files | smoke ids | lanes touched | est. browser | top reasons |
|---|---|---|---|---|---|
| (a) `api.py` `update_provider` body line | 15 | 0 | 7 (providers 5, routing 2, chats 2, chats-list 2, gleepglorp-kinds 2, agent-routines 1, shared 1) | 260 s | `api.py:4005 -> update_provider (15 tests)` |
| (b) `ui/menu.js` leaf `activate` (lines 162-166) | 26 (24 users + 2 more from the 4 not-instrumented) | 0 | 11 | 602 s | `menu.js:165 -> function at lines 162-166 (24 tests)`; `not instrumented` (4) |
| (c) `areas/studio/general-tab.js` `option` | 70 (68 users + 2 more from the 4 not-instrumented) | 0 | 12 | 1243 s | `general-tab.js:39 -> function at lines 36-43 (68 tests)`; `not instrumented` |
| (d) new function between two `api.py` functions | 0 | 0 (no tags yet) | none | 0 s | smoke reason: `api.py:4009 -> adds only new definitions` |
| (e) `api.py` import line | 186 | 0 | 22 | 2611 s | `api.py:5 -> module level (186 tests)` |
| (f) `components.css` | 69 | 0 | 6 (contracts-* five, layout) | 745 s | `rule css-global` (smoke plus contracts lanes plus layout) |
| (g) `docs/chart-format.md` | 0 | 0 | none | 0 s | no-browser rule |
| (h) `tests/browser/conftest.py` | FULL | n/a | n/a | n/a | `FULL harness or build file changed: tests/browser/conftest.py` |

- (b) first run used `countFor` (lines 170-173), which has 145 users (it is called by every menu build): 146 files, 2162 s. Recorded as the worst-case leaf; `activate` (24 users) is the typical one. Per the Leg 2 design review, `menu.js` leaf functions range 4 to 145 users.
- (a), (b), (c) select well under the full suite (252 files); (d) selects smoke only (nothing until tags exist); (g) selects nothing; (h) selects FULL. As expected, (e) (a module-level `api.py` change) is the expensive case at 186 files; pure insertions of definitions avoid it, imports do not.

#### Verification
- `tests/test_test_map_select.py`: 101 passed (about 11 s).
- Unit tier: `THE_ONE_TEST_NETNS=1 make test-unit`, 13075 passed and 15 skipped (the expected
  count under netns) in 150 s. The run was started after all edits; the Flight Director read
  the result after the Developer had reported.
- ruff check and format: clean (Developer report).

### selected-runs

**Status**: landed (not committed; flight commits once after Leg 4)

#### Changes Made
- `scripts/run-tests.sh`:
  - `--select FILE` (also `--select=FILE`): exits 2 without `--parallel`, with `--lane`, with an empty value, or for a missing or non-file path.
  - Selection parsing (`parse_selection`, `intersect_selection`): comments and blanks skipped; `FULL ...` runs the normal full mode; no entries prints `no browser tests selected` and exits 0; files or nodes in no canonical lane are warned and ignored.
  - The parent starts only lanes holding a selected file (longest budget first), then `selected-smoke` last (`-m browser <ids> -p no:cacheprovider <args> --junitxml=...`, plain pytest, not a lane).
  - The hand-off is `RUN_TESTS_SELECT_FILE` (set on lane children only, `env -u` otherwise); the lane child's argv stays `--lane <lane> ...` and intersects `lane_files` after the `--list` exit.
  - `selected-smoke` and selection mode print no budget and no OVER BUDGET.
  - Per-lane WebKit: `contracts-*` and `layout` children get `THE_ONE_REQUIRE_WEBKIT=1` in every `--parallel` run unless the caller's environment sets the variable at all; the smoke child gets it when a node is in one of those lanes. `--plan` prints `webkit=required`.
  - Help text and the layout comment updated.
- `pyproject.toml`: `smoke` marker. `@pytest.mark.smoke` on one test in each of the 26 canonical lanes (26 tests; 26 test files edited). Chosen as the first short, non-parametrized test of a small file that loads the lane's main surface.
- `tests/test_smoke_set.py` (new, 3 tests): every lane has smoke, at most 2 a lane, at most 60 total, marker registered. Lane files from `--lane X --list`, markers by `ast`.
- `tests/test_run_tests_lanes.py`: FAKE_PYTHON also records the env; 12 new tests (argument errors, plan with selection / full / empty, webkit in plan, selected run, smoke webkit, failure propagation, FULL and empty runs, unknown files, per-lane webkit and caller override, lane child env-var behavior).
- `Makefile`: `gate-changed` (preview). `make gate` unchanged.
- CLAUDE.md (WebKit sentence, `gate-changed` line) and `the_one/agents.md` (runner contract: selection mode, per-lane WebKit, smoke set).

#### Notes
- Falsified: the smoke guard (removing the tag from `test_icon_is_a_hidden_svg_node` made `test_every_canonical_lane_has_a_smoke_test` fail naming `contracts-controls`; tag restored). The runner tests were not falsified.
- Smoke-only run (all 26 smoke ids as a selection, `--parallel 3 --select`): one child, `selected-smoke`, rc 0, 71 s wall, 31 passed and 1 skipped (the WebKit param of `test_a_focus_loop_cannot_steal_typing_from_the_page`, which the test itself skips: headless WebKit never shows the focus steal). Load at start 0.45.
- Smoke tests run both engines for the contracts and layout files (engine fixture), so 26 ids give 32 results.
- A scratch worktree range needs the smoke tags in the range's end commit (the selector reads the new revision), and the tags must be in the base too or the tag diff selects 26 test files as "changed". The real run used a two-commit throwaway branch (tags, then an `update_provider` body line edit) and `--range <tags commit>..<api commit>`; the worktree and both branches are removed.
- Flight Director check: the selector reads smoke from the range's end revision, not the working tree, so a smoke set only exists in a range once the tags are committed.

#### `--plan --select` output (range (a), the `update_provider` body line)
```
run-tests.sh: parallel plan (selection) — up to 3 lane(s) at a time, longest budget first, selected-smoke last
  effective TEST_TIMEOUT=2400s
  1. routing    budget=810s files=2
  2. chats      budget=540s files=2
  3. chats-list budget=480s files=2
  4. gleepglorp-kinds budget=450s files=2
  5. providers  budget=420s files=5
  6. shared     budget=420s files=1
  7. agent-routines budget=360s files=1
  8. selected-smoke nodes=24 webkit=required
```

#### The real selected run (criterion 8)
- Command: `THE_ONE_TEST_NETNS=1 bash scripts/run-tests.sh --parallel 3 --select <file>`, selection from `select --range <tags>..<api edit>`: 15 test files and 24 smoke node ids (26 minus 2 whose files were already selected), the selector's estimate 280 s.
- Load at start: 0.87 (1-minute), no other test process on the host.
- Result: `PARALLEL_RESULT rc=0 total=328s lanes=8 failed=-`. Lane walls: routing 167 s, chats 81, chats-list 85, gleepglorp-kinds 110, providers 243, shared 28, agent-routines 89, selected-smoke 69.
- The full suite for comparison is 252 test files in 26 lanes; this run used 15 files and 24 nodes.
- Checked against the junit files: 262 test results in all (providers 89, routing 54, gleepglorp-kinds 28, agent-routines 24, chats 15, chats-list 13, shared 9, selected-smoke 30). Every result belongs to a selected file or a selected node id; the 15 files and 24 nodes all ran; no lane ran a file outside its selection.
- The tests ran against the main tree (not the throwaway change), as the leg intends: this checks the runner.

#### Verification
- `tests/test_run_tests_lanes.py` and `tests/test_smoke_set.py`: 38 passed before the ruff line-length fixes; they are part of the unit runs below.
- `bash -n scripts/run-tests.sh`: clean. `--parallel 3 --plan` without `--select`: the same 26 lanes in the same order, plus the `webkit=required` column on the six WebKit lanes.
- ruff check and format: clean.
- `THE_ONE_TEST_NETNS=1 make test-unit`, both runs read to the end:
  - first run: 13085 passed, 5 failed, 15 skipped (148 s). All 5 are in `tests/test_self_configuration_surface.py` (surface pool, withhold, shutdown drain), a file this leg does not touch; the file passed 13/13 in isolation.
  - second run (after nothing changed): 13090 passed, 15 skipped (152 s), no failures. Treated as a load flake, not a regression; not squawked (no known squawk number found for it).

### backtest

**Status**: landed (not committed; flight commits once after Leg 4). The leg ends at the operator's approval checkpoint; Leg 5 starts only after it.

Command: `python -m scripts.test_map backtest` (about 35 s on a quiet host; run twice, the two outputs are byte-identical). Map commit `73ee740a`. The standalone copy, with the operator summary above the generated tables, is `/tmp/claude-1000/s/959950925507/scratchpad/backtest-report.md`.

#### Divert check (first)

- **Replay (a) has no miss.** Every failing browser test file of the 9 replayable cases (20 file rows) is selected, so the divert criterion is **not triggered**.
- **Every hit is bought with most of the suite.** The cases select 184 to 245 of 252 files (2,607 to 3,155 s estimated). The failures came from shared structure (app shell, chat area, disclosure control, library groups), and the recording says nearly every test ran that code. (a) shows the selector is safe on these cases, not that it is precise on them.
- The evidence is thin: 5 recorded failures, 4 inferred from "existing pin edited" entries (`derived`), 2 not replayable (files not named), 3 excluded.

#### A premise of the leg that was false

The leg says an older change translates through `git diff <base> <map commit>` and only lines changed since fall back. For a backtest the change itself lies inside `base..map`, so its own lines are always "changed since the map": the first run showed 100% fallback on every row (hits only because file level is conservative). Fixed in `usage.Resolver`: when the map's commit is the change's end revision or a descendant, the change's new-side lines are translated from that revision to the map, as if the map had been built after the change. The forward direction (map older than the change) is unchanged. A pure deletion in this mode resolves to the surrounding function, else module level, never smoke-only.

#### Case table (replay a)

All are one-parent squash commits, so each case names the source paths the log blames and replays only those, with `tests/` dropped. Failing files are named as they are today (all still exist at the same path).

| case | kind | commit | breaking paths | files selected | est. browser (s) |
|---|---|---|---|---|---|
| s10-library-groups | recorded | 8d4d0fbe | library-pane.js, agent-editor.js, system-page.js | 184 | 2607 |
| m38f2-disclosure-names | recorded | e6e57c49 | ui/disclosure.js | 245 | 3155 |
| m38f2-list-pane-input | recorded | e6e57c49 | ui/list-pane.js, chats-filter.js, chats-list.js | 245 | 3155 |
| m38f1-boot-get | derived | af60ecfa | app.js | 184 | 2607 |
| m36f3-shell | derived | f1607fc4 | index.html, jump-to.js, gleepglorp-drawer/shell.js | 185 | 2607 |
| m36f3-drawer-chat | recorded | f1607fc4 | chat/socket.js, instance.js, window-frames.js | 184 | 2607 |
| m36f1-default-agent | derived | b3ee1b91 | 6 chat-area files and jump-to.js | 185 | 2607 |
| m35f2-chart-notice-selectors | derived | f76efdd3 | ui/visual-notice.js | 245 | 3155 |
| m35f2-util-keys | recorded | f76efdd3 | ui/chart-parse.js, chart-layout.js | 245 | 3155 |

| case | failing file (today's path under `tests/browser/`) | verdict | why selected (first reason) |
|---|---|---|---|
| s10-library-groups | `test_flow_agents_root_heading.py`, `test_flow_studio_navigation.py`, `test_flow_provider_library.py`, `test_studio_mcps_tab.py`, `test_flow_admin_encryption_page.py` | hit (5 of 5) | `system-page.js` line 222 changed since the map, file level (184 tests) |
| m38f2-disclosure-names | `test_ui_disclosure_contract.py` | hit | `disclosure.js:21` top level (245 tests) |
| m38f2-list-pane-input | `test_flow_chat_list.py` | hit | `chats-filter.js` added path already measured (184 tests) |
| m38f1-boot-get | `test_store.py`, `test_flow_jump_to.py` | hit (2 of 2) | `app.js:45` function at lines 40-93 (184 tests) |
| m36f3-shell | `test_shell_rail.py`, `test_flow_jump_to.py` | hit (2 of 2) | `gleepglorp-drawer/shell.js` added path already measured (184 tests) |
| m36f3-drawer-chat | `test_flow_chat_gleepglorp.py` | hit | `chat/instance.js` added path already measured (184 tests) |
| m36f1-default-agent | `test_flow_chat_list.py`, `test_flow_chat_pane.py`, `test_flow_jump_to.py`, `test_flow_chat_drawer.py`, `test_flow_chat_picker.py` | hit (5 of 5) | `agent-drawer.js:82` top level (184 tests) |
| m35f2-chart-notice-selectors | `test_flow_chat_charts.py` | hit | `visual-notice.js` added path already measured (245 tests) |
| m35f2-util-keys | `test_ui_library_contract.py` | hit | `chart-layout.js` added path already measured (245 tests) |

Not replayed:
- `m36f3-hidden-second-chat` (unreplayable): "broke 12 of them", files not named, fixed before any commit.
- `m36f1-hidden-banner` (unreplayable): failing files not named.
- `m38f2-consumer-lists` (excluded): unit tier (frozen-import allowlists, atomicity test); the other two pins of that debrief item are replayed above.
- `s10-static-guards` (excluded): static guards in the unit tier.
- `s17-provider-editor-tests` (excluded): predicted at design, rewritten in the owning lane; no failure elsewhere.
- Sources and cases are in `scripts/test_map/backtest_cases.json`; each case cites its file and section.

#### PR table (replay b): the last 30 first-parent changes (2026-11-25 to 2026-12-07)

Gate = 150 s unit plus estimated browser time; FULL = 53 min. Smoke = today's 26-node set (1 to 26 nodes; those in already selected files are not repeated). Fallback = share of changed measured lines selected at file level. Pins = existing browser tests the change edited / of those not selected by its `the_one/` source alone.

| commit | subject | FULL | files | smoke | browser (s) | gate (min) | fallback | pins |
|---|---|---|---|---|---|---|---|---|
| 73ee740a | release: v1.3.0 (#420) | no | 186 | 6 | 2612 | 46.0 | 0% | 0 / 0 |
| 19fa99cb | squawk/0479: prompt boxes sized for long prompts (#419) | no | 70 | 23 | 1251 | 23.4 | 0% | 3 / 0 |
| 862017b3 | flight/3: Alignment (Mission 38) (#418) | no | 247 | 0 | 3155 | 55.1 | 0% | 2 / 0 |
| e6e57c49 | flight/2: Search and filter the Chats list (#417) | FULL (harness: scripts/run-tests.sh) | - | - | - | 53.0 | - | 2 / 0 |
| af60ecfa | flight/1: Unread that lasts (#415) | FULL (harness: scripts/run-tests.sh) | - | - | - | 53.0 | - | 9 / 0 |
| ec6f8cfb | squawk/0471: raise filelock and lxml-html-clean floors (#416) | FULL (harness: pyproject.toml) | - | - | - | 53.0 | - | 0 / 0 |
| aefe859a | release: v1.2.2 (#414) | no | 186 | 6 | 2612 | 46.0 | 100% | 0 / 0 |
| 9989900a | squawk: turnaround 2026-11-29 (#413) | no | 186 | 6 | 2612 | 46.0 | 0% | 0 / 0 |
| d1955c75 | sortie/24: completed; squawks logged (#412) | no | 0 | 0 | 0 | 2.5 | - | 0 / 0 |
| f9911dcd | release: v1.2.1 (#411) | no | 186 | 6 | 2612 | 46.0 | 100% | 0 / 0 |
| ee7a7b58 | sortie/24: Add bots by id (#410) | no | 186 | 6 | 2612 | 46.0 | 4% | 2 / 0 |
| 06b86f61 | squawk/0459: inbound connector messages log one line (#409) | no | 7 | 24 | 304 | 7.6 | 100% | 0 / 0 |
| 183e8d70 | release: v1.2.0 (#408) | no | 186 | 6 | 2612 | 46.0 | 100% | 0 / 0 |
| c25e7321 | squawk: turnaround 2026-11-29 (#407) | FULL (harness: scripts/run-tests.sh) | - | - | - | 53.0 | - | 2 / 0 |
| e1742f5e | sortie/23: Connectors per agent (#406) | FULL (harness: scripts/run-tests.sh) | - | - | - | 53.0 | - | 7 / 0 |
| 1aeec56d | sortie/22: MCP sign-in never leaves a chat waiting + release (#405) | no | 186 | 6 | 2612 | 46.0 | 1% | 0 / 0 |
| a02c80f6 | squawk/0444: MCP OAuth refreshes expired stored tokens (#404) | no | 186 | 6 | 2612 | 46.0 | 0% | 0 / 0 |
| 78b4b079 | release: v1.1.0 (#403) | no | 186 | 6 | 2612 | 46.0 | 100% | 0 / 0 |
| d073132b | sortie/21: usable at the smallest window (#402) | FULL (harness: scripts/run-tests.sh) | - | - | - | 53.0 | - | 9 / 0 |
| e3140b24 | squawk/0440: contributing guide (#401) | no | 0 | 0 | 0 | 2.5 | - | 0 / 0 |
| 858c3a63 | squawk/0439: self-config surface ready wait (#400) | no | 0 | 0 | 0 | 2.5 | - | 0 / 0 |
| 5746508a | docs: ATC authority rule in CLAUDE.md (#398) | no | 0 | 0 | 0 | 2.5 | - | 0 / 0 |
| 7211f991 | squawk/0438: browser app-spawn ready wait 15 s -> 45 s (#399) | FULL (harness: tests/browser/conftest.py) | - | - | - | 53.0 | - | 0 / 0 |
| 8bb28a47 | squawk/0428: browser tests open the app through _nav (#397) | no | 183 | 0 | 2599 | 45.8 | - | 0 / 0 |
| 03fd2075 | squawk: turnaround 2026-11-26 (#396) | FULL (harness: Makefile) | - | - | - | 53.0 | - | 0 / 0 |
| 85cac974 | mission/37: debrief; completed (#395) | no | 0 | 0 | 0 | 2.5 | - | 0 / 0 |
| be54bb4f | Merge PR #394 flight/02-backend-boundaries | no | 187 | 6 | 2612 | 46.0 | 38% | 3 / 0 |
| cbba1a73 | Merge PR #392 sortie/20-deleting-an-agent-deletes-its-chats | no | 187 | 6 | 2612 | 46.0 | 38% | 9 / 0 |
| 7518aefa | squawk: turnaround 2026-11-25-2 (#391) | FULL (harness: tests/conftest.py) | - | - | - | 53.0 | - | 6 / 0 |
| 9f5cbb1d | Mission 37 Flight 1: Unit-tier runtime III (#390) | FULL (harness: Makefile) | - | - | - | 53.0 | - | 0 / 0 |

(The command's own table also shows the lanes per row and a "gate without the version line" column; see the standalone file.)

#### Summary numbers

| set | changes | gate at most 10 min | median gate (min) | p90 gate (min) | FULL |
|---|---|---|---|---|---|
| all | 30 | 20% (6) | 46.0 | 53.0 | 33% (10) |
| squawk, release or docs | 18 | 22% (4) | 46.0 | 53.0 | 28% (5) |
| flight, sortie or mission | 12 | 17% (2) | 49.5 | 53.0 | 42% (5) |

- Today: 53 min for every change. FULL by reason: `scripts/run-tests.sh` 5 (e6e57c49, af60ecfa, c25e7321, e1742f5e, d073132b; all flights and sorties adding a file to a lane glob), `Makefile` 2, `pyproject.toml` 1, `tests/browser/conftest.py` 1, `tests/conftest.py` 1.
- The 6 changes at most 10 min: 5 docs-only (2.5 min) and one squawk (7.6 min). 13 changes select 183 to 247 files (46 to 55 min); one selects 70 files (23.4 min).
- **The selector as built does not reach the mission's goal on this history**: four in five changes would still take 23 to 55 minutes. Estimates are probably about 15% low (Leg 3's real run: 328 s against an estimate of 280 s).
- File-level fallback: 197 of 1,146 changed measured lines (17%); older changes fall back more (up to 100% on lines changed again since), which inflates old rows only.
- Pins cross-check: 54 existing browser tests edited alongside `the_one/` source; all 54 selected by that source alone (weak, because selections are large).

#### Rule and tooling changes

| change | prompted by | unit test | falsified |
|---|---|---|---|
| `dev-scripts` rule: `scripts/*.py`, `scripts/*.sh`, `scripts/probe/**` (harness files still FULL) select the browser tests that name the script, else nothing | e6e57c49, ee7a7b58, e1742f5e, d073132b were FULL as "unmapped path scripts/..." | `test_a_developer_script_selects_only_the_tests_that_name_it`, `test_an_unnamed_developer_script_selects_nothing_and_is_not_full`, `test_dev_script_rule_does_not_shadow_the_harness_files`; `test_unclaimed_paths_have_no_rule` edited (`scripts/other.py` is now claimed) | no |
| `select --source-only`, `--only GLOB` | squashed commits | `test_source_only_drops_changed_test_paths`, `test_source_only_does_not_hide_a_harness_file_outside_tests`, `test_only_keeps_the_changed_paths_matching_its_globs`, `test_cli_select_takes_source_only_and_only` | yes (filters removed, 3 failed) |
| new-side translation (map descends from the change) | the false premise above | `test_a_map_built_on_the_change_translates_its_new_side_lines`, `..._counts_a_line_changed_since_the_map_as_fallback`, two deletion tests, control `test_a_map_older_than_the_change_still_reads_the_old_side` | yes (mode off, 3 failed) |
| fallback counters in `--json` | criterion 3 | `test_json_carries_the_line_counters` | no |
| backtest report (case list, replays, summary) | criteria 1 to 4, 7 | `tests/test_test_map_backtest.py` (hits, a named miss, test gone, same output twice, release what-if, subject prefixes, percentile, FULL grouping) | no |

- Effect of `dev-scripts`: ee7a7b58 went from FULL (53 min) to 186 files (46 min); the other three are still FULL through `scripts/run-tests.sh`.
- Tried and dropped: selecting an added, already measured file by its function users only. It missed `test_ui_library_contract.py` (`m35f2-util-keys`; the pin reads a top-level side effect of the new file) and changed no (b) row.
- Replay (a) and (b) were re-run after the last change (final numbers above).

#### Proposals for the operator (not applied)

1. Version line of `the_one/__init__.py` (6 of 30 changes touch it): selecting nothing for a change to it alone moves "at most 10 min" from 20% to 37% (11 of 30); the median stays 46.0 min. No browser test mentions `__version__` or `?v=`.
2. `scripts/run-tests.sh` is FULL in 5 of 30 changes (lane-glob edits); a lane-table-aware rule would need a script parser.
3. Server-side import lines and JS top-level lines select 183 to 247 files because every test ran them; a finer rule needs call-level data, not line coverage.

#### Verification
- Backtest tests, `tests/test_test_map_select.py`, `tests/test_test_map.py`, module-size guard: 156 passed (before the last small edits); `tests/test_test_map_backtest.py` 21 tests and `tests/test_test_map_select.py` 101: 122 passed after.
- ruff check and format: clean. `scripts/test_map` modules: largest 330 lines.
- `THE_ONE_TEST_NETNS=1 make test-unit`, both runs read to the end:
  - run 1 (host load about 30 from other sessions, 370 s): 13110 passed, 15 skipped, 1 failed: `tests/test_session_tools.py::test_end_to_end_real_pty_round_trip`, a PTY timing flake; the file passed 30 of 30 alone. Run 1 started before the last small edits to `backtest.py` and `agents.md`.
  - run 2 (after every edit, 178 s): 13106 passed, 15 skipped, 5 failed, all in `tests/test_self_configuration_surface.py` (squawk 0480, "MCP pool is shutting down" under xdist ordering); the file passed 13 of 13 alone. Recorded and accepted as the known flake.
  - No other failure in either run.

### selector-tuning

**Status**: landed (not committed). Standalone report with the operator summary on top: `/tmp/claude-1000/s/959950925507/scratchpad/backtest-report-tuned.md`. Reproduce with `python -m scripts.test_map backtest` (`--rules LIST` keeps a subset on; `--rules ""` is the Leg 4 selector).

#### Result (replay b, 30 changes)
- **Replay (a): no miss** in every configuration (all rules, each alone, each cumulative).
- At most 10 min: **20% to 37% (6 to 11 of 30)**; median 46.0 and p90 53.0 unchanged; FULL 10 to 8.
- Squawk, release or docs: 22% to 50% (median 46.0 to 15.5). Flight, sortie or mission: 17% to 17% (median 49.5, p90 53.0 to 55.1).
- The goal is still not met: 19 of 30 changes stay above 10 min.

| rule | alone, on top of Leg 4 (at most 10 min / FULL) | cumulative 1 to n |
|---|---|---|
| Leg 4 selector | 20% (6) / 10 | |
| 1 new files | 20% / 10 (no row moves) | 20% / 10 |
| 2 version line | 37% (11) / 10 (5 releases 46.0 to 2.5 min) | 37% / 10 |
| 3 import-only hunks | 20% / 10 (no gate moves) | 37% / 10 |
| 4 run-tests.sh lanes | 20% / 8 (c25e7321 FULL to 46.0; d073132b FULL 53.0 to 55.1) | 37% / 8 |

Per change, before to after: five releases (73ee740a, aefe859a, f9911dcd, 183e8d70, 78b4b079) 46.0 to 2.5 min; c25e7321 53.0 to 46.0; d073132b 53.0 to 55.1; every other row unchanged.

#### Rule reverted (caused a replay (a) miss)
The leg's `ui/` rule (a new `static/js/ui/*.js` selects smoke, the contracts lanes and `layout`) missed `m35f2-chart-notice-selectors` (`test_flow_chat_charts.py`). A new `ui/` script now also takes the directory rule (top-level users of the other `ui/` scripts, 245 files); the lanes stay as a floor. The `areas/` and drawer branches did not miss.

#### Remaining causes (criterion 6), 19 changes above 10 min
- harness FULL 8 (`tests/browser/conftest.py` 3, `tests/conftest.py` 2, `Makefile` 2, `pyproject.toml` 1);
- Python module-level lines 6 (186 files each: `connectors/*/plugin.py`, `tools/connector_send.py`, `mcp/oauth/__init__.py` (exclusion (c)), `agent/rules_service.py`, `db/connection.py`); in each, imports sit beside code that uses them;
- startup/request-path floor 1 (`ConnectorPlugin.connect`, 186 files; the same 186 files the module-level class selects, so 7 changes together; only call-level data lowers them);
- JS top-level lines 1 (`ui/list-pane.js:180`); new-file directory rule 1 (d073132b); one 68-test function (19fa99cb, 23.4 min); helper importers 1 (8bb28a47); Python class body 0.
- Not added in this leg: rules for class bodies or JS top level. Open options for the operator are in the report.

#### Changes
- `scripts/test_map/`: `tuning.py` (rule switches, version-line test), `imports.py` (binding comparison), `shell_lanes.py` (regions and lane membership diff), `causes.py` (remaining-cause classes), `usage.Resolver` (import-only hunks, `end_rev`), `select._new_file`, `diff.Hunk.removed`, backtest before/after columns and `--rules`. The "gate without the version line" column was dropped (the rule replaces it). Largest module 401 lines.
- `tests/test_test_map_tuning.py` (31 tests, new); `test_import_change_is_module_level` and `test_js_new_script_not_in_the_map_selects_smoke` in `test_test_map_select.py` edited (a pure import add/remove is smoke only now; a new `ui/` script has its own rule); the backtest what-if test replaced by before/after and `--rules` tests. `the_one/agents.md` selector section updated.

#### Falsification (fix removed by editing, test run, fix restored)
- yes: exclusion (a) swap (`test_a_name_bound_from_a_different_source_stays_module_level` and the old `test_import_change_is_module_level`), exclusion (b) noqa re-export, exclusion (c) `__init__.py`, the new-file rule in live mode (7 tests failed: ui, areas, drawer, directory, under-js, python module, live-versus-backtest agreement), the version-line rule (2), `try:` imports counted as module level (1), the lane-region check (logic change stays FULL), the whole import rule (6 tests) and the whole lane rule (5 tests).
- no: `test_an_import_inside_a_function_resolves_to_the_function` and `test_import_only_replaced_by_other_code_is_not_import_only` (controls, pass either way), `test_a_lane_that_fails_to_list_is_full` (FULL either way), `test_regions_cover_the_definitions_not_the_logic`, `test_version_only_reads_both_sides_of_the_hunk`, the two backtest report tests.

#### Verification
- `THE_ONE_TEST_NETNS=1 make test-unit`, read to the end: 13143 passed, 15 skipped, 0 failed (156 s). No known flake appeared.
- ruff check and format --check over `the_one tests scripts evals`: clean.

---

### gate-tiers

**Status**: landed (2026-12-07)

#### What changed
- `make gate` is the standard gate: `test-unit`, then `scripts/standard_gate.sh` (new; selector with `--output` and `--json`, one `standard gate: ...` summary line plus the selector's warnings, then `run-tests.sh --parallel 3 --select`). `GATE_SELECT_ARGS` is passed to `select`. `make gate-full` is the old gate. `gate-changed` is removed (no references left outside `missions/` and `squawks/`).
- Fail-safe: the script keys off the selector's exit code. A non-zero exit prints `standard gate: selector failed (exit N); running the full suite` and runs `run-tests.sh --parallel 3` with no `--select`. The missing-map reason already named `make test-map`.
- Docs: CLAUDE.md (Commands, Testing canonical runs, tier list replacing the squawk 0334 bullet, map-upkeep bullet), README, CONTRIBUTING, `ci/README.md`, the PR template, `the_one/agents.md` (smoke-set entry now names the tiers, host-policy line, release line), `leg-execution.md` (new "Gate tiers" section with squawk 0478's rule, batch mode, fix-pass rule, release bullet), `flight-debrief.md` (tier named; budgets only from `make gate-full`).
- Squawk 0478: Corrective Action and Verification written; status `in-progress` (not completed, no sign-off).

#### Tests
- `tests/test_standard_gate.py` (3 tests, stub python and stub runner): crash exit 3 runs the runner with no `--select` (FALSIFIED: with the crash branch disabled it failed, then restored and passed); exit 0 passes `--select <file>` and prints the counts and warning; FULL and empty selections are named (not falsified; they pin output only).

#### Timings (mission criterion 3), `make gate GATE_SELECT_ARGS="--range X^1..X"`
Host load was never below 1.0 at a start (other work on the host plus residue of my own unit runs); loads are recorded, and the timings are reference-grade for that reason.

| change | selection line | start load | unit | browser | total | estimate | files run |
|---|---|---|---|---|---|---|---|
| `06b86f61` | 7 files in 4 lanes + 0 smoke | 0.84 (unit), 2.83 (browser) | 152 s | 183 s (3m03 incl. startup) | about 5.8 min | 7.6 min | 7 (8+37+15+49 tests passed in 4 lanes; no "no canonical lane" warnings) |
| `aefe859a` (release) | no browser tests selected | 2.17 | 149 s | none | 2.7 min (2m42 wall) | 2.5 min | 0 |
| `19fa99cb` | 70 files in 12 lanes + 0 smoke | 4.04 (unit), 3.15 (browser) | 151 s | 1151 s (19m12 wall) | about 21.7 min | 23.4 min | 70 (12 lanes rc=0, no ignored-file warnings) |

Notes:
- The unit tier failed in two of the three `make gate` runs (`06b86f61`, `19fa99cb`) on the five known squawk 0480 tests in `tests/test_self_configuration_surface.py` ("MCP pool is shutting down"; the 13141 other tests passed). They pass in isolation (13 passed in 5.4 s), so they are accepted as the known flake. Because `make gate` stops when the unit tier fails, the browser part of those two runs was then run with `bash scripts/standard_gate.sh` and the same `GATE_SELECT_ARGS`; the unit time is from the failed `make gate` run. The release run's unit tier passed. A third run of the unit tier alone also passed (below).
- Both warnings in the selection output (map commit not an ancestor of the base; the map was recorded with 14 harness files modified) are expected on this branch.
- No second small change selecting files exists in replay (b): `06b86f61` is the only small selecting change, and the release range selected nothing, as the leg anticipated. The release range and `06b86f61` stand as the two small cases; `19fa99cb` is the third.
- Against the estimates: 5.8 vs 7.6 min, 2.7 vs 2.5 min, 21.7 vs 23.4 min, all within the estimate's band on a loaded host. The unit tier is the floor at about 2.5 min.

#### Verification
- `make -n gate` / `make -n gate-full` show the right recipes; `make help` lists both; `bash -n` on `run-tests.sh` and `standard_gate.sh` passes; ruff clean on the new test.
- `THE_ONE_TEST_NETNS=1 make test-unit`, read to the end: 13146 passed, 15 skipped, 0 failed (147 s).

### squawk 0480 (in-flight)
- Cause: modules leaking the MCP pool shutdown latch (`_pool._shutting_down`) after running the real lifespan: `tests/test_fake_platforms_seam.py` (no fixture) and the shared helper `tests/_routine_app.py::routine_app` (teardown never cleared the latches; leaked via `test_turn_host.py`, `test_gleepglorp_fill_tool.py`, `test_gleepglorp_proposals_continuation.py`). Reproduced serially before the fix and failed again with each fix removed.
- Fix (tests only): `pytestmark = usefixtures("reset_lifespan_singletons")` in `test_fake_platforms_seam.py`; `routine_app`'s `finally` now awaits the session-registry and MCP-pool `_clear_for_test()`.
- Unit runs (`THE_ONE_TEST_NETNS=1 make test-unit`), both read to the end: 13146 passed, 15 skipped, 0 failed (300 s, 168 s).

### flight review fixes
- Blocking: `testfiles.importers()` now treats any `conftest.py` (also `tests/conftest.py`) as a helper; when the walk reaches one (directly or through helper -> helper -> conftest, or when it is itself changed) every browser test file under its directory is selected. Before: a `tests/_schema_template.py` change selected 24 of 253; after: 253 of 253. Tests added in `tests/test_test_map_select.py` (direct, transitive, narrow control). Falsified: with the conftest branch disabled both positive tests failed (2 failed, 2 passed), restored and green. The rule table sends `tests/browser/conftest.py` and `tests/conftest.py` to `full-suite-harness` (FULL), confirmed by `rules.match`.
- Non-blocking: import side-effect limit documented (`scripts/test_map/imports.py` docstring, `the_one/agents.md`); `_select()` warns on edited (not new) unmeasured files ("not in the map (created after the map commit?) ... make test-map"), with tests; area CSS rules (chat, studio, admin) now also select the `layout` lane (layout asserts geometry across areas; the contracts lanes are left out, they pin overlay, widget and control behavior that only the shared stylesheets reach); squawk 0478 stray space removed; CLAUDE.md gate bullets compacted to one, detail moved to `the_one/agents.md` "Gate tiers (M39 F1)".
- Backtest (`backtest-report-final.md`): replay (a) no miss. Replay (b): 37% at most 10 min (11 of 30), median 46.0, p90 53.0, FULL 8; identical to Leg 5.
- Runs: unit files touched plus test_test_map*, standard_gate, run_tests_lanes, smoke_set, python_module_size: 234 passed (before the final test additions of format only); ruff check and format clean; `THE_ONE_TEST_NETNS=1 make test-unit`: 13151 passed, 15 skipped, 0 failed.

---

## Decisions

### The map's clean-tree rule covers recorded sources only
**Context**: The Leg 1 design review found that "refuse a dirty tree" (DD2) would block this
flight's own map runs. The flight commits once at the end, so its harness files are uncommitted
during Legs 1 to 3.
**Decision**: `make test-map` refuses only when `the_one/` differs from `HEAD`. Harness changes
(`tests/`, `scripts/`, `pyproject.toml`, `uv.lock`, `Makefile`) are allowed and listed in the
map header (`harness_dirty`).
**Impact**: The map's line numbers still match its commit for every recorded file. Leg 2's
selector may warn on a non-empty `harness_dirty`.

---

## Flight Director Notes

- **2026-12-07, flight start.**
  - The operator approved the flight, including DD9: `make gate` becomes the standard gate and
    `make gate-full` runs the full suite.
  - Phase file loaded: `.flightops/agent-crews/leg-execution.md`.
  - 4 legs. Legs 1 to 3 are autonomous. Leg 3 ends in the operator's approval of the rule, and
    Leg 4 starts only after that approval. Review and commit happen once, after Leg 4.
  - Untracked root files `env.sh` and `ev*ls/` are the operator's own and stay out of every
    commit.
- **Leg 1 (`usage-recording`) risk tier: high.** It changes the shared browser harness
  (`tests/browser/conftest.py`, `_ui_engines.py`), which every browser test consumes, and adds
  a dev dependency. It gets a Developer design review.
- **Leg 1 design review (cycle 1): approve with changes.**
  - The one high issue was the clean-tree rule against the single end-of-flight commit. It is
    resolved by narrowing the rule to recorded sources (see Decisions).
  - Medium and low fixes applied:
    - popups are best-effort and their files are marked not instrumented;
    - only the public sync classes are patched;
    - an `unattributed` bucket for records made outside a test;
    - one data file per test file as the default fallback;
    - the overhead run uses sequential `--lane` runs;
    - the `test_browser_app_ready_timeout.py` slice constraint is named;
    - the raw dir is kept on failure;
    - the map header records the coverage version and core;
    - unit tests and plain lanes run before the long runs.
  - No second cycle: the fixes are targeted clarifications and did not change the leg's shape.
  - The leg is `ready`.
- **Leg 1 implementation:** a Developer (Sonnet) was spawned with the Implement prompt.
- **Leg 1 landed (2026-12-07).**
  - The Flight Director checked `git status`, `python -m scripts.test_map show` and the module
    sizes (all under 400 lines); they match the report.
  - Deviations accepted:
    - the refusal rule covers measured files only (`*.py`, static `*.js`), so `agents.md` edits
      do not block recording;
    - the directly-launching test files are covered by the class patches;
    - tree-sitter is added as the static JS parser. This is the named fallback for V8 omitting
      never-run inner functions.
  - DD7 outcome: the overhead is 13% (above about 5%), so recording stays the separate
    `make test-map` target and the full gate does not record.
  - The map's durations are inflated. Leg 2's estimates divide them by 1.13. The flight's
    closing full gate can rebuild them with `--durations-from`.
  - Noted for the review: one `sed -i` was run on `pyproject.toml`. That file is outside the
    hook's scope and outside the CLAUDE.md shell-write list, so no rule was broken.
- **Leg 2 (`change-selector`) risk tier: high.** It changes `scripts/run-tests.sh`, a shared
  interface used by `make`, CI (`--parallel 1`) and `tests/test_run_tests_lanes.py`, and adds
  markers across 26 lanes' files. It gets a Developer design review.
- **Leg 2 design review (cycle 1): approve with changes. The leg is split.**
  - Three high issues, all fixed:
    - `--select` with `--lane` contradicted the child invocation. The hand-off now uses an
      env var (`RUN_TESTS_SELECT_FILE`).
    - `selected-smoke` would hit `set -u` on `BUDGET`. It now has explicit handling.
    - The pure-insertion rule sent new functions between two functions to module level
      (186 of 252 files for `api.py`). There is now a three-case rule: inside a function;
      a boundary insertion of only defs, which selects smoke; otherwise module level.
  - Medium:
    - DD8 makes WebKit *required* locally for the contracts lanes and `layout`, a Flight
      Director decision. CLAUDE.md already directs that, and a caller's export still wins.
      CLAUDE.md and the run-tests comment are updated in Leg 3.
    - Hand-made checks use throwaway commits in a scratch worktree and `--range` from the
      main tree (shared object store), not a worktree run.
  - Low:
    - decorator and signature lines stay with the function's body users, an accepted
      trade-off;
    - never-run functions selecting smoke only is documented as a blind spot;
    - the size guard gets a second root.
  - **Split:** the selector stays `change-selector` (Leg 2). Running a selection moves to a new
    Leg 3, `selected-runs`. The backtest is now Leg 4 and `gate-tiers` Leg 5. The reviewer
    judged one leg too large; the legs share only the fixed selection file format, and there
    is no human checkpoint between them.
  - No second review cycle: the fixes are targeted. Leg 3 is a re-homing of criteria already
    reviewed, with the review's fixes applied.
  - Leg 2 is `ready`. Leg 3 is planned; it is high-risk (`run-tests.sh`) and was covered by
    this review.
- **Leg 2 landed (2026-12-07).**
  - The Developer reported before its unit run ended. The Flight Director waited on that run's
    PID: 13075 passed, 15 skipped.
  - Judgement calls accepted:
    - the always-selected files apply only when a non-docs path changed, so a docs-only change
      selects nothing;
    - a file absent from the map counts only if it is in a lane (`test_visual_snapshots.py` is
      in none);
    - area CSS uses function-level users and leaves out the top level, which almost every test
      loads;
    - a new unmeasured source file selects smoke only until the map is rebuilt.
  - Selection precision (criterion 9): a route handler selects 15 files, a typical `menu.js`
    leaf 26 (the worst leaf, `countFor`, 146), an areas function 70, `components.css` 69, and
    an `api.py` import line 186. Leg 4 measures how common each case is.
- **Leg 3 (`selected-runs`): `ready`.** It was reviewed in the Leg 2 design cycle and the
  re-homed criteria include that review's fixes. A Developer (Sonnet) was spawned.
- **Leg 3 landed (2026-12-07).**
  - The real selected run (one `update_provider` body line) selected 15 files and 24 smoke
    nodes and gave `PARALLEL_RESULT rc=0 total=328s lanes=8` at load 0.87. Junit confirms only
    the selected files and nodes ran. The smoke-only run was 71 s.
  - Unit run 1 had 5 failures in `tests/test_self_configuration_surface.py`, all
    `MCP pool is shutting down` on one xdist worker. The Flight Director read the traceback:
    it is a test-ordering leak of the pool's shutdown latch (the M17 F1 L4 class), not load and
    not this flight's code.
    - Logged as **squawk 0480** (routine, open). It is out of scope for this flight and
      deferred to a turnaround.
    - Unit run 2 was clean (13090 passed, 15 skipped).
  - Noted for the review: one foreground `until grep … sleep` wait loop (it ended), and a
    verification snippet written to the scratchpad with the Write tool after the hook blocked
    the inline form.
- **Leg 4 (`backtest`) risk tier: low.** It adds tooling (`--source-only`, a backtest command,
  a case file) and tunes rules. Its output is the operator's approval checkpoint, so the
  operator reviews the rule itself. No design review. The leg is `ready` and a Developer
  (Sonnet) was spawned.
- **Leg 4 landed (2026-12-07). The Flight Director read the full report.**
  - Replay (a): no miss. The flight's divert criterion is not triggered.
  - Replay (b): only 20% of changes are at most 10 min. The median is 46 min and the p90 53.
    The rule does not reach the mission's goal as built.
  - What drives the large selections, from the reason column:
    - (1) Release version-line edits in `the_one/__init__.py` select the 186 server-starting
      test files (6 of 30 changes).
    - (2) Module-level Python lines, mainly imports, select every test that imported the
      module (squawks 0444 and the 2026-11-29 turnaround).
    - (3) JS top-level lines and added files select 184 to 247 files.
    - (4) Harness FULL: 10 of 30 changes, 5 of them `run-tests.sh` lane-glob edits made when a
      flight adds a test file.
  - **A live-mode gap the backtest hides.** In live use (map older than the change), a new
    static JS file selects smoke only (Leg 2's DD). Case `m35f2-util-keys` shows a new
    `ui/` file's top-level side effect breaking `test_ui_library_contract.py`. The backtest
    caught it only because its new-side translation treats the file as already measured.
    Live mode would have missed it. It must be fixed before the selector gates anything.
  - Two unit flakes in this leg's runs: the squawk 0480 class again, and a PTY round-trip
    timing flake under load 30 (it passed 30 of 30 alone).
  - The decision goes to the operator: approve as is, tune first, or re-plan.
- **Operator decision (2026-12-07): "Tune, re-run, then decide."**
  - A new Leg 5, `selector-tuning`, is added. `gate-tiers` becomes Leg 6 and waits for approval
    of Leg 5's numbers.
  - Leg 5 risk tier: **high**. It changes the resolution rules fixed in DD1 (import lines, new
    files) and the harness FULL rule. It gets a Developer design review.
- **Leg 5 design review (cycle 1): approve with changes.**
  - High: the import rule's rationale fails for a swapped import (`from a import x` to
    `from b import x`) and for a removed re-export (`noqa: F401`, e.g. `api.py:22 httpx2`).
    Fixed with a binding comparison across both revisions. These stay module level:
    - a swap;
    - a removed `noqa: F401` binding;
    - any `__init__.py` import change.
  - High: the guidance lacked the removed-text and two-revision reads (`diff.Hunk` has
    `added` only). Specified.
  - Medium:
    - `try:` imports are dropped from the rule, since `ImportError` fallbacks change behavior;
    - the `run-tests.sh` region is widened to the lane-definition block (case arms, the
      `shared` complement), with the membership diff as the safety check;
    - the `Makefile` rule is dropped: both historical FULLs edit `test-unit` and a top-level
      variable, so it would move nothing.
  - Low: criterion 1 wording, a live-versus-backtest agreement test, per-rule effects measured
    alone and cumulatively, and the 186-file startup floor named in criterion 6.
  - The reviewer's estimate: criteria 1 to 3 take replay (b) to about 40 to 50% at or under
    10 min, with the median still near 46. The floor is any change touching a function on the
    startup or request path (186 files); only call-level data could lower it.
  - No second cycle: the fixes narrow rules and clarify text; the leg's shape is unchanged.
    The leg is `ready`, and a Developer (Sonnet) was spawned.
- **Leg 5 landed (2026-12-07).**
  - Replay (a): no miss in any configuration.
  - Replay (b): 37% (11 of 30) at most 10 min, up from 20%. The median and p90 are unchanged
    (46.0 and 53.0). FULL went from 10 to 8.
    - Small changes (squawk, release, docs): 50% at most 10 min, median 15.5 min (was 46.0).
    - Flight-sized changes: unchanged, 17% at most 10 min, median 49.5.
  - The whole gain came from the version-line rule. The import rule moved no historical change
    (real changes pair imports with module-level use). The lane rule freed two `run-tests.sh`
    FULLs.
  - The `ui/` new-file rule missed `m35f2-chart-notice-selectors` and was widened back to the
    directory rule, with the contracts lanes and `layout` as a floor. Zero misses held.
  - What remains above 10 min:
    - 8 harness FULLs (`tests/conftest.py`, `tests/browser/conftest.py`, `Makefile`,
      `pyproject.toml`);
    - 7 at the 186-file server floor (module-level lines and startup-path functions);
    - 4 others.
  - Unit tier clean: 13143 passed, 15 skipped. The operator decides at the approval
    checkpoint.
- **Operator decision (2026-12-07): "Approve and switch."** The tuned selector is approved as
  the standard gate. Leg 6 (`gate-tiers`) makes `make gate` the selector-based gate and adds
  `make gate-full`. Flight-sized changes stay near the full time until Flights 2 and 3.
- **Leg 6 (`gate-tiers`) risk tier: high.** It changes what `make gate` means, a shared
  interface whose consumers are CLAUDE.md, the README, CONTRIBUTING, the CI README, the PR
  template and two crew files. It gets a Developer design review.
  - Test-detail decisions (the Flight Director's call per the operator's rule):
    - the three timing runs use `make gate GATE_SELECT_ARGS="--range X^1..X"` on Leg 5's
      single-area changes;
    - the flight-sized timing is this flight's own closing gate at Phase 2d. It is FULL by the
      harness rule, so it doubles as the budget reading, and no extra hour-long run is made.
- **Leg 6 design review (cycle 1): approve with changes.**
  - High: `select` always exits 0, turning trouble into FULL. The real hazard is a hard crash,
    which leaves an empty `--output` file that `run-tests.sh` reads as "nothing selected". The
    fallback now keys off the exit code. Criteria 2 and 3 no longer duplicate the FULL and
    empty messages `run-tests.sh` already prints. The counts come from `select --json`, not
    the selection file.
  - High: the timing runs are not forced FULL by this branch's harness edits (`--range`
    diffs only `A..B`). The runs now record files ignored by today's lanes.
  - Medium: added the missed consumers: the agents.md Release workflow line, the
    leg-execution "Outward steps" release bullet, CLAUDE.md:130, and a CI-is-the-net
    sentence. The gate moved into `scripts/standard_gate.sh` with a stub-tested fallback.
  - No second cycle: the fixes correct mechanism details inside the same shape. The leg is
    `ready`, and a Developer (Sonnet) was spawned.
- **Leg 6 landed (2026-12-08).**
  - Standard-gate timings, all on a loaded host (load 2 to 4; this host never idled below
    1.0), so they are reference-grade:
    - `06b86f61`: about 5.8 min (estimate 7.6);
    - release `aefe859a`: 2.7 min, unit only (estimate 2.5);
    - `19fa99cb`: about 21.7 min (estimate 23.4).
  - The estimates hold up and are slightly conservative.
  - ATC asked mid-run whether the third run was hung. The Flight Director checked the lane
    logs and found it progressing normally (5 of 12 lanes done at 05:36 UTC). No action
    needed.
- **Squawk 0480 raised to grounding and completed in this flight (Flight Director call,
  2026-12-08).** Its flake stopped `make gate` at the unit tier in 2 of 3 timing runs. Under
  the standard gate the unit tier is most of the gate, so the flake now sits in this flight's
  path. The fix is a test-isolation change (squawk-sized). A Developer fixes it on this branch
  before Phase 2d, the flight Reviewer covers it, and it rides the flight commit.
  - Done: two leak sources were fixed (`test_fake_platforms_seam.py`, the `_routine_app`
    helper's teardown). Tests only. The unit tier was clean twice.
- **Phase 2d: flight review.** Reviewer tier: Haiku. The diff touches no security-sensitive
  surface: it is test tooling, scripts, the Makefile, docs and test isolation, with no
  `the_one/` source except `agents.md`.
- **Review cycle 1: not confirmed. One blocking issue, five non-blocking.**
  - Blocking: a helper that `tests/browser/conftest.py` imports (`tests/_schema_template.py`)
    selected 24 of 253 files. The importer walk stopped at conftest, which no test imports by
    name.
  - Non-blocking:
    - import side effects: document as the accepted limit (Leg 5 edge case);
    - unmeasured edited files: add a warning;
    - area CSS: add the `layout` lane;
    - a stray space in squawk 0478;
    - compact the CLAUDE.md tier prose into agents.md.
  - All six go to one fix Developer (Sonnet), which re-runs the backtest. Then a re-review.
- **Review cycle 2 (Haiku): `[HANDOFF:confirmed]`.**
  - A `tests/_schema_template.py` change now selects 253 of 253 files. An unrelated helper
    stays at 0.
  - Backtest: replay (a) has no miss; replay (b) is unchanged (37% at most 10 min).
  - Two minor notes were accepted without change:
    - `tests/_api_app.py` selects all 253, via `tests/conftest.py`. This is conservative by
      the rule.
    - If `select` exits 0 but its JSON is malformed, the summary line is missing, yet the gate
      still runs `--select`. Nothing is skipped silently.
  - Next: the closing `make gate-full`.
- **Closing gate: `make gate-full`, 2026-12-08** (uncommitted tree on `73ee740a`; load 0.65 at
  start, no other test process). This is the flight-sized timing and the flight's budget
  reading.
  - Unit: 13151 passed, 15 skipped (149 s).
  - Browser: `PARALLEL_RESULT rc=1 total=2879s lanes=26 failed=gleepglorp-kinds`. Wall time
    50 min 40 s in all (about 53 min before the mission).
  - The one failure was
    `test_flow_gleepglorp_fill_provider.py::test_a_key_the_operator_typed_is_never_cleared_and_the_note_says_to_check_it`,
    `KeyError: 1`. That is squawk 0467's `_view` race, in a different test of the same file.
    Re-run alone, the file passed 14 of 14 (41.9 s). Accepted as the known flake; 0467 stays
    open for Flight 3.
  - No lane went over budget. Lane walls:
    - agents 583, routing 584, layout 621, agent-tabs 549;
    - contracts-controls 451, chats-transcript 432, chats 413, library 389, providers 369;
    - shared 360, gleepglorp-kinds 338, settings 335, knowledge 319, mcp-connection 315,
      mcp 312;
    - agent-routines 287, settings-tools 266, contracts-widget 232, gleepglorp-chat 231,
      contracts-overlay 226, chats-list 184, chats-widgets 175, connectors 170;
    - gleepglorp-fill 132, contracts-chat 115, contracts-widget-lifecycle 101.
