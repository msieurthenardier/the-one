# Squawk 0525: The mock provider cannot end a run with an error

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-20
**Completed**: —

## Report
`MockProvider` scripts replies, streaming and latency, but it has no option to raise a provider error. So no test can drive a sub-agent (or a chat turn) to a real `error` ending on the mock. Mission 41 Flight 2's leg 3 tested the error view with a mocked detail-route answer. Its leg 4 screenshot faked "ended with an error" by rewriting a list answer. The first real error ending was seen only in the operator's HAT, as a plan refusal. Flight 3's background-failure cases need one.

## Evidence
- `the_one/llm/mock.py` `MockProvider` docstring: options `response`, `responses`, `stream_chunks`, `delay_ms`, `input_tokens` and so on; no error option.
- `missions/41-sub-agents/flights/02-seeing-and-stopping-them/flight-log.md`, leg 3 and leg 4 entries ("the mock provider cannot fail").

## Corrective Action
*(written at completion)*

Suggested: an optional per-response key (for example `"error": "message"`) that makes `complete` and `stream` raise the provider error type the agent loop already translates, documented in the docstring beside the others. Dev-mode only, like the provider itself. If raising needs a new error type or a change to how the loop classifies errors, escalate.

## Verification
A unit test drives one sub-agent with the new key and reads its row as `error` with the message as its `reason`. Existing mock tests pass unchanged.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
