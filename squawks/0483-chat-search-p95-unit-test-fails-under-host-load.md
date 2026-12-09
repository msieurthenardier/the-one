# Squawk 0483: Chat search p95 unit test fails under host load

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-08
**Completed**: —

## Report
Found mid-flight in Mission 39 Flight 4, during the DD10 landing pass.
- `THE_ONE_TEST_NETNS=1 make test-unit` (xdist) gave 1 failed, 13,268 passed.
- The failure was
  `tests/test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms`.
- The host's load average was about 23-27, from another project's docker self-test.
- The test passed alone on a rerun (12.9 s), and in the flight's four other unit runs.

The test asserts an absolute wall-clock p95 in the unit tier, so the unit gate can fail with
no code change. The flight changed only the Makefile and docs.

## Evidence
- `tests/test_chat_search_api.py:test_search_p95_over_a_thousand_chats_is_under_300_ms`
  times 35 searches over 1,000 chats with `time.perf_counter()` and ends with
  `assert p95 < 0.3, p95`.
- Under xdist on a loaded host, the worker's CPU share falls, and so does the measured p95.

## Corrective Action
*(written at completion)* Choose one at completion: a load-tolerant bound, a measure
relative to a baseline query, or moving the timing check behind a perf marker outside the
unit tier. Keep the functional assertions in the unit tier.

## Verification
*(written at completion)*

## Sign-Off
*(written at completion)*
