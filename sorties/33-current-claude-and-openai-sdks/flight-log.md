# Flight Log: Current Claude and OpenAI SDKs

**Flight**: [Current Claude and OpenAI SDKs](flight.md)

## Leg Progress

### plan-token-check
**Status**: landed
**Started**: 2026-12-23T16:00Z
**Completed**: 2026-12-23T16:01Z
**Changed**: No source change. One live Haiku 4.5 message sent with the eval plan token on `anthropic` 2.23.0. The API accepted it on version `2026-10-21`.
**Files**: `legs/01-plan-token-check.md` (status), `flight-log.md` (this entry). The script and its output are in the session scratchpad (`plan-token-check.dCDUox/`), outside the repo.
**Verified**:
- Offline first, with a fake `httpx2` transport and a dummy token (200, 401, 400, 429, connection error): one request per case; an error message echoing the token was printed redacted.
- Live, one run, `max_retries=0`, every `ANTHROPIC_*` variable cleared. Request to `https://api.anthropic.com/v1/messages` with `anthropic-version: 2026-10-21`, `anthropic-beta: oauth-2025-04-20`, the plan token as bearer, no `x-api-key`, no `temperature`.
- Outcome: status 200, reply `'OK.'`, model `claude-haiku-4-5-20251001`, `stop_reason: end_turn`.
- The script read the token from its file; a search of the live output for the token prefix finds nothing.
- `git status --short` shows only this sortie directory (untracked).
- No gate or tests run: the leg changes no source.

### move-both-sdks
**Status**: landed
**Started**: 2026-12-23T16:04Z
**Completed**: 2026-12-23T16:28Z
**Changed**: `anthropic` 0.96.0 to 2.23.0 and `openai` 2.32.0 to 3.74.1 (with `jiter` 0.14.0 to 0.21.0, `truststore` 0.10.4 to 0.10.5, `distro` removed). DD1 to DD13 implemented, the live check apart.

**Files**:
- New: `the_one/llm/_sdk_clients.py`, `_openai_errors.py`, `_sdk_probe.py`; `tests/_sdk_wire.py`, `test_sdk_client_guard.py`, `test_sdk_credentials.py`, `test_sdk_errors.py`.
- Code: `the_one/diagnostics.py`, `interfaces/web/api.py`, `llm/anthropic_provider.py`, `anthropic_plan_provider.py`, `model_listing.py`, `openai_provider.py`, `openrouter_provider.py`, `evals/judge.py`, `pyproject.toml`, `uv.lock`.
- Docs: `CLAUDE.md`, `SECURITY-MODEL.md`, `evals/README.md`, `the_one/agents.md`.
- Tests changed: `conftest.py`, `fixtures/scripted_transport.py`, `fixtures/tool_schemas.py`, and `test_anthropic_prompt_caching`, `test_anthropic_provider`, `test_anthropic_thinking_model`, `test_doctor`, `test_empty_assistant`, `test_evals_freeze`, `test_evals_models`, `test_evals_outcomes`, `test_gleepglorp_proposals_continuation`, `test_history_repair`, `test_image_providers`, `test_image_wire`, `test_llm_provider_cross_provider_conformance`, `test_model_catalog_integration`, `test_openai_provider`, `test_openrouter_provider`, `test_openrouter_wire_level`, `test_operator_port_guard`, `test_output_limits`, `test_provider_api`, `test_stop_reason`, `test_streaming`.

**Verified**:
- Versions: `uv lock --check` passes; only the five packages above changed.
- Requests, credentials, errors: new transport-level tests (`test_sdk_credentials.py`, `test_sdk_errors.py`, additions to `test_provider_api.py`); static guards in `test_sdk_client_guard.py`; port guard in `test_operator_port_guard.py`.
- Evals: `test_evals_models.py`, `test_evals_baseline.py`, `test_evals_compare_models.py`.
- `ruff check` and `ruff format --check` clean. Module sizes: `api.py` 4866, `diagnostics.py` 1380, `anthropic_provider.py` 736; no ceiling raised.
- Source `the-one doctor` (scratch data dir, loopback only): `llm providers: OK - all 6 provider modules importable; SDK requests ok`, RESULT: PASS.
- Linux package: `packaging/linux/build.sh` with `M32_BUILD` in the scratchpad built the AppImage and `.deb`. AppImage `--appimage-extract-and-run doctor` (loopback only, scratch data dir, no display): `llm providers: OK - all 6 provider modules importable; SDK requests ok`, RESULT: PASS.
- `pip-audit --skip-editable`: one advisory, `pillow` 13.0.0 CVE-2026-137940 (the known one).
- Gate, exit 0. Unit tier 14813 passed, 17 skipped. `PARALLEL_RESULT rc=0 total=71s lanes=3 engines=chromium,webkit failed=-`.
  - `standard gate: capped: 100 item(s) of at most 100 (floor 38, edited 0, ranked 62)`
  - `standard gate: left out: ranked 212 file(s) not reached of 266`
  - `standard gate: engines: chromium,webkit (engine harness changed: pyproject.toml, uv.lock)`
  - `standard gate: query: Claude, OpenAI and OpenRouter providers run on new SDK versions: chat replies and streaming, tool calls, thinking, provider test connection and model list in the provider form, plan token sign-in, and provider error messages shown in a chat could break`
  - `standard gate: ranked: doodlebug 0.5.0 (fused), 266 files ranked, 0 without vectors`
  - `standard gate: ran 100 browser test item(s) (floor 38, edited 0, ranked 62); nothing more to run`
- Tree fingerprint before and after the gate: `9bffa73ee54bb4b94517302e7a60c275bbe515b9fc2f83b964f1f5ee64a2a9bc` (unchanged). 1-minute load before the gate 1.90.

**Falsification** (code broken on purpose, then restored):
- Yes: port guard without `httpx2` (the four `httpx2` cases failed); custom-header reset removed (credential, model-list, provider-test tests failed); plan placeholder removed (no-token tests failed); `full_error_text` disabled (body tests and the context-length image test failed); a direct construction, a `.with_options(` call and an `httpx` client handed to an SDK (each static guard failed).
- No: the no-`temperature` wire test, the strip and plan-translation tests in `test_sdk_errors.py`, the image-refusal-still-strips test, and the new `test_doctor.py` tests.

**Deviations**:
- `tests/test_evals_freeze.py`: the `judge.py` digest was re-pinned, with a comment. DD1 changes `judge.py`, which that test freezes; the leg did not list it.
- `tests/test_output_limits.py`: 2.23.0 no longer lists `claude-opus-4-1-20250805` in `MODEL_NONSTREAMING_TOKENS`, so a non-streaming call for that id is no longer clamped to 8192 (it sends the looked-up ceiling, at most 21333). The test now uses `claude-opus-4-20250514`, which the map still holds. Chats stream and are not clamped.
- New test helper `tests/_sdk_wire.py`.
- Breach: falsifying the port guard let four unguarded `httpx2` test requests try `127.0.0.1:8484` and `:8485` (`GET /api/live`, and `POST /api/window/quit` for `localhost`). The observed failure was a connect timeout, `ss` showed no Linux-side listener afterwards, and no credential was sent.
- Breach: the first provider test run after the SDKs moved, before the fakes were converted, ran outside a network namespace. `test_openrouter_wire_level.py` then patched only `httpx`, so four chat requests reached `openrouter.ai` with dummy keys and the message "hi". All later test runs were loopback-only.
- `uv sync --all-extras --frozen` removed `coverage` 7.18.0, `tree-sitter` 0.25.2 and `tree-sitter-javascript` 0.25.0 from `.venv` (not in the lock); they were reinstalled at those versions.
- The package build leaves the Docker image `m32/linux-build:f2` on this host.
- Gate run records under `.doodlebug/results/` are left untracked.

**Release notes (DD13)**:
- Claude API keys now travel as `Authorization: Bearer`. This matters behind a gateway that reads `X-Api-Key`.
- A Claude provider with no key no longer falls back to `ANTHROPIC_AUTH_TOKEN`.
- Claude requests carry no `temperature`; older Claude models run at the API's default.
- Claude, OpenAI and OpenRouter connections now verify TLS against the operating system's trust store (`SSL_CERT_FILE` overrides).
- Error text is new: everywhere for Claude, and in the provider test and model list for OpenAI.

**Out of scope, not fixed**:
- Some existing tests let the OpenRouter context lookup reach the real `openrouter.ai` over `httpx` when run outside a network namespace.

### move-both-sdks: Review fixes
**Completed**: 2026-12-23T16:35Z
**Changed**: Three minor review findings.
- `the_one/agents.md`: corrected the `httpx` / `httpx2` sentence. `SECURITY-MODEL.md` was checked and needs no change.
- `tests/test_doctor.py`: the "SDK requests ok" assertion moved into `test_ok_when_all_modules_importable`; the duplicate test removed.
- `tests/test_sdk_errors.py`: `test_status_errors_carry_the_body` cut from 16 cases to 10 (four bodies on `OpenAIProvider`, `metadata.raw` on `OpenRouterProvider`, both modes).

**Verified**:
- The two edited test files: 124 passed. `ruff check` and `ruff format --check` clean.
- Gate, exit 0. Unit tier 14806 passed, 17 skipped (seven cases fewer, as removed). `PARALLEL_RESULT rc=0 total=67s lanes=3 engines=chromium,webkit failed=-`.
  - `standard gate: capped: 100 item(s) of at most 100 (floor 38, edited 0, ranked 62)`
  - `standard gate: left out: ranked 212 file(s) not reached of 266`
  - `standard gate: engines: chromium,webkit (engine harness changed: pyproject.toml, uv.lock)`
  - `standard gate: query: Claude, OpenAI and OpenRouter providers run on new SDK versions: chat replies and streaming, tool calls, thinking, provider test connection and model list in the provider form, plan token sign-in, and provider error messages shown in a chat could break`
  - `standard gate: ranked: doodlebug 0.5.0 (fused), 266 files ranked, 0 without vectors`
  - `standard gate: ran 100 browser test item(s) (floor 38, edited 0, ranked 62); nothing more to run`
- Tree fingerprint before and after the gate: `bd60de9375c28ff9a851ed253550c5a0ad30574c320c202eea294efa1b9797b6` (unchanged).

### live-check
**Status**: completed
**Started**: 2026-12-23T16:36Z
**Completed**: 2026-12-23T17:04Z
**Changed**: No source change. The operator used real accounts on a scratch instance (port 8493, scratch data and working directories) running commit `0383ec3c`.

**Results** (operator's screen, checked against the saved chats and the server log):
- Connection and live model list: all three accounts pass. The operator connected them; the Flight Director then ran the test and list calls for each.
- Claude plan, Haiku 4.5: replies, `current_time` and `python_exec` calls. No thinking, as designed for a fixed-budget model.
- Claude API key, Haiku 5.5 and Opus 5.6: replies, thinking before and after tool calls, web tools, and three sub-agents with their results collected.
- OpenRouter, `nvidia/nemotron-3.5-lightning:free`: replies and a `current_time` call. No thinking shown: the OpenRouter provider has never read reasoning text from replies.
- Made-up Claude key: `401 invalid x-api-key (...)` in the provider test and model list. The key is in neither the reply nor the log. Run by the Flight Director.
- Log: no `temperature` retry, no credential. Every error was the provider's answer, listed next.

**Provider errors seen, none caused by the SDK move**:
- Claude plan with Sonnet 5.6: a bare 429, translated to our "Your Claude plan didn't allow this request" message. The new SDK's error text still reaches that translation.
- OpenRouter: 429 from two overloaded free models, and a 402 from a paid model picked by mistake. The full upstream cause was kept in the error (DD12).
- Claude plan model list before sign-in: a logged traceback and the built-in list, as designed.
- DuckDuckGo search refused automated requests (status 202).

**Not covered**: OpenAI directly, and an OAuth token refresh.

---

## Flight Director Notes
- 2026-12-23: Charter agreed by the operator. Operator decisions the same day: loosen the dependency soak from 14 days to 5; go to `anthropic` 2.23.0 and drop `temperature`; move both SDKs in this sortie and update the other packages in a second PR.
- 2026-12-23: Architect design review, cycle 1: approve with changes. All two high, four medium and one low findings were taken into the spec (new DD3a, DD12 and DD13; DD3, DD6, DD7, DD10 and DD11 corrected; the plan-token check is now its own first leg). The Flight Director re-ran the custom-header probe on old and new SDKs and confirmed the leak. No second cycle: no decision was replaced.
- 2026-12-23: Gate re-check: still one cluster of decisions (how our code meets the two SDKs). Three legs, one over the soft limit; kept as one sortie because `plan-token-check` is a single message and there is one coding leg.
- 2026-12-23: The operator approved the spec and one short live Haiku 4.5 message with the eval plan token. Accounts for `live-check` are still to be chosen. No other live or quota-using call is approved.
- 2026-12-23: Risk tiers: leg 1 low (one approved call, no source change); leg 2 high (credentials, a shared provider interface, many test fakes), so its Developer reviews the design first.
- 2026-12-23: Leg 2 design review: one high, two medium, four low, all taken. The high one corrected DD12: openai 3.74.1 drops the response body from its error text, so an OpenRouter context-length error would have been read as an image refusal. Chosen fix: keep today's text on chat errors, since the charter says the rest of the app sees no difference.
- 2026-12-23: Code review (Sonnet tier: credentials): confirmed, nothing blocking. Its three minor findings were fixed in one pass and gated; no second review round, because no finding was blocking.
- 2026-12-23: The re-pinned `judge.py` digest rests on the approved DD1, which names that edit. The diff is the temperature argument and one docstring line. Reported to the operator, with both breaches and the Opus 4.1 limit change.
- 2026-12-23: Planning probes ran in a throwaway environment outside the repo, with fake transports only. No request reached Anthropic or OpenAI, and no project file outside this sortie directory was changed.
