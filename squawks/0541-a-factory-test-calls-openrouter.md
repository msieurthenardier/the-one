# Squawk 0541: A factory unit test calls the real OpenRouter

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
`test_factory_resolves_openrouter_provider` builds an agent on `https://openrouter.ai/api/v1` without stubbing the model-limit lookup, so the factory sends `GET /models` with the dummy key `sk-stored`. The lookup's failure is swallowed, so the test passes with or without a network. It reaches the internet on any run outside a network namespace. Found by the sortie 33 debrief (by reading, not by capturing traffic).

## Evidence
- `tests/test_factory_openrouter.py::test_factory_resolves_openrouter_provider` - `base_url="https://openrouter.ai/api/v1"`, no stub for the lookup.
- `the_one/agent/factory.py` - `_lookup_context_window(llm)` in `AgentFactory.create`.
- `the_one/llm/openrouter_provider.py::_resolve_max_context_tokens` - calls `openrouter_api.get_model_limits`.

## Corrective Action
*(written at completion)*
Suggested: stub `openrouter_api.get_model_limits` in the test. A suite-wide guard against non-loopback connections needs design and is a sortie 33 debrief recommendation, not this squawk.

Done: the test stubs `openrouter_api.list_models`, not `get_model_limits`. The factory makes a second `GET /models` through the capability lookup, which the suggested stub would have left in place; both lookups go through `list_models`. The `httpx` and `httpx2` transports, sync and async (the sync one added after review), refuse and record any request, and the test asserts the record is empty (the factory swallows lookup errors, so a raise alone would not fail it) and that the lookup got the decrypted key. The file holds only this one test.

Files: `tests/test_factory_openrouter.py`.

## Verification
The test passes with an `httpx` transport that fails on any request, and fails with the stub removed (inside a network namespace).

All runs used `THE_ONE_TEST_NETNS=1` through `scripts/run-tests.sh`. With the fix: 1 passed. Falsified: yes, with the `list_models` stub removed the test failed on `sent == []`, showing two `GET https://openrouter.ai/api/v1/models` requests stopped at the transport. Stub restored. After the review fix (sync transport patched too): 1 passed, ruff check and format check clean; not falsified again. The gate (query, `standard gate:` lines, counts and fingerprints) is recorded in [squawk 0543](0543-crew-prompts-isolate-only-browser-runs.md).

## Sign-Off
**Reviewer**: independent Reviewer (Haiku tier: tests only). One non-blocking finding, the sync transport left unpatched, was fixed after the review; the Flight Director read that change, and it was not re-reviewed.
**Verdict**: confirmed
**Commit**: branch `squawk/turnaround-2026-12-23`
