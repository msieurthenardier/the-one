# Flight Log: Room for the query

**Flight**: [Room for the query](flight.md)

## Summary
Planning (2026-12-10), on branch `flight/04-room-for-the-query` from main `835178a6`.

### Flight Director Notes
- **Planning started at ATC's prompt** after PR #431 (squawks 0501, 0502) merged.
- **Inputs:** the Flight 3 debrief's recommendations (a step-2 budget after measuring step 2's
  size; a truncation line; `rank()` split per step; a conditional floor; the replay's frozen
  rules as a constant) and the mission's optional Flight 4 (alignment).
- **Operator answers (2026-12-10):**
  - scope: budget, then align;
  - judging: parameters frozen from a survey before the replay; the same 10 cases and 7-of-10
    bar, labelled not blind; the backtest alongside;
  - alignment: one session at the end.
- **FD probe at planning** (read-only; `THE_ONE_TEST_HISTORY_DIR` on a scratch copy,
  `THE_ONE_TEST_ENGINES=chromium`, `select --cap 100 --json --range c^1..c`, no query), over the
  last 45 first-parent merges on main:

  | commit | app files | FULL | step 2 | function-level | file-level | test files |
  |---|---|---|---|---|---|---|
  | 3b405ade | 14 | | 2,244 | 2,244 | 0 | 182 |
  | 19fa99cb | 3 | | 611 | 611 | 0 | 67 |
  | 862017b3 | 4 | | 1,993 | 1,993 | 0 | 165 |
  | e6e57c49 | 24 | yes | 2,266 | 2,266 | 0 | 181 |
  | af60ecfa | 30 | yes | 2,275 | 2,275 | 0 | 183 |
  | 9989900a | 4 | | 49 | 49 | 0 | 11 |
  | ee7a7b58 | 24 | | 1,747 | 1,747 | 0 | 153 |
  | 06b86f61 | 2 | | 78 | 0 | 78 | 7 |
  | c25e7321 | 7 | | 687 | 687 | 0 | 74 |
  | e1742f5e | 41 | yes | 2,265 | 2,265 | 0 | 180 |
  | 1aeec56d | 12 | | 9 | 9 | 0 | 7 |
  | d073132b | 30 | | 2,199 | 2,199 | 0 | 179 |
  | 03fd2075 | 1 | yes | 1,431 | 1,431 | 0 | 136 |
  | be54bb4f | 13 | | 2,197 | 2,197 | 0 | 178 |
  | cbba1a73 | 14 | | 2,111 | 2,011 | 100 | 179 |
  | 7518aefa | 3 | yes | 112 | 0 | 112 | 31 |
  | c3df3d73 | 7 | | 2,271 | 369 | 1,902 | 184 |
  | cc8da538 | 3 | | 90 | 2 | 88 | 9 |

  - The other 27: 18 pick no browser test; 9 are FULL with step 2 empty (floor 36, score 0).
  - Step 2 overflows the free slots (64-74) in 16 of 18; median 1,870.
  - Selector median 1.6 s per range (warm).
- **Breadth of the changed units** (`per_test_resolve.resolve`, same store, 10 of the ranges):
  - broad units: `api.py` module level 2,239 tests (3b405ade, be54bb4f); `list-pane.js` lines
    200-838 1,993; `provider_service.py` module level and `create_provider` 1,481;
    `connectors_api.py` module level 1,470; `menu.js` (file level) 1,463; `editor.js` 1,457;
    `router.js` 1,146;
  - mid: `general-tab.js` and `agent-connectors.js` 611, `chats-list.js` 610,
    `connector_entries.py` 554, `admin.js` and `system-page.js` 391;
  - narrow, in the same changes: 2 (`ProposeChangeTool._propose`), 5, 39, 47, 52, 82, 88,
    125-131.
  - FD reading: step 2 floods because a few broad units (module level of large API modules,
    whole JS factories) are each run by about half the suite, and step 2 counts that hit the
    same as a narrow one. Specificity (DD2) is the lever; file-level demotion is not (the flood
    is function-level on ordinary changes).
- **Store:** the per-test store is at `3daba587`; 379 of 2,125 recorded functions are stale
  against main. It is not rebuilt for this flight, so the survey, the replay and the gate read
  the same store.
- **Leg plan (first draft):** three legs. The operator checkpoint sits at the end of Leg 1,
  before the rule is built. This follows the Flight 3 debrief's lesson that a checkpoint must
  come where the decision is still cheap.
- **Design review cycle 1 (Architect, Opus): approve with changes.** It raised 3 high issues, 7
  medium and 5 low, from read-only probes on a scratch copy. It did not run the replay.
  - **High:**
    - DD6 (now DD7): every floor function is stale or missing on the old store, so "reached"
      would never fire;
    - `BROAD_UNITS`'s rule pointed the wrong way, and on the probe data no line fits the
      budget (the narrow-pool medians were 74 at 50 tests and 170 at 200 tests);
    - the order was undefined: the spread across files undid specificity, and the merge of the
      two levels was unstated.
  - **Medium:**
    - `narrowest` needs a min-merge through `Measured`;
    - the budget's arithmetic and order;
    - `candidates` has no path into the run record (`read_capped`, Flight 3 DD11);
    - edited tests rarely run;
    - the survey runs with freshness off;
    - Leg 2 was too large;
    - the proof needed pinning.
  - **Operator answers on its questions (2026-12-10):**
    - re-record the store at Leg 1 start;
    - edited tests get bounded slots after the floors;
    - tier first, then level;
    - narrow hits alone reach an area.
  - **FD calls:**
    - `BROAD_LINE` takes the largest candidate that fits, falling back to the smallest with no
      divert;
    - give-back goes to step 2, then 3a, then 3b, followed by a stable sort by step;
    - `# candidates:` goes in the capped file and the run record;
    - the query shows "N of reserve R";
    - the survey excludes the two backtest commits and never reaches older than `a2546415`;
    - the baseline replay runs at Leg 1 but is held back until after the approval;
    - blind survey checks are added;
    - Leg 2 is split into 2a and 2b;
    - a one-area CSS edit still runs every area (not addressed);
    - the store is pinned by hash.
  - The changes are substantive, so cycle 2 follows.
- **Design review cycle 2 (Architect, Opus): approve with changes.** It confirmed every cycle-1
  issue resolved or resolved in form, and raised 3 new high issues, 8 medium and 10 low.
  - **Its probes:**
    - the full floor is 26 items in Chromium and 36 under both engines;
    - 11 of the 43 ranges have edited test functions (2-98 each);
    - 13 of the 43 ranges are FULL;
    - `0163769d` still resolves through `Shift.between` against a newer store;
    - `test-map-per-test` leaves the map alone.
  - **High issues:**
    - the survey needed a rule that Leg 1 never built;
    - `EDITED_MAX`'s 80% rule had no answer (each candidate admits 8 of 11 ranges);
    - a store stamped with a branch commit would empty step 2 for every other session's gate.
  - **FD calls, all within the operator's answers, with no new design choice:**
    - the rule is built in Leg 1b as a pure `rank(Params)`, switched off at the gate, and the
      survey re-ranks with it;
    - `EDITED_MAX` falls back to the largest candidate;
    - the store is recorded from a detached worktree at `origin/main`, with an ancestor
      assertion;
    - `Hits.breadths` lists carry narrowest, narrow hits and tier, and `Measured.reached` gives
      DD7's reach before freshness;
    - the proof drops the clock fields, and the FD compares by sha256 so the Developer never
      sees the baseline;
    - nothing new reaches any output before the proof passes;
    - one frozen history snapshot serves the proof, the survey and both replays, with separate
      copies for the two proof sides;
    - the floor and the divert use the Chromium figure (26) and one formula;
    - the survey shows the areas each range reaches under each `BROAD_LINE`;
    - Leg 1 is split into 1a and 1b;
    - the store's own unmeasured and added paths also run every area;
    - the old store is backed up;
    - the lows' wording, units and counts (43 ranges, 13 FULL).
  - **The review closes at two cycles, the maximum.** The spec goes to the operator for
    approval.

## Decisions

## Deviations

## Anomalies
