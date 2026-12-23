# Flight Log: Current packages

**Flight**: [Current packages](flight.md)

## Leg Progress

### isolated-by-default
**Status**: landed
**Started**: 2026-12-23T19:52Z (baseline taken just before)
**Completed**: 2026-12-23T20:06Z
**Changed**: `run-tests.sh` isolates the network by default (`THE_ONE_TEST_NETNS`: unset, `1`, `0`; anything else exits 2). A new guard, `tests/_net_guard.py`, refuses non-loopback `httpx`/`httpx2` requests and ends a run that selected a `live` item inside the namespace with exit 4. No package moved.

**Files**:
- Changed: `scripts/run-tests.sh`, `Makefile`, `scripts/ui_capture.py`, `ci/tasks/browser.yml`, `tests/conftest.py`, `tests/_runner_helpers.py`, `tests/test_run_tests_doodlebug.py`, `tests/test_mcp_sandbox_integration.py`, `CLAUDE.md`, `CONTRIBUTING.md`, `the_one/agents.md`, `.flightops/agent-crews/leg-execution.md`
- New: `tests/_net_guard.py`, `tests/test_net_guard.py`, `tests/test_run_tests_netns.py`
- Records: three files under `.doodlebug/results/` (`...195113z-c7f09b2d`, `...200403z-e24907be`, `...200524z-4a3b39a0`)
- Sortie artifacts: this log and the leg status

**Baseline** (before any edit, `THE_ONE_TEST_NETNS=1 make test-unit`): 14806 passed, 17 skipped.

**Gate** (`env -u THE_ONE_TEST_NETNS DOODLEBUG_RUN_LABEL=agent:developer make gate`, exit 0). The variable was unset, so this gate is itself the proof of AC1; both tiers printed the namespace line. Unit 14877 passed, 17 skipped in 221 s: the baseline plus 71 new tests, with the same 17 skips by name. Browser `rc=0 total=69s lanes=3 engines=chromium,webkit failed=-`.
- query: test runs are now cut off from the network by default in run-tests.sh, a conftest guard refuses outside httpx requests and live tests inside the namespace; what could break is browser lanes and unit tests that start subprocesses, run-tests parallel children, or sandbox network tests
- `standard gate: capped: 100 item(s) of at most 100 (floor 38, edited 0, ranked 62)`
- `standard gate: left out: ranked 214 file(s) not reached of 266`
- `standard gate: engines: chromium,webkit (engine harness changed: Makefile, scripts/run-tests.sh)`
- `standard gate: query:` (the text above)
- `standard gate: ranked: doodlebug 0.7.0 (fused), 266 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 38, edited 0, ranked 62); nothing more to run`
- Fingerprint before and after: `736dd571c4860ddb139e192ce41e23f49da77965ad40361c1e4a656c450be815`. It was the same again after the later falsification edits were undone.

**Verified**:
- AC1, AC3, AC4: `tests/test_run_tests_netns.py` (stubbed `unshare`, `ip`, `uname`); an unset run of one file printed the namespace line.
- AC2: the two exit-2 tests in `tests/test_run_tests_doodlebug.py`, now also unset, plus `--parallel`; no doodlebug call, history store or lane directory.
- AC5: `make test-bwrap` unset: 42 passed, 2 skipped (`..._unrecognised_exit_code_..._msg2`, `..._eperm_on_unshare_..._msg3`); no `8.8.8.8` left in the module. The before figure (41 passed, 3 skipped) is from the design review's run through the script.
- AC6 to AC8: `tests/test_net_guard.py`, serially and with `-n 2` where it applies.
- AC9: `tests/test_operator_port_guard.py`, unchanged, passed in the gate.
- AC10: a scratch file (not in the repo) under `env -u THE_ONE_TEST_NETNS`: `OSError` errno 101 (`ENETUNREACH`), passed.
- AC11: the counts above.
- AC12, AC13: read back; grep for `THE_ONE_TEST_NETNS`.

**Falsified** (by editing, then putting the code back):
- `test_net_guard.py`: outside-host refusals, sync and async: yes (check disabled; also with the `conftest.py` registration removed). Loopback passes: yes. Guard stays and lifts for `live`: yes (never lifted). Back after a `live` item: yes (flag never reset). `live` refusal serial and xdist: yes (hook disabled; worker branch removed for xdist). `not live` unaffected: yes (`trylast` removed). `live` runs outside the namespace: yes (sentinel check removed).
- `test_run_tests_netns.py`: all 35 cases yes, across the default, the `uname` branch, the value check, the launch branch, the `--parallel` decision and message, and the no-namespace modes. The `unset-darwin` parallel case was falsified through the default and value edits.
- `test_run_tests_doodlebug.py` new variants (unset, and `--parallel`): yes.
- Changed bwrap tests: yes, both, against `bubblewrap.py` (`--unshare-net` never, then always added); `the_one/` has no diff.

## Deviations
- AC8: added `test_the_guard_is_back_once_a_live_item_has_finished`. Falsifying showed that the planned test could not see the flag staying set after a `live` item.
- One falsification run (the launch branch disabled) ran its own pytest without the namespace; it selected only the stubbed `unset_and_1` script tests.

### move-the-packages
**Status**: in-flight (AC11, the Windows and macOS builds, is open and is the Flight Director's)
**Started**: 2026-12-23T20:07Z
**Completed**: not yet; everything but AC11 done at 2026-12-23T20:28Z
**Changed**: 91 packages moved up and `pytest-base-url` left the lock, equal to the trial's list. New holds `model2vec<0.10`, `tokenizers<1` (now a direct dependency, only to hold it) and `readability-lxml<0.9`. Route-listing tests walk included routers. Both release audits skip `CVE-2026-137940`. Nothing under `the_one/` changed but `agents.md`, and no package was held back beyond the plan.

**Files**:
- Changed: `pyproject.toml`, `uv.lock`, `.github/workflows/pr-lint.yml`, `.github/workflows/release.yml`, `tests/test_release_workflow.py`, `tests/test_api_name_rule.py`, `tests/test_secrets_api.py`, `tests/test_seam_routes_403_sweep.py`, `tests/test_credential_gate.py`, `the_one/agents.md`
- New: `tests/_api_routes.py`, `tests/test_api_routes_helper.py`
- Records: new files under `.doodlebug/results/` from the two gate runs
- Sortie artifacts: this log and the leg status

**Gate** (`DOODLEBUG_RUN_LABEL=agent:developer make gate`, variable unset, exit 0). Unit 14881 passed, 17 skipped in 197 s: leg 1's 14877 plus 4 new tests, with the same 17 skips by name. Browser `rc=0 total=87s lanes=3 engines=chromium,webkit failed=-`.
- query: the sentence given in the hand-off (ninety packages moved; sign-in, live chat streaming, form validation, stored keys and MCP sign-ins, knowledge search and file watching could break)
- `standard gate: capped: 100 item(s) of at most 100 (floor 38, edited 0, ranked 62)`
- `standard gate: left out: ranked 211 file(s) not reached of 266`
- `standard gate: engines: chromium,webkit (engine harness changed: Makefile, pyproject.toml, scripts/run-tests.sh (+1 more))`
- `standard gate: ran 100 browser test item(s) (floor 38, edited 0, ranked 62); nothing more to run`
- Fingerprint before and after: `1dddc2b36244de4c85a81e607aabaefd12b23dd9592d22b03dc48bed08e1d721`.

**Verified**:
- AC1: read back in `pyproject.toml`; the `watchfiles` and `urllib3` comments the move made wrong are corrected.
- AC2, AC3: `uv lock --check` passes; no `[options]` block; the name and version changes equal the trial's 92 lines; newest upload 2026-12-18; no held package moved.
- AC4: `tests/test_api_routes_helper.py`; the seam set the 403 sweep expects is unchanged.
- AC5: the option is set and `pytest-asyncio>=1.5`. One intermittent warning (`aiosqlite` worker, "Event loop is closed") showed in both gate runs, on a different test each time, and in neither of leg 1's two logs; the trial's run on the old packages has it too, so it is not new with this move.
- AC6, AC7: written by the old set, read by the new from a copy: all nine encrypted columns, the three files, chat and document search, and an expired MCP sign-in refreshed against a loopback stub (`POST /token`, then 200) with the new token stored.
- AC8: with self-configuration on, everything a mock model received in a run that calls all four of its tools (tool schemas and results) is byte-identical on both sets, as are the built-in tool and OpenAPI schemas; platform prompt fingerprint `534eba71...` unchanged.
- AC9: `api.anthropic.com` 401, `api.openai.com` 401, `openrouter.ai` 401 through `httpx2` 2.18.1, one request each.
- AC10: AppImage and `.deb` built; frozen `doctor` PASS; one WebSocket to the frozen app: `join` answered with `join_failed`, closed with 1000.
- AC12: `pip-audit` on the release closure: "No known vulnerabilities found, 1 ignored".
- AC13: the new test in `tests/test_release_workflow.py`.
- AC14: `the_one/agents.md` "Held packages"; no quoted old version found in `CLAUDE.md` or `ci/README.md`.

**Falsified** (in memory and in scratch copies of the workflows): both helper tests fail with a walk that skips included routers; the audit test fails for each file with the flag removed, a second id added, or the squawk comment gone.

**For AC11**: `pyobjc` 12.2 to 13.1, `pythonnet` 3.1.0 to 3.2.1, `pywin32` 311 to 312, `pywinpty` 3.0.5 to 3.1.2; `cryptography` 51, `uvicorn` 0.58, `websockets` 17.4.

**Not covered**: the Linux desktop window was never opened on `pygobject` 3.58.2 (no display; the build log warns that hidden import `gi._option` was not found).

## Deviations
- AC8: the trial's agent-side dump was not saved, so it was rebuilt as a scratch script that drives the real app with a mock provider; the trial's two other probes ran as they were.
- The second, plain `uv lock` said it ignored the existing lockfile and resolved again; the result still equals the trial's list.
- AC12: `pip-audit` asks PyPI for advisories, a request the hand-off's list of approved outward steps did not name.
- The first gate run failed one unit test, `test_api_app_guard`: the new helper test named its toy routers `router`, which the guard reads as the API router. Renamed; the second run is the gate above.
- AC10: stopping the AppImage by its recorded PID left the app it launched running. It was identified by its scratch data directory and port and stopped; the check script's cleanup was not enough.
- `the_one/agents.md`: also removed a `tzdata<2026.5` ceiling that `pyproject.toml` no longer has.

---

## Flight Director Notes
- 2026-12-23: Charter agreed by the operator, including one full browser run in both engines for this sortie.
- 2026-12-23: Qualification: one outcome and one cluster of decisions. Network isolation by default is a separate concern, kept here as the first step because moving packages changes which library carries traffic, and that caused both sortie 33 breaches.
- 2026-12-23: Before design, a research spike tries the full upgrade in a scratch worktree, with every test run isolated. Nothing from it is kept.
- 2026-12-23: Spike result: the full set would have broken MCP sign-in refresh (`mcp` 2.4) and embedding of longer text (`model2vec` 0.10 and later), so both are held under the charter's "real code changes" rule, and `readability-lxml` 0.9 for its LGPL `chardet` pin. A second round on the exact held set found only two test failures and no change in what models see.
- 2026-12-23: Correction to sortie 33's closing message: PRs #459 and #460 did have a check, `pr-lint`, and it failed. The cause is the known `pillow` advisory, red on every PR since 2026-12-22, not those changes. DD10 asks the operator what to do.
- 2026-12-23: Architect review: approve with changes (2 high, 6 medium, 3 low), all taken. The high ones: `full` mode never opens a window (DD8 now uses `lifecycle`), and a per-test guard would break three tests (DD4 installs it once). No second round: the changes follow the Architect's own fixes, except that a missing `unshare` on Linux now fails instead of warning (my answer to their question); leg 1 gets its own design check.
- 2026-12-23: Gate re-check: still one cluster of decisions and two legs.
- 2026-12-23: Operator approved the spec, including: pushing the sortie branch and running the Windows and macOS package workflows on it (DD8), skipping `CVE-2026-137940` in the PR and release audits (DD10), and one request without a credential to each of the three API hosts (DD11).
- Leg 1 risk tier: **high**. It changes the shared test runner and the safety net that keeps tests off the network, so the Developer reviews the design first.
- Leg 2 risk tier: **high** (every page, stored secrets and all three packages). The trial and the Architect already tested its design, so the Developer's design check runs in the same hand-off and stops the leg only for a high or medium finding.
- Commit order for leg 2: the Windows and macOS builds need a pushed branch, so the Flight Director makes one checkpoint commit after leg 2's standard gate, and a second after `make gate-release` and the review.
- Leg 1 design check: 2 high, 5 medium, 4 low, all taken with the Developer's own probed fixes, so no second round. The high ones: refusing `live` items did not work under xdist, and the check for a cut-off socket would have passed without isolation.
