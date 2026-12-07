# Flight Debrief: Search and filter the Chats list

**Date**: 2026-12-06
**Flight**: [Search and filter the Chats list](flight.md)
**Status**: completed
**Duration**: 2026-12-06 - 2026-12-07 (UTC)
**Legs Completed**: 5 of 5 (four planned plus `erasure-cost`, added mid-flight)
**Plugin version**: 1.2.4 (1.2.5 available, not installed)
**PR**: #417 (draft; design `2fad9d53`, flight `fdd4c405`, behavior-test fix and run `22a20de8`)

## Outcome Assessment

### Objectives Achieved

The operator can find any chat quickly. A collapsed "Search and filter" panel at the top of
the Chats list searches titles and agent names in the browser as they type, and the text of
the operator's messages and the agents' replies through a server search index (FTS5 trigram,
accents folded, `secure-delete` on, SQLite 3.45 floor). An icon bar narrows the list to unread
chats or chosen agents (multi-select), sorts it A–Z as one flat list, and marks the chats shown
as read ("Mark all read" / "Mark N read"). The collapsed header says what is narrowed ("N of M
shown · A–Z"); everything resets on each visit.

**The operator's requirement** ("expired chats are deleted from the index when they are
deleted from the db") is met on every delete path: a chat that is deleted, expires, is cleared,
or goes with its agent leaves the index in the same write, with its text physically erased.
A guard test fails if any new SQL path deletes or rewrites chats without going through
`forget_chats`, and it found one gap in review (`DELETE FROM agents`, which cascades).

Verification:

- 1,000-chat browser timing, last keystroke to the hit row: p95 232 ms (n=20, bar 1 s).
- Flight review: Code Reviewer and Accessibility Reviewer (Sonnet). One blocking
  accessibility issue (`announce()` deduped on the count, so a repeated text was not re-read)
  and five non-blocking items fixed; second pass confirmed.
- Behavior test `chats-search-filter`: 18/18 at the end
  ([run log](../../../../tests/behavior/chats-search-filter/runs/2026-12-07-00-11-08.md)).
  Checkpoints 15 and 16 (a deleted chat and a retention-expired chat leave the index, text
  gone from vocabulary and content) passed, with the Validator's own read-only database check
  agreeing. Checkpoint 17 failed on a real defect (below), was fixed, and passed on rerun.
- Tests: see Test Metrics.

### Mission Criteria Advanced

- **Find a chat by what was said**: delivered (titles, agents, message text with the matching
  line, accent folding, the "Include message text" switch). Meets the 1 s target at 1,000
  chats; at 10,000 chats the route's p95 is 1.5 s (operator-accepted, see Technical).
- **Narrow and sort the list**: delivered (Unread with count, multi-select Agent, A–Z, the
  header note, reset per visit, all combinable with search).
- **Mark read acts on what is shown**: delivered on Flight 1's route and clamp; the count and
  the rail badge come from the same `'sessions'` store rows.
- **Keyboard and screen reader**: delivered for the panel, icon bar and Agent menu.
- **Contrast in both themes**: delivered by static review and pinned tokens (a new 3:1 border
  for unchecked menu checkboxes).
- **Smallest window**: delivered for the panel header and icon bar after the checkpoint 17
  fix, verified at 624x321.
- For Flight 3 (the alignment HAT): walk Flights 1 and 2 with the operator for what
  automation cannot settle (felt layout and contrast, screen-reader use, the narrow-window
  second rail click), plus Flight 1's carried items.

## What Went Well

- **Erasure as a structural guarantee, not a convention.** `forget_chats` runs in the same
  transaction on every delete path, and an AST guard test enumerates every SQL site that
  deletes or rewrites chats, with a synthetic proof that it can fail. It turned "a future
  delete path forgets the index" into a test failure and caught `DELETE FROM agents` in review.
  Byte-level tests (vocabulary, content, docsize) and falsification on every path back it.
- **Measure, then decide with the operator.** Leg 2's timing showed `secure-delete` erasure
  far costlier than planned; the flight stopped, put the numbers and options to the operator
  (keep instant erasure; chunk bulk deletes; background merge; measure at 10x), and added Leg 5
  rather than quietly weakening the requirement.
- **Design review before code, every high-risk leg.** Each of the five legs' design reviews
  found two to five high-severity issues; all were fixed before implementation and none needed
  a second cycle.
- **Client/server split (DD1).** Titles, agents, Unread, A–Z and the Mark read count work from
  the pushed `'sessions'` rows; only message text asks the server. The list projections and
  their pins did not change.
- **Reusable library work (DD9).** `button.pressed`/`setLabel`, `menu.multi`/`setItems` with
  focus stability, the disclosure note and list-pane's second block, snippet, predicate and
  empty state are general controls with inventory rows and Chromium + WebKit contract tests;
  the next filterable list (Library, Agents) needs no new library work.
- **The behavior test found what every automated layout check missed** (checkpoint 17), and
  the live-mode rerun-checkpoint after a mid-run fix kept the rest of the run's evidence.
- **The Validator caught the Orchestrator's vacuous check** (the `find` timestamp; see
  Process), which is the Witnessed pattern working as intended.

## What Could Be Improved

### Process

- **The erasure cost premise was measured without the durable write.** DD4's "about 21 ms to
  re-index a typical chat" (planning) and Leg 1's "38 ms that secure-delete adds" both left out
  the commit and flush; with them, forgetting a median chat cost about 113 ms and a 1,956-message
  chat about 4.2 s, which tripped the flight's own divert criterion and added Leg 5. A cost
  premise for a write path must be measured with the commit on, at the corpus size and at 10x,
  before the DD is locked. The Flight Director's first diagnosis (a re-index reorder) measured a
  probe that ended in `ROLLBACK` and so missed the flush; it was corrected in the log.
- **Incident: a crew process wrote to the default data directory.** An ad-hoc profiling
  wrapper imported `the_one` before `THE_ONE_DATA_DIR` was set, so `init_db` ran against the
  Linux default directory (a disposable dev instance; the operator's real chats are in the
  Windows app and were never touched). Cleaned with the operator's approval. Hardening landed:
  the timing script refuses to run unless the resolved `settings.data_dir` sits inside its
  `--dir`, falsified by a subprocess test, and every crew prompt now says never to import
  `the_one` until the data directory points at scratch.
- **The pre-commit hook is not installed on this host** (`.git/hooks/pre-commit` absent), so
  two files that fail `ruff format --check` reached the pushed flight commit `fdd4c405`; a push
  to `main` would have failed CI lint. Found and fixed before merge (`22a20de8`). The commit
  step had no lint gate of its own.
- **A "nothing changed" check that could not fail.** The Orchestrator's default-directory
  check used `find -newermt "2026-12-07 00:11:00 UTC"`, which this host's `find` (bfs) rejects;
  with stderr discarded it printed nothing and would have passed whatever happened (the
  squawk 0084 class). Re-run in ISO form with a positive control. Negative checks need a
  control that proves they can fail.
- **The gate run was killed at its bound.** `make gate` with `TEST_TIMEOUT=3600` started quiet
  (load 0.89), then another project's Docker self-test pushed the load to 31; 16 of 26 lanes
  had passed at the SIGKILL, and the other 10 passed separately (pass/fail only). A 26-lane
  `--parallel 3` run needs `TEST_TIMEOUT=5400`.
- **Consumer lists recalled, not grepped.** Leg 1 missed `test_schema_frozen_imports.py`'s
  `ALLOWED`, `ALLOWED_DIRECT_CALLERS` and the `build.ps1` gate order; Leg 3 broke a 2-id
  `aria-labelledby` pin; Leg 4 broke the "no `input` in the pane" pin; Leg 5 did not anticipate
  Sortie 20's atomicity test. Each was handled in-leg, but a grep at design time would have
  listed them.
- **10x targets written as hard criteria.** Leg 5's "max merge step about 250 ms" and "chunk
  hold about 250 ms" at 10x proved unmeetable; they should have been "measure and report" at
  10x with the hard bar at 1x.

### Technical

- **Accepted scale limits (operator decision, 2026-12-06).** Real use is hundreds of chats,
  mostly one or two replies, well inside the 1,000-chat corpus where every target is met. At
  10,000 chats (635 MB of message JSON) these miss: search route p95 1.5 s (240 ms at 1x);
  multi-chat chunks peak at 873 ms after merge; a median chat's erasure alone costs 285 ms; a
  3.6 MB chat holds the write lock 3.4-5.5 s; the merge's longest step is 485 ms (target
  250 ms). Run-to-run variance on this host is about 2x. The index roughly doubles the database
  (about 140 MB for 30 MB of text). A design for larger scale needs **deferred, bounded
  erasure** (hide at once by deleting the docs row, erase in bounded background steps from a
  durable pending list: "hidden immediately, erased within N seconds"), or a coarser index
  (per chat or per chunk rather than per message), and search p95 work (result cap, snippet
  cost).
- **The agent delete is no longer all-or-nothing** (accepted contract change). It deletes the
  agent's chats in committed chunks, then one final transaction for late chats and the agent
  row. A failure part-way leaves the agent with fewer chats (their text erased), attaches
  `partial_chat_ids`, pushes `sessions_changed`, and a retry completes it. Sortie 20's test was
  rewritten to the new contract, and `SECURITY-MODEL.md` and `agents.md` were corrected. What
  the UI tells the operator after a partial failure is untested.
- **Size ceilings are full.** `repositories.py` 4098, `api.py` 5048, `app.py` 4067,
  `schema.py` 3479 and `diagnostics.py` 1385 all sit exactly at their `ALLOWANCE` ceilings (each
  raise carries a reason; `repositories.py` shrank). New code went into new modules
  (`_chat_search.py` 564, `_chat_search_backfill.py` 240, `_chat_chunks.py` 154,
  `chat_search_api.py` 59, `areas/chat/chats-filter.js` 565). The next growth in any of the five
  must be paid for by a split.
- **`static/js/ui/list-pane.js` grew from 720 to 837 lines, over the 800-line rule, and nothing
  caught it**: `tests/test_area_module_size.py` scans `static/js/areas` only, so `js/ui/` has no
  size guard.
- **Smaller debt.** `start_backfill` reads `connection._connection` (private) to set `indexing`
  synchronously; tests reset a contended `asyncio.Lock` per test because it binds to the first
  loop; the chunk guard's rate model bounds chunks only roughly; Concourse (SQLite 3.40.1) skips
  the index tests (squawk 0472); the packaged Windows and macOS SQLite versions were never
  observed, and the `chat search` doctor gate is hard in frozen builds, so the first release
  candidate's `the-one doctor` output is the check.
- **Single turn-end hook slot (Flight 1 carry).** Not needed: the index is maintained at the
  repository write seam, not at turn end. Resolved by avoidance; the slot still takes only one
  consumer.
- **`mark_read` at scale (Flight 1 carry).** 90.8-92 ms for 1,000 chats in one transaction; the
  panel sends 5,000-entry chunks. No change needed.

### Documentation

- `the_one/agents.md` lacks: the erasure guard pattern (same-transaction derived data plus a
  guard test enumerating every SQL site, with a can-fail synthetic); "a bulk delete is chunks of
  whole chats" and what the agent delete now guarantees; the FTS5 `secure-delete` cost model and
  the `usermerge=2` / 1024-page merge settings; the 10x limits and the deferred-erasure
  candidate; the background maintenance task helper (`start`/`stop`/`clear_for_test`, dirty
  flag); "a script that touches a data directory validates what `settings` resolved"; and
  "layout tests assert content fits its box, not only that outer boxes do not overlap".
- `SECURITY-MODEL.md` covers the index's erasure (around line 465) but does not name the new
  `GET /api/chat/search` route; it sits behind the standard credential gate.

## Test Metrics

Both runs at `22a20de8` (2026-12-07). The gate at `fdd4c405` does not qualify for reuse: it was
loaded and killed at its bound, and `22a20de8` changed `the_one/` and `tests/`.

- **Unit tier** (debrief Developer, `THE_ONE_TEST_NETNS=1 make test-unit`, load 0.52 at start):
  12942 passed, 15 skipped (the expected count under netns), 0 failed, 0 flakes; 148.1 s
  (pytest), 157 s wall. Flight 1's debrief had 12805 passed in 184 s at load 6-18; the gate at
  `fdd4c405` and the commit run at `22a20de8` both read 12942 / 15. The tier grew 137 tests
  (1.1%) and did not slow.
- **Browser tier** (Flight Director, `run-tests.sh --parallel 3`, `THE_ONE_REQUIRE_WEBKIT=1`,
  `TEST_TIMEOUT=5400`): `PARALLEL_RESULT rc=0 total=2972s lanes=26 failed=-`. **Quiet-host
  reading**: 1-minute load 0.82 at start, no other test process; the load rose to 3.9 during
  the run and fell straight back once it ended, with nothing else running, so the load was the
  run's own. Every lane passed with no flakes (the gleepglorp fill `KeyError` of squawk 0467
  and the PTY load flake did not occur).
- **Against Flight 1's loaded run** (3059 s): 87 s faster overall with one more file set. Lane
  walls: routing 597 s (budget 810), agents 591 (780), layout 637 (780), agent-tabs 570 (750),
  library 402 (570), chats 425 (540), chats-transcript 452 (540), contracts-controls 481 (540),
  settings 354 (480), gleepglorp-kinds 352 (450), mcp 319 (450), knowledge 326 (420),
  providers 383 (420), shared 383 (420), mcp-connection 330 (390), agent-routines 294 (360),
  gleepglorp-chat 241 (330), settings-tools 274 (330), contracts-widget 229 (300),
  chats-widgets 174 (240), contracts-overlay 238 (240), gleepglorp-fill 137 (210), connectors
  182 (210), contracts-chat 124 (180), contracts-widget-lifecycle 101 (150).
- **Budget notes.** No lane is over budget. `chats-list` read 188 s against the provisional
  480 s (Leg 4 raised it from 300 s for four new files); this is the quiet reading squawk 0470
  has waited for. `contracts-overlay` is at 99% of its budget (238 of 240 s) after this
  flight's menu contract additions. The three lanes over budget in Leg 3's loaded run
  (providers, shared, contracts-widget-lifecycle) are 77-91% here, so those readings were load,
  not growth.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| Leg 5 `erasure-cost` added mid-flight (numbered 05, run before Legs 3-4) | Leg 2's timing tripped the divert criterion; operator chose instant erasure with chunked bulk deletes and a background merge | Yes: number legs by creation, record the insertion in the log |
| Bulk deletes chunked; the agent delete no longer atomic | Erasure cost under the global write lock | No: an accepted trade-off, documented as a contract |
| 10x targets missed and accepted | Real data is hundreds of chats | No: state 10x as "measure and report" |
| Timing script validates the resolved `settings.data_dir` | The default-directory incident | Yes: every data-touching script |
| `ui-menu-trigger--counted`: icon-only menu triggers grow to hold a count pill (behavior-test fix) | The 24 px Agent button clipped its icon; outer-box checks passed | Yes: assert content fits its box |
| Behavior-test step 17 needed a second rail Chats click below 768 px | The one-pane layout reopens the last chat; a spec gap, now in the spec | No |
| Behavior-test delete armed and confirmed in one driver call | The armed state lapses in a few seconds; the first attempt deleted nothing | Yes: in the spec |
| The 1,000-chat seed went through `app_restartable` and a restart | Rows written after start-up are not backfilled (a wrong assumption in Leg 4's design review) | No |

## Key Learnings

- **`secure-delete` is not free, and its cost lands on the deleter.** Physically erasing FTS5
  rows rewrites the pages that held them; it scales with the index, not the chat. Measure write
  paths with the commit on, at 10x, before locking a design that promises instant erasure.
- **Put derived data at the repository seam, in the same transaction, and guard the seam.**
  The guard test is what makes the operator's erasure requirement durable against future code.
- **Outer-box geometry can pass while the content inside is clipped.** Checkpoint 17's Agent
  button had 29 px of content in a 22 px box; the narrow layout test, the menu contract and the
  behavior test's own overlap geometry all passed. Only the screenshot showed it. Assert
  `scrollWidth <= clientWidth` (or child rects inside the parent) and judge `[rendered]` steps
  from the picture.
- **A check that prints nothing must be shown able to print something.** Discarded stderr plus
  an unsupported argument made a safety check vacuous; a positive control exposes that.
- **Ad-hoc processes are part of the safety boundary.** Importing the package is enough to
  touch the default data directory.

## Methodology Observations

Installed mission-control plugin 1.2.4 throughout.

1. **flight, Phase 4 (premise audit) and agentic-workflow, Phase 2a (risk checks).** DD4 rested
   on an empirical cost premise ("re-indexing a typical chat costs about 21 ms") that was
   measured at planning, as the skill asks, but in a way that left out the commit and flush.
   Neither skill asks that a performance premise for a write path be measured durably and at a
   multiple of the expected scale. Cost: a mid-flight divert, one added leg (Leg 5), an operator
   decision round, and an accepted scale limit.
2. **agentic-workflow, Phase 2d (commit).** The commit step relies on the project's pre-commit
   hook for lint; the hook was not installed, and nothing in the skill or the crew's commit
   prompt runs the CI lint commands first. Cost: two unformatted files in a pushed flight
   commit, a follow-up formatting commit, and a CI failure avoided only because the
   Orchestrator ran `ruff format --check` while reviewing an unrelated fix.
3. **behavior-test, Phase 4 (live mode).** The Executor stopped once mid-burst (after the step 2
   expanded capture) and had to be resumed with an instruction not to repeat a click; the
   Flight 1 observation about live-mode hand-back noise recurred in the same form. Cost: one
   extra round trip.
4. **behavior-test, Phase 4 (fail then rerun-checkpoint).** The skill's fail options (continue,
   halt, rerun) worked for a product defect fixed mid-run: holding step 18, fixing through a
   Developer and a scoped Reviewer, reloading, and rerunning only step 17 kept every other
   checkpoint's evidence. Recorded as working; the skill does not say how to hold the final
   teardown step while a fix is made, which the Orchestrator improvised.
5. **flight-debrief, Phase 2 (Developer interview with a fresh test run).** The Developer was
   told to wait (up to 30 minutes) for a quiet host before the browser run and was ended by the
   harness's hand-back enforcement while waiting, having run only the unit tier. The Flight
   Director started the browser run directly. Cost: one wasted spawn's wait and a split metrics
   source. A debrief whose test run can take an hour and needs a quiet host does not fit a
   single crew spawn.
6. **flight-debrief, project quiet-host rule (Flight 1 observation 4 recurring).** Two
   consecutive flights' gates were loaded by another project on the host; squawk 0470's
   re-budget had waited two flights for a quiet reading. The debrief's own run got one only by
   polling the load from a background command and starting when it fell below 1.0; the skill
   has no such step, and a crew spawn cannot hold the wait (observation 5).

## Recommendations

1. **Before the next flight, run `pre-commit install`** on this host, and have the commit step
   run `ruff format --check` and `ruff check` over the CI paths before it commits (a crew-prompt
   line in `.flightops/agent-crews/leg-execution.md`).
2. **Measure write-path cost premises durably and at 10x at planning.** Any design that
   promises instant erasure or a bounded lock hold states its 1x bar as a hard criterion and its
   10x figure as "measure and report".
3. **If chat volume ever approaches thousands, plan a flight for deferred, bounded erasure**
   (hide at once, erase in background steps) and search p95 at 10,000 chats. Not needed at
   today's volume.
4. **Layout tests assert content fits its box** (`scrollWidth <= clientWidth`, child rects
   inside the parent), not only outer-box overlap; behavior-test `[rendered]` steps are judged
   from the screenshot.
5. **Split before growing** `api.py`, `repositories.py`, `app.py`, `schema.py` or
   `diagnostics.py`; all five are at their ceilings. Add a size guard for `static/js/ui/`.

## Action Items

Squawks logged (operator-approved, 2026-12-06):

- [ ] Squawk 0473: put `static/js/ui/` under the 800-line module guard, with ceilings for
  `ui/list-pane.js` (837) and `ui/key-value-table.js` (818, pre-existing).
- [ ] Squawk 0474: name `GET /api/chat/search` in `SECURITY-MODEL.md`.
- [ ] Squawk 0475: promote this flight's patterns to `the_one/agents.md` (Documentation
  above), separate from squawk 0469's Flight 1 list.
- [ ] Squawk 0476: the commit step runs `ruff format --check` and `ruff check` over the CI paths
  before committing (`.flightops/agent-crews/leg-execution.md`).

Existing squawks this debrief feeds:

- [ ] Squawk 0470: re-budget `chats-list` from this debrief's quiet reading (188 s against the
  provisional 480 s), and consider `contracts-overlay`'s headroom (238 of 240 s).
- [ ] Squawk 0472: a Concourse image with SQLite 3.45 or later, so the index tests run in CI.

- [ ] Flight 3 (HAT): walk Flights 1 and 2 together, including the narrow-window list, the
  Agent menu with counts, Mark read, search with accents, and a delete followed by a search;
  decide what the operator should see after a partly failed agent delete.
- [ ] Operator: `pre-commit install` on this host (Recommendation 1).
- [ ] Packaging: read `the-one doctor`'s `chat search` line on the first Windows and macOS
  release candidates (SQLite 3.45 floor; the gate is hard in frozen builds).
