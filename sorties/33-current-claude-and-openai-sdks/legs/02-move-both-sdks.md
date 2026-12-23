# Leg: move-both-sdks

**Status**: completed
**Flight**: [Current Claude and OpenAI SDKs](../flight.md)

## Objective
Run the app on `anthropic` 2.23.0 and `openai` 3.74.1 with every provider type behaving as today, except where the flight's design decisions say otherwise.

## Context
All of DD1 to DD13 apply; this leg implements every one except the live check. Only what the flight does not say is repeated here.

**Risk tier: high** (credentials, a shared provider interface, many test fakes). The Developer reviews this design before editing.

## Acceptance Criteria

**Versions**
- [ ] `pyproject.toml` has the DD7 ranges and the `truststore>=0.10.5` floor; the lock has `anthropic` 2.23.0 and `openai` 3.74.1; no package outside DD7's list changes version — verify: `uv lock --check`; diff of `uv.lock` package versions against `HEAD`

**Requests**
- [ ] A Claude `complete` and `stream` each send exactly one request, with `anthropic-version: 2026-10-21` and no `temperature`, for all three Claude provider types, even when a caller passes `temperature=0.0` — verify: new wire-level test on `httpx2.MockTransport`
- [ ] OpenAI, OpenRouter and Ollama requests still carry `temperature` as before — verify: existing tests

**Credentials** (each sent header is asserted at the transport)
- [ ] With `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, a broken `ANTHROPIC_PROFILE` and `ANTHROPIC_CUSTOM_HEADERS="Authorization: Bearer LEAK"` all set, a plan and a plan-token request carry only the plan token, before and after a rotation, and an OAuth plan provider with no token constructs and sends nothing — verify: new test
- [ ] With `OPENAI_API_KEY` and `OPENAI_CUSTOM_HEADERS="Authorization: Bearer LEAK"` set, a keyless OpenRouter request carries the placeholder, and a keyed one its own key — verify: new test
- [ ] The clients built in `api.py` (provider test) and `model_listing.py` ignore both custom-header variables too; no SDK client in `the_one/` is constructed without going through the DD3a helper, and none is copied with `.copy(` or `.with_options(` — verify: new tests, one of them static
- [ ] Our own default headers (`anthropic-beta`, `HTTP-Referer`, `X-Title`) still arrive — verify: the same tests

**Errors**
- [ ] SDK-raised errors (a `tools.N` 400, a "thinking ... not supported" 400, a `cache_control` 400, the plan's bare 429, a plan-token 401) produced through the transport still reach the right strip or translation — verify: new test
- [ ] On the OpenAI and OpenRouter providers, `complete` and `stream` errors carry the response body in `str(exc)` as on 2.32.0 (DD12), for a body with `error.metadata.raw`, `{"detail": ...}`, `{"error": "..."}` and plain text; type, `status_code` and `body` are unchanged — verify: new test through the transport
- [ ] An OpenRouter 400 whose `metadata.raw` is a context-length message, on a turn with images, does not strip the images or remember the model as blind; one whose raw text refuses images still does — verify: new test through the transport, falsified once

**Tests stay honest**
- [ ] The operator-port guard refuses 8484 and 8485 through `httpx` and `httpx2`, sync and async — verify: new test
- [ ] Every fake in DD6's list is converted, and a static guard fails if `httpx.` objects are handed to `AsyncOpenAI` / `AsyncAnthropic` in `the_one/`, `evals/` or `tests/` — verify: guard test, falsified once
- [ ] `test_openrouter_wire_level.py` and `TestNoNetworkOnResolvePath` cover both libraries, and wire tests assert the request was captured — verify: the tests

**Packaged app**
- [ ] `_probe_llm_providers` runs one `complete` and one `stream` per SDK on a fake transport, with no network and no real credential, and never raises — verify: `tests/test_doctor.py`; `.venv/bin/the-one doctor` passes
- [ ] The Linux package builds and its `doctor` passes the `llm providers` probe — verify: `packaging/linux/build.sh`, then run the packaged `doctor`

**Evals and docs**
- [ ] Claude providers record `temperature: None`; comparing a new Haiku run with an old baseline is refused, and a local-model-only comparison is not — verify: `tests/test_evals_models.py`, `tests/test_evals_baseline.py`
- [ ] `CLAUDE.md` states the 5-day soak and the waiver (DD9); `SECURITY-MODEL.md`, `evals/README.md` and `the_one/agents.md` match the new behaviour; the flight log holds the DD13 release notes — verify: read
- [ ] `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes, and `pip-audit` shows only the known `pillow` advisory — verify: output in the flight log

## Implementation Guidance
- **Order.** Extend the port guard first, on the old SDKs. Then edit `pyproject.toml` and lock. Use `uv lock --upgrade-package anthropic==2.23.0 --upgrade-package openai==3.74.1` with `--exclude-newer 2026-12-19T00:00:00Z`, then a plain `uv lock` to drop the `[options]` block that flag writes; check the versions did not move. Then `uv sync --all-extras --frozen`. The repo `.venv` is shared with the running app only if that app runs from this checkout; confirm none does before syncing.
- **The helper (DD3a).** One small module in `the_one/llm/`, importing neither SDK at module level: `api.py` and `model_listing.py` import the SDKs lazily, and a dev install may lack them. Tests replace the `anthropic` module through `sys.modules` with mocks, so the helper must tolerate a mock client.
- **`_custom_headers`** must be reset before the first request and must keep our own default headers. The SDK merges it last in `default_headers`, so an empty mapping would drop `anthropic-beta`.
- **Module sizes.** `api.py` (4866) and `diagnostics.py` (1385) are at their ceilings and `anthropic_provider.py` is at 744 of 800. Keep the first two line-neutral; new logic goes in new modules under `the_one/llm/`. Do not raise a ceiling.
- **Signature.** `test_plan_wrappers_keep_parent_signature` requires the plan wrappers' defaults to equal the parent's, so change `temperature` to `float | None = None` on all of them together. `LLMProvider`'s own default stays `0.0`.
- **Temperature tests.** Tests that use a `temperature` 400 to drive the strip loop lose their trigger. Keep what they prove (one strip per key, no loop, no retry after a yielded chunk) by driving it with `cache_control` or `thinking`; do not just delete them. Files that pin temperature on Claude, strip tests and plain value pins alike: `test_anthropic_provider.py`, `test_anthropic_prompt_caching.py`, `test_anthropic_thinking_model.py`, `test_streaming.py`, `test_llm_provider_cross_provider_conformance.py`, `test_empty_assistant.py` (exact kwargs dict) and `test_evals_models.py` (the plan-token value becomes `None`; its Ollama assertion stays).
- **`doctor`.** Provider constructors read environment keys. Pass dummy values explicitly and swap in the fake transport, so a real key on the machine is never used. Do not call `OpenRouterProvider.complete`: it fetches model limits over real `httpx`.
- **Packaging.** The build stages the working tree. Its output goes under the scratchpad through `M32_BUILD`, never the repo. Do not start the packaged app's window or server; run `--appimage-extract-and-run doctor` only, with a scratch `THE_ONE_DATA_DIR`. Judge the `llm providers` line; report any other failing line without fixing it. The build image is not cached, so the first build downloads it. If Docker cannot mount the scratchpad, use a new scratch directory under `$HOME` for `M32_BUILD` and remove it afterwards.
- **Also search for** `X-Api-Key` expectations on Claude requests, `"<0.97"`, `0.96.0`, and the stale comments listed in the flight's Technical Approach.
- **Not in this leg:** other package updates, new SDK features, new stop reasons, eval runs, any live call. Report anything found there instead of fixing it.

## Citation Audit
Checked at `c79bbc3c`, before leg 1 (which changes no source).

- `the_one/llm/anthropic_provider.py::_build_client` - returns `AsyncAnthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))` - verified
- `the_one/llm/anthropic_plan_provider.py::_before_request` - returns early on `self._access_token is not None` - verified
- `the_one/llm/openrouter_provider.py::OpenRouterProvider.__init__` - builds its own client, never calls `super().__init__()` - verified
- `the_one/llm/model_listing.py::_plan_bearer_client` - takes the `anthropic` module as a parameter so tests can substitute it - verified
- `tests/test_anthropic_provider.py::test_plan_wrappers_keep_parent_signature` - compares parameter defaults - verified
- `evals/models.py::effective_values` - reads the `stream` signature default - verified
- `the_one/diagnostics.py::_probe_llm_providers` - imports provider modules only; a failure is a hard fail only when frozen - verified

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow.
