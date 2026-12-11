# Mission: The hundred that matter

**Status**: completed

## Outcome
Locally, an agent says in plain words what it changed and what needs checking, and the gate
runs at most the 100 browser tests that matter for it, in a few minutes. Every test has a record
of what it checks and how it has performed, so the choice rests on evidence, not on running
everything. The full suite still runs before release and on GitHub.

## Context
- **Mission 39** cut the full browser run from about 53 to about 35 minutes. But flight-sized
  changes reach the shared start-up path, so the selector falls back to FULL and the standard
  gate still runs nearly all 5,468 collected tests (3,285 functions).
- **The operator, at the Mission 39 debrief:** "100 tests should be plenty to make sure the app
  is working. Time is everything."
- **How it got here:**
  - It was planned first as Sortie 25 ([flight](../../sorties/25-a-hundred-browser-tests/flight.md),
    [log](../../sorties/25-a-hundred-browser-tests/flight-log.md)): delete down to 100, then
    select 100 per run instead.
  - It was escalated on 2026-12-09, when the operator asked for a record of every test that can
    be searched by meaning, a second cluster of decisions.
  - The sortie's approved design (four Architect review cycles) is the starting input for
    Flights 1 and 3.
- **Operator principle (2026-12-08):** *a test that never fails is not a good test.* Passing
  earns a test nothing.
- **Where the full suite runs:** GitHub, once Concourse is replaced (the GitHub Actions sortie
  after this mission), plus `gate-full` and `gate-release`. So the local selection only has to
  be fast and good enough before merge.

## Success Criteria
- [x] Every browser test has a record: what it is, a plain-language description of what it
      checks, how long it takes, its run and failure record, and its score. The records stay in
      step with the suite on their own when tests are added, changed, removed or renamed. A test
      that is moved, renamed or lightly edited keeps its history: its body is unchanged, or it
      passes a similarity threshold stated in the design. Anything else counts as a new test.
- [x] Every local gate and lane run records its failures and what later fixed them, with the
      fixing commit and whether it was a real catch, a flake, a test fix or an intended change.
      The past month of history is backfilled once from session transcripts; after that,
      nothing reads transcripts.
- [x] A test's score counts real catches, and flakes and test fixes count against it; a test
      that never fails scores zero. A report lists the tests with no real catch, with how many
      full runs each has passed, as candidates for a later deletion decision.
- [x] An agent can describe a change in plain words and get back the tests that check it,
      ranked by relevance, working offline.
- [x] A local gate runs at most 100 browser tests, each engine's run counted. In order, they are
      the area and security floors, the tests whose recorded code the change touches, then the
      agent's query results. Each pick carries its reason, and the query and the set are logged
      with the run.
- [ ] Replayed over the real catches in the failure history, the capped selection includes the
      failing test in at least two thirds of the cases. A case is a failing test, its commit and
      the commit that fixed it. The bar is fixed before any result is seen.
      - The query for each case is written from its fixing commit's message under a rule frozen
        before the replay.
      - Each case is scored only on history from before it.
      - The results report what the floors, the code match and the query each contribute.
      - **Not met, accepted by the operator:** 2 of 10 in Flights 3 and 4. See the
        [mission debrief](mission-debrief.md).
- [x] The browser part of a local gate takes under 5 minutes on a quiet host.
- [x] The full and release gates still run the whole suite, unchanged, and a test pins it.

## Stakeholders
- **The operator:** wall time per gate, and a fast, trusted signal that the app works.
- **The crew agents** (Developer, Reviewer, Flight Director) write the queries and run the gates.
  The leg-execution crew file needs to say how.
- **The GitHub Actions sortie** that follows: it adds CI results to the same history.

## Constraints
- No browser test is deleted in this mission. Deletion candidates are only reported.
- Offline and local: search uses the embedding model already bundled with the app, with no
  network calls and no LLM cost. Descriptions come from the test code itself.
- The history and records stay local and are never committed. They hold only test ids,
  outcomes, commits, timestamps, fingerprints and descriptions, nothing of a transcript's
  content. Transcripts are read once, for the backfill (operator direction via ATC,
  2026-12-09); `cleanupPeriodDays` stays at 30, and the loss of older transcripts is accepted.
- Product code is not changed. The tooling may import the app's embedding module read-only.
- Standing test rules:
  - browser runs go through `scripts/run-tests.sh` with `THE_ONE_TEST_NETNS=1`;
  - at most 3 at once, never alongside the unit tier;
  - timings count only from a quiet host (squawk 0259).
- WebKit runs count toward the 100. Security tests have a reserved floor.

## Environment Requirements
- Host-native WSL2 (shared with another project that loads it heavily); quiet windows for
  timings are taken when they appear.
- The repo venv with the base dependencies (`model2vec` and the bundled `potion-retrieval-32M`
  model under `the_one/embeddings/data/`).
- Mission 39's test-map and per-test usage stores under the git common dir.

## Design Notes (Architect viability check, 2026-12-09)
- **Feasible with caveats.**
- **Embedding:** `LocalStaticBackend.load()` takes 0.56 s and embeds 4,000 short strings in
  0.11 s. It imports cleanly from `scripts/`. `embed()` returns an `EmbedResult`. A numpy cosine
  search over about 3,300 vectors needs no index.
- **Placement:** a new sibling package, `scripts/test_history/`, with its own store under the
  git common dir. It reads Mission 39's stores through `scripts/test_map/store.py` and
  `usage.py`, and never extends their formats.
- **The replay set:**
  - Mission 39's `backtest_cases.json` holds 14 entries, but only 9 can be replayed (5
    recorded, 4 derived). That is too few, so the replay uses the failure history's real
    catches instead (operator, 2026-12-09).
  - Code and catalog state at a case's commit are approximated by HEAD, a known bias. The
    results report the three tiers separately, so the query's contribution is visible.
- **Descriptions** are built from the test name, the module docstring and filename, `_nav`
  routes, testids, `/api/` paths, lane and area, and assertion strings, with a length cap.
  Ranking quality is checked against the recorded cases in the catalog flight, before the
  selection flight depends on it.
- **A stale code record means unknown, not a miss:** a test whose usage entry predates a change
  to the code it used ranks in the weaker no-data group (Flight Director call).
- **Rename keys** include the parametrize ids, so duplicated parametrized bodies do not collide.

## Open Questions
- How the crew writes queries: at what point in a leg, who reviews them, and what the gate does
  when no query is given (floors plus code match only).
- Description quality: only 955 of 3,291 test functions have a docstring. The Architect advises
  a convention, not a lint rule, for new tests.
- The ranking among code-match picks: score then hits, or hits then score (Sortie 25, DD13).
- The similarity threshold for carrying history across a lightly edited rename.

## Known Issues

## Flights

> **Note:** These are tentative suggestions, not commitments. Flights are planned and created one at a time as work progresses. This list will evolve based on discoveries during implementation.

- [x] Flight 1: **Failure history.**
      - The compact failure store, written by gate and lane runs, with run summaries.
      - The one-time transcript backfill: built, tested and run first, since transcripts expire
        daily, then removed.
      - Squawk flake labels, the durations file, scores, and the report.
      - Small on purpose, so history starts being saved soon.
      - Input: Sortie 25's DD2-DD5 as revised on 2026-12-09.
- [x] Flight 2: **The test catalog and search.**
      - A record for every test, built from the code and kept in step with adds, edits,
        removals and renames, with history following moves and light edits.
      - Descriptions and embeddings, and a search command.
      - Freshness of the record of what code each test runs.
      - The description ranking is checked against the recorded catches.
- [x] Flight 3: **Picking and running the hundred.**
      - The floor marker, the per-test code match and the agent's query.
      - The cap of 100 with reasons, and the runner taking the set in three balanced batches.
      - `make gate` wiring and its fallback, and the crew's query step.
      - The replay over the history's catches, and the timing.
      - Input: Sortie 25's DD1 and DD6-DD13.
- [x] Flight 4: **Room for the query** (planned 2026-12-10; landed 2026-12-11).
      - First, from the Flight 3 debrief: step 2 is ordered by specificity inside a budget that
        reserves slots for the query.
      - A change's own edited tests come right after the floors.
      - The area floor becomes conditional, and every capped gate gets a truncation line.
      - The rule's parameters are frozen from a survey of past changes, then the frozen replay
        is re-run, labelled not blind.
      - Then the planned alignment: the operator and the Flight Director try real queries on
        real changes and tune the ranking and floors by hand.
      - It closes the mission on `make gate-release`.
