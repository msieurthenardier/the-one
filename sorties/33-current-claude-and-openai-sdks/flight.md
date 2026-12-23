# Sortie: Current Claude and OpenAI SDKs

**Status**: in-flight

## Charter

*Agreed by the operator 2026-12-23.*

### Outcome
Agents talk to Claude and OpenAI through current SDKs, on Claude's current API version, and every provider type works as it does today.

### Why Now
The Claude SDK is two major versions behind (0.96.0, from April) and OpenAI's is one behind (2.32.0). Both are held back by version ceilings in `pyproject.toml`, so the gap keeps growing.

### Success Criteria
- [ ] **Current versions.** `anthropic` 2.23.0 and `openai` 3.74.1 are locked, and the old ceilings are replaced with ones for the new major versions.
- [ ] **Clean Claude requests.** No Claude request carries `temperature`, and none relies on the fail-and-retry fallback to succeed.
- [ ] **Providers still work.** Sign-in, model listing, chat, streaming, tools and thinking work for Claude (API key, plan sign-in, plan token), OpenAI and OpenRouter. Automated tests cover all of them, plus a short live check on the accounts the operator chooses.
- [ ] **Soak rule written down.** `CLAUDE.md` states the 5-day soak, including that the operator can waive it.

### Constraints
- Plan credentials never fall back to an API key from the environment, and OpenRouter never picks up `OPENAI_API_KEY`.
- `httpx` changes to `httpx2` only where our code meets these SDKs. Ollama, OpenRouter's own API calls (`openrouter_api.py`) and the plan sign-in code (`anthropic_oauth.py`, `plan_credentials.py`) stay on `httpx`.
- No prompt text changes. Eval baselines recorded at temperature 0 are not comparable; re-running them waits for the operator's approval (plan quota).
- No live check touches the installed app or its data.

**Not included**: the other package updates (a second PR: everything else within the 5-day soak), the held packages (`pywebview` 6, `usearch`, `tokenizers` 1.0, `model2vec` 0.13), `pillow` (CVE-2026-137940 has no fixed release; `the_one/` does not use `ImageMath`), and new SDK features.

---

## Pre-Flight

### Objective
Move `anthropic` 0.96.0 to 2.23.0 and `openai` 2.32.0 to 3.74.1 in one change, adapting the few places where our code meets the SDKs: the request builder (`temperature`), client construction (credentials), and the HTTP objects we pass in (`httpx` to `httpx2`). The rest of the app sees no difference.

### Open Questions
- [x] Go to 2.x or stop at 1.x? Operator, 2026-12-23: 2.23.0, and drop `temperature`. See DD1.
- [x] One SDK or both? Operator, 2026-12-23: both here, other packages in a second PR.
- [x] Does API version `2026-10-21` accept plan tokens (`anthropic-beta: oauth-2025-04-20`)? Yes: leg 1's live message returned 200 (2026-12-23).
- [x] Which accounts are used in the live check? Operator, 2026-12-23: Claude plan (OAuth), Claude API key, and OpenRouter with free models only. OpenAI directly is not checked live; OpenRouter exercises the same SDK, and the OpenAI provider is covered by the wire tests.

### Design Decisions

**DD1. Claude providers never send `temperature`.** `AnthropicProvider._build_kwargs` stops adding it. `complete()` and `stream()` on the three Claude classes keep the parameter, because it is part of the `LLMProvider` interface, but its default becomes `None` and the value is ignored. The `temperature` branch of `_strip_for_bad_request` goes, since the key can no longer be present. `evals/judge.py` stops passing `temperature=0.0`.
- Rationale: 2.x has no such argument, and API version `2026-10-21` returns a 400 for it on every model. Left alone, every call would raise `TypeError`, be stripped by `_strip_for_type_error`, log a WARNING and run again.
- Trade-off: models before Claude 4.7 (Haiku 4.5, Sonnet 4.6, Opus 4.6) move from 0 to the default 1.0, so their replies vary more. Accepted by the operator. Claude 4.7 and later already use the default.
- Other providers (OpenAI, OpenRouter, Ollama) keep sending `temperature` as today.

**DD2. The generic `TypeError` strip stays.** `_strip_for_type_error` still guards against future signature drift. Its log text loses the stale "expected <0.97".

**DD3. No Claude client is ever built without an explicit credential.** Where we have none, we pass a non-empty placeholder.
- *API-key provider* (`AnthropicProvider._build_client`): stored key, else `ANTHROPIC_API_KEY`, else a placeholder as `api_key`. The same applies to the two clients built directly from `provider.api_key` (`api.py` provider test, `model_listing.py`), which keep their `ANTHROPIC_API_KEY` fallback.
- *Plan providers* (`AnthropicPlanProvider._build_client`): `access_token`, else a placeholder as `auth_token`. `_before_request` replaces or refuses it before any request leaves.
- Rationale: with no explicit credential, 2.x reads the environment and then an `ant` sign-in profile on disk. 0.96.0 has no profile lookup. The OAuth plan provider is always built with no token, so it would raise `CredentialsError` at construction on a machine with a broken profile, or start out holding someone else's credential. Passing one credential makes the SDK skip the lookup entirely. OpenRouter already uses this pattern (`_NO_KEY_PLACEHOLDER`).
- Trade-off: an API-key provider with no key now gets a 401 from Anthropic instead of a local "could not resolve authentication" error. `ANTHROPIC_AUTH_TOKEN` stops being an accidental fallback for API-key providers.
- `client.api_key = None` stays in both bearer builders as a second guard.
- `AnthropicPlanProvider._before_request` tests `self._access_token` for truth, not `is not None`; otherwise `access_token=""` would send the placeholder.
- A keyless API-key provider sends the placeholder to `models.retrieve` (failure cached 10 minutes) and then to `messages`, at whatever `ANTHROPIC_BASE_URL` names. Harmless, recorded here.
- `test_plan_provider_constructs_without_access_token` pins `client.auth_token is None` and changes to expect the placeholder.

**DD3a. SDK custom-header environment variables are ignored on every client.** Right after construction, each client's `_custom_headers` is reset to our own default headers (or an empty mapping), through one shared helper in `the_one/llm/`. Sites: `AnthropicProvider._build_client`, `AnthropicPlanProvider._build_client`, `model_listing.py::_plan_bearer_client`, `OpenAIProvider.__init__`, `OpenRouterProvider.__init__`, and the clients built directly in `api.py` (provider test) and `model_listing.py`.
- Rationale: `ANTHROPIC_CUSTOM_HEADERS` and `OPENAI_CUSTOM_HEADERS` are new since our pins and are applied over the credential. With `Authorization: Bearer X` in either, a plan or OpenRouter request sends `X` even when we passed an explicit credential, and token rotation (DD4) has no effect. Confirmed on both new SDKs; the old ones ignore both variables. Ignoring them everywhere keeps today's behaviour.
- Trade-off: `_custom_headers` is private. A premise test sets both variables and asserts the header actually sent, so an SDK change fails loudly. `copy(set_default_headers=...)` is not an alternative: the constructor reads the environment again. For the same reason the static guard forbids `.copy(` and `.with_options(` on SDK clients in `the_one/`; nothing uses them today.

**DD4. In-place token rotation stays.** `client.auth_token = <fresh>` still takes effect per request on 2.23.0. The existing premise test is kept and its version text updated.

**DD5. SDK timeouts use the SDK's own type.** `DEFAULT_OPENAI_TIMEOUT` and the `timeout` annotations become `openai.Timeout`. `openai_provider.py` and `openrouter_provider.py` then need no `httpx` import.
- Rationale: 3.x raises `TypeError` for an `httpx.Timeout`. `openai.Timeout` is the documented name.
- No process-wide `httpx2.alias_httpx()`: it would move Ollama, connectors and the web tools too.

**DD6. Tests follow the SDK, and the port guard covers both libraries.**
- Fakes that feed an SDK client move to `httpx2`; fakes for Ollama and OpenRouter API calls stay on `httpx`:
  - `http_client=` users: `fixtures/scripted_transport.py` (OpenAI and OpenRouter parts), `test_openai_provider.py`, `test_openrouter_provider.py` (also its `httpx.Timeout`), `test_stop_reason.py`, `test_output_limits.py`.
  - SDK error builders: `fixtures/tool_schemas.py::make_bad_request`, `test_anthropic_provider.py::_status_error`, `test_image_wire.py`, `test_image_providers.py`, `test_evals_outcomes.py`.
- `test_openrouter_wire_level.py` patches **both** libraries: `complete()` also calls `openrouter_api.get_model_limits` on `httpx`, which would otherwise reach the real OpenRouter. `test_model_catalog_integration.py::TestNoNetworkOnResolvePath` patches both too, or it checks nothing.
- A static guard test fails when an `httpx.` object is passed to `AsyncOpenAI` or `AsyncAnthropic`. It is needed because openai 3.74.1 still accepts a legacy `httpx.AsyncClient`, so an unconverted test keeps passing on the wrong library.
- `tests/conftest.py::_never_reach_operator_ports` also patches `httpx2.Client.send` and `httpx2.AsyncClient.send`. Today it covers `httpx` only, so SDK traffic would escape it. MCP traffic, already on `httpx2`, escapes it now.
- A wire-level test that patches `httpx.AsyncClient` no longer intercepts SDK calls and could reach the network. Each converted test must assert that it captured the request.

**DD7. Version ranges.** `anthropic>=2.23.0,<3` and `openai>=3.74.1,<4`, in the single extras and in `all-llms`. The ceiling comments are rewritten. Re-lock only these two and what they force: `jiter` 0.14.0 to 0.21.0, `distro` removed (nothing here imports it), and `truststore` 0.10.5, which `anthropic` requires on macOS and Windows. A `truststore>=0.10.5` floor keeps every platform on one version. All are past the soak; `httpx2` 2.13.1 already satisfies both SDKs.
- `httpx` stays a direct dependency for our own calls. The `openai>=2.16` no-leak note is kept in its new form: 3.74.1 still rejects `api_key=""` and still reads `OPENAI_API_KEY` for `None`.

**DD8. Eval baselines need no edit.** `evals/models.py::effective_values` reads the `stream` default, so Claude cells will record `temperature: None` instead of `0.0`. That changes the `models` fingerprint, and `compare` then refuses the old Haiku cells by itself. Local-model cells stay comparable with `--models`. `evals/README.md` gets a dated note saying so and that the Haiku judge no longer runs at temperature 0. Re-baselining is a separate, quota-approved step. Until it happens, a prompt change has no Haiku baseline to compare against.

**DD9. The 5-day soak goes in `CLAUDE.md`, Conventions.** A new dependency version must have been on PyPI for 5 days before we lock it; the operator may waive this, for example for a security fix. Dated comments in `pyproject.toml` that mention 14 days are history and stay.

**DD10. `doctor` exercises the SDKs, and a packaged build runs it.** `_probe_llm_providers` today only imports our own provider modules, but the SDKs load about 25 modules at first use, so a missing one would pass `doctor` and fail the first chat. The probe gains one `complete` and one `stream` per SDK on an `httpx2.MockTransport` (no network, no real credential). It also builds each client once with its default transport, so a missing TLS piece (`truststore`) shows up too. The probe body lives in its own module, because `diagnostics.py` is at its size ceiling. The Linux package is then built locally and its `doctor` must pass.
- Windows and macOS are not built here. They are checked by the same probe in the next release run. A PyInstaller module-graph check found no missing SDK module (one compiled extension, `jiter.jiter`, was unclear), so the risk is low.

**DD11. TLS trust moves to the operating system for Claude and OpenAI.** `httpx2` uses the OS trust store instead of `certifi`, as MCP already does. A Linux machine with no CA certificates now fails for these two providers, and someone relying on a custom `certifi` bundle must set `SSL_CERT_FILE`. `SECURITY-MODEL.md` ("MCP client transport: trust store") says the LLM SDKs use `certifi`; that sentence is corrected.
- Cryptography: this flight chooses no algorithm. Key exchange is negotiated by the OpenSSL that Python links, as before. Post-quantum hybrid key exchange arrives with OpenSSL 3.5 or later; this host links 3.0.13.

**DD12. Claude's new error text is accepted; OpenAI-family chat errors keep today's text.** Claude errors now read `400 <message> (path: ..., type: ...)`, and our matchers still work on that. OpenAI errors shrink to `Error code: 400 - <error.message>`, which drops the rest of the body. OpenRouter puts the real cause there (`error.metadata.raw`, under "Provider returned error").
- Without it, `is_image_rejection` reads an upstream context-length 400 as "this model can't take images", strips the images and may remember the model as blind. The user also loses the cause.
- So status errors leaving `complete` and `stream` on the OpenAI and OpenRouter providers carry the body again: `str(exc)` is `Error code: N - <body>` as on 2.32.0, with the exception's type, `status_code` and `body` unchanged. The matchers then need no edit. Found by the leg 2 design review.
- The provider test and model list keep the SDK's shorter text.
- A test feeds real SDK-raised errors through the strip, translate and image-fallback paths.

**DD13. Release notes** carry the visible changes: API keys travel as `Authorization: Bearer` (matters behind a gateway that reads `X-Api-Key`), `ANTHROPIC_AUTH_TOKEN` is no longer a fallback for a keyless Claude provider, older Claude models run at the default temperature, the trust-store move, and the new error text (Claude everywhere, OpenAI in the provider test and model list). They are recorded in the flight log for the next release.

### Citation Audit
Verified against the working tree at `c79bbc3c`. SDK claims were checked in a throwaway environment with fake transports.

| Citation | Status |
|---|---|
| `the_one/llm/anthropic_provider.py::AnthropicProvider._build_kwargs` always sets `"temperature"` | verified |
| `the_one/llm/anthropic_provider.py::_strip_for_bad_request` / `_strip_for_type_error` strip and re-run | verified |
| `the_one/llm/anthropic_provider.py` imports `anthropic._constants.MODEL_NONSTREAMING_TOKENS`; it still exists in 2.23.0, and the non-streaming ceiling formula is unchanged | verified |
| `the_one/llm/anthropic_plan_provider.py::AnthropicPlanProvider._build_client` passes `auth_token=self._access_token`, which may be `None` | verified |
| `the_one/llm/model_listing.py::_plan_bearer_client` and the callers in `api.py` check for a token first | verified |
| anthropic 2.23.0: `messages.create` / `stream` have no `temperature`; `cache_control`, `thinking`, `output_config`, `stop_sequences` remain | verified |
| anthropic 2.23.0: with no explicit credential, a missing profile raises `CredentialsError` at construction; with an explicit `auth_token`, environment and profile are ignored | verified |
| anthropic 2.23.0: setting `client.auth_token` changes the next request's bearer header | verified |
| anthropic 2.23.0: API keys are sent as `Authorization: Bearer`, not `X-Api-Key` | verified |
| openai 3.74.1: `httpx.Timeout` raises `TypeError`; `openai.Timeout` exists | verified |
| openai 3.74.1: `api_key=""` raises, `None` reads `OPENAI_API_KEY`, a placeholder is kept | verified |
| `tests/conftest.py::_never_reach_operator_ports` patches `httpx` only | verified |
| `evals/baseline.py::check_comparable` refuses on a `models` fingerprint mismatch | verified |
| `the_one/diagnostics.py::_probe_llm_providers` fails a frozen build when a provider module does not import | verified |
| Both new SDKs apply `*_CUSTOM_HEADERS` over the credential; resetting `client._custom_headers` restores ours; 0.96.0 and 2.32.0 ignore the variables | verified |
| API version `2026-10-21` accepts plan bearer tokens | verified (leg 1, live) |

### Prerequisites
- [x] Both versions are past the 5-day soak (both uploaded 2026-12-18).
- [x] Docker answers on this host (29.10.2), for the Linux package build.
- [x] **Plan-token check, before any source edit.** With the operator's approval, the Developer sends one short Haiku 4.5 message through the plan token on 2.23.0, from a scratch environment. The token is read from its file by the script and never printed. If the API refuses, stop: the version choice goes back to the operator.
- [ ] The working tree is clean and `make gate` can run (`THE_ONE_TEST_NETNS=1`, quiet host). Re-check at leg start.

---

## In-Flight

### Technical Approach
1. Run the plan-token check.
2. Extend the port guard to `httpx2` before the environment changes, so no test run is unguarded.
3. Change the ranges, re-lock, and sync the project environment (`uv sync --all-extras --frozen`).
4. Adapt the Claude providers (DD1 to DD4), then OpenAI and OpenRouter (DD3a, DD5), then the evals (DD8) and `doctor` (DD10).
5. Convert the SDK-facing fakes. Then search `the_one`, `evals` and `tests` for `httpx` objects still handed to an SDK, and for `X-Api-Key` expectations.
6. Update the docs: `CLAUDE.md`, `SECURITY-MODEL.md`, `evals/README.md`, and the `agents.md` passages on the temperature retry, strip ladder, eval fingerprint note and plan bearer path. Fix stale comments about `x-api-key`, `ANTHROPIC_AUTH_TOKEN` and temperature in the files touched.

No user-facing surface changes, so no mockup is needed and the app guide is unaffected.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses.

- [x] `plan-token-check` - One short live Haiku 4.5 message on 2.23.0 with the eval plan token, from a scratch environment. No source edits. Needs the operator's approval; a refusal stops the flight.
- [x] `move-both-sdks` - Everything else above, with its tests, docs and packaged-build check. One leg: the two SDKs share the test fixtures and the port guard, and a half-moved tree does not pass.
- [ ] `live-check` - A guided session on a scratch instance (non-default port and data directory) with the accounts the operator chooses: test connection, model list, a streamed reply, a tool call, and thinking where the model supports it. Uses a small amount of real quota.

---

## Post-Flight

### Verification
- **Versions**: `uv lock --check` passes; the lock shows `anthropic` 2.23.0 and `openai` 3.74.1.
- **Clean requests**: wire-level tests on a fake `httpx2` transport assert that a Claude request succeeds on the first attempt, has no `temperature`, and sends `anthropic-version: 2026-10-21`. Covers `complete` and `stream`.
- **Credentials**: tests with `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, a broken `ANTHROPIC_PROFILE`, and an `Authorization` line in both `ANTHROPIC_CUSTOM_HEADERS` and `OPENAI_CUSTOM_HEADERS` show that a plan request carries only the plan token, that an OAuth plan provider still constructs, and that nothing is sent when it has no token. The OpenRouter no-leak tests still pass and prove they captured the request.
- **Port guard**: a test shows the guard refuses port 8484 through both `httpx` and `httpx2`.
- **Standard gate**: `THE_ONE_TEST_NETNS=1 make gate QUERY='Claude and OpenAI provider requests, model listing and connection tests could fail after the SDK upgrade'`.
- **Packaged build**: `packaging/linux/build.sh` succeeds, and the packaged `doctor` passes its `llm providers` probe.
- **Live check**: the `live-check` leg, signed off by the operator.
- **Audit**: `pip-audit` reports nothing new beyond the known `pillow` advisory.
