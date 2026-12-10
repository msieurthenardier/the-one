# Flight Log: Picking and running the hundred

**Flight**: [Picking and running the hundred](flight.md)

## Summary
Planning (2026-12-09), on branch `flight/03-picking-and-running-the-hundred` from main
`8d2555d2`.

### Flight Director Notes
- **Planning started at ATC's prompt** after PR #427 (Flight 2) merged. Main already had Flight
  2 ticked in the mission and squawks 0490-0492 logged.
- **Inputs:**
  - Sortie 25's DD1 and DD6-DD13;
  - Flight 1's debrief (replay breadth, classifier version, a missing run record is not a
    pass);
  - Flight 2's debrief:
    - select on files or a union;
    - a rule for the about 35% of tests with no per-test record;
    - a non-CLI API;
    - squawk 0491.
- **Measured at planning:**
  - **Real catches:** 10 `catch` resolutions, all from one fixing commit (`0163769d`, 44 files)
    and one failure commit (`3aa9ea94`, dirty), in 5 chats files.
  - **Other resolutions:** 1,143 authoring, 274 unknown, 2 change, 1 infra (backfill); the live
    store adds 12 flakes.
  - **Durations:** 5,474 items, mean 1.16 s, median 0.45 s.
  - **No full-suite pin:** no test pins that `gate-full` or `gate-release` run the whole suite.
- **Operator answers (planning, 2026-12-09):**
  - the 10 real catches carry the 2/3 bar, with their breadth printed; the backtest is
    reported alongside;
  - pick order: floors, code, query, then score on FULL only; no query skips the query step
    with a warning;
  - a query picks top files, then their best functions;
  - the Developer writes the query per leg and fix pass through `make gate QUERY`, and the
    Reviewer checks it.
- **FD calls (planning):**
  - squawk 0491 (the selector rule) is bundled into Leg 1, as a shared surface every leg
    changes; squawks 0490 and 0492 stay open (different surfaces);
  - three legs, as in Sortie 25, with the runner and the replay in Leg 2 so the checkpoint has a
    real time and a real replay;
  - a query alone never makes a docs-only gate run browser tests.
- **Design review cycle 1 (Architect, Opus): approve with changes**, 5 high, 9 medium. All
  incorporated; the list is in flight.md's Design Review. Three answers came from the operator:
  - weak code-match picks are ordered by the query;
  - harness changes are capped, with a printed `gate-full` instruction;
  - a local ref and a case snapshot keep the replay's commit (its reflog entry expires about
    2026-12-20).
  - **FD calls:**
    - the resolver runs on FULL over measured files;
    - freshness takes precedence, with an explicit base;
    - added files give no per-test hit (the leaky rule is a sensitivity row);
    - the replay is source-only;
    - the cap stage lives in `scripts/test_history/cap.py`, imported lazily;
    - `standard_gate.sh` goes in HARNESS;
    - Leg 1 is split, so there are four legs.
  - The changes are substantive, so cycle 2 follows.
- **Design review cycle 2 (Architect, Opus): approve with changes**, 1 high, 7 medium. Its
  probes found that on a broad change the measured hits alone overflow the cap (about 680
  fresh functions on the replay range; the targets rank 63-434 by hits).
  - **Operator:** build both step-2 orders (`hits` and `query`) and choose at the checkpoint
    from each target's rank.
  - Everything else was incorporated, as flight.md's Design Review lists. The runner mode and
    the run record moved to Leg 2, which leaves Leg 3 as the query and the replay.
  - The review closes at two cycles. The spec goes to the operator for approval.
- **Approved** (ATC, for the operator, 2026-12-10): the spec is `ready` and cleared to fly.

#### Execution (agentic-workflow, plugin 1.2.6)
- Planning committed as `802ffda6`; flight `in-flight`. Crew file
  `.flightops/agent-crews/leg-execution.md` loaded (Developer Sonnet; Reviewer Haiku unless a
  security-sensitive surface).
- **The replay commit, protected first** (2026-12-10): `0163769d` still resolved, so the FD
  created the operator-approved local ref `refs/the-one-test-history/catch-0163769d` →
  `0163769ddcf2…` with `git update-ref` (a ref, not source). Leg 1's `ensure_refs` treats it as
  done. The snapshot is Leg 1's.
- **Leg 1 `api-and-resolver`: tiered high.** It refactors shared interfaces with existing
  consumers (`freshness.annotate` out of `catalog_cli`, `search.prepare`, `Selection` and its
  JSON shape) and touches the selector's rules. A Developer design review runs before
  implementation.
- **Leg 1 design review (Developer, Sonnet): approve with changes**, 3 high, 4 medium, 4 low.
  - High: B1's byte comparison needs a warmed baseline (a first run syncs and builds caches),
    with only the catalog cost line normalised; C1's adapter shape (line pairs, index users,
    keep empty JS spans, no boundary splitting); B3's hidden consumer, a
    `search.catalog_cli` monkeypatch in the search tests.
  - FD calls on its questions:
    - B1 uses a warmed baseline;
    - the `cases --snapshot` sync may create the real dir's ordinary `catalog/` cache;
    - a FULL selection always has `floor_trigger` False (the cap stage runs floors on FULL
      anyway);
    - `Hits` needs no per-item shared flag (freshness already marks all-shared functions).
  - All incorporated as the reviewer recommended. No second cycle: the edits apply its own
    fixes and add no new design. Leg 1 is `ready`.
- **Leg 1 landed** (Developer report checked): the snapshot loads with 10 cases and 2 fix
  events; the working tree holds only the leg's files; the leg's FULL gate passed.
- **Leg 2 `cap-stage-and-floor`: tiered high.** It changes the runner's
  selection handling, the run record's schema (`RUN_FIELDS`), the browser conftest's
  collection hook and the selector's CLI. A Developer design review runs first.
  - FD call: the floor guard goes into `tests/test_smoke_set.py` beside the smoke checks, so
    Leg 4 can rename that file into the floor guard (DD9), rather than a new file Leg 4 would
    have to merge.
  - FD call: the floor-mark AST reader lives in `scripts/test_map/testfiles.py`, so the
    fallback imports nothing from `scripts.test_history` (DD2, DD12).
- **Leg 2 design review (Developer, Sonnet): approve with changes**, 2 high, 5 medium.
  - High: the run record's `query` and `items` stopped at `run.json` (the store's run record
    is built in `record()`); `report.build` with git history also runs `first_def_times`, too
    costly per gate.
  - FD calls on its questions:
    - "first item under each engine" is the sorted-first item;
    - `until` filters records before `episodes()` (no resolution leak);
    - a lean scores-and-churn path is in this leg's scope;
    - a capped file without `# engines:` exits 2;
    - the allow-list test is the store writer test, which gains a `run` case.
  - All incorporated, as the reviewer recommended. No second cycle: no new design. Leg 2 is
    `ready`.
- **Leg 2 landed** (Developer report checked):
  - the floor proposal is 22 functions, 30 items under both engines;
  - the warm cap stage takes 2.6 s;
  - the FULL gate passed under both engines.
  - Another session's unit run was on the host during that gate; the gate passed regardless.
- **Leg 3 `query-and-replay`: tiered high.** The replay is the mission's key measurement, and
  DD14's leak traps (cutoff, base, added files, floor) are easy to get subtly wrong. A Developer
  design review runs first.
  - **FD reading of DD14's "no run record" rule.** It came from Flight 1's debrief ("a missing
    run record (a timed-out lane) is not a pass"). Read literally, it would void all 10 cases:
    they are `backfill` failures and no backfill run record exists. So the leg reads it as
    "missing evidence is never scored as caught": a missing target, an uncomputable change or
    a replay error is a miss, never a pass and never dropped.
    - This touches the bar's frozen rules, so `floor.md` puts the reading to the operator at
      the checkpoint.
  - `strip_title` does not strip `flight/3:` today. DD14's frozen query rule extends it (B3).
- **Leg 3 design review (Developer, Sonnet): approve with changes**, 4 high, 4 medium.
  - High:
    - `Capped` lacked the step-2 diagnostics the replay needs;
    - there was no seam for the leaking-added-files sensitivity;
    - the search session would re-annotate or embed cold;
    - the CLI sample would not reproduce the replay's selection.
  - **A probe already predicts the bar under `hits`:** a no-query replay caught 3 of 10, with
    step 2 filling the cap. `floor.md` must state that this range cannot inform the 3a/3b
    constants.
  - FD calls:
    - `Capped` gains a diagnostics block, fed by the same step-2 helper `rank` uses;
    - `search-check` stays frozen: only the replay strips `flight/N:`;
    - no shared-session seam is needed (about 0.5 s a session).
  - All else incorporated as recommended. No second cycle. Leg 3 is `ready`.
- **Leg 3 landed (Developer, Sonnet). The frozen bar failed under both orders: an Adaptation
  Criterion.**
  - Result: `hits` caught 2 of 10 and `query` caught 0 of 10 (bar 7). The floor was credited
    with 0.
  - Why: step 2 has 2,232 measured-hit candidates and fills the 77 free slots on every replay,
    so 3a and 3b never run. The targets rank 45-542 under `hits` and 113-521 under `query`.
  - Nothing was tuned. The mission criterion "two thirds of the cases" is unmet as built.
  - FD reading: the 10 cases are one flight-sized change (33 source files). On a change that
    broad, any fixed order over thousands of file-level and function-level hits picks from the
    same pool, and the two orders built differ only in which 77 they take.
  - The FD did not change any rule or the bar. The checkpoint (`floor.md`, 8 decisions) goes to
    the operator before Leg 4 is designed.
  - The anomaly (the probe's 3 of 10 against this run's 2 of 10) is explained in `floor.md`
    section 6 and in Anomalies: the store and catalog moved, and the shape is the same.
- **Operator checkpoint (2026-12-10): every `floor.md` recommendation accepted.**
  - The failed bar is accepted. The cap is a ceiling, and `gate-full` before merge is the
    safety net.
  - The mission criterion "two thirds of the cases" is recorded as unmet. A per-file diversity
    rule for step 2 is deferred to a later flight, with its own replay.
  - The floor is kept as proposed, plus both flagged contracts.
  - The rest:
    - markdown sorted-first;
    - `hits` as the step-2 default, with `query` selectable;
    - the query constants kept;
    - step 4 on FULL only;
    - missing evidence counts as a miss.
  - Leg 3 is accepted. Leg 4 (`capped-gate`) is next.
- **Leg 4 `capped-gate` designed. Risk tier: high.**
  - Why high:
    - it changes the gate every crew runs, which is a shared interface;
    - it changes the crash behaviour (the floor instead of the full suite), with test
      inversions;
    - it removes `smoke` across the selector, its outputs and 26 test files;
    - it edits the crew file.
  - Developer design review requested.
  - FD calls:
    - the two contracts join as the `AREAS` entries `chart-corpus` and `api-errors`;
    - the FULL message is the gate's last line, also after a failed run;
    - zero picks skips the runner;
    - DD15 runs only if the host is quiet at H4, and otherwise the FD schedules it, with no
      waiting loops;
    - the unmet replay criterion is noted inline in `flight.md`, and the mission artifact is
      left to the debrief.
- **Leg 4 design review (Developer, Sonnet): approve with changes**, 2 high, 5 medium; all
  incorporated.
  - Its probes confirmed:
    - `$(value QUERY)` with an inline `QUERY="$$GATE_QUERY"` is byte-safe;
    - real `make` must run on a scratch copy of the Makefile with `test-unit` and
      `_ensure-playwright` overridden.
  - FD calls:
    - `Selection.smoke_reasons` stays as an attribute (DD9), and only its output key becomes
      `floor_reasons`;
    - a FULL change that picks zero items fails the gate (exit 1), since a missing floor is not
      a pass;
    - the DD15 readings call `standard_gate.sh` directly on a scratch history copy.
  - No second cycle. Leg 4 is `ready`.
- **Leg 4 landed (Developer, Sonnet). Every leg is now landed.**
  - H4 (DD15) was left open: the host was not quiet, with a 1-minute load of 3.2 after H3.
  - The FD runs DD15 itself, before the flight review, so that no other test run overlaps it.
    - It calls `standard_gate.sh` directly on a scratch history copy, Chromium only, once the
      1-minute load is below 1.0.
    - Readings: the broad range `3aa9ea94..0163769d --source-only`, the small range `55990476`
      (3 files, including one CSS file and one JS file), and FULL (the working tree).
  - **FD probe before the reading: even the small range fills the cap** (floor 26, change 74).
    Any app-code change has enough file-level measured hits to fill 74 slots. In practice the
    "small range" reading is another full-cap reading. This is noted for the debrief: step 2's
    file-level hits dominate every non-trivial change.
- **DD15 readings (FD, 2026-12-10).**
  - **Setup:** `bash scripts/standard_gate.sh` with `THE_ONE_TEST_NETNS=1`,
    `THE_ONE_TEST_HISTORY_DIR` on a scratch copy and `THE_ONE_TEST_ENGINES=chromium`, run
    sequentially.
  - **Broad** (`3aa9ea94..0163769d --source-only`, query "batch A: chat instance factory,
    GleepGlorp drawer and its chat"):
    - it started at a 1-minute load of 0.90 with no other test process: the quiet reading;
    - `capped: 100 item(s) (floor 26, change 74, in-file 0, query 0, score 0)`, Chromium;
    - the children took 80, 78 and 76 s, the gate 84 s, and rc was 0.
    - **Under 300 s.** The runs themselves raised the load to about 7.
  - **Small** (`55990476`, 3 files):
    - it started at a load of 6.8, raised by the broad run itself;
    - `capped: 100 (floor 26, change 74)`, Chromium;
    - the children took 82, 86 and 88 s, the gate 91 s, and rc was 0.
  - **FULL** (the working tree, query "the capped standard gate, the floor and the retired
    smoke set"):
    - it started at a load of 8.9, again raised by the previous runs;
    - `capped: 86 (floor 36, query 40, score 10)` under both engines, and the FULL line was
      printed;
    - the children took 48, 49 and 49 s, the gate 53 s, and rc was 0.
  - **Comparison:**
    - Before this flight, a FULL change ran every lane. This flight's own `make gate-full` (H3,
      both engines, loaded) took 1,967 s of browser time.
    - The capped FULL reading took 53 s.
    - Mission 39's last standard-gate figures for a non-FULL range are left for the debrief to
      quote from its flight logs.
  - The `per-test store is newer than the base: freshness ignored` warning appears on ranges
    whose base predates the store. It is expected (Leg 1's `STORE_NEWER_WARNING`).
- **Flight review next.** Reviewer tier: Haiku. The diff is test tooling, the gate and docs.
  It touches no credential, sandbox or middleware code; floor marks on security tests are
  decorator-only.
- **Flight review (Reviewer, Haiku): `[HANDOFF:confirmed]`, with no blocking issues.**
  - It ran 630 targeted tests (all passed), and ruff is clean.
  - It raised 9 non-blocking findings. The FD sends 1-8 to one Developer fix pass, then a
    Reviewer re-check scoped to the fixes:
    - the fallback branch's gate-full line;
    - `_select_capped`'s rendering inside the try;
    - the replay's hardcoded "of 10";
    - a warning when a group is skipped;
    - the leftover "(smoke)" texts;
    - the shared 500 constant;
    - two redundant tests;
    - style nits.
  - Finding 9 (bookkeeping) the FD fixed directly: the "pending" lines and the FULL reading's
    query.
  - The DD15 broad reading's query describes the historical range on purpose: it is a
    measurement, not a gate on this branch.
- **Fix pass (Developer, Sonnet) and re-check (Reviewer, Haiku): `[HANDOFF:confirmed]`.**
  - Results: 265 targeted tests passed, and ruff is clean.
  - The fix pass's gate: unit 13,809 passed and 16 skipped; capped 86 under both engines, 51 s,
    rc 0; FULL.
  - FD probe of the new skip warning: 0 warnings on the full-cap broad range under Chromium and
    under both engines, so it is not noise on ordinary gates.
  - Accepted: the deleted floor static-import test also covered imports nested in functions.
    The fallback behaviour test still covers it.
  - Not re-run: `make gate-full` (H3) passed before the review fixes, which touch only the gate
    script, the cap and replay tooling, and unit tests. Whether it must be re-run before merge
    is the operator's call.
  - All four legs are `completed`. Squawk 0491 is signed off. One commit and a draft PR follow.
- **Landed (2026-12-10).**
  - Commit `71c07aa8`; draft PR #429.
  - The flight is `landed` and checked off in the mission.
  - `[COMPLETE:flight]`. A debrief is recommended next, on this branch, before the merge.

#### Debrief (flight-debrief, plugin 1.2.6, 2026-12-10)
- **Crew:** an Architect (Sonnet; design review) and a Developer (Sonnet; interview and a fresh
  `make gate-full`). No human interview: the log covers the flight.
- **The merge-clearing `gate-full` (operator: the debrief's run) passed on `16a5714e`.**
  - Unit: 13,809 passed, 16 skipped, 0 failed (181.5 s).
  - Browser: `PARALLEL_RESULT rc=0 total=1988s lanes=26 engines=chromium,webkit failed=-`.
  - No flakes. It ran 12:50-13:27 local and started on a quiet host.
- **Hung waiters (ATC asked, about 70 minutes after the pass).**
  - The gate itself finished on time. Two wait loops (`until ! pgrep -f "make gate-full"`)
    matched their own command lines and never exited.
  - The FD stopped both by PID (957908 and 1253266) and read the result from the log; the
    Developer then reported.
  - Logged as squawk 0493 (renumbered 0501, below).
- **Debrief written:** `flight-debrief.md`. Squawks 0493 (the debrief crew's wait rule) and 0494
  (the nested-import guard) are logged.
- **Squawks renumbered and completed (2026-12-10, after the merge).** Sortie 26's debrief also
  logged squawks 0493-0500 at the same time. To leave its eight in place, this flight's pair
  became 0501 and 0502. Both were completed in the `squawk/turnaround-2026-12-10` batch.
- **Flight `completed`** (an FD bookkeeping call).
- **PR #429** is ready to merge once the operator marks it ready for review. The harness refused
  the FD's `gh pr ready`, so that step is the operator's.

### Leg 1 api-and-resolver
**Status**: landed

#### Changes Made
- A: `cases.ensure_refs` (never moves a ref, reports `exists`/`created`/`conflict`/`unresolved`),
  `write_snapshot`/`load_snapshot` (`replay-cases.json`, version 1, `fix_event` key), `cases
  --snapshot [--force]`; `classify.VERSION = 1`.
- B: `annotate` moved to `freshness` (with `base=`; a non-default base computes in memory and
  writes nothing), `catalog_cli.annotate` is a re-export; `freshness.alias_index` is the one alias
  index helper; status constants, `STORE_NEWER`, `Result.store_newer` (carried through
  `block()`/`cached()`), `FRESHNESS_VERSION` 2. `search` no longer imports `catalog_cli`;
  `prepare(result=)`; `search.Session` (lazy backend, one matrix, `rank(query, candidates)`,
  `rank_files`); `run_search` and `check` go through it.
- C: new `scripts/test_map/per_test_resolve.py` (`store_usage`, `Hits`, `resolve`; a `Resolver`
  subclass records which resolution entries came from `file_level`, so level is per entry).
- D: new `scripts/test_history/code_match.py` (`measured`, `Measured`, `universe_items`).
  `universe` is `{function id: its collected items}` (the items are needed to pick the catalog item
  and its representative), built by `universe_items(catalog)`.
- E: `Selection.floor_trigger` (set after the file loop from `col.smoke`; `set_full` clears it;
  in `render.as_json`); rule `test-history` before `dev-scripts`; `scripts/standard_gate.sh` in
  `HARNESS`.
- Tests: new `tests/test_test_history_cases.py` (9), `tests/test_test_map_per_test_resolve.py`
  (17), `tests/test_test_history_code_match.py` (9); changed freshness (3 new, one key set),
  search (4 new, one monkeypatch), select (`RULE_PATHS`, 9 new cases).

#### A5 output (real history dir; the only sanctioned writes)
```
note: no catalog: bootstrapped from 8d2555d22274
wrote 10 case(s) to <git common dir>/the-one-test-history/replay-cases.json
fixing commits: 1 (0163769dd)
fix events: 2
areas: chats
ref refs/the-one-test-history/catch-0163769d: exists
```
Snapshot reloads as 10 cases, 2 fix events, classifier_version 1; a second run reports the set
frozen. The run also created the real dir's `catalog/bdd0dc720aa4.json.gz` (the ordinary cache).

#### B1 comparison
Baselines taken on a scratch copy of the history dir before any edit, warmed once, captured
twice (the pair identical). After the edits: warmed once (FRESHNESS_VERSION bump), captured. All
seven commands (`catalog summary`, `catalog show <agents_scale test>`, `search`, `search --files`,
`search --json`, `search-check`, `search-check --json`): stdout, stderr and exit codes
byte-identical, except the cost line of `catalog summary` (`catalog sync: 0.10s` vs `0.08s`).

#### F1 (replay range `3aa9ea94..0163769d`, store `3daba587`, `new_rev` explicit)
- 44 changed files, 33 source-only. Measured lines 315, fallback lines 121.
- Fallback paths: `static/js/areas/chat/socket.js`, `static/js/router.js`.
- Added (no hit, listed): `instance-render.js`, `instance.js`, `window-frames.js`,
  `gleepglorp-drawer/chat.js`, `gleepglorp-drawer/shell.js`, `ui/corner-button.js`. Unmeasured: none.
- 31 units (29 function-level, 2 file-level); 13 notes (units no recorded test ran).
- Store items: 750 with function-level hits, 2,259 with file-level hits (682 and 1,391 distinct
  functions, file-level-only for the latter).
- After `code_match.measured` against today's merge-base `8d2555d2` (fresh 2061, stale 1, shared
  63, missing 1166, unknown 0): 749 catalog items (681 functions) function-level, 2,232 items
  (1,365 functions, file-level only) file-level. Dropped: shared 27 functions; unmapped 0; no
  warnings. (The 1,166 missing functions have no store record, so no hit to drop.)
- The 10 case targets: all `fresh`; kept function-level hits 11 (`test_flow_chat.py` live
  region), 6, 6, 6, 7, 8 (the five `chat_live_updates`/`build_failed` ones), 4 (`chat_pane`), 12,
  11, 12 (`new_chat`); file-level hits 2 each; nothing dropped for them.
- Deliberate mismatch (DD14): hits from the historical range, freshness against today's
  merge-base.

#### Falsification
Yes for: `floor_trigger` (3 select tests), the `test-history` rule (2 tests), the `HARNESS` entry,
level-per-entry (path-level detection fails the mixed test) and the precedence filter (3
code_match tests). No (not falsified): cases/ref/snapshot tests, adapter tests, annotate-base,
Session, AST guards, the other code_match and resolve tests.

#### Verification
- Unit tier inside the gate: 13690 passed, 16 skipped (the expected 16 under NETNS).
- Module line counts: cases 209, freshness 498, search 451, catalog_cli 107, code_match 97,
  per_test_resolve 199, select 477, rules 248, render 96 (all under 800). `ruff check` and
  `ruff format --check` clean on `the_one/ tests/ scripts/ evals/`.
- Gate: `THE_ONE_TEST_NETNS=1 make gate` passed (rc 0). Selection line: `standard gate: FULL
  (harness or build file changed: scripts/test_map/render.py (rule full-suite-harness))`. Unit
  tier 13690 passed, 16 skipped; 26 browser lanes, all rc 0, Chromium only, total wall 1663s;
  `test_history: recorded 0 failure(s), 0 resolution(s)`.

#### Notes
- `resolve` skips non-measured kinds (CSS, assets, md) entirely: `unmeasured`/`added` list only
  Python and static-JS paths.
- `fallback_paths` counts a changed file only when `modified` fell back (a deleted file's
  file-level hit is not a fallback).
- `Hits.units` labels are the `Resolution` reasons (`path:line -> label (n tests)`).

### Leg 2 cap-stage-and-floor
**Status**: landed

#### Changes Made
- A: `floor` marker in `pyproject.toml`; `tests/browser/_floor.py` (`AREAS`, `SECURITY`,
  `filter_items`); `testfiles.floor_marks`/`FloorMark`/`floor_entries`/`case_of`/`item_engine`/
  `floor_items`/`function_of` (AST, shared by the hook, `cap.py` and the fallback);
  `pytest_collection_modifyitems` in `tests/browser/conftest.py` (off unless
  `THE_ONE_FLOOR_CASES=1`); 22 decorator-only `floor` marks; floor checks in
  `tests/test_smoke_set.py` (3 tests, one collect subprocess).
- B: `scripts/test_history/cap.py` (`run`, pure `rank`, `split_children`, `edited_functions`,
  `change_and_files`, `sanitize_query`, `gate_engines`, constants) and `cap_render.py` (capped
  file, `--explain`, `--json`); `report.scores` (lean: no `first_def_times`, no `_full_runs`),
  `report._until`, `build(until=)`, `churn_index(until=)` (with `until` the 90-day window ends at
  the cutoff, so a replay sees that time's churn).
- C: `select --cap N [--query=]` (cap stage imported inside `_select_capped`), `floor` subcommand
  (`scripts/test_map/floor.py`, imports nothing from `scripts.test_history`).
- D: `run-tests.sh` capped mode (`is_capped_file`, `parse_capped`, `capped-N` children,
  `--capped` to the fingerprint); `record.fingerprint(capped=)`/`read_capped`, run record
  `query`/`items`, `store.RUN_FIELDS`, `__main__ fingerprint --capped`.
- Tests: new `test_test_history_cap.py` (30), `test_run_tests_capped.py` (26),
  `test_test_map_floor.py` (18); shared runner helpers moved to `tests/_runner_helpers.py`
  (`test_run_tests_lanes.py` 1207 -> 1048 lines, passes unchanged); store test, smoke-set guard.

#### Proposed floor (22 functions, 30 items under both engines, about 52 s of item time)
`kind name test (seconds per item; items under both engines)`:
- area chats `test_flow_chat.py::test_chat_send_receives_mock_response` (1.9; 1)
- area agents `test_flow_agent_crud.py::test_studio_agent_crud_flow` (2.3; 1)
- area library `test_flow_studio_library_focus.py::test_mcp_save_cancel_and_test` (3.9; 1)
- area settings `test_flow_admin_navigation.py::test_admin_picker_click_from_tools_redirects_to_appearance` (1.4; 1)
- area knowledge `test_flow_studio_knowledge_inventory.py::test_knowledge_grid_renders_real_inventory_no_stub` (3.8; 1)
- area connectors `test_flow_connectors_library.py::test_sections_are_in_the_designed_order_and_create_mode_has_no_lists` (3.4; 1)
- area gleepglorp `test_flow_chat_gleepglorp.py::test_a_gleepglorp_chat_starts_replies_and_shows_its_row_header_and_drawer` (2.3; 1)
- area shell `test_router_route_change.py::test_a_commit_notifies_once_after_the_area_mounted` (1.7; 1)
- area providers `test_flow_provider_setup.py::test_first_start_provider_setup_flow` (1.7; 1)
- area mcp `test_flow_studio_mcp_editor_create.py::test_mcp_created_toast_survives_the_remount` (4.3; 1)
- area ui-contracts `test_ui_notice_contract.py::test_muted_is_the_default_and_text_is_set_as_text` (0.6/0.4; 2)
- area ui-contracts `test_ui_modal_dialog_rule.py::test_a_stacked_escape_peels_one_layer_each` (0.7/0.6; 2)
- security widget-sandbox `test_ui_widget_frame_contract.py::test_the_frame_is_inserted_sandboxed_then_srcdoc_is_assigned` (1.1/1.3; 2)
- security widget-sandbox `...::test_a_full_document_source_cannot_loosen_the_policy` (0.8/0.8; 2)
- security widget-sandbox `...::test_forged_and_malformed_messages_are_ignored` (1.3/1.4; 2)
- security widget-links `test_ui_widget_frame_links.py::test_hostile_replacements_cannot_lift_the_link_wrappers` (0.1/0.3; 2)
- security widget-links `...::test_link_route_opens_no_connection` (2.9/3.0; 2, default first case per engine of 26)
- security oauth-callback `test_flow_oauth_callback_cross_site.py::test_oauth_callback_reachable_cross_site_with_no_cookie` (2.3; 1)
- security oauth-callback `test_flow_chat_widgets.py::test_a_widgets_forged_oauth_message_arrives_with_origin_null` (1.0; 1)
- security credential-wiring `test_app_spawn_credential_wiring.py::test_page_authorization_header_matches_the_app_navigated_to` (5.6; 1)
- security credential-wiring `test_flow_studio_tools_mcp_credentials.py::test_the_main_save_of_a_credentialed_agent_keeps_its_credentials` (1.0; 1)
- security markdown-sanitization `test_markdown.py::test_markdown_xss_body_is_inert_text` (about 0; 1 of 5, default) and `...::test_markdown_href_injection_and_encoded_schemes_regression` (about 0; 1 of 4, default)

The markdown pair keeps only the sorted-first payload (a `cases=` list would keep more, costing
items: 5 + 4); the operator may prefer that at Leg 3. Not marked (flagged for Leg 3): the chart
corpus check and the JS API error shapes.

#### Measurements
- Guard collect (`-m "browser and floor"`, both engines, filter on): 3.5 s, 30 items (max 40).
- E1 FULL-class range `8d2555d2~1..8d2555d2` (`FULL: harness or build file changed:
  tests/conftest.py`): `cap: 40 item(s) of at most 100 (floor 30, change 0, in-file 0, query 0,
  score 10)`, engines chromium,webkit, no warning but none needed; children 10/12/18 items, about
  28 s each; every pick has a step and reason (floor 30 `floor:area|security:<name>`, score 10
  `score:1`). A FULL set is well under 100. Head of the output:
  `child 1: 10 item(s), ~28s` / `score score:1 tests/browser/test_flow_chat_live_updates.py::...`
  / `floor floor:area:chats tests/browser/test_flow_chat.py::test_chat_send_receives_mock_response`.
- E1 `--range 3aa9ea94..0163769d --source-only`: `cap: 100 item(s) of at most 100 (floor 30,
  change 70, in-file 0, query 0, score 0)`: step 2 fills the cap; children 14/48/38 items, about
  81 s each; warnings: map commit not an ancestor of the base, store newer than the base (freshness
  ignored), no query given. (In-file 0 because the cap is full.)
- Cap stage time: cold (fresh copy of the history dir, one parse and sync) 6.8 s whole command,
  warm 2.6 s whole command (stage itself 2.1 s); the second range 1.9 s. Warm is under the 15 s
  bar.
- E2 (DD1): cap-stage Chromium item set (catalog items with `engine_of in (None, chromium)`, in
  a lane) 3987; real Chromium-only collect 3987; difference none (collect 3.2 s).
- E3: the FULL-class capped file (40 items, both engines) through `run-tests.sh --parallel 3
  --select`: capped-1 27 s, capped-2 24 s, capped-3 31 s, total wall 32 s, rc 0, 0 failures; the
  run record is `mode: capped` with `items` (40) and `query`.
- E4: `test_map floor` file (22 function ids, `# floor-cases`, both engines): 30 items passed (8,
  11, 11 per child), capped-1 24 s, capped-2 14 s, capped-3 19 s, total wall 24 s, rc 0.
- Module line counts: cap 463, cap_render 82, report 443, record 548, store 237, testfiles 435,
  test_map `__main__` 320, floor 45, `_floor` 68 (all under 800); `run-tests.sh` 1135 lines.
- Gate: `THE_ONE_TEST_NETNS=1 make gate` passed. Selection lines: `standard gate: FULL (harness or
  build file changed: pyproject.toml (rule full-suite-harness))` and `standard gate: both engines
  (engine harness changed: pyproject.toml, scripts/run-tests.sh, tests/browser/conftest.py)`. Unit
  tier 13765 passed, 16 skipped; 26 lanes rc 0 under both engines, total wall 2088 s;
  `test_history: recorded 0 failure(s), 0 resolution(s)`. (An earlier gate run failed one unit
  test, `test_summary_sync_and_show_render`, which replaces `churn_index` with a one-argument
  lambda; `build` now calls `churn_index(repo)` exactly as before when `until` is unset.) `ruff
  check` and `ruff format --check` clean.

#### Falsification
Yes for: the collection hook no-op (removed the env check), `report._until` (post-cutoff
resolution test), step 2's level order, the runner's `THE_ONE_FLOOR_CASES`, the runner's header
engines env (2 tests), `RUN_FIELDS` `query`/`items` (store test and the recorded-run test).
No (not falsified): the floor reader/`case_of`/`floor_items` tests, the child-split tests, the
other `rank` step tests, `edited_functions`, `change_and_files`, the stage glue tests, the
other runner pins, the guard tests.

#### Notes
- `catalog.sync`'s own collect is the only collect (E2 confirms the filtered set equals a real one).
- Step 5 ("by score", FULL only) is the flight's step 4; a FULL set today is floors plus about
  10 score picks.
- Another session's unit run was seen on the host during the final gate (a `make test-unit` under a
  different shell); not mine.

### Leg 3 query-and-replay
**Status**: landed. The operator checkpoint passed on 2026-12-10: every `floor.md`
recommendation was accepted (see the FD notes).

#### Changes Made
- A: `cap.py`: `Inputs.similarity`/`step2_order`/`triggered` (the one trigger), `step2_items` (the
  one step-2 helper `rank` and the diagnostics share), query order for step 2 (reason gains
  `/<sim>`), 3a by query (`in-file:<file rank>/<sim>`, files fixed once), 3b (`QUERY_PER_FILE` 3,
  `QUERY_MAX_ITEMS` 40, `query:<file rank>/<sim>`), `_similarities` (one `search.Session` built from
  `search.Prepared(result, fresh, resolved_dir, records)`, lazy import, any failure degrades with
  `query ranking unavailable: <reason>; using the no-query order`), `Capped` diagnostics (`step2`,
  `step2_functions`, `step2_files`, `fallback_lines`, `fallback_paths`, `added`), `run` seams
  `step2_order`, `floors`, `leak_added`; `cap_render` (JSON keys, `--explain` counts);
  `per_test_resolve.resolve(leak_added=)`; stale text in `cap.py` and `select --query` help.
- B: `search.strip_title` strips `flight/N:` and `flight/N leg M:` (only the replay uses it;
  `search-check` unchanged: its history rows use the raw subject and no backtest title starts
  with `flight/`, so Flight 2's frozen check result does not move); new `replay.py`
  (`Replayer`, `judge`, `run_replay`, backtest column) and `replay_render.py`;
  `python -m scripts.test_history replay [--json] [--write-capped DIR]`.
- Tests: new `tests/test_test_history_replay.py` (15); `tests/test_test_history_cap.py` +20
  (rank orders, limits, fallbacks, session wiring, seams), the stage fixture stubs the model;
  `test_test_history_search.py` (strip rule); `test_test_map_per_test_resolve.py` (leak seam).
- Module lines: cap 593, cap_render 91, replay 301, replay_render 170, search 457,
  per_test_resolve about 205 (all under 800). `ruff check` and `ruff format --check` clean.

#### The replay (scratch copy of the real history dir; ref and snapshot re-verified: ref present, 10 cases)
**The bar FAILED under both orders (Adaptation Criterion; nothing tuned).**
- Order `hits`: caught 2 of 10 (bar 7). Order `query`: caught 0 of 10. Without the floor: 2 and
  0 (no floor entry is a target; floor-credited 0). Breadth: 1 fixing commit, 2 fix events, area
  chats, classifier version 1.
- Contributions: `hits` picked #8 and #10 by `change` (ranks 45 and 69 in step 2); nothing was
  picked by floor, in-file, query or score; 8 cases none. `query`: none picked.
- Every replay: floor 23, change 77, in-file 0, query 0, score 0 (step 2, 2232 candidates: 749
  function-level, 1483 file-level, fills the cap); fallback lines 121 in 2 paths.
- Step-2 ranks of the 10 targets, `hits`: 154, 381, 404, 408, 317, 212, 542, 45, 119, 69;
  `query`: 134, 119, 220, 113, 230, 170, 242, 409, 171, 521.
- Sensitivity: non-source-only 2 / 0 (no case changed); added files leaking 2 / 0 (no case
  changed; adds 8 file-level hits). Backtest (hindsight, no bar): hits 7 of 19, query 11 of 19
  failing files hit under the cap.
- The leg-design probe's step-2 ranks (63, 64, 71, ...) were not reproduced (45, 69, 119, ...; 15,
  16, 71, ... with no cutoff): the store and catalog moved since; same shape.
- Wall time 160 s for the replay (34 `cap.run` calls), host load 18.4 at start, 13.3 at end (other
  sessions' tests on the host).
- Cap stage with a query (scratch copy, load 12-14): cold vectors cache 9.5 s, warm 3.5 s and
  3.9 s (bar 15 s).
- C1: the 9-case `query` capped file (100 items, Chromium): capped-1 89 s, capped-2 90 s, capped-3
  94 s, total wall 94 s, rc 0, 0 failures; host load 13.2 at start (about 22 a minute in); not
  the quiet reading.
- `floor.md` written beside this log (decisions with recommendations, floor, replay, times,
  samples, what the replay can and cannot tell).

#### Falsification
Yes for: step 2's query order (similarity key removed), the no-op pin (the `triggered` guard on
3b removed). No (not falsified): the other new rank tests, stage wiring tests, the replay tests,
the strip rule, the leak seam test.

#### Gate
`THE_ONE_TEST_NETNS=1 make gate` passed. Selection lines: `standard gate: FULL (harness or build
file changed: pyproject.toml (rule full-suite-harness))` and `standard gate: both engines (engine
harness changed: pyproject.toml, scripts/run-tests.sh, tests/browser/conftest.py)`. Unit tier 13801
passed, 16 skipped; 26 lanes rc 0 under both engines, total wall 2061 s; `test_history: recorded 0
failure(s), 0 resolution(s)`. The first gate run failed one unit test,
`test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms` (a latency bar),
with the host at load about 20 from other sessions; it passes in isolation (17.9 s) and in the
second full gate: load-sensitive flake, recorded and accepted.

#### Notes
- "No run record" reading (FD): missing evidence is a miss, not a pass and not dropped; it did
  not change this result (all 10 targets are in the catalog). Put to the operator in `floor.md`.
- Operator checkpoint: passed 2026-12-10 (`floor.md`, "Operator decisions").

### Leg 4 capped-gate

**Status**: landed

#### Changes Made
- `scripts/standard_gate.sh` rewritten: `select --cap 100 --output --json [--query=...]`, one `-c`
  block that prints the `standard gate: warning/capped/engines/query` lines and writes count,
  engines, FULL flag and reason to files (never `eval`ed); FULL message printed before the run and
  as the last line whatever the runner's exit code; zero picks exits 0 (FULL: exit 1); a selector
  failure or unreadable JSON runs `floor` alone (both engines, `THE_ONE_FLOOR_CASES=1`), and a failing
  `floor` exits non-zero without a runner call. It exports the JSON's engines.
- `Makefile`: `GATE_QUERY := $(value QUERY)`, `export GATE_QUERY`, recipe sets
  `QUERY="$$GATE_QUERY"` inline; `gate:` help text reworded.
- Floor: `chart-corpus` and `api-errors` entries and marks (`_floor.py`, `test_ui_chart_contract.py`,
  `test_ui_api_errors.py` x2).
- `smoke` retired: 26 `@pytest.mark.smoke` marks and the marker removed; `testfiles.smoke_ids` and
  helpers, `Selection.smoke`, `smoke_empty_note`, `_smoke`, `estimate()`'s smoke argument, render's
  smoke lines and JSON key (`smoke_reasons` -> `floor_reasons`, heading `floor reasons:`) and
  `backtest.py`'s smoke column removed; kept `("smoke",)` action, `_Collector.smoke`,
  `Selection.smoke_reasons`, `selected-smoke`. `tests/test_smoke_set.py` -> `tests/test_floor_set.py`
  (`git mv`, smoke checks deleted).
- Tests: select/tuning/backtest pins inverted or updated (smoke cases renamed `..._triggers_the_floor_...`);
  `tests/test_standard_gate.py` rewritten on a subcommand-branching stub (18 tests, 367 lines): crash ->
  floor alone, fallback failure, FULL last line (also on a failing runner), zero picks, query intact
  (4 hostile strings, NUL-separated argv), engines, per-step line, real `make gate QUERY=...` (byte
  for byte, empty and unset), help text, and the `make -n gate-full`/`gate-release` full-suite pin.
- Docs: `leg-execution.md` (Interaction Protocol gate lines, Implement query paragraph, Fix Review
  Issues, Reviewer query check), CLAUDE.md (Commands, Testing, Gates), CONTRIBUTING, `agents.md`
  (floor/gate-tier paragraph, selector section, new "Capped gate (M40 F3)" section), flight.md F2 note,
  squawk 0491 closed (`completed`, 2026-12-10; sign-off and commit reference left for the FD).

#### Notes
- Floor: 36 items under both engines (26 under Chromium alone, 10 WebKit-only: the plan's 18 was a
  mis-estimate; the guard bar is 40 for both), collect time 3.1 s (`test_floor_set.py -s`).
- B2 grep (`mark\.smoke|smoke_ids|smoke_empty_note|_smoke\(|sel\.smoke\b|"smoke"|smoke set|plus smoke`)
  finds only kept items: `rules.py` and `select.py` action strings, `_ui_engines._smoke` and its
  caller, `test_anthropic_provider` name, sample strings in `test_test_history_bodies.py` and
  `_catalog.py`, my negative JSON-key pin in `test_test_map_select.py:880`, and two history sentences in
  `agents.md` (3073, 3729).
- C5 mechanism verified through real `make` in the test: raw text via `$(value QUERY)` into an exported
  `GATE_QUERY`, handed over inline as `QUERY="$$GATE_QUERY"`.
- H1: `make test-unit` 13807 passed, 16 skipped (171 s).
- H2: `THE_ONE_TEST_NETNS=1 make gate QUERY='the capped standard gate script and make gate QUERY handoff,
  retiring the smoke marks and the smoke set from the selector, the floor marks and guard, the select
  JSON keys; what could break is a browser test that lost its smoke mark, a floor test, or the gate
  wiring'`. `standard gate: capped: 86 item(s) of at most 100 (floor 36, change 0, in-file 0, query 40,
  score 10)`; `engines: chromium,webkit (engine harness changed: Makefile, pyproject.toml,
  scripts/run-tests.sh (+1 more))`; FULL line `FULL change (harness or build file changed: Makefile (rule
  full-suite-harness)): ... run make gate-full before merge`, printed before the run and last. Runner
  `PARALLEL_RESULT rc=0 total=51s lanes=3 engines=chromium,webkit` (both engines, 43/50/44 s per child;
  not a Chromium reading). Run record (newest `run` in `failures.jsonl`): mode `capped`, 86 items,
  engines both, query as above.
- H3: `make gate-full` passed: unit 13807 passed, 16 skipped; 26 lanes rc 0 under both engines,
  `total=1967s`.
- H4 / DD15: NOT the quiet reading. After H3 the 1-minute load was 3.22 (15-minute 9.56), and the H2
  51 s run came straight after the unit tier on a host that other sessions also use, so no scratch-copy
  DD15 set was run (no waiting or looping, per the leg). Loaded readings only: H2 capped both-engine
  run 51 s browser wall (86 items). The FD schedules DD15 for the next quiet window.
- Falsified: the query-intact tests (unquoted `--query=$QUERY` fails both
  `test_the_query_reaches_the_selector_as_one_argument_intact` and
  `test_make_gate_hands_the_query_through_byte_for_byte`) and the make test alone (dropping the inline
  `QUERY="$$GATE_QUERY"` fails it). Not falsified: the other new gate tests, the floor-key and explain pins.

#### Deviations
- None to the design. The plan's "18 under Chromium alone" floor figure was wrong (26); the bar (40 under
  both) holds.

### Flight review fix pass
- Findings 1-8 fixed: (1) the floor-fallback branch prints a last line saying the gate ran the floor alone
  and `make gate-full` must pass; (2) `_select_capped` renders inside its guard; (3) the replay uses the
  case count, `Replayer.warnings` replaces the `_runs` read, a catalog sync failure is a one-line error;
  (4) `_Filler` warns when a group does not fit the slots left; (5) "(smoke)" reason text now "(floor)",
  B2 grep shows only kept items; (6) one `QUERY_MAX` (record.py); (7a) the static floor import test is
  deleted (caveat: it also checked imports nested in functions, which the remaining top-level guard does not;
  the unimportable-package behaviour test still covers the fallback), (7b) the two crash tests are merged; (8) style nits (help alignment only in run-tests.sh).
- Query: 'Review fixes to the capped gate: the standard gate prints a floor-alone line when the selector
  fails, the cap stage renders inside its guard, the replay uses the case count and guards the catalog
  sync, the cap warns on a skipped group, a shared query length constant, retired smoke wording in reason
  text, and two redundant tests merged or removed'
- Gate: `standard gate: capped: 86 item(s) of at most 100 (floor 36, change 0, in-file 0, query 40, score
  10)`, engines chromium,webkit. Unit 13809 passed, 16 skipped; browser capped-1/2/3 rc=0. FULL change
  (Makefile): `make gate-full` is needed before merge.
- Falsified (yes): the gate last-line assertions, the cap-stage render guard (json and explain), the sync
  guard, the skipped-group warning. Not falsified: the "of 3" pin update.

## Decisions

## Deviations

## Anomalies
- The leg-design probe caught 3 of 10 under `hits`; this run caught 2 (ranks shifted with the
  store and catalog). Not tuned.
