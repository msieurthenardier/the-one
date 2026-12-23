# Leg: move-the-packages

**Status**: in-flight
**Flight**: [Current packages](../flight.md)

## Objective
Move the lock to the tested set with its holds, fix what that breaks, prove existing data opens, and build all three packages.

## Context
- The trial's move list is `moves-final.txt` in the session scratchpad: 90 updates and one removal. Its worktree `.venv` holds the same set.
- Test runs are isolated by default since leg 1, so the TLS check (AC9) and the package build (AC10) run outside `scripts/run-tests.sh`. The unit baseline is now 14,877 passed and 17 skipped.
- Leg 1's guard wraps the `httpx` and `httpx2` transports, and its `live` refusal uses `pytest-xdist` hooks. `tests/test_net_guard.py` runs early, because this leg moves all four packages. It does not show which transport a library uses: check that `huggingface-hub` 2.x and the SDKs still go through the guarded ones.
- The operator approved the two workflow dispatches, the audit exception and the three TLS requests (flight log). Nothing else outward is approved.

## Acceptance Criteria

**The lock**
- [ ] AC1. `pyproject.toml` carries every hold in DD1 with a one-line reason: `model2vec<0.10`, `tokenizers<1` and `readability-lxml<0.9` are new; the rest exist. A comment made wrong by the move is corrected, `pytest-base-url` included — verify: reading
- [ ] AC2. `uv lock --check` passes, the lock has no `[options]` block, and its changes equal the trial's list; any difference is reported before it is kept — verify: compare names and versions
- [ ] AC3. No package in the lock is younger than 2026-12-19, and no `mcp`, `anthropic`, `openai`, `ruff`, `playwright`, `pillow`, `usearch` or `pywebview` version changes — verify: the lock diff

**Tests**
- [ ] AC4. One shared helper lists routes through included routers, and `test_api_name_rule`, `test_secrets_api`, `test_seam_routes_403_sweep` and `test_credential_gate` use it. A test proves it finds a route in a nested sub-router with its full prefix — verify: those files; the 403 sweep covers the same seams as before the move
- [ ] AC5. `asyncio_default_fixture_loop_scope = "fixture-scope"` is set, the floor is `pytest-asyncio>=1.5`, and the unit tier shows no warning that is absent on `main` — verify: compare warning summaries

**Existing data (DD7)**
- [ ] AC6. A scratch data directory written by the old packages opens under the new ones: each of the nine encrypted columns decrypts to its dummy value; the chat and the knowledge document are found by search; `api-credential`, `window-state.json` and `model_catalog.json` read back equal — verify: the check's output, with one line per item
- [ ] AC7. An expired MCP sign-in stored by the old set refreshes against a loopback stub, and the new token is stored — verify: the same check
- [ ] AC8. What an agent receives is unchanged: tool schemas and results with self-configuration on are byte-identical, and so is the platform prompt's fingerprint — verify: the trial's probe on both sets. **A difference stops the leg**

**Outside this host**
- [ ] AC9. One request without a credential to each of `api.anthropic.com`, `api.openai.com` and `openrouter.ai`, through `httpx2` with default verification, returns an HTTP status — verify: host and status only. No key is read and nothing is retried
- [ ] AC10. The Linux package builds and its `doctor` passes, and the frozen app opens one WebSocket with the scratch credential and exchanges a message or gets a clean close — verify: output
- [ ] AC11. The Windows and macOS workflows pass in `lifecycle` mode on the pushed branch — verify: run ids, head SHA and both `SUMMARY.txt` results. **The Flight Director does this step**

**The audit exception (DD10)**
- [ ] AC12. `pr-lint.yml` and `release.yml` end their `pip-audit` command with `--ignore-vuln CVE-2026-137940` and a comment naming squawk 0544. The same command run here reports nothing else — verify: run it on the exported closure
- [ ] AC13. A test pins that the exception is that one id in both files — verify: `tests/test_release_workflow.py`

**Documents**
- [ ] AC14. `the_one/agents.md` lists what is held, why, and what lifts it, in one place; `CLAUDE.md` and `ci/README.md` stay correct — verify: grep for the old version numbers

## Verification Steps
- Standard gate at the end of the local work, with the tree fingerprint before and after.
- Then the Flight Director commits, pushes and dispatches AC11. `make gate-release` runs after both builds pass, on the settled lock.

## Implementation Guidance
1. **Old data first.** Write the AC6 and AC7 directory with the repo `.venv` before any sync, under `$HOME` in a new scratch directory with its own port (8490 or higher). Afterwards open a **copy**, so a failed attempt can be repeated.
2. **Resolve.** `uv lock --upgrade --exclude-newer 2026-12-19T00:00:00Z`, then a plain `uv lock`, then `uv sync --all-extras --frozen`. The sync changes the shared `.venv`; do it only when no other test run is using it.
3. **`httpx2`** is what the Claude and OpenAI SDKs and MCP use: run `tests/test_sdk_credentials.py`, `test_sdk_errors.py` and `test_mcp_transport_timeouts.py` early.
4. **A failure the trial did not show** is reported with its package before anything is worked around. A package that needs a change under `the_one/` is held back, not patched.
5. **The AC6 and AC7 script** is a one-off check and stays in the scratchpad. If a part would make a lasting test at little cost, say so in the report.

## Edge Cases
- **`%0A` paths**: a path ending in an encoded newline now gives 404 with a valid credential (DD6). If a test pins 200, change the pin and say so.
- **Skips**: a new unit skip is explained by name.

## Files Affected
- `pyproject.toml`, `uv.lock`, a route helper under `tests/` and its four users, `.github/workflows/pr-lint.yml`, `.github/workflows/release.yml`, `tests/test_release_workflow.py`, `the_one/agents.md`, `CLAUDE.md`

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow.
