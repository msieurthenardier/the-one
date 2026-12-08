# Leg: usage-recording

**Status**: completed
**Flight**: [Run What the Change Touches](../flight.md)

## Objective

Record, for every browser test file, which Python lines (in the test server and in the pytest
process) and which JS functions (in every Chromium page) it executes. Build those recordings
into a local usage map with `make test-map`, measure the recording overhead, and record a
first full map on this host.

## Context

- Flight design decisions this leg implements: DD1 (recording (a), (b), (c) and the
  measured-file set), DD1a (every Chromium page, script identity, take-before-close), DD2 (map
  location, contents, replace only after a passing run, clean-tree rule), DD6 (the
  incomplete-file marker; the selector itself is Leg 2), DD7 (pinned recording environment,
  overhead measurement, the probes).
- Leg 2 (`change-selector`) consumes the map. The map format is this leg's to define, but it
  must give Leg 2:
  - the map commit;
  - the measured file sets;
  - per test file: executed Python lines per source file;
  - per JS script: every recorded function's line range, and which test files ran each
    function;
  - the incomplete and not-instrumented test files;
  - per-file durations.
- The recording mode is off unless asked for. With it off, the browser suite must behave
  exactly as it does today: same spawn command, no CDP sessions, no coverage import.
- Quiet-host rule (squawk 0259): overhead numbers are read only on a quiet host (1-minute load
  below about 1.0, no other test process).

## Inputs

- `tests/browser/conftest.py` at `73ee740a`:
  - `_spawn_app` (:220) builds a `[sys.executable, "-m", "uvicorn", "the_one.interfaces.web.app:app", "--host", "127.0.0.1", "--port", …, "--log-level", "warning"]`
    command and an `env` dict, then calls `subprocess.Popen` (:288);
  - `_teardown_proc` (:329) sends SIGTERM, waits 10 s, then kills;
  - `page` (:470) does `browser.new_context(...)` then `context.new_page()` before any `goto`;
  - `credentialed_context` (:428);
  - `browser` (:393) is module-scoped `chromium.launch(headless=True)`;
  - `RestartableApp.restart` (:593) respawns through `_spawn_app`.
- `tests/browser/_ui_engines.py` at `73ee740a`:
  - `_launch` (:120);
  - `_smoke` (:126) calls `browser.new_page()`;
  - `engine_page` (:177) does `engine_browser.new_context()` then `new_page()` and closes only
    the context (:189);
  - `load_harness` (:~205) injects `static/js/icons.js` and every `static/js/ui/*.js` through
    `page.add_script_tag(path=…)`.
- `scripts/run-tests.sh --parallel N`:
  - each lane child inherits the parent's environment;
  - junit files go to `$TEST_LANE_DIR/<lane>.xml` (`launch_lane`, :494-506).
- `the_one/interfaces/web/app.py`: static files are served verbatim (`StaticFiles`, :793), and
  asset refs carry `?v=` (:152-178).
- `pyproject.toml` `dev` extra (:186); `coverage` is not installed and not in `uv.lock`.
- Python 3.12.3 in `.venv`.

## Outputs

- `pyproject.toml` `dev` extra gains `coverage` (exact pin, a 7.x release with `sysmon`
  support for Python 3.12), and `uv.lock` is updated (`uv lock`, then
  `uv sync --all-extras --frozen`).
- `tests/browser/_test_map_recording.py` (new, harness):
  - the recording switch (env var `THE_ONE_TEST_MAP_RAW=<raw dir>`);
  - the server command wrapper;
  - the pytest-process coverage;
  - the CDP page instrumentation;
  - writing raw records.
- `tests/browser/conftest.py` and `tests/browser/_ui_engines.py`: minimal wiring into that
  module. With the env var unset, nothing changes.
- A recording coverage config (an rc file the wrapper passes with `--rcfile`, kept beside the
  recording module, with `sigterm = true` and `source = the_one`).
- `scripts/test_map/` (new package, each module under 800 lines):
  - the builder that merges a raw dir into the map;
  - the map's read/write API, which Leg 2 imports;
  - a small CLI (`python -m scripts.test_map build …`, or an equivalent the leg names).
- `Makefile`: a `test-map` target (with a `##` help line). It:
  - refuses a dirty tree;
  - runs the parallel browser suite with recording on (`--parallel 3`,
    `THE_ONE_TEST_NETNS` passed through as for `test-browser`);
  - then builds the map, replacing the stored map only if the run passed.
- Map location: `$(git rev-parse --git-common-dir)/the-one-test-map/`. The raw data for a run
  goes in a subdirectory there and is deleted after a successful build.
- Unit tests under `tests/` for the pure parts (see the acceptance criteria).
- `the_one/agents.md`: a short "Test usage map (M39 F1)" section covering:
  - what is recorded;
  - where the map lives;
  - how to build it;
  - the recording env var;
  - the clean-tree and replace-on-pass rules;
  - the known gaps.
- Flight log: the probe results, the overhead measurement and the first full map's numbers.

## Acceptance Criteria

1. **Off by default.**
   - With `THE_ONE_TEST_MAP_RAW` unset, `_spawn_app` builds the same command as at
     `73ee740a`, and no CDP session is opened.
   - `coverage` is not imported by the browser conftest or the recording module at import time.
   - A unit test pins the unset-env spawn command: the command building is factored into a
     function the test can call without spawning.
2. **Server recording (DD1 (a), DD7).** With recording on:
   - the server runs as `sys.executable -m coverage run --rcfile=<recording rc> --data-file=<raw>/py/server-<test-file-key>-<pid-or-unique>.cov -m uvicorn …`;
   - the env has `COVERAGE_CORE=sysmon`;
   - the rc has `[run] sigterm = true` and `source = the_one`.
   - The test file is taken from `PYTEST_CURRENT_TEST` at spawn time, so module-scoped servers
     are attributed to their file.
   - A server killed after the 10 s SIGTERM window is recorded as incomplete for its test file:
     `_teardown_proc` writes a marker the builder reads.
3. **pytest-process recording (DD1 (b)).**
   - With recording on, each pytest process records `the_one` lines executed in-process,
     attributed per test file.
   - The leg probes whether `switch_context` works under `sysmon`. If it does not, or if the
     result is ambiguous, the default is one data file per test file (stop, save, restart at
     each file change).
   - The probe result is in the flight log.
4. **JS recording (DD1a).** With recording on, every Chromium page gets a CDP session with
   `Profiler.enable`, `Profiler.startPreciseCoverage` (call counts, function granularity) and
   `Debugger.enable` (for `scriptParsed`) before its first navigation or `set_content`. That
   covers pages created:
   - through `BrowserContext.new_page`;
   - through `Browser.new_page`;
   - through `context.on("page")` (popups).
   Coverage is taken and written, tagged with the test file, before the page's scripts end:
   - on `Page.close`;
   - on `BrowserContext.close` (for each open page);
   - on `Browser.close` (for each open page);
   - if the reload probe (criterion 6) shows data is lost on navigation, also before
     `Page.goto` and `Page.reload` of an already-navigated page.
   Popups (`context.on("page")`) are best-effort, because the CDP session attaches after the
   popup may have started running. A test file that opens a popup is recorded as
   not instrumented for JS, so the selector treats it conservatively.

   WebKit pages are left alone. These test files are recorded as not instrumented for JS:
   - a file whose only pages are WebKit;
   - a file that launches its own browser outside the patched paths (`sync_playwright()` or
     `.launch(` directly; the leg lists the three files it finds by grep).

   Patch only the public sync classes (`playwright.sync_api`), not the impl classes, to avoid
   double wrapping. The `page` fixture's per-instance `goto` wrapper layers over a class patch.
5. **Script identity.**
   - A `/static/…?v=…` URL resolves to the repo path `the_one/interfaces/web/static/…`.
   - A script injected with `add_script_tag(path=…)` resolves through its appended
     `/*# sourceURL=<absolute path>*/` to a repo-relative path, including when the absolute
     path is in another worktree.
   - Other scripts (inline evaluates, `about:`, extensions) are dropped.
   - V8 byte offsets (UTF-16 code units) are converted to 1-based file lines.
   - Unit tests cover: query stripping, worktree path normalization, and UTF-16 offset to line
     conversion on a file with non-ASCII characters before the function.
6. **Probes, each result recorded in the flight log.**
   - **Reload:** in a recording run of one small flow file that reloads, a function that ran
     only before `page.reload()` appears in that file's record.
   - **Contracts harness:** one `engine_page` contract test records `static/js/ui/` functions
     under their repo paths.
   - **sysmon contexts:** criterion 3.
   - **Never-run inner functions:** does V8's precise coverage report inner functions that
     never ran? If not, the builder takes function ranges from a static parse; the leg names
     the parser and adds it as a dev dependency only if needed.
   - **Killed servers:** the count in the full recording run.
7. **Builder and map (DD2).** The builder merges a raw dir into one map file holding:
   - a schema version, the coverage version and `COVERAGE_CORE`;
   - `harness_dirty` (criterion 8);
   - an `unattributed` bucket for records made while `PYTEST_CURRENT_TEST` was unset. It is
     reported in counts and never crashes the run;
   - the map commit (`git rev-parse HEAD` at record time);
   - the measured Python files: every file under `the_one/`, including files no test ran;
   - the JS scripts seen;
   - per test file: Python executed lines per source file, as ranges, merged across the server
     and pytest processes;
   - per JS script: every recorded function's 1-based start and end line, and the set of test
     files that ran it (count > 0);
   - the incomplete and not-instrumented test files;
   - per test file wall seconds, summed from junit testcase times. A `--durations-from <lane
     dir>` option takes them from a plain `--parallel` run's junit files; otherwise they are
     the recording run's and marked `inflated`.
   The map is written atomically (temp file, then rename) and replaces the stored map only when
   the recording run exited 0. The raw dir is deleted only after a successful build and kept
   for debugging otherwise. Unit tests build a map from a small hand-made raw dir and assert
   each field.
8. **`make test-map`.**
   - It exits non-zero, saying why, when the **recorded sources** differ from `HEAD`: tracked
     changes or untracked files under `the_one/`.
   - Changes under `tests/`, `scripts/`, `pyproject.toml`, `uv.lock` or `Makefile` are allowed.
     They do not move the line numbers of recorded files. The map header lists them
     (`harness_dirty: [paths]`).
   - This narrows the flight's DD2 "clean tree" to what the map's line numbers depend on. It
     lets this flight record maps before its single end-of-flight commit; the Flight Director
     records it as a flight decision.
   - Otherwise it runs the recording suite and builds the map.
   - A unit test covers the check: a tracked change under `the_one/` refuses; a change under
     `tests/` passes and is listed.
9. **Overhead measurement (DD7).** On a quiet host, run the `connectors` and `contracts-chat`
   lanes once plain and once with recording, each lane with `--lane` in sequence
   (`--parallel` cannot select lanes). Record wall times, the ratio and the load in the flight
   log. If no quiet window comes within 30
   minutes, measure anyway and mark the reading loaded.
10. **First full map.**
    - `make test-map` runs once to completion on this host.
    - The flight log records: wall time, load at start, map size, test files mapped,
      incomplete count, not-instrumented count, and the share of measured Python files and JS
      scripts with at least one recorded user.
    - If the recording run has failures, they are triaged per the gate-flake rule. The map is
      built only from a passing run; a known squawk flake may be re-run alone and the run
      repeated.
11. **No regressions.**
    - `THE_ONE_TEST_NETNS=1 make test-unit` passes.
    - In plain mode, the `connectors`, `contracts-chat` and `routing` lanes pass.
    - ruff check and format are clean.
    - New modules are each under 800 lines.
12. **Docs.** The `the_one/agents.md` section exists. `make help` lists `test-map`.

## Verification Steps

- Criterion 1: the new unit test; `git diff 73ee740a -- tests/browser/conftest.py` shows only
  wiring behind the env check.
- Criteria 2 to 6: the probe runs, with their raw output summarized in the flight log, and the
  unit tests for identity, offsets and naming.
- Criterion 7: builder unit tests; `python -m scripts.test_map show` (or equivalent) prints the
  stored map's header and counts.
- Criterion 8: unit test; a manual `make test-map` with a scratch tracked change refuses. Undo
  the change by editing.
- Criteria 9 and 10: numbers in the flight log.
- Criterion 11: command outputs reported.

## Implementation Guidance

1. **Dependency.**
   - Add `coverage==<7.x>` to the `dev` extra, then run `uv lock` and
     `uv sync --all-extras --frozen`.
   - Confirm that `.venv/bin/python -c "import coverage"` works and that `coverage debug sys`
     shows `sysmon` available for 3.12.
2. **Recording module first, behind the env var.**
   - Keep conftest edits to a few hook calls, for example:
     - `cmd = _server_command(port)`, then `cmd, env = recording.wrap_server(cmd, env)`;
     - `recording.instrument_playwright()` once per session in a `pytest_configure` or
       session fixture when on;
     - `recording.note_killed(...)` in `_teardown_proc`'s kill branch.
   - Read the test file from `os.environ["PYTEST_CURRENT_TEST"]` (format
     `path::name (phase)`) and make a filesystem-safe key from it. When it is unset, use the
     `unattributed` key.
   - `tests/test_browser_app_ready_timeout.py:50-60` greps the conftest source from
     `def _spawn_app(`. It needs `ready_timeout = app_ready_timeout()` and
     `_wait_for_ready(base_url, proc=proc, timeout=ready_timeout)` inside `_spawn_app`, with a
     literal `subprocess.Popen(` after the timeout line. Keep the `Popen` call in `_spawn_app`;
     a factored command builder lives outside that slice.
3. **Playwright instrumentation.**
   - Patch the sync API classes once (`playwright.sync_api.BrowserContext.new_page`,
     `Browser.new_page`, `Browser.new_context`, which adds a `context.on("page")` listener, and
     the close methods).
   - Use `page.context.new_cdp_session(page)` for Chromium only
     (`page.context.browser.browser_type.name == "chromium"`).
   - Keep the `scriptParsed` events per session so `takePreciseCoverage` results can be joined
     to URLs and `sourceURL`s.
   - Write one JSON record per page take: test file key, script identity, function ranges as
     offsets, counts. Writing is cheap; the builder converts offsets to lines by reading the
     file content from disk, since files are served verbatim.
   - Guard every recording call with try/except. A recording failure must never fail a test;
     the file is recorded as incomplete instead.
4. **Server-side SIGTERM.** Use `python -m coverage run` (not `coverage.process_startup`) so
   coverage starts before uvicorn installs its handlers (DD7).
5. **Builder.**
   - Use the coverage API (`CoverageData`) to read the `.cov` files and contexts, and the
     junit XML (`xml.etree`) for durations.
   - Take the measured Python file set from walking `the_one/**/*.py` at the map commit. Do not
     rely on coverage's unexecuted-file reporting.
   - Keep the map compact: line ranges, not line lists, and integers for test-file ids. JSON,
     optionally gzip; record the choice in the agents.md section.
6. **Probes before the full run.** Run the reload, `engine_page` and sysmon-context probes on
   one or two files with `scripts/run-tests.sh … -m browser` and `THE_ONE_TEST_NETNS=1`. Apply
   the named fallbacks before the full run.
7. **Unit tests, plain lanes, overhead, then the full map**, in that order. Run criterion 11's
   unit tier and plain lanes before the long runs, so the harness is known-good first.
   - Check `uptime` and `ps` for other test processes first.
   - Run the long runs in the background and wait for their completion notification.
   - Scratch logs go in `/tmp/claude-1000/s/959950925507/scratchpad`.
8. **Docs and tests last:** the agents.md section and `make help`, then the unit tier and the
   three plain lanes.

## Edge Cases

- **A test that spawns two servers (two-provider apps, restart flows).** Each server gets its
  own data file. Both are attributed to the same test file.
- **xdist.** Browser lanes do not use xdist. If a worker id is present, include it in data file
  names anyway.
- **A page closed by the test itself.** The close patch takes coverage first. A page whose
  renderer crashed yields no data; record nothing for it rather than failing.
- **`set_content` pages (the contracts harness).** Instrumentation attaches at page creation,
  before `set_content`.
- **Widget iframes and other CDP targets.** Iframe scripts in the same renderer usually appear
  in the page's coverage; out-of-process targets do not. The flight's hand rule for
  `widget-frame.js` covers the gap; note what the probe saw.
- **A dirty tree in a worktree.** The clean-tree check runs in the current worktree. The map
  store is shared through the git common directory.
- **No `.git` directory (a tarball).** `make test-map` refuses with a clear message.

## Citation Audit

Checked at `73ee740a` during leg design (2026-12-07): `_spawn_app` :220 and its Popen at :288;
`_teardown_proc` :329-335; `browser` :393-399; `credentialed_context` :428; `page` :470-513;
`RestartableApp.restart` :593; `_ui_engines._launch` :120-123; `_smoke` :126-131; `engine_page`
:177-189; `load_harness` script injection (`add_script_tag(path=…)`); `run-tests.sh`
`launch_lane` :494-506 (`--junitxml="$lane_dir/$l.xml"`, environment inherited); `pyproject.toml`
`dev` :186. All present as described.
