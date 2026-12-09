# Flight: Leaner Full Runs

**Status**: completed
**Mission**: [A Ten-Minute Gate](../../mission.md)

> **Landed 2026-12-08 by operator decision ("land flight 4")**:
> - Legs 1 and 2 are completed.
> - Leg 3 (`closing-readings`) was aborted by the operator before any run.
> - Leg 4 (`ci-parallel`) was not flown, because Concourse is down.
> - Under DD10, `make gate-full` runs both engines until CI's browser job runs again.
>
> The criteria below stay as planned. The full-suite criterion and CI's before and after
> measurements are not met in this flight; they carry to the mission debrief.

## Contributing to Criteria

- [ ] **The full suite is faster.** The operator restated the bar at this planning: the
  both-engine full gate runs in at most **35 minutes** on a quiet host (it was a provisional 30).
  CI's browser run must be measurably shorter than its pre-flight time.
  - **The measured quantity** is the browser half's `PARALLEL_RESULT total` in a quiet
    `make gate-release`. That is the quantity the operator compared with 35 min (the 34.8-min
    planning reading). The unit tier runs before it, never alongside, and is reported next to
    it but not counted.
  - **The margin is thin.** DD1 does not shorten the both-engine run; only DD3 does, by about
    55 s. The projection is about 2,035 s against 2,100 s, about 3%. Adaptation Criteria say what
    happens if it is missed.
- [ ] **The standard gate finishes in about 10 minutes for ordinary changes.** The standard gate
  runs Chromium only (operator), and the selector gets pool-on durations.
- [ ] **The open test-health squawks are closed.** Squawk 0470 (the `chats-list` budget) is
  completed, and every lane budget is set from this flight's quiet reading.
- [ ] **No behavior loses its only check without the operator's say.** WebKit leaves the
  pre-merge gates but stays in CI on `main`, the release gate and the mission-end gate. No test
  is deleted, and nothing loses its only check.

---

## Pre-Flight

### Objective

Make the local full gate and CI's browser run shorter, and close the mission's full-suite
measurement.
- **WebKit becomes a release-tier engine.** The standard gate and the local `gate-full` run the
  engine-parametrized tests in Chromium only. CI on `main`, a release and a mission's last
  flight run both engines through a new `gate-release` target.
- **The contract harness loads as one document**, so each contract test pays one
  `set_content` instead of about 50 separate injections.
- **CI's browser job is measured, then parallelized** if the worker has room.
- **The flight closes with quiet readings** of the both-engine and Chromium-only full runs. It
  re-budgets every lane from those readings, completes squawk 0470, and fixes squawk 0482.

### Context

- **Flight 3's debrief** (`../03-cheaper-startup/flight-debrief.md`) found the browser suite
  throughput-bound: the lanes pack at about 98%, so a rebalance gains only a few percent. Only
  less summed lane time shortens the run.
  - The mission's Flight 4 line ("splitting or rebalancing the longest lanes") is retired on
    that evidence; see the Reconnaissance Report in the flight log.
- **The quiet planning reading** (2026-12-08, `main` at `1e6f00c7`, pool on, `--parallel 3`,
  start load 0.09, Flight Director):
  - `PARALLEL_RESULT rc=0 total=2090s`, all 26 lanes passed;
  - the lane walls sum to 6,122 s; spread over 3 slots, that is 2,041 s, so packing is 98%;
  - `contracts-controls` took 589 s (budget 540 s, over), and `layout` took 518 s;
  - WebKit-parametrized tests took **1,008 s** of junit time in total; Chromium-parametrized
    tests took 760 s.
  - This matches Flight 3's loaded 2,074 s, so the loaded host was not what kept the run over
    30 minutes. The load rose to about 8 during the run from the run's own processes; it
    started quiet.
  - Logs: `/tmp/claude-1000/s/959950925507/scratchpad/f4base/` (ephemeral).
- **The harness probe** (2026-12-08, quiet host, 40 iterations per engine, Flight Director;
  `scratchpad/f4base/probe_harness.py`). Each iteration is a new context, a harness load and a
  check that `App.ui` exists:

  | Engine | `load_harness` now | One combined document | Bare page |
  |---|---|---|---|
  | Chromium | 138 ms | 88 ms | 24 ms |
  | WebKit | 231 ms | 163 ms | 107 ms |

  The first probe's document was broken: `widget-frame.js:439` holds a literal `'</script>'`,
  which ends an inline script early. The design review caught it. The probe was re-run on an
  escaped document, with a `pageerror` listener, an end-of-document sentinel and a script
  count, and gave the same timings: Chromium 140 to 86 ms, WebKit 229 to 160 ms.

  The combined document saves about 50 ms (Chromium) and about 68 ms (WebKit) a test. Over
  about 1,400 contract tests per engine, that is about **55 s of wall time** on a both-engine
  run, and about 25 s on a Chromium-only run. Most of what remains is parsing about 850 KiB of
  CSS and JS (8 CSS files and 41 scripts).
- **CI is unmeasured, and it is down.**
  - `ci/README.md` "Measured times" records no completed browser task.
  - The `fly` token for the `the-one` target expired on 2026-11-04.
  - `docker ps -a` (2026-12-08) shows the Concourse workers, the docker proxy and Vault exited
    (127) 4 days ago; only web, db and MinIO are up. Vault is a dev server that keeps its
    secrets in memory (`ci/README.md`), so reviving it means re-seeding secrets, an
    operator-only step.
  - CI shares this WSL VM's memory with everything else on the host. `ci/README.md:72-75`
    records a three-task browser trial that exhausted memory (about 12.6 GB of Shmem, load near
    140) and took Concourse down, which is why CI runs a single browser task.
  - The pipeline runs `browser` `in_parallel` with `test`, `bwrap`, `lint` and `windows-tests`
    (`ci/the-one.pipeline.yml`). Tasks cannot set `container_limits` on these workers.

### Open Questions

- [x] **What is the full-suite bar?** 35 minutes for the both-engine full gate, on a quiet host
  (operator, 2026-12-08, after the 34.8-min quiet reading). The Chromium-only local
  `gate-full` is reported too, but it is not the criterion.
- [x] **Where does WebKit run?** In CI on `main`, the release gate and the mission-end gate.
  The standard gate and the local `gate-full` run Chromium only (operator). → DD1
- [x] **How far does the contract work go?** A faster harness load only, with a fresh context
  per test; no page sharing (operator, after the probe showed about 55 s). → DD3
- [x] **What does the flight do about CI?** Measure it, then parallelize if the worker has room
  (operator). → DD5
- [x] **Rebalance the lanes?** No: at 98% packing it gains a few percent (Flight 3 debrief,
  confirmed by the quiet reading).
- [x] **A pool-off A/B?** Optional, the Flight Director's call at the closing leg (DD6). The
  quiet reading already shows `contracts-controls` over budget with no outside load, so the A/B
  would only split the pool's own overlap cost from the rest.

### Design Decisions

**DD1. Engines are chosen by one environment variable; the default is both.**
- `THE_ONE_TEST_ENGINES` is a comma list read by `tests/browser/_ui_engines.py` when it builds
  `ENGINES`. Unset means `chromium,webkit`, so a bare `run-tests.sh` run, CI and any caller
  that does not opt in keep today's coverage (fail safe). An unknown engine name or an empty
  list fails loudly at import, not by running nothing.
- The parsing is a pure function, `engines_from_env(env)`, unit-tested like `webkit_policy`.
  One test pins that the bash side in `run-tests.sh` reads the variable the same way:
  - unset means both;
  - set but empty is an error (bash `${VAR+x}`), because an empty value set in the environment
    survives Make's `?=`.

  `tests/test_ui_engines_policy.py` imports `_ui_engines`, so a bad value breaks unit
  collection. That is loud, and accepted.
- **Make wiring is per recipe, not exported.**
  - `THE_ONE_TEST_ENGINES ?= chromium` is a plain Make variable. The `test-browser`, `gate`
    (`standard_gate.sh`), `test-map` and `test-map-per-test` recipe lines each pass
    `THE_ONE_TEST_ENGINES=$(THE_ONE_TEST_ENGINES)`, so `gate-full` (which calls
    `test-browser`) is Chromium only, and nothing else sees the variable.
  - A global `export` would leak into `make test-unit`, where `tests/test_run_tests_lanes.py`
    runs `run-tests.sh --plan` and `--parallel` as subprocesses and would lose its
    `webkit=required` rows (design review, cycle 2).
- **A new `gate-release` target** is `test-unit`, then
  `$(MAKE) test-browser THE_ONE_TEST_ENGINES=chromium,webkit`. A value on the command line beats
  the environment and `?=`, so a stray shell export cannot turn a release or criterion reading
  into a Chromium-only run. It is for a release, a mission's last flight and lane budget
  readings.
- **`--plan` and the `PARALLEL_RESULT` line print the engines,** so a reading's log shows what
  ran.
- **Test helpers strip the variable.** Every `tests/test_run_tests_lanes.py` helper base env
  removes `THE_ONE_TEST_ENGINES`, as it already removes `THE_ONE_REQUIRE_WEBKIT`, and the new
  engine-aware variants pass it explicitly. A developer's shell export must not change the
  pins.
- `scripts/run-tests.sh` gives `THE_ONE_REQUIRE_WEBKIT=1` to the contracts lanes, `layout` and
  the WebKit smoke child only when WebKit is among the engines (`run-tests.sh:654`). `--plan`
  shows the engines.
  - Correctness does not depend on this: with no WebKit params, `REQUIRE_WEBKIT` is read only
    by `engine_browser` and `test_flow_agents_scale.py`. It matters for an accurate plan.
- `tests/browser/test_flow_agents_scale.py:118` launches WebKit directly through
  `_ui_engines._launch`, outside the params. It skips its WebKit part when `webkit` is not in
  `ENGINES`.
- `ci/tasks/browser.yml` sets `THE_ONE_TEST_ENGINES=chromium,webkit` explicitly, so CI does
  not depend on the default.
- **Guards that change in this leg:**
  - `tests/test_run_tests_lanes.py:540-660` pins the `webkit=required` plan rows and the
    `THE_ONE_REQUIRE_WEBKIT` child environment. It gains engine-aware variants.
  - Its CI-task pins (`test_ci_browser_task_runs_every_lane_through_parallel_1`, about line
    711) gain the engine variable.
- No test exists only in WebKit. Every engine branch (`tile:141`, `choice:807`,
  `radio_group:212`, `widget_frame_focus:46`) is a Chromium-only extra or a WebKit fallback, so
  a Chromium-only run of every engine test is valid (design review).
- Rationale: the operator's choice. It saves about 1,008 s of summed lane time, about 5.5 min
  of wall time locally. A default of both keeps every path that does not ask for less at
  today's coverage.
- Trade-off: a WebKit-only regression surfaces in CI on `main` or at the release gate, not
  before merge. That is recorded in the mission doc and CLAUDE.md "Testing".
- Selection still works Chromium-only. `select` emits only file paths and smoke node ids, and
  smoke ids carry no parametrize brackets (`scripts/test_map/testfiles.py:246`), so no
  `[webkit]` id can be selected (verified at design review).

**DD2. Lane budgets stay both-engine readings.** Budgets are read from the quiet
`gate-release` run, because that is what CI and the release gate run. A Chromium-only run is
always under them, and over budget is only a warning (`run-tests.sh:62`). The
`run-tests.sh --help` text and the agents.md budget history say which engines a reading is from.
- Trade-off: a Chromium-only run's budget warnings lose sensitivity for the contracts lanes and
  `layout`. Accepted, because budgets are a long-run drift alarm, not a gate.

**DD3. The contract harness loads as one cached document.**
- `load_harness` builds the document once per process, in this order:
  - in `<head>`, the `@layer` order statement first, then each index CSS file as an inline
    `<style>`;
  - at the start of `<body>`, `icons.js` and each `js/ui/` script as an inline `<script>`, in
    index order. `document.body` exists when they run, as today; it holds only the scripts
    parsed so far, and no contract test reads the body before `#harness-root` (design
    review);
  - an end-of-document sentinel script;
  - the themed `#harness-root` last.
- It is cached by theme, keyed on the asset files' mtimes, so a run never sees stale assets.
  The signature and its 220 call sites are unchanged.
- **Escaping is required.** `widget-frame.js:439` holds a literal `'</script>'`, which would end
  an inline script early. The builder escapes `</script` as `<\/script` and `<!--` as `<\!--` in
  JS, and `</style` in CSS.
- **The builder fails loudly.** During the load it listens for `pageerror` and asserts the
  sentinel, so a broken document fails the test instead of passing quietly. A unit test builds
  the document and checks one `</script>` per script.
- `<\!--` is a valid escape only inside a JS string. The unit test also fails if a script
  source contains a raw `<!--` outside a string.
- `url=None` uses one `page.set_content(doc)`.
- **The `url` variant** (`tests/browser/_widget_harness.py:24`) needs a real http page carrying
  the sink's frame-policy header. `WidgetSink` serves the combined document at a harness path,
  with the same `FRAME_POLICY` header (`_widget_sink.py:59-66`).
  - `FRAME_POLICY` is `frame-src 'none'; child-src 'none'`, so inline scripts are allowed.
  - Not `page.route`: it changes network behavior on a page whose tests count escaping
    requests.
  - If this cannot keep the header, the variant keeps today's path (Adaptation Criteria).
- Inline scripts keep a `//# sourceURL=<file>` line, so stack traces still name the file.
- Rationale: the probe measured 36% (Chromium) and 29% (WebKit) off the load, with no change
  to isolation, since each test still gets a new context.
- Trade-off: one more piece of harness code. `add_style_tag` and `add_script_tag(path=)` inject
  the same inline content, so with escaping the behavior should be identical. The full
  both-engine run proves it. The 55 s is approximate: the probe ran one process at a time,
  outside the netns (the `url=None` path makes no network calls), and did not cover the `url`
  variant.

**DD4. Squawk 0482 is fixed in this flight.**
- `Pool.take` produces a registered server (`_claim`, or the direct and fallback `_spawn`
  branches, which register through `_app_spawn.py:267`), then calls `fill()`
  (`tests/browser/_app_pool.py:123`). A raising refill leaks that server on every branch.
- The fix wraps `fill()` in `try/except BaseException`, calls `self.release(proc, base_url)`
  on the result produced, and re-raises.
- Not "fill before claim": that leaks the popped spare, which by then is in neither `spares`
  nor the fixture (design review).
- Unit tests pin the claimed path and the direct-spawn path.
- It rides this flight's full runs (Flight 3 debrief, Recommendation 5).

**DD5. CI: measure, then parallelize, with memory as the limit.**
- **Revival first.** The operator brings Concourse back: the workers and Vault, re-seeding
  Vault's secrets, and `fly -t the-one login`. These are credential steps, so they wait for the
  operator, not ATC. Until then the CI leg cannot start; the rest of the flight does not wait.
  Before each `fly` step, the leg re-checks `fly -t the-one status` and `fly -t the-one workers`.
- **Memory is measured, not `memory.max`.** That prints `max`, because tasks cannot set
  `container_limits` here. The leg records peak whole-VM `MemAvailable` and `Shmem`
  (`/proc/meminfo`, sampled) during a local `--parallel 3` run, plus the RSS of idle pool
  spares. It adds the footprint of the tasks the pipeline runs beside `browser`.
- **Change.**
  - `ci/tasks/browser.yml` runs `--parallel 2` first, with both engines and
    `THE_ONE_REQUIRE_WEBKIT=1`.
  - The leg decides from the memory numbers whether CI also runs at pool depth 1
    (`THE_ONE_TEST_APP_POOL=1`), and whether `browser` leaves the pipeline's `in_parallel`
    block.
  - It goes to `--parallel 3` only if the measured headroom allows it.
  - `tests/test_run_tests_lanes.py`'s CI pins, the `browser.yml` header, and `ci/README.md`
    ("Concurrency policy", "Measured times") change with it.
- **Before.**
  - The last completed browser build's lanes phase, from `fly builds` and the build log.
  - If none has ever completed, a `fly execute` of `main`'s task at `--parallel 1` is the
    before reading. A timeout at its 5,400 s `TEST_TIMEOUT` is recorded as a lower bound. The
    lanes' summed quiet wall is 6,122 s, so a timeout is likely.
- **After.** A `fly execute` of the flight's tree, from a clean export (`git archive`; the
  working tree has `.venv`, `env.sh` and `ev*ls/`).
  - Compare the lanes phase (`PARALLEL_RESULT total` in the log), not the task's wall time:
    `fly execute` installs with cold caches.
  - The first post-merge build on `main` is the confirming reading, recorded in the mission
    debrief.
- **Safety.** A trial is aborted (`fly abort-build`, or interrupting the `fly execute`) if
  `MemAvailable` drops below about 2 GiB. No CI trial overlaps a local reading or gate.
- Rationale: the workers share this VM, and a past trial took Concourse down through memory, so
  the parallelism is set from measured memory, not from the CPU count.
- Trade-off: CI may settle at `--parallel 2`, which is still shorter than `--parallel 1`.

**DD6. The closing readings and budgets.**
- Two quiet `--parallel 3` runs (1-minute load below about 1.0 at start, no other test process):
  - `make gate-release`: both engines. This is the criterion reading against 35 min and the
    budget source.
  - The browser half of `make gate-full`: Chromium only. This is the local full gate's reading,
    and its junit becomes the selector's duration source (DD7).
- Every lane budget is set from the both-engine reading, with about 25% headroom rounded up to
  30 s (the `run-tests.sh` rule). This includes `chats-list` (squawk 0470) and
  `contracts-controls`. The agents.md budget history gets the row.
  - This is a deliberate reset, not the usual rule (`the_one/agents.md:3110`: re-budget only a
    lane over budget or moved more than 15%). Flight 3's pool moved most flow lanes by 40 to 50%,
    and the mission criterion asks for every budget from a post-mission quiet reading. The
    history row says so.
- **Before each reading:** check `uptime`, `ps`, and that no Concourse build is running
  (`docker ps`, or `fly builds` once CI is revived). If the pipeline is revived, pause it during
  readings, because `ps` cannot see container processes.
- The junit directories of both readings are copied to the git common dir
  (`the-one-test-map/f4-closing-<engines>/`, local, uncommitted, next to `baseline-f1.json`),
  because `TEST_LANE_DIR` defaults to a temporary directory.
- A pool-off A/B (`THE_ONE_TEST_APP_POOL=0`, both engines, quiet) is optional, the Flight
  Director's call. It is worth it if the contracts lanes do not fall as projected.
- If a code leg's own full run happened to be quiet, it can serve as one of these readings. The
  Flight Director records which.

**DD7. The selector gets pool-on, Chromium-only durations, and the map records Chromium only.**
- `make test-map` passes `--durations-from $(TEST_MAP_DURATIONS)` when that variable is set
  (`scripts/test_map/__main__.py:189` already accepts the option).
- The map records in Chromium only, through DD1's per-recipe Make wiring. `cmd_record` runs
  `run-tests.sh` with `os.environ` (`__main__.py:94-107`). WebKit pages are only marked, never
  instrumented (`tests/browser/_test_map_recording.py:326-331`), so recording WebKit is pure
  cost. No test runs only in WebKit, so `build.py:234` is unaffected.
- agents.md "Gate tiers (M39 F1)" says: the map is recorded pool-off for usage, with timing from
  a pool-on Chromium-only junit directory. The first source is the closing reading's copy in
  `the-one-test-map/f4-closing-chromium/` (DD6).
- The re-record on `main` after the mission lands is the mission debrief's step (CLAUDE.md
  "Gates (M39)").

**DD8. No product change.** The flight touches `tests/`, `scripts/`, the Makefile, `ci/` and
docs only.

**DD9. A change that can break WebKit runs both engines before merge, chosen by the tooling.**
- The standard gate is Chromium only. Some changes can break WebKit with nothing pre-merge to
  see it. **The engine-harness set:**
  - `tests/browser/_ui_engines.py`, and DD3's document builder if it moves to its own helper;
  - `tests/browser/conftest.py` (`playwright_instance`);
  - `scripts/setup-webkit-userland.sh` (the wrapper `_webkit_launch_kwargs` uses);
  - `scripts/run-tests.sh` and the `Makefile`;
  - `pyproject.toml` and `uv.lock`, because a Playwright bump is the likeliest WebKit breaker
    (operator, 2026-12-08: yes, about 5.5 min more on a dependency bump).
- Not `ci/tasks/browser.yml`: it matches the `no-browser-docs` rule, and a local WebKit run
  does not exercise it.
- `standard_gate.sh` and `scripts/test_map/**` set the mark themselves, so unit tests guard
  them, not a WebKit run.
- **Mechanism** (design review, cycle 2). It is not in the rule loop, which returns early
  (`select.py:240-241`, `:246`, `:305-306`, `:311`), so a mark set per rule would be lost.
  - `rules.py` gains an `ENGINE_HARNESS` glob tuple beside `HARNESS`.
  - After `_select`, `select()` makes a separate path-only pass over the unfiltered change
    (`diff.compute_change`, which needs no map). It sets `sel.engines = ["chromium", "webkit"]`
    and `sel.engines_reason`. A change it cannot compute fails safe to both engines. `None`
    means the caller's default, so DD1's environment stays the single source of truth.
  - **Output:**
    - `as_json` gains `engines` and `engines_reason`;
    - the selection file gains only a **comment** line, `# engines: chromium,webkit (<reason>)`.
      A non-comment line kind would be parsed as a file path by `run-tests.sh:424-445`;
    - `explain` prints the engines.
  - `standard_gate.sh` reads `engines` from the JSON it already parses, prints
    `standard gate: both engines (<reason>)`, and runs the runner with
    `THE_ONE_TEST_ENGINES=<joined>`.
  - Its crash fallback (`standard_gate.sh:27-31`) runs both engines, in keeping with the
    script's fail-safe header.
  - **Pins:**
    - a `Makefile` plus `_ui_engines.py` change gives both engines (the ordering case);
    - a no-map selection that touches `_ui_engines.py` gives both engines;
    - an ordinary change gives `None`;
    - `test_standard_gate.py`'s stub runner records its environment.
- CLAUDE.md "Testing" and the crew files say the same, alongside `gate-release`'s uses.
- Rationale: the mission asks that the tooling, not memory, choose what runs. This flight's own
  `_ui_engines.py` edit is the first case.

**DD10. `gate-full` keeps WebKit while CI's browser job cannot run** (operator, 2026-12-08,
after learning that Concourse is down).
- The flight builds the split as designed.
- If Concourse is not running the browser job by landing, the Makefile default becomes
  `chromium,webkit` with a comment naming the condition, so the local `gate-full` keeps WebKit
  until CI runs again. It is a one-line change; the standard gate stays Chromium-only either
  way.
- The closing leg records which default landed. The Chromium-only reading is taken either way,
  with an explicit `THE_ONE_TEST_ENGINES=chromium`.

**Docs this flight updates** (design review list):
- CLAUDE.md "Commands" and "Testing";
- `the_one/agents.md`: "Gate tiers (M39 F1)", the lanes and budgets section, and the warm-pool
  note on why the contracts lanes do not use the pool;
- `the_one/agents.md:3189` ("A release closes on `make gate-full`" becomes `gate-release`);
- `CONTRIBUTING.md:55`, `README.md:228`, `.github/pull_request_template.md:10`. "gate-full for
  a release or harness change" becomes: a harness change needs `make gate` (the tooling picks
  FULL and the engines), and a release needs `gate-release`;
- the `Makefile:261` help text;
- `.flightops/agent-crews/leg-execution.md:78,83,100` and `flight-debrief.md:75`;
- `ci/README.md`, in Leg 4.

### Citation Audit

Verified against the working tree at `1e6f00c7`:

| Citation | Status |
|---|---|
| `tests/browser/_ui_engines.py:52` — `ENGINES = ["chromium", "webkit"]`, a module constant used for the params | verified |
| `tests/browser/_ui_engines.py:136` — `engine_browser` is `scope="module", params=ENGINES` | verified |
| `tests/browser/_ui_engines.py:177` — `engine_page` opens a new context and page per test | verified |
| `tests/browser/_ui_engines.py:214` — `load_harness`: `set_content` or `goto(url)`, then `add_style_tag` per CSS and `add_script_tag(path=)` per script, then `#harness-root` via `evaluate` | verified |
| `tests/browser/_widget_harness.py:24` — the only `url=` caller of `load_harness` | verified |
| `scripts/run-tests.sh:654` — `THE_ONE_REQUIRE_WEBKIT=1` when `want_webkit` and the caller has not set it | verified |
| `ci/tasks/browser.yml:70` — CI exports `THE_ONE_REQUIRE_WEBKIT=1` and runs every lane | verified |
| `Makefile:239`, `:255`, `:261` — `test-browser`, `gate`, `gate-full` | verified |
| `tests/browser/_app_pool.py:123` — `take()` calls `_claim` and then `fill()`, with no guard | verified |
| `scripts/test_map/testfiles.py:246` — smoke node ids have no parametrize brackets | verified |
| `scripts/test_map/__main__.py:189` — `record --durations-from` exists | verified |
| `scripts/test_map/__main__.py:94-107` — `cmd_record` runs `run-tests.sh` with `**os.environ` plus `THE_ONE_TEST_MAP_RAW` | verified |
| `tests/browser/_test_map_recording.py:326-331` — a non-Chromium page is only marked `webkit` | verified |
| `the_one/interfaces/web/static/js/ui/widget-frame.js:439` — a literal `'<script>' + PRELUDE + '</script>'` | verified |
| `tests/browser/_widget_sink.py:59-66` — the harness path is served with `Content-Security-Policy: FRAME_POLICY` | verified |
| `tests/browser/test_flow_agents_scale.py:118` — `test_filter_keystroke_cost_webkit_reported`, which launches WebKit outside the params | verified |
| `ci/README.md:72-75` — the three-task browser trial that exhausted memory | verified |

The Architect (cycle 1) spot-checked the original rows independently and found them
accurate.

### Prerequisites

- [x] **The quiet planning reading exists** (2,090 s; Context).
- [x] **The harness premise is probed** (Context table), and re-probed on an escaped document
  after the design review. The operator kept the change at its measured size.
- [ ] **The operator revives Concourse before Leg 4:** the workers and the docker proxy, Vault
  with its secrets re-seeded, then `fly -t the-one login`. These are credential steps, so they
  wait for the operator, not ATC. Leg 4 re-checks `fly status` and `fly workers` at its start
  and before each `fly` step, because tokens expire. Legs 1 to 3 do not wait for this.
- [x] **`baseline-f1.json`** is present in the git common dir (`the-one-test-map/`, local
  only), for junit comparisons.
- [x] **No other project's tests are running** at planning; each quiet reading re-checks
  `uptime` and `ps`.

### Pre-Flight Checklist

- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [ ] Prerequisites verified (the Concourse revival waits for the operator, before Leg 4)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

1. **`engine-tiers`**: DD1, DD2's help text, DD4, DD7, DD9 and the docs list.
   - It adds the engine variable and its unit tests, the Make targets (`gate-release`),
     the `run-tests.sh` and CI-task wiring, the agents-scale skip, the squawk 0482 fix, the
     selector's both-engines mark and the `TEST_MAP_DURATIONS` variable.
   - **Its own gate is a deliberate exception** to "a leg closes on `make gate`"
     (`the_one/agents.md:3709`). It runs `make test-unit`, plus `--collect-only` and `--plan` in
     both engine modes. Under DD9 its standard gate would be a full both-engine run, which
     Leg 2's gate runs anyway on both legs' code (Flight 3 precedent).
2. **`combined-harness`**: DD3.
   - **Its gate covers both code legs** (a harness path forces FULL anyway): one both-engine
     full run (`make gate-release`), plus a Chromium-only run of the contracts lanes and
     `layout` to prove the split.
3. **`closing-readings`**: DD6. The quiet readings, every budget, squawk 0470 completed, and
   the criterion reading recorded in the mission doc.
4. **`ci-parallel`**: DD5, after the operator revives Concourse.
   - Legs 3 and 4 never overlap, and the readings do not wait for CI. If Concourse is revived
     early, Leg 4 may run before Leg 3, with the pipeline paused during readings.

### Checkpoints

- [ ] The engine variable works both ways: a Chromium-only run collects no WebKit params, and
  a default run collects both.
- [ ] The combined harness passes the contracts lanes in both engines, with no page errors.
- [ ] The quiet both-engine reading is at most 35 min, or the gap is explained.
- [ ] CI's before and after lanes-phase times are recorded.

### Adaptation Criteria

**Divert if**:
- the both-engine quiet reading is over 35 min after Legs 1 and 2. The projection is about
  2,035 s against 2,100 s, about 3% of margin. Go to the operator: further cuts, or the bar;
- the CI worker cannot take `--parallel 2` within memory, so CI cannot be made shorter. Go to
  the operator;
- the operator cannot revive Concourse in this flight. Land without Leg 4, apply DD10 (the
  local `gate-full` keeps WebKit), and record the CI criterion as open for the mission debrief.

**Acceptable variations**:
- the `url` variant cannot keep its page's headers with a combined document: it keeps today's
  path, and that is recorded (no operator call);
- the combined document is cached per session rather than keyed on mtimes;
- CI settles at `--parallel 2`, or at pool depth 1;
- a quiet code-leg run doubles as a closing reading;
- the pool-off A/B is skipped.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `engine-tiers` - The engine variable, `gate-release`, the run-tests.sh and CI wiring, the
  selector's both-engines mark for engine-harness changes, the squawk 0482 fix, the selector's
  duration source, and docs.
- [x] `combined-harness` - `load_harness` builds one escaped, cached document. Its gate is a
  both-engine full run, which gates both code legs.
- [ ] ~~`closing-readings` - The quiet both-engine and Chromium-only readings, every budget,
  squawk 0470, and the criterion recorded.~~ **Aborted by the operator (2026-12-08)** before
  any run.
- [ ] ~~`ci-parallel` - After the operator revives Concourse: measure CI before, measure memory,
  run `--parallel 2` (or more) in CI, and measure after.~~ **Not flown**: the flight landed
  while Concourse was down (operator, 2026-12-08). Carried to the mission debrief.

---

## Post-Flight

### Completion Checklist

- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing
- [ ] Documentation updated

### Verification

- `THE_ONE_TEST_ENGINES=chromium scripts/run-tests.sh --lane contracts-controls --collect-only`
  collects no `[webkit]` ids, and the default run collects both.
- The quiet `make gate-release` reading's browser `PARALLEL_RESULT total` is at most 2,100 s
  (recorded with its start load), and the log shows both engines ran. The unit tier's time is
  reported beside it.
- The Chromium-only reading is recorded, and its lanes are checked against the new budgets.
- A change touching `tests/browser/_ui_engines.py` makes `make gate` print a both-engines reason
  and run WebKit. An ordinary change runs Chromium only.
- `make test-unit` passes with `THE_ONE_TEST_ENGINES` exported in the shell.
- CI's browser lanes phase is shorter than its pre-flight reading.
- Squawks 0470 and 0482 are completed.
