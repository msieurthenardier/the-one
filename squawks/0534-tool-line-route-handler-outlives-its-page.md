# Squawk 0534: A sub-agent tool-line test's route handler outlives its page

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
The v1.6.0 release gate (`make gate-release`, both engines, branch `release/v1.6.0`) failed on one error in the `chats` lane. The error was at the setup of `tests/browser/test_flow_chats_subagent_tool_line.py::test_a_handle_the_map_lacks_reads_the_list_once_more_then_says_it_is_gone`: `TargetClosedError: BrowserContext.new_page: "Route.fetch: Request context disposed."`, with Playwright's hint "Consider awaiting `page.unroute_all(behavior='ignoreErrors')`". The traceback is in the previous test's handler. `test_the_header_counts_live_and_after_the_turn_and_after_a_reload` routes every `/subagents` read through `serve`, which calls `route.fetch()`. The dock keeps re-reading `?current=1`, so a read can arrive while the page is closing, and its error lands in the next test's setup. This is a teardown race in the test, not a product defect. Every other case of the gate passed: 5,681 cases, 7 skipped.

## Evidence
- `tests/browser/test_flow_chats_subagent_tool_line.py:342` — `def serve(route) -> None: resp = route.fetch()`, routed at `:355`, never unrouted.
- The gate's `chats` lane: `225 passed, 1 error`. The doodlebug record is `.doodlebug/results/branch-release-v1.6.0-6da099d5-20261221t154327z-e2de620a.json`.

## Corrective Action
*(written at completion)*

Suggested: end the test, in a `try`/`finally`, with `page.unroute_all(behavior="ignoreErrors")`. The same applies to any other test in the file whose handler calls `route.fetch()`.

## Verification
The file passes in both engines repeated (for example 5 runs through `scripts/run-tests.sh`), with no setup error in the test after the routed one.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
