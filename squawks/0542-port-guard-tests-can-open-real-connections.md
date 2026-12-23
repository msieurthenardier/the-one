# Squawk 0542: The port guard's own tests can reach the operator's app

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: —

## Report
The tests that prove unit tests cannot reach ports 8484 and 8485 use real clients. When the guard is missing or broken, they send the request they are meant to refuse, including `POST /api/window/quit`. In sortie 33 this happened while the guard was removed on purpose to falsify the tests: four requests were sent, all timed out, none carried a credential.

## Evidence
- `tests/test_operator_port_guard.py` - `library.get(...)` and `library.post(f"http://localhost:{port}/api/window/quit", ...)` on the default transport.
- `sorties/33-current-claude-and-openai-sdks/flight-log.md`, `move-both-sdks`, Deviations.

## Corrective Action
*(written at completion)*
Suggested: use `library.Client(transport=library.MockTransport(...))` and the async equivalent. The guard patches `Client.send`, which still runs with a mock transport, so the tests prove the same thing.

## Verification
The tests pass. With the guard disabled inside a network namespace, they fail because no `AssertionError` is raised, and the mock transport is what answered.

## Sign-Off
*(written at completion)*
