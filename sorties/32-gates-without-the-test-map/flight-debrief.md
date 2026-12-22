# Flight Debrief: Gates without the test map

**Date**: 2026-12-22
**Flight**: [Gates without the test map](flight.md)
**Status**: completed (landed 2026-12-22; debriefed on the branch, PR #455)
**Duration**: 2026-12-21 (charter, after the operator's "lets stop using the test map") to 2026-12-22. The span covers the design (two Architect cycles), two legs (leg 2 in five passes), the flight review, one fix pass and this debrief.
**Legs Completed**: 2 of 2 (`gate-picks-without-the-map`, `retire-the-map`)
**Plugin version**: mission-control 1.2.6

Sources:
- the flight log and spec;
- a Developer interview and an Architect design review (both Sonnet, read-only);
- the Flight Director's own checks of the code and docs.

The operator interview was skipped, because the log holds every operator ruling. Test metrics reuse the fix pass's `make gate`, which ran on the tree committed as `bf7e2f61` (only `sorties/` Markdown changed after it). The full Chromium run (C9) is reference only, since it ran on a loaded host.

## Outcome Assessment

### Objectives Achieved
`make gate` now picks its browser tests without a test map, and nothing is left to rebuild after a mission.
- **A new selector, `scripts/gate/`.**
  - It has an entry point, path rules (`paths.py`), a pure rule (`rule.py`), an I/O stage (`stage.py`) and line rendering (`render.py`).
  - It also holds the helpers moved from the map: `testfiles`, `floor`, `diff`, `harness` (formerly `rules`), `shell_lanes` and `picker`.
- **How it picks:**
  1. the floor, when an app, harness or engine-harness path changed;
  2. the change's edited tests, at most 20 items;
  3. doodlebug's ranking for the query, when the change is browser-relevant. The ranking is a quota pass with carry, then a fill pass, up to 100 items.
- **When there is nothing to rank,** the `ranked:` line says why (`ranked: none (...)`). A change with no browser-relevant path runs no browser tests, and the gate says so.
- **No FULL change remains.**
- **The map is retired.**
  - `scripts/test_map/`, the recorder hooks in the browser harness, the cap stage and the tuning tools (survey, replay, backtest, cases, code match, freshness, squawk import) are gone.
  - `make test-map` and `make test-map-per-test` are stubs that exit 2.
  - `run-tests.sh` lost the uncapped `--select` path. It now refuses a selection file that isn't capped.
  - Three dev dependencies left: `coverage`, `tree-sitter` and `tree-sitter-javascript`.
- **Test history records only.** New resolutions have class `authoring` or `unknown`. `report` shows run totals, plus per test: open, failures and last failure. Two subprocess tests prove recording still works in the `--parallel` call shape.
- **The docs describe the new gate:** CLAUDE.md, README.md, `the_one/agents.md` (new "Gate selection (sortie 32)"; three map sections deleted), the `run-tests.sh` and Makefile help, and the crew file.

Size: 133 files changed, +8,779 and -18,257 lines (about 7,400 of the deleted lines are tests of the map and the old selector).

### Charter Success Criteria
| Criterion | Result | Note |
|---|---|---|
| **The gate picks without the map** | **Met** | All three real gates printed the new lines. Leg 1: `capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)`. Leg 2 and the fix pass: floor 38, ranked 62, both engines. Each ended `ran 100 browser test item(s) ...; nothing more to run`. Unit tests stub the picker for every `ranked: none` reason. A subprocess guard fails if any `scripts.test_map` module loads. |
| **The map is retired** | **Met** | `scripts/test_map/` is deleted, and the two targets are stubs that exit 2 (a test runs `make` for real). `rg` over `scripts tests Makefile` finds only the stubs, their test and the revival guards. "Gone" is met with stubs, as DD10 planned. |
| **The fallback still works** | **Met** | The selector's failure paths (non-zero exit, unreadable JSON, `error` set) run `python -m scripts.gate floor` in both engines and exit non-zero (`tests/test_standard_gate.py`). The floor output is checked against independent facts (B7). This is weaker than leg 1's old-versus-new comparison, but that comparison could not outlive the old command. |
| **The docs match** | **Met, one small gap** | CLAUDE.md, README.md, `agents.md`, the help texts and the crew file are rewritten, and the doc-pin tests pass. Recording is proven by `tests/test_test_history_recording.py`. Gap: `agents.md` does not say that a change the gate cannot compute has no edited step (squawk 0538). |

Constraints: all held.
- The cap stays at 100.
- doodlebug is unchanged.
- Under `the_one/`, only `agents.md` changed.
- `make gate-release` is unchanged.
- `capped:`, `left out:` and the doodlebug records are kept.
- `.git/the-one-test-map/` is untouched; deleting it is the operator's call.

### Was a sortie the right vehicle?
Yes. It had one outcome, and the operator's five rulings (the floor trigger, the ranked trigger, no fill without a query, record-only history, removing the tuning tools) formed one conversation. No second cluster of decisions surfaced at design or in flight. The size (133 files, 18k lines deleted) is large for a sortie, but almost all of it is deletion and moves, with few decisions. Leg 2's five passes were sequencing inside one decision, not new decisions. No later work depends on an interface it left open.

## What Went Well
- **The design reviews caught three would-be leg-sized mistakes before any code.**
  - Architect cycle 1 found that the ranked step had no trigger, so a docs-only squawk with a query would have run 100 browser tests. It also found that rewriting leg 1 in place would break survey and replay.
  - Cycle 2 reversed a `HARNESS` placement made in cycle 1.
  - Leg 2's Developer review found an import-direction trap: moving `diff.py` would have made test history import the gate.
- **Additive, then delete.** Leg 1 built `scripts/gate/` beside the old selector with no imports from the cap stage, so the old and new paths were both green for a whole leg and the gate proved the new path before anything was deleted. Leg 2 was then moves and deletions.
- **Dependency-ordered passes.** Leg 2 cut test history loose first, because `record.py` and `classify.py` imported map modules at module level and `history_py` swallows errors. Deleting the map first would have stopped failure recording silently.
- **Silent paths got real-process tests.** The recording test drives `fingerprint` then `record` through a subprocess in a scratch repo. The revival guard checks `sys.modules` in a fresh interpreter, which catches transitive imports an AST check would miss. Every new guard was falsified by an edit.
- **The fallback and the degradations say what happened.** `ranked: none (...)` and `no browser tests selected (...)` make a missing picker or an empty selection visible.
- **Gate cost held while picking more.** About 292 to 300 s for 100 items, against about 275 s for 86 items at sortie 31 (see Test Metrics).
- **The Flight Director started no gate or test run.** Developers ran all five unit runs, three gates and the full browser run.

## What Could Be Improved

### Process
- **Two environment prerequisites were missed.** They were not design misses, and each cost a leg's attention.
  - **The worktree venv was built on Python 3.13,** because the repo pins no version and the prerequisite said only `uv sync --all-extras --frozen`. A seam test failed there every time, and the first leg 1 gate stopped at the unit tier (squawk 0536).
  - **The worktree lacks the gitignored tiktoken cache,** so the unit tier skipped 42 tests, not 17. Leg 1's pass C reported 42 without reading `-rs`, and the question stayed open until leg 2 pass A (squawk 0537).
  - Both come from running in a worktree. The worktree was itself a recovery from the Flight Director's mistake (see Methodology Observations).
- **A skip count that differs from the documented one should be explained on the spot** with `-rs`, not carried as an open item.
- **One Developer edited code while its own test run was still going,** which gave one false failure in the skip-count run (leg 2 pass A). It cost no rework, but it read like a regression until explained.
- **Leg 2's pass count was under-sketched.** The spec said two passes (code, docs); the work needed five. The adaptation clause handled it, and the design review sized it. Sortie 31 was under-sized in the same way.

### Technical
- **`main_ref` has two copies,** in `scripts/gate/diff.py` and `scripts/test_history/common.py`. This keeps history from importing the gate, but the copies already read git's answer differently, and nothing checks that they agree (squawk 0539).
- **Retired stubs accumulate:** `make gate-full`, and now `make test-map` and `make test-map-per-test`. They have no expiry. Remove them at a later release, once nobody types them.
- **Selection quality is no longer measured.** DD8 removed survey, replay and backtest deliberately, so there is no tool left that would show the ranked step missing what a change breaks. See Recommendations.
- **The floor costs 38 of 100 slots on every harness change** (both engines), which leaves about 62 ranked slots. That suits this sortie's own changes. Revisit it if routine one-line harness edits start to dominate.
- **`tests/test_gate_isolation.py` has four import-direction guards that overlap.** They are cheap AST checks, so they were left as is.

### Documentation
- `the_one/agents.md` does not say that a change the gate cannot compute gets no edited step (squawk 0538).
- CLAUDE.md's skip count does not mention the 25 extra skips in a worktree (squawk 0537).

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| Leg 2 ran as five passes (A, B-1, B-2, C-1, C-2), not two | Import dependency (history first), then size (the design review split B and C) | Yes: when a flight deletes a package, count its import-direction boundaries at design and give each a pass |
| Leg 1's AC11 (old and new floor files equal) was replaced by independent floor checks | The old command was deleted in leg 2 | Yes: a comparison with the old implementation is time-limited; plan its replacement in the deleting leg |
| `rules.py` moved as `harness.py` | One letter from `rule.py`, and its content had shrunk to the harness lists | No (a one-off) |
| History got its own `main_ref`; `record.py` got its own `node_id` and `classname_parts` | Keep history from importing the gate or the map | Yes: copy a tiny function, with a test, rather than invert an import (a parity test is squawk 0539) |
| `shell_lanes.py` cut to two functions | The rest only served the old selector (removing dead code) | No |
| `run-tests.sh --select` refuses a file that isn't capped (exit 2) | Removing the uncapped path would otherwise let a stale file fall through to a full run | Yes: when a removed input format exists, refuse it loudly |
| The worktree venv was rebuilt on Python 3.12 | uv picked 3.13; a seam test fails there | Yes: name the interpreter in worktree prerequisites (squawk 0536) |
| A review fix pass after a confirmed review (the stale "cap stage" warning) | User-visible text named a retired component | No |

## Key Learnings
- **For a "retire X" change, build the replacement additively in one leg and delete in the next.** The old and new paths both being green for a leg made the deleting leg safe, and the gate proved the new path before anything was removed.
- **A recorder whose caller swallows errors needs a real-process test before anything it imports moves.** Here `history_py` would have hidden a broken import.
- **Guard import direction with a fresh-interpreter `sys.modules` check, not only an AST scan:** transitive imports are where the regressions are.
- **State the unit of every limit in a spec** (functions or items). Cycle 1's high-severity unit mix-ups came from limits stated without one.
- **A worktree is a different environment:** gitignored caches are missing and the interpreter can differ. When a flight runs in one, its prerequisites should say so.

## Test Metrics
Sources: the flight log (the leg 1 pass C, C7, C8, C9 and fix-pass entries), the Developer interview, and the sortie 31 and Mission 41 debriefs.

- **Last gate (reused, standard tier), the fix pass on the tree committed as `bf7e2f61`.**
  - Result: `PARALLEL_RESULT rc=0 total=71s lanes=3 engines=chromium,webkit failed=-`, 292 s wall.
  - Unit tier: 14,709 passed, 42 skipped.
  - Browser: 100 items, floor 38 and ranked 62; 216 ranked files were not reached.
  - Host: load below 1 before the run.
- **The other gates:**
  - leg 1: 300 s, 100 items in Chromium, floor 27 and ranked 73;
  - leg 2 C8: 295 s, both engines, floor 38 and ranked 62, browser 78 s.
- **Against sortie 31:** about 275 s for 86 items in both engines (unit about 195 s, picker about 25 s, browser about 55 s). Now about 292 to 300 s for 100 items.
  - The browser part grew with the item count (71 to 78 s).
  - The cap stage's extra picker time is gone.
  - So the gate takes about the same time for 14 more items, as the spec expected.
- **The unit tier:**
  - Sortie 31: 14,982 passed, 17 skipped. This flight's C8 gate: 14,709 passed, 42 skipped.
  - That is 273 fewer passing tests. 17 test files of the map, cap and tuning tools were deleted (8 `test_test_map*`, 9 `test_test_history_*`), against about 6 new gate files and some rewritten ones.
  - This is the first net shrink in the recent series. Mission 41 Flights 1 and 2 added 366 and 154, and sortie 31 added 104.
  - The +25 skips are the worktree's missing tiktoken cache (squawk 0537), not drift.
  - Unit time inside the C8 gate: 196.7 s on a quiet host, against sortie 31's 194 s in its gate and 210.8 s fresh. The time is flat; sortie 31's `--durations` action item is still open.
- **`make test-browser`, reference only** (C9: Chromium, 26 lanes, three at a time):
  - 2,217 s, at a load of about 12 from the run itself.
  - 25 lanes passed first time. `chats` had 225 passed and 1 error, then 226 passed when re-run alone.
  - Not comparable with sortie 30's 2,083 s Chromium reading or with the both-engine release gates (2,289 s).
- **Flakes:** squawk 0534 (`test_flow_chats_subagent_tool_line.py`, `TargetClosedError ... Route.fetch` at teardown) recurred. It was first seen at the v1.6.0 release gate; this is the second sighting, both under load.
- **Lane budgets:** not measured this flight (no `make gate-release`).

## Methodology Observations
Plugin version 1.2.6 throughout.

1. **The git workflow assumes the flight owns the project root's working tree.** (Skill: agentic-workflow, Git Workflow: "All agents work in the project root on a feature branch created at flight start".)
   - **What happened:** another Claude session was mid-squawk in the same checkout (squawk 0535, eight uncommitted changes). Following the skill, the Flight Director ran `git checkout -b` there, which moved that session's tree to the new branch.
   - **What was expected instead:** the skill could say what to do when the root is shared, for example create a git worktree, or check `git status` and the branch before branching.
   - **What it cost:** the other session's tree was off its branch for under a minute (restored, all changes intact). The sortie then ran in a worktree, and that brought two environment misses (Python 3.13, a missing gitignored cache) costing one failed gate attempt and an open item carried for a leg.
   - **Recurrence:** first seen in this project.
2. **Flight design under-sketched the passes of a deleting leg.** (Skill: flight Phase 5 and sortie step 4; agentic-workflow 2a.)
   - **What happened:** the spec sketched leg 2 as two passes; it took five, ordered by import dependency.
   - **What it cost:** a replanned leg at leg design, and no rework. The adaptation clause and the leg design review absorbed it.
   - **Recurrence:** sortie 31 was also under-sized (two legs became three). It may be a project habit rather than a methodology issue; recorded for the sweep.
3. **The design-review cadence earned its cost.** (Skill: flight Phase 5b; agentic-workflow 2a risk tiers.)
   - Two Architect cycles and one leg design review each found a high-severity issue that would have cost a leg.
   - Recorded as a credit, not a defect, so a later sweep can weigh it against review cost.

## Recommendations
1. **Measure what the ranked step misses.** With the map, survey and backtest gone, nothing shows whether doodlebug's ranking catches what a change breaks. Keep a minimal record: for each failure first seen at `make gate-release` or a full `make test-browser`, whether the last standard gate on that change selected it, plus the query that gate used. This needs design (where the record lives, and who reads it), so it belongs in the next gate-related flight or sortie, not a squawk.
2. **Make worktrees a supported way to run a flight.** Pin the interpreter (squawk 0536), document the cache gap (squawk 0537), and have the flight template's environment prerequisites name the interpreter and the worktree when a flight runs in one.
3. **Fix squawk 0534 soon.** Two sightings at full-suite runs, both under load. Its suggested fix (`unroute_all` in a `finally`) is small.
4. **Retire the stubs on a schedule.** Remove `make gate-full`, `make test-map` and `make test-map-per-test` at the next minor release after one full mission has run without anyone typing them.
5. **Read `-rs` whenever the skip count differs from the documented one.** Do it in the same pass, before reporting.

## Action Items
- [x] Squawk 0536: a new venv picks Python 3.13, where a seam test fails (defect, routine)
- [x] Squawk 0537: a worktree's unit run skips 25 more tests than CLAUDE.md says (servicing, routine)
- [x] Squawk 0538: the gate docs do not say an uncomputable change has no edited step (servicing, routine)
- [x] Squawk 0539: the two copies of `main_ref` can drift apart (servicing, routine)
- [ ] Squawk 0534 (existing): add this sortie's recurrence (C9, `chats` lane, 2026-12-22) to its evidence when it is completed
- [ ] Operator: delete `.git/the-one-test-map/` when convenient (nothing reads it)
- [ ] Next gate-related flight: design the "what the ranked step missed" record (Recommendation 1)
- [ ] Later release: remove the retired `make` stubs (Recommendation 4)
