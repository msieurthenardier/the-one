# Squawk 0542: The port guard's own tests can reach the operator's app

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
The tests that prove unit tests cannot reach ports 8484 and 8485 use real clients. When the guard is missing or broken, they send the request they are meant to refuse, including `POST /api/window/quit`. In sortie 33 this happened while the guard was removed on purpose to falsify the tests: four requests were sent, all timed out, none carried a credential.

## Evidence
- `tests/test_operator_port_guard.py` - `library.get(...)` and `library.post(f"http://localhost:{port}/api/window/quit", ...)` on the default transport.
- `sorties/33-current-claude-and-openai-sdks/flight-log.md`, `move-both-sdks`, Deviations.

## Corrective Action
*(written at completion)*
Suggested: use `library.Client(transport=library.MockTransport(...))` and the async equivalent. The guard patches `Client.send`, which still runs with a mock transport, so the tests prove the same thing.

Done differently: an `answered` fixture replaces `HTTPTransport.handle_request` and `AsyncHTTPTransport.handle_async_request` with a stub that answers 200 and records. The calls are unchanged, so the tests still cover the module-level `library.get` / `library.post`, which take no `transport` argument. The refusal tests also assert nothing reached the stub. `test_other_ports_are_untouched` now asserts that a sync and an async request to port 9 pass the guard and reach the stub.

Files: `tests/test_operator_port_guard.py`.

## Verification
The tests pass. With the guard disabled inside a network namespace, they fail because no `AssertionError` is raised, and the mock transport is what answered.

All runs used `THE_ONE_TEST_NETNS=1` through `scripts/run-tests.sh`. With the fix: 10 passed. Falsified: yes, inside the namespace with `_OPERATOR_PORTS` in `tests/conftest.py` emptied by editing, all 8 refusal tests failed with `DID NOT RAISE`, and a temporary print showed the stub answering each one; the 2 other-port tests passed. Both temporary edits were removed (`tests/conftest.py` has no diff). The gate (query, `standard gate:` lines, counts and fingerprints) is recorded in [squawk 0543](0543-crew-prompts-isolate-only-browser-runs.md).

## Sign-Off
**Reviewer**: independent Reviewer (Haiku tier: tests only). No findings.
**Verdict**: confirmed
**Commit**: branch `squawk/turnaround-2026-12-23`
