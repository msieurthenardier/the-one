# Squawk 0483: Chat search p95 unit test fails under host load

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-08
**Completed**: 2026-12-22

## Report
Found mid-flight in Mission 39 Flight 4, during the DD10 landing pass.
- `THE_ONE_TEST_NETNS=1 make test-unit` (xdist) gave 1 failed, 13,268 passed.
- The failure was
  `tests/test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms`.
- The host's load average was about 23-27, from another project's docker self-test.
- The test passed alone on a rerun (12.9 s), and in the flight's four other unit runs.

The test asserts an absolute wall-clock p95 in the unit tier, so the unit gate can fail with
no code change. The flight changed only the Makefile and docs.

**Added 2026-12-12 (sortie 27 debrief):** it recurred twice, and a second chat-search test joined it.
- Two leg-4 `make gate` runs stopped in their unit phase at host load 35-45, from another project.
  - p95 readings: 0.85 s, then 0.48 s alone at load 36, against 0.3 s.
  - `tests/test_chat_search_backfill.py::test_lifespan_backfills_and_stops_the_task` failed in the second gate and passed alone.
- Neither test was touched by the sortie, and both passed on a quiet host.
- Because `make gate` stops on the first failure, the browser phase never ran. The leg's gate waited hours for a quiet host.
- The corrective action should look at the backfill test's wait too: it is probably a fixed timeout or a poll bound. Read it before choosing a fix.

## Evidence
- `tests/test_chat_search_api.py:test_search_p95_over_a_thousand_chats_is_under_300_ms`
  times 35 searches over 1,000 chats with `time.perf_counter()` and ends with
  `assert p95 < 0.3, p95`.
- Under xdist on a loaded host, the worker's CPU share falls, and so does the measured p95.

## Corrective Action
The operator chose the fix. No product code changed. Files touched:
`tests/test_chat_search_api.py`, `tests/test_chat_search_backfill.py` and `the_one/agents.md`.

**A. The p95 test** (`tests/test_chat_search_api.py`), now
`test_search_cpu_p95_over_a_thousand_chats_is_under_1_s`:
- The limit is 1 s (was 0.3 s). It is a regression alarm, not the product target;
  `scripts/chat_search_timing.py` still states the 300 ms target.
- It measures `time.process_time()`, not wall-clock time, so waiting for a busy host does
  not count. The workload and the functional assertions are unchanged.

**B. The backfill test** (`tests/test_chat_search_backfill.py::test_lifespan_backfills_and_stops_the_task`):
- No log of the original failure message was found, so the cause comes from reading the test
  and reproducing it. It had two fixed time bounds, and neither is a product defect:
  - `asgi_lifespan.LifespanManager` defaults to 5 s for startup and for shutdown of the
    whole real app.
  - A poll of 200 rounds of 0.05 s (about 10 s) for the backfill to finish.
- Both `LifespanManager` timeouts are now 60 s.
- The poll is replaced by a wait on the backfill task itself (ceiling 60 s). The test now
  also asserts that the lifespan started that task. The other assertions are unchanged.

**C. The live doc.** `the_one/agents.md` (chat search, "Timing") said the unit test pins
`search` p95 under 300 ms. It now states the CPU-time limit of 1 s and leaves the 300 ms
product target to `scripts/chat_search_timing.py`. No live doc or guard named the old test.
The records under `sorties/` keep the old name.

## Verification
**Measurements by the Flight Director** (2026-12-22, load 20-24, the test's own body, two runs):
- Wall median / p95 / max: 256 / 289 / 315 ms and 269 / 307 / 344 ms.
- CPU median / p95 / max: 254 / 273 / 284 ms and 257 / 279 / 287 ms.
- Mission 38 Flight 2 recorded about 237 ms p95.

**`process_time` counts the database thread:** a scratch script ran a heavy query through
`aiosqlite`: process 0.590 s, event-loop thread 0.000 s, wall 0.573 s.

**A, the alarm still fires:** with temporary extra database work in 3 of the 35 measured
searches, the test failed with a p95 of 2.57 s against 1.0 s. The extra work was then removed.

**B, reproduction with the old test** (temporary delays in the test, since removed):
- A 6 s delay in `init_db`: `TimeoutError` from `LifespanManager`.
- A 15 s delay before the backfill: failed on `indexing is False`.

**B, the new test:**
- Passes under both delays.
- Falsified three ways: backfill not started (fails "the lifespan did not start the
  backfill"); backfill indexes nothing (fails on the empty result list); backfill not stopped
  at shutdown (fails on `_task is None`).

**Covering tests:** both chat search files, 26 passed; after the review fixes, those two files
with the test-history catalog, gate-select and shell-write-hook files, 262 passed. `ruff check` and `ruff format --check`
are clean.

**Standard gate** (`THE_ONE_TEST_NETNS=1 make gate`, exit 0): unit tier 14734 passed, 17 skipped.
- `standard gate: capped: 0 item(s) of at most 100 (floor 0, edited 0, ranked 0)`
- `standard gate: engines: chromium`
- `standard gate: query: Chat search unit tests changed: the search timing alarm now measures CPU time with a 1 s limit, the lifespan backfill test waits on the backfill task, and agents.md states the new limit; chat search, the startup backfill and agents.md doc pins could be affected`
- `standard gate: ranked: none (no browser-relevant change)`
- `standard gate: no browser tests selected (no browser-relevant change)`

Tree fingerprint before and after the gate:
`870c303466de7463da538c60a517bfccabcfc6da7e5be7a80545e31ea297e9ab`.
This is the run after the review fixes.

## Sign-Off
**Reviewer**: independent Reviewer (Haiku tier: no security-sensitive surface). One blocking finding (the old limit in `the_one/agents.md`) was fixed and re-reviewed. Noted and left as is: the test's percentile index picks sample 33 of 35, slightly below a true p95, which does not matter against a 1 s alarm.
**Verdict**: confirmed
