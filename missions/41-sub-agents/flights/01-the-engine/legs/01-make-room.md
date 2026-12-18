# Leg: make-room

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

Move three self-contained chunks out of `agent/factory.py`, `interfaces/web/app.py` and `interfaces/web/api.py` with no behaviour change, so later legs have room under the size ceilings and the model listing is a function a tool can call.

## Context

- `agent/factory.py` (846), `interfaces/web/app.py` (4078) and `interfaces/web/api.py` (5053) each sit exactly at their ceiling in `tests/test_python_module_size.py::ALLOWANCE`. Legs 2 to 4 add to all three.
- DD5 of the flight: `list_subagent_models` (leg 3) needs the per-provider listing code that today sits inline in the `GET /api/providers/{provider_id}/models` route. A tool cannot import the route table (`the_one/llm/` must not import `the_one/interfaces/`), so the code moves down a layer.
- This leg is moves only. No route path, status code, response shape, log message, environment variable or test expectation changes. No new behaviour, no new tests beyond what a move needs.
- `db/schema.py` and `db/repositories.py` are not touched here: leg 2 raises their ceilings with a reason (flight Technical Approach).
- This is the first leg; there are no prior-leg learnings. Base commit: `8150cea1` on branch `flight/01-the-engine`.

## Inputs

- Branch `flight/01-the-engine`, cut from `origin/main` at `8150cea1`. The only uncommitted files are the Flight Control artifacts under `missions/41-sub-agents/`.
- `make test-unit` green on the base (run it first if in doubt; record the pass and skip counts).

## Outputs

- New `the_one/agent/_source_index.py` holding `_build_source_index`.
- New `the_one/llm/model_listing.py` holding the per-provider-type model listing and a typed error.
- New `the_one/interfaces/web/_catalog_refresh.py` holding the daily model-catalog refresh loop, its interval reader, its task handle and its shutdown drain.
- `agent/factory.py`, `interfaces/web/app.py` and `interfaces/web/api.py` shorter, with `ALLOWANCE` updated to match.
- `the_one/agents.md` updated where it names the moved symbols' homes.

## Acceptance Criteria

- [ ] `the_one/agent/_source_index.py` defines `_build_source_index` with its signature, docstring intent, lazy imports, log messages and behaviour unchanged; `the_one/agent/factory.py` imports it at module level so `the_one.agent.factory._build_source_index` still resolves and the factory's call site looks the name up in the factory's own namespace (so `patch("the_one.agent.factory._build_source_index", ...)` still takes effect).
- [ ] `the_one/llm/model_listing.py` defines one async function that takes a stored provider row and returns the same list of dicts the route returns today for every provider type (`mock`, `ollama`, `openrouter`, `openai-compatible`, `openai`, `anthropic`, `anthropic-plan`, the plan-token type, and `[]` for any other type), and a typed exception carrying the HTTP `status` and `detail` the route raises today for each failure.
- [ ] `GET /api/providers/{provider_id}/models` keeps its path, its 404 for an unknown provider, and for every provider type the same status codes, `detail` strings and response rows as before; the route body is the provider lookup, one call, and the translation of the typed exception to `HTTPException`.
- [ ] `the_one/llm/model_listing.py` imports nothing from `the_one/interfaces/`.
- [ ] `_plan_bearer_client` and `_auth_headers` each have exactly one definition in the package; `interfaces/web/api.py`'s other callers (the provider test routes) still use them under the names they use today.
- [ ] `the_one/interfaces/web/_catalog_refresh.py` holds the refresh loop, `THE_ONE_CATALOG_REFRESH_CHECK_INTERVAL_SECONDS` reader (default 3600, floor 60, same warning text), the task handle and the shutdown drain; `app.py`'s lifespan starts the loop at the same point in startup and drains it at the same point in shutdown, with the same log messages on failure.
- [ ] No existing test's expectation is edited. A test file is edited only if a patch target or import path must follow a moved symbol, and each such edit is listed in the flight log with the reason. (Expected: none.)
- [ ] Line counts after the leg: `agent/factory.py` is at least 80 lines shorter than 846; `interfaces/web/app.py` at least 35 shorter than 4078; `interfaces/web/api.py` at least 150 shorter than 5053.
- [ ] `ALLOWANCE` in `tests/test_python_module_size.py`: `interfaces/web/api.py` and `interfaces/web/app.py` ceilings equal their new line counts, with the entry's comment extended (`... (M41 F1 L1: model listing moved to llm/model_listing.py)` and the like). `agent/factory.py`: if it ends at 800 lines or fewer its entry is removed (the guard fails on a listed module at or under 800); otherwise its ceiling equals its new count.
- [ ] No new module is over 800 lines.
- [ ] `the_one/agents.md` names the new homes wherever it describes the moved code (`factory._build_source_index`, the model listing route, the catalog refresh loop) and its module map lists the three new modules, in the document's existing style.
- [ ] `ruff check the_one/ tests/ scripts/ evals/` and `ruff format --check the_one/ tests/ scripts/ evals/` pass.
- [ ] `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes; its query, `capped:` and `left out:` lines are in the flight log.

## Verification Steps

- `python -c "from the_one.agent import factory, _source_index; assert factory._build_source_index is _source_index._build_source_index"` in the repo venv.
- `grep -n "interfaces" the_one/llm/model_listing.py` prints nothing.
- `grep -rn "def _plan_bearer_client\|def plan_bearer_client\|def _auth_headers\|def auth_headers" the_one/` shows one definition of each helper (the desktop package's unrelated `_auth_headers`, if any, is not counted; say so if it shows).
- `.venv/bin/python -m pytest tests/test_provider_api.py tests/test_agent_mcp_tool_cache.py tests/test_search_tools.py tests/test_self_configuration_agent_writes.py tests/test_view_image.py tests/test_mcp_tool_provider.py tests/test_factory.py tests/test_python_module_size.py tests/test_model_catalog.py tests/test_model_catalog_integration.py -x --timeout 60 -q` passes.
- `git diff --stat` shows test edits only in `tests/test_python_module_size.py` (or the flight log explains each other one).
- `wc -l` on the three shrunk modules and the three new ones, recorded in the flight log.
- `make lint` and `ruff format --check ...`.
- The standard gate.

## Implementation Guidance

1. **Baseline.** Record `wc -l` for the three modules and run the verification pytest line above on the untouched tree, so a later failure is known to be yours.

2. **`_build_source_index` to `the_one/agent/_source_index.py`.**
   - Move the function whole (today `the_one/agent/factory.py:130-228`), keeping every import inside the function body: its docstring explains the circular import (`agent.__init__` -> `agent.factory` -> `db.repositories` -> `agent.config` -> `agent.__init__`). The new module's top level may import only what is cycle-safe: `logging`, `typing`, `the_one.agent.config.AgentConfig` (under `TYPE_CHECKING` if you prefer), `the_one.config.settings`, and `the_one.self_configuration.constants.override_for` (the factory imports it at top level today, so it is cycle-safe there; confirm by importing `the_one.agent` in a fresh interpreter).
   - The WARNING it logs ("has no cached tools; refresh on source-edit page ...") is emitted on the factory's logger today. Check for a test that reads it by logger name (`grep -rn "no cached tools" tests/`): if one filters on `the_one.agent.factory`, have the new module log through `logging.getLogger("the_one.agent.factory")`; if none does, use the module's own `__name__`.
   - In `factory.py`: `from the_one.agent._source_index import _build_source_index` (add `# noqa: F401` only if ruff asks; it is used at the call site, so it should not). Keep the call site as it is. Update the `TYPE_CHECKING` comment that says "that `_build_source_index`'s docstring records" only if its wording is now wrong. Remove imports the factory no longer needs (ruff F401 will name them; `override_for` may be one).
   - Tests reach it four ways, all of which must keep working unchanged: `from the_one.agent.factory import _build_source_index` (three files), `patch("the_one.agent.factory._build_source_index", ...)` (`tests/test_view_image.py`, `tests/test_mcp_tool_provider.py`), and patches of `the_one.db.repositories.MCPSourceRepository` (lazy import inside the function keeps that working). Check whether any test patches `the_one.agent.factory.<something the function uses>` (for example `the_one.agent.factory.settings` or `get_encryptor`) and expects the function to see it; if so, keep that lookup going through the factory's namespace or report it.

3. **The model listing to `the_one/llm/model_listing.py`.**
   - Suggested shape:
     ```python
     class ModelListingError(Exception):
         def __init__(self, status: int, detail: str) -> None: ...

     async def list_models_for_provider(provider: <the stored provider row type>) -> list[dict[str, Any]]: ...
     ```
   - Move the body of `list_provider_models` from `if provider.type == "mock":` to the final `return []` (today `the_one/interfaces/web/api.py:4382-4572`). Replace each `raise HTTPException(status_code=S, detail=D)` with `raise ModelListingError(S, D)`, same `S` and `D`. The two plan branches log with `provider_id`: pass `provider.id` (same value).
   - The route becomes: provider lookup and its 404 (unchanged), then `try: return await list_models_for_provider(provider)` / `except ModelListingError as e: raise HTTPException(status_code=e.status, detail=e.detail)`.
   - **Patch seams. These decide how the new module must import.** `tests/test_provider_api.py` patches:
     - `the_one.interfaces.web.api.httpx.AsyncClient`: this replaces the attribute on the `httpx` module object itself. The new module must `import httpx` and call `httpx.AsyncClient(...)` (attribute lookup at call time), never `from httpx import AsyncClient`.
     - `the_one.interfaces.web.api.ollama_api.list_models` (and `get_model_capabilities`, `get_model_context_length`): same rule; `from the_one.llm import ollama_api` and call through the module.
     - `monkeypatch.setattr(openrouter_api, "list_models", ...)`: call `openrouter_api.list_models(...)` through the module.
     - `patch.dict(sys.modules, {"openai": ...})` and `{"anthropic": ...}`: keep `import openai` and `import anthropic` inside the function branches, as today.
     - `monkeypatch.setattr(plan_credentials, "_provider_repo", ...)` and `plan_credentials.get_credential_source`: call through the `plan_credentials` module.
     - `context_window_for` and `models_for` are imported inside the branches today; keep them there unless you confirm no test patches `the_one.llm.model_catalog.<name>` in a way a top-level `from` import would defeat.
   - `_plan_bearer_client` and `_auth_headers` (today `api.py:3894-3917`) are also used by the provider test routes in `api.py`. Move both definitions to the new module and import them into `api.py` under their current names (`from the_one.llm.model_listing import _auth_headers, _plan_bearer_client`), so there is one definition and the other callers do not change. No test patches either by name (checked: `grep -rn "_plan_bearer_client" tests/` is empty; `tests/test_desktop_split_guard.py` lists an unrelated `_auth_headers`).
   - The plan-token type string: import `PLAN_TOKEN_TYPE` from `the_one.llm.provider_service` (`api.py` aliases it as `_PLAN_TOKEN_TYPE` today). Confirm the import does not create a cycle (`python -c "import the_one.llm.model_listing"` in a fresh interpreter).
   - The two WARNING log lines ("live model listing failed ...") keep their text. Check for a test that filters them by logger name before choosing the new module's logger, as in step 2.
   - Remove imports `api.py` no longer needs only where ruff reports them, and note that `api.py` re-exports some names on purpose for tests (`import httpx2  # noqa: F401`); do not remove `httpx`, `ollama_api` or `plan_credentials` from `api.py`'s namespace even if ruff would allow it, because the tests patch through `the_one.interfaces.web.api.httpx` and `...api.ollama_api`. If ruff flags one as unused, keep it with a `# noqa: F401` and a short comment naming the tests.

4. **The catalog refresh to `the_one/interfaces/web/_catalog_refresh.py`.**
   - Move the section "Daily model-catalog refresh" (today `the_one/interfaces/web/app.py:1782-1828`): `_catalog_refresh_task`, `_get_catalog_refresh_check_interval`, `_model_catalog_refresh_loop`, `_model_catalog_refresh_shutdown_drain`.
   - The lifespan today does `global _catalog_refresh_task; _catalog_refresh_task = asyncio.create_task(_model_catalog_refresh_loop())` (around `app.py:373-374`). A module-level global cannot be assigned from another module by `global`, so give the new module a `start()` that creates and stores the task, and have the lifespan call it at the same point; the drain stays one awaited call at the same point in shutdown (around `app.py:659`), inside the same `try/except` with the same log message.
   - Nothing outside `app.py` references these names (checked: no hit in `tests/`, `scripts/` or elsewhere in `the_one/`). Grep once more before moving.
   - Do not move the purge loop or the reaper: tests reach them through `app_mod` and monkeypatch `app_mod._chat_history_purge_task`.
   - If you see a second chunk of `app.py` that is as self-contained (no test or script reaches it through the `app` module, no module global assigned from the lifespan), you may move it too for more room; say what and why in the flight log. Do not move anything a test patches or reads through `the_one.interfaces.web.app`.

5. **Ceilings and docs.**
   - Update `ALLOWANCE` as the acceptance criteria say.
   - `the_one/agents.md`: update the places that name the moved code (`grep -n "_build_source_index\|list_provider_models\|catalog refresh\|_model_catalog_refresh" the_one/agents.md`) and add the three modules to the module map. Check for a doc-drift test over the module map (`grep -rln "agents.md" tests/`) and run it.
   - `CLAUDE.md` needs no change in this leg.

6. **Gate.** Query suggestion: `'moved the model listing out of the providers models route into llm/model_listing.py, the MCP source index out of the agent factory, and the model-catalog refresh loop out of the web app; the provider model picker, an agent build with MCP servers attached and app startup and shutdown could break'`.

## Edge Cases

- **A test patches a name in the old module's namespace that the moved code reads.** A moved function looks names up in its new module, so such a patch would silently stop applying and the test might still pass for the wrong reason. For each of the three moves, grep the tests for `the_one.agent.factory.`, `the_one.interfaces.web.api.` and `the_one.interfaces.web.app.` patch targets that the moved code uses, and list what you found in the flight log.
- **`patch("the_one.interfaces.web.api.httpx.AsyncClient")`** patches the shared `httpx` module, which the Ollama helpers and others also use; this is unchanged by the move.
- **The plan-token branch with no token** must still return the static catalog without building a client (the SDK would otherwise read `ANTHROPIC_AUTH_TOKEN` from the environment).
- **The OpenRouter branch** maps an upstream 5xx to 502 and keeps other statuses; keep the four distinct failure mappings (504, mirrored status, 502, 500).
- **The factory under 800 lines**: the guard fails on a listed module at or under 800, naming the entry to remove.

## Files Affected

- `the_one/agent/_source_index.py` - new; `_build_source_index`
- `the_one/agent/factory.py` - function removed, import added
- `the_one/llm/model_listing.py` - new; the listing function, the typed error, `_plan_bearer_client`, `_auth_headers`
- `the_one/interfaces/web/api.py` - route body reduced to a call; two helpers imported
- `the_one/interfaces/web/_catalog_refresh.py` - new; the refresh loop, its start and drain
- `the_one/interfaces/web/app.py` - section removed; lifespan calls the new module
- `tests/test_python_module_size.py` - `ALLOWANCE` entries
- `the_one/agents.md` - new homes, module map

## Citation Audit

Checked by the Flight Director against the working tree at `8150cea1`.

- `the_one/agent/factory.py:130` `_build_source_index(config, agent_name, source_index)` - async, mutates `source_index`, every DB and MCP import lazy inside the body; called once at `factory.py:546` - verified
- `tests/test_view_image.py:183`, `tests/test_mcp_tool_provider.py:1402` and `:1460` - `patch("the_one.agent.factory._build_source_index", ...)`; `tests/test_agent_mcp_tool_cache.py:18`, `tests/test_self_configuration_agent_writes.py:496`, `tests/test_search_tools.py:975` import it from the factory - verified
- `the_one/interfaces/web/api.py:4374` `list_provider_models(provider_id)` - provider lookup and 404, then one `if/elif` chain by `provider.type` ending `return []` at `:4572`; failures raise `HTTPException` with 502, 504, a mirrored upstream status or 500 - verified
- `the_one/interfaces/web/api.py:3894` `_plan_bearer_client(anthropic_mod, token)` and `:3914` `_auth_headers(api_key)` - also called by the provider test routes at `:4253`, `:4293`, `:4311`; no test patches either - verified
- `the_one/interfaces/web/api.py:3846` `_PLAN_TOKEN_TYPE = provider_service.PLAN_TOKEN_TYPE`; `the_one/llm/provider_service.py:63` `PLAN_TOKEN_TYPE = "anthropic-plan-token"` - verified
- `tests/test_provider_api.py` - the listing tests patch `the_one.interfaces.web.api.httpx.AsyncClient`, `the_one.interfaces.web.api.ollama_api.list_models`, `sys.modules["openai"]`, `sys.modules["anthropic"]`, `openrouter_api.list_models` and `plan_credentials._provider_repo`, all through module objects - verified (the patch lines; the Developer re-greps before moving)
- `the_one/interfaces/web/app.py:1782-1828` - the catalog refresh section; started at `:373-374` with a `global` assignment, drained at `:659` inside its own `try/except`; no reference outside `app.py` in `the_one/`, `tests/` or `scripts/` - verified
- `tests/test_chat_history_purge.py:68` `monkeypatch.setattr(app_mod, "_chat_history_purge_task", None)` - why the purge loop stays - verified
- `tests/test_python_module_size.py::ALLOWANCE` - `interfaces/web/api.py` 5053, `interfaces/web/app.py` 4078, `agent/factory.py` 846, each equal to `wc -l`; a listed module at 800 or fewer fails - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
