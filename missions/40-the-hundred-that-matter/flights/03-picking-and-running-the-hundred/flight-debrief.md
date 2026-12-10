# Flight Debrief: Picking and running the hundred

**Date**: 2026-12-10
**Flight**: [Picking and running the hundred](flight.md)
**Status**: landed (marked `completed` by this debrief)
**Duration**: Planned 2026-12-09: planning commit `802ffda6`, two Architect cycles, approved by
ATC for the operator. Flown 2026-12-10 in four legs from main `8d2555d2`. Committed as
`71c07aa8`, landed in `16a5714e` (draft PR #429).
**Legs Completed**: 4 of 4
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
- **The standard gate's browser half is capped at 100 collected items, with a reason for each
  pick.**
  - `make gate QUERY='...'` → `scripts/standard_gate.sh` → `select --cap 100 --query=...`.
  - The cap stage is `scripts/test_history/cap.py`, imported lazily. Its steps:
    1. floors;
    2. measured hits (fresh per-test records, function-level before file-level);
    3. 3a, in-file picks ordered by the query; 3b, query picks;
    4. score, on FULL only.
  - The set runs as three duration-balanced children (`# capped` runner mode). The run record
    gains `mode: capped`, `query` and `items`.
- **Code match through the per-test store** (`scripts/test_map/per_test_resolve.py`).
  - It shifts from the store's commit and works out hits per entry.
  - Freshness decides precedence: only a `fresh` record's hits count, measured against the
    change's own base. A warning covers the case where the store is newer than the base.
- **The non-CLI API Flight 2 recommended:**
  - `freshness.annotate(base=)`;
  - `search.Session`, which ranks a set of candidates;
  - status constants.

  A warmed baseline proved byte-identical output for `catalog`, `search` and `search-check`.
- **The floor marker replaces `smoke`.**
  - Floor: 36 items under both engines, 26 under Chromium.
    - 12 area entries, plus the `chart-corpus` and `api-errors` entries the operator added;
    - security entries for the widget sandbox, widget links, the OAuth callback, credential
      wiring and markdown sanitization.
  - `tests/test_floor_set.py` guards it at 40 items or fewer.
  - `smoke` is retired from 26 files, the selector, the renderers and the backtest.
- **The crash fallback runs the floor alone, never the full suite.**
  - `python -m scripts.test_map floor` needs no map, store or catalog.
  - The two crash tests were inverted and renamed (later merged into one in the fix pass).
- **A FULL change is capped, and its last line says to run `make gate-full` before merge.**
  This is also the case after a failed run and in the floor fallback.
- **The full-suite pin** is in `tests/test_standard_gate.py`. It asserts that `make -n
  gate-full` and `make -n gate-release` run `test-browser` with no selection and no cap.
- **The query reaches the gate byte for byte.**
  - The Makefile has `GATE_QUERY := $(value QUERY)`, exported, and the recipe passes it inline
    as `QUERY="$$GATE_QUERY"`.
  - A real `make` test checks an apostrophe, a double quote and a `$`.
- **The crew's query step** is in `.flightops/agent-crews/leg-execution.md`: Implement, Fix
  Review Issues and the Reviewer's check.
- **Squawk 0491 completed:** the `test-history` rule now covers `scripts/test_history/**`, and
  `standard_gate.sh` is in HARNESS.
- **The replay and the backtest:** `python -m scripts.test_history replay`, under both step-2
  orders. Each case reports its contributions, floor-target flags and sensitivity rows.

### Mission Criteria Advanced

| Criterion | Status |
|---|---|
| A local gate runs at most 100 browser tests, each engine's run counted, in floor, code, query order, each with its reason, with the query and set logged | **Met.** Every gate in the flight printed `capped: N item(s) ... (floor, change, in-file, query, score)`. The run record holds the query and the items. |
| Replayed over the real catches, the capped selection includes the failing test in at least two thirds of the cases | **Not met.** The replay caught 2 of 10 under `hits` and 0 of 10 under `query`; the bar was 7. The operator accepted this at the Leg 3 checkpoint (`floor.md`, 2026-12-10). See What Could Be Improved. |
| The browser part of a local gate takes under 5 minutes on a quiet host | **Met.** The quiet DD15 reading was 100 items in Chromium, with children of 80, 78 and 76 s and a gate of 84 s, starting at a load of 0.90. The two loaded readings were 91 s (a small range) and 53 s (FULL, 86 items, both engines). |
| The full and release gates still run the whole suite, unchanged, and a test pins it | **Met.** The pin is in `tests/test_standard_gate.py`. This debrief's `make gate-full` ran all 26 lanes in both engines. |
| *(supports)* An agent can describe a change in plain words and get back the tests that check it | **Advanced as wiring, not as effect.** The query reaches the gate and is logged. On any app-code change, though, step 2 fills the cap first, so the query steps run only on FULL changes (3b gave 40 picks there). |

## What Went Well
- **Protecting the replay set came first and held.**
  - The local ref `refs/the-one-test-history/catch-0163769d` and `replay-cases.json` were made
    before any code was written.
  - Every leg re-checked them.
  - The reflog entry for `0163769d` expires around 2026-12-20; the ref keeps the commit after
    that.
- **The bar was frozen and not tuned.**
  - The leg-design probe predicted the failure (3 of 10, with step 2 filling the cap) before
    Leg 3 was built.
  - The leg went ahead anyway, reported 2 of 10, and took the decision to the operator with
    each case's contribution and each target's rank in step 2.
  - DD14's frozen rules made the result trustworthy enough to act on:
    - the history and churn cutoff;
    - freshness against today's base;
    - the added-files rule;
    - the floor-leak flags;
    - missing evidence counted as a miss.
- **Every design review found structural defects before any code.** All four legs were tiered
  high, and each got one Developer review cycle. The reviews found:
  - **Leg 1:** the warmed baseline, the adapter's shape, and a hidden `catalog_cli`
    monkeypatch;
  - **Leg 2:** the run record stopped at `run.json`, and `report.build` was too costly per
    gate;
  - **Leg 3:** step-2 diagnostics, the leak seam, and the probe that predicted the bar;
  - **Leg 4:** `$(value QUERY)` is byte-safe only with an inline hand-over, and the real
    `make` test needs a scratch copy of the Makefile.

  The flight review found nothing blocking.
- **The quiet reading worked.** The FD waited for a 1-minute load below 1.0, then ran the three
  DD15 readings one after another on a scratch copy of the history. Nothing was re-budgeted from
  a loaded run.
- **The FULL path became cheap.** A harness change used to run the whole suite: H3's own
  `gate-full` took 1,967 s of browser time. It now runs 86 items in about 51-53 s under both
  engines, followed by a printed `gate-full` instruction.
- **The cap stage is fast.** Warm, it takes 2.6 s with no query and 3.5-3.9 s with one (cold:
  6.8 and 9.5 s), against a 15 s divert line. Leg 2 showed that the Chromium item set filtered
  from the catalog equals a real collect (3,987 items).
- **Falsification was asked for and reported in every leg.** These tests were shown to fail
  when the code they guard was broken:
  - the query hand-over;
  - the `floor_trigger` field;
  - the level-per-entry resolution;
  - the order of the query steps;
  - the no-op pin;
  - the gate's last line.

## What Could Be Improved

### Process
- **The decisive design risk was found at planning, but it was hedged, not settled.**
  - Architect cycle 2 found that "step 2 alone overflows the cap on a broad change, so its
    order decides the bar and the query gets no slot".
  - The answer was to build two step-2 orders and choose between them at the checkpoint.
  - Both orders sort the same pool, so neither could make room for the query. The failure was
    caused by a budget missing between steps, not by the sort key.
  - A step-2 size reading over 20-50 past ranges, taken at the end of Leg 2 or at planning,
    would have shown this while DD7 was still cheap to change.
- **The Leg 3 checkpoint could only offer "accept".** It came after the rule was built, so the
  real choice was "accept, or plan another flight". A checkpoint that can change the design has
  to come before the code that fixes the design in place.
- **The Leg 4 DD15 plan assumed a quiet host right after H3.** The load was 3.2, so the FD ran
  DD15 separately before the flight review. That was the right call, but the leg spec should have
  scheduled it that way from the start.
- **The debrief's gate-full waiters never finished.** Both the Developer's waiter and the FD's
  used `until ! pgrep -f "make gate-full"`. That command line contains the pattern it searches
  for, so pgrep always matched the waiter itself.
  - The gate passed at 13:27 local, but the report was stuck for about 70 minutes, until ATC
    asked about it.
  - The FD read the result from the log and stopped the two waiters by PID.

### Technical
- **Step 2's file-level hits fill the cap on nearly every app-code change.**
  - On the replay, 2,232 candidates (749 function-level, 1,483 file-level) competed for 77
    free slots.
  - Even the three-file range `55990476` gave floor 26 and change 74.
  - So 3a and 3b never run outside FULL, which means the query, the crew's query step (DD13)
    and the 3a/3b constants are untested on ordinary changes.
  - The gate prints no sign of this truncation: `capped: 100` does not say that 2,000 more
    candidates matched.
- **Two step-2 orders are now debt.** `hits` is the default; `query` is selectable and has no
  user. Each order has its own tests and its own diagnostic columns.
- **`cap.py` is 602 lines.** `rank()` holds every step inline. Pull it apart into one function
  per step before the next change to it, or the next rule takes it over 800.
- **The floor is unconditional.** 26 to 36 items run on every app-code gate, including a CSS
  edit to one area.
- **One guard was lost in the fix pass.** The deleted static-import test also caught a
  `scripts.test_history` import nested inside a function in `scripts/test_map/floor.py`. The
  remaining AST guard checks module-level imports only. The test that makes the package
  unimportable still covers the behaviour, but only at run time.
- **The replay's frozen rules exist only in prose.** These are fixed by DD14 but written only
  in `flight.md`:
  - `strip_title` for `flight/N:`;
  - the history and churn cutoff;
  - freshness against today's base;
  - the added-files rule;
  - "missing evidence is a miss".

  Nothing ties the replay's output to the rule version it ran under, the way the classifier
  version is tied in.

### Documentation
- `the_one/agents.md` gained "Capped gate (M40 F3)" and the floor/gate-tier paragraph, and the
  selector section was updated. CLAUDE.md (Commands, Testing, Gates), CONTRIBUTING and the
  crew file now describe `make gate QUERY='...'`, the FULL message and the floor fallback.
- **Missing:**
  - a sentence saying that on an app-code change step 2 usually fills the cap and the query
    steps run only on FULL;
  - the catalog invalidation table, still pending from Flight 2's Recommendation 4.

## Test Metrics

**Source.** This debrief's own `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 make gate-full`, run by
the debrief Developer on `16a5714e` (the landed tree), 12:50 to 13:27 local on 2026-12-10.
- **Engines:** both (DD10).
- **Host:** quiet at the start (load 0.04 / 0.16 / 0.73 at 12:50, no test process in `ps`).
  The run itself pushed the 1-minute load to about 18, which is normal for 3 lanes at once,
  and it was 0.26 at the end. A `gate-full` is not a `gate-release`, so these timings are for
  reference only, not budget readings.
- **Merge:** this is the run that clears PR #429, as the operator decided.
- **Report:** the Developer's waiter hung (see Process). It reported once the FD stopped the
  waiter; the FD checked its figures against the gate log.

**Unit tier: 13,809 passed, 16 skipped, 0 failed, in 181.5 s** (`-n 4`).
- **Count:** +171 against Flight 2's debrief run (13,638). That is this flight's new tests (cap
  50, runner 26, floor 18, replay 15, resolver 17, code match 9, cases 9, gate 18, and others),
  less the smoke checks removed in Leg 4 and the 2 tests removed or merged in the fix pass.
- **Skips:** 16 under the namespace, the same as Flight 2. No new skip.
- **Time:** 181.5 s, against Flight 2's 172.6 s (pre-review) and 216.7 s (loaded). Unit times
  within the flight: H1 171 s. This is in line with the added tests.
  - The seven new and changed gate, cap, floor, replay and resolver test files run 145 tests
    in 14.4 s serial.
  - The slowest is `test_floor_set::test_the_floor_stays_small_and_every_named_case_exists`
    at 4.2 s (its collect subprocess), then the two `test_test_map_floor` fallback tests at
    2.0 s and 1.9 s.
  - Every other new test takes under 0.4 s; the real-`make` tests take 0.24 s or less.
- **Flake during the flight:** `test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms`
  failed once during Leg 3, with the host load around 20. It is the same latency-bar test that
  failed during Flight 1 (squawk 0483). It passed in isolation and in the second gate.

**Browser (gate-full, both engines):** `PARALLEL_RESULT rc=0 total=1988s lanes=26
engines=chromium,webkit failed=-`.
- **Longest lanes:** layout 527 s, contracts-controls 400 s, routing 349 s, agents 349 s,
  agent-tabs 337 s. Every lane was inside its budget; the closest was contracts-widget, 212 s
  against 300 s.
- **Comparisons:**
  - Flight 1's own loaded both-engine gate: 1,923 s.
  - Earlier both-engine readings in this flight: Leg 2's gate 2,088 s, Leg 3's 2,061 s, H3's
    1,967 s.
  - The last quiet both-engine readings from Mission 39: F3 2,074 s and F4 planning 2,090 s.
  - Mission 39 F4's `gate-release`: 2,990 s.

  1,988 s is in line with all of these. The flight changed no app code and only marked tests,
  so there is no regression to explain. Chromium-only readings (Flight 1 1,633 s, Flight 2
  1,912 s) cannot be compared with this run.
- **Flakes:** none. The recorder logged 0 failures and 0 resolutions.
- **Lane budgets:** not measured (no quiet `make gate-release`).

**The capped gate (new this flight; it seeds future comparisons):**
- **Quiet broad reading:** 100 items in Chromium, children 80/78/76 s, gate 84 s, start load
  0.90.
- **Loaded readings:**
  - small range: 100 items, gate 91 s;
  - FULL: 86 items in both engines, gate 53 s, and 51 s in the fix pass.
- **Cap stage:** warm 2.6-3.9 s.
- **Not measured:** the end-to-end `make gate` time on a quiet host. Every gate in the flight
  ran on a host other sessions were also using.

**Redundant tests:** the fix pass removed or merged the two the Reviewer named: the static
floor-import test, and the two crash tests merged into one. No other redundancy was found.
`tests/test_smoke_set.py` was renamed into the floor guard, not duplicated.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| The replay bar failed (2/10 `hits`, 0/10 `query`); accepted by the operator | Step 2 fills the cap on a flight-sized change; the query steps never run | No. Next time, measure the step's size before choosing a rule that depends on its order |
| "No run record" read as "missing evidence is a miss" | Read literally, it would void all 10 backfill cases; operator approved | Yes: a replay rule that would void its own set is read for intent and put to the operator |
| Floor 36 items under both engines, not about 30 (the plan said 18 under Chromium; 26 is right) | The operator added `chart-corpus` and `api-errors`, and the planning count was wrong | No (inside the 40-item bar) |
| A FULL gate that picks zero items fails (exit 1) | A missing floor is not a pass | Yes |
| The FULL message is the last line even after a failed run | So the instruction can't scroll away | Yes |
| The FD ran DD15 itself on a scratch history copy | The host was loaded at H4; the leg forbade wait loops | Yes: a quiet reading is an FD step after the legs, not a leg step |
| The fix pass deleted the static floor-import test | The Reviewer called it redundant with the behaviour test; it also covered nested imports | No; restore the nested-import check (squawk 0502, logged as 0494) |
| A `search.strip_title` extension used only by the replay | It keeps Flight 2's frozen `search-check` result unchanged | Yes: a frozen measurement's inputs are never changed in place |

## Key Learnings
- **On a capped pipeline, the size of each step's pool matters more than its sort order.** A
  step that can hold thousands of candidates needs a budget, or the steps after it never run.
  Measure each step's pool across a spread of past changes before choosing an order.
- **A checkpoint is only a decision point if it can still change the design.** Put the operator
  checkpoint where the cheap-to-change choice is (here, after Leg 2's step-2 numbers), not after
  the leg that builds the choice in.
- **The frozen-bar discipline paid off.** Because the bar, the rules and the leak traps were
  fixed before any result, 2 of 10 is a trustworthy negative result, not a tuned near-miss.
  Mission 40's later work starts from a measured baseline.
- **Function-level and file-level hits are different signals.** A function-level hit means the
  test ran the changed function. A file-level hit only means the test loaded the changed file.
  Ranking them in one pool lets 1,483 weak hits crowd out the query.
- **Waiting on a process by `pgrep -f "<pattern>"` from a shell whose own command line holds
  the pattern never returns.** Wait on a recorded PID (`while kill -0 $pid`), or on the log's
  final line. This cost about 70 minutes of the debrief.

## Methodology Observations

1. **The flight design review accepted a hedge in place of a measurement.**
   - What happened: in the flight skill, Phase 5b, Architect cycle 2 raised a high finding:
     step 2 overflows the cap, so its order decides the bar. The fix built two step-2 orders
     and left the choice to the Leg 3 checkpoint.
     - The design review closed at its two-cycle maximum.
     - Nothing asked whether any step-2 order could meet the bar, which it could not.
   - Expected: Phase 4 already says "a DD that rests on an empirical premise should have that
     premise verified before it's locked". DD7 rested on the premise that an order could fix
     overflow. A cheap probe was available: step-2 size over past ranges.
   - Cost: a mission criterion went unmet; Leg 3 built a second order with no user; and the
     fix moves to a later flight.
   - Plugin 1.2.6.
2. **The checkpoint came after the decision it was meant to make.**
   - What happened: in the flight skill, Phase 4 and Leg Identification, the only operator
     checkpoint was at the end of Leg 3. By then the step order was built, replayed and
     tested. The checkpoint's real options were "accept" or "a new flight".
   - Expected: leg identification puts a checkpoint at "a mid-flight human decision". It
     should also check that the decision can still be changed at that point. Here, Leg 2
     already had the step-2 numbers (floor 30, change 70 on the replay range).
   - Cost: the operator accepted a failed bar instead of choosing a design.
   - Plugin 1.2.6.
3. **A fix-pass agent stopped before it finished.**
   - What happened: in agentic-workflow Phase 2d, the Fix Review Issues Developer stopped while
     its gate was still running in the background, with no flight-log entry. The FD read
     `gate.log` (passed), sent the result, and the agent wrote its entry.
   - The same pattern recurred in this debrief (flight-debrief Phase 2). The Developer moved
     `make gate-full` to the background and stopped. Its waiter then never exited, and it
     reported only after the FD stopped the waiter. It also left the diff review
     (implementation quality, leg spec accuracy) undone; the Architect's review and the flight
     log cover that ground.
   - Expected: a crew agent whose gate runs longer than the tool timeout either waits on a
     recorded PID or hands the log path to the FD and reports what it has.
   - Cost: about 70 minutes idle, and ATC had to chase the result.
   - Plugin 1.2.6.
4. **Marking the PR ready was blocked by the harness permission check.**
   - What happened: agentic-workflow Phase 3 ("Flight landed → Mark PR ready for review") and
     ATC's request both called for `gh pr ready 429`. Claude Code's auto-mode classifier denied
     it as an unwanted outward action. The FD did not retry and left it to the operator.
   - Expected: the skill's PR table assumes the FD can change a PR's state. Where it cannot,
     the skill should say the step is the operator's (or ATC's, with its own permission).
   - Cost: the PR stayed a draft, and ATC was blocked on merging until the operator acts.
   - Plugin 1.2.6.
5. **A Leg 4 step depended on a quiet host.**
   - What happened: in agentic-workflow Phase 2a, Leg 4's H4 told the Developer to take the
     DD15 quiet reading straight after `make gate-full`. The load was 3.2, so H4 stayed open,
     and the FD ran DD15 itself.
   - Expected: leg design treats a reading that needs host conditions as an FD step after the
     legs, not a leg step, because a leg cannot control the host.
   - Cost: small; one open box and an FD step.
   - Plugin 1.2.6.

## Recommendations
1. **Next flight: give step 2 a budget, not a new sort key** (Critical).
   - First, measure the size of step 2 over 20-50 past ranges, with held-out cases.
   - Then design together:
     - per-file diversity in step 2 (k=1 per file on the first pass);
     - a reserved query budget of about 25-30 slots;
     - file-level hits demoted below the query.
   - Replay it against the same frozen 10 cases, with no new rules.
2. **Print the truncation on every capped gate** (Important). For example: "change: 74 of
   2,232 candidates ran". Today only FULL changes get a warning. A capped gate that dropped
   most of its candidates should say so.
3. **Re-scope the replay bar once the history has more catches** (Important). Count fix
   events: at least 8 across at least 3 fixing commits. The current 10 cases are 2 fix events
   from one commit. Keep the snapshot mechanism, and add cases from the CI history as they come
   in.
4. **Split `cap.rank()` into one function per step before changing it** (Important). `cap.py`
   is 602 lines, and Recommendation 1 adds rules there. Drop the unused `query` step-2 order in
   the same change, unless the next flight's design keeps it.
5. **Make the floor conditional** (Minor). Run the security floor always, and an area entry
   only when the change touches that area. This frees about 15-20 slots on a narrow change.
   Decide it in the same flight as Recommendation 1.

## Action Items
- [ ] Next flight's design: step-2 size distribution, per-file diversity, reserved query budget,
      file-level demotion, `rank()` split, conditional floor (Recommendations 1, 4, 5)
- [ ] Truncation line on every capped gate (Recommendation 2; it adds output, so it is a design
      item for the same flight, not a squawk)
- [ ] Re-scope the replay bar to fix events when the CI-history sortie adds catches
      (Recommendation 3)
- [x] The crew files tell agents to wait on a recorded PID or the log, never `pgrep -f` on a
      pattern their own shell holds: squawk 0501 (logged as 0493; renumbered after Sortie 26
      took 0493-0500), completed 2026-12-10
- [x] Restore the nested-import check for `scripts/test_map/floor.py`: squawk 0502 (logged as
      0494), completed 2026-12-10
- [ ] A sentence in `the_one/agents.md` "Capped gate (M40 F3)": on app-code changes step 2
      usually fills the cap, and the query steps run only on FULL (with Recommendation 1's flight)
- [ ] Mark PR #429 ready for review: the operator (the harness refused the FD's `gh pr ready`)
