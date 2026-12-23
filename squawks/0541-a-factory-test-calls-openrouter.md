# Squawk 0541: A factory unit test calls the real OpenRouter

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: —

## Report
`test_factory_resolves_openrouter_provider` builds an agent on `https://openrouter.ai/api/v1` without stubbing the model-limit lookup, so the factory sends `GET /models` with the dummy key `sk-stored`. The lookup's failure is swallowed, so the test passes with or without a network. It reaches the internet on any run outside a network namespace. Found by the sortie 33 debrief (by reading, not by capturing traffic).

## Evidence
- `tests/test_factory_openrouter.py::test_factory_resolves_openrouter_provider` - `base_url="https://openrouter.ai/api/v1"`, no stub for the lookup.
- `the_one/agent/factory.py` - `_lookup_context_window(llm)` in `AgentFactory.create`.
- `the_one/llm/openrouter_provider.py::_resolve_max_context_tokens` - calls `openrouter_api.get_model_limits`.

## Corrective Action
*(written at completion)*
Suggested: stub `openrouter_api.get_model_limits` in the test. A suite-wide guard against non-loopback connections needs design and is a sortie 33 debrief recommendation, not this squawk.

## Verification
The test passes with an `httpx` transport that fails on any request, and fails with the stub removed (inside a network namespace).

## Sign-Off
*(written at completion)*
