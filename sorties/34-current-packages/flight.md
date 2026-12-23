# Sortie: Current packages

**Status**: completed

## Charter

### Outcome
The app runs on current versions of its other packages, and the user notices no difference.

### Why Now
Sortie 33 moved the Claude and OpenAI SDKs and left everything else for a second change. A trial resolve on 2026-12-23 moves 96 packages; `fastapi` goes from 0.136 to 0.168. Staying current also makes security fixes quicker to take.

### Success Criteria
- [x] **Current versions.** Every package is on the newest version that is at least 5 days old, or is listed here with the reason it is held back.
- [x] **Isolated by default.** Test runs on this machine are cut off from the network without anyone setting anything.
- [x] **Nothing broke.** The full browser suite passes in Chromium and WebKit, and the Linux package passes its `doctor` check.
- [x] **Existing data opens.** Saved keys, sign-ins, chats and knowledge bases written by the current version still open.

### Constraints
- No new features and no visible changes.
- A package that needs real code changes is dropped and handled separately.
- The operator's installed app and its data are not touched.
- If text sent to models changes (prompt text, tool descriptions or schemas), stop and ask the operator: checking it needs an eval run, which uses plan quota.

**Held back at charter:** `pywebview` 6, `usearch` above 2.26.4, `tokenizers` 1.0, `model2vec` 0.13. `ruff` and `playwright` move in their own small updates. The trial added three more; DD1 has the full list.

---

## Pre-Flight

### Objective
Move 91 locked packages to their newest versions at least 5 days old, hold the ones that need real code changes, and first make test runs isolated by default so a changed HTTP library cannot send test traffic out.

### Open Questions
- [x] What breaks? A two-round trial in a scratch worktree on 2026-12-23 answered this for Linux (Citation Audit).
- [x] Is an eval run needed? No, with `mcp` held: tool schemas and results that a self-configuring agent receives are byte-identical, and so is the platform prompt.
- [x] May the Windows and macOS package workflows be dispatched on the sortie branch? Yes (operator, 2026-12-23; DD8).
- [x] May the audit check skip `CVE-2026-137940` until `pillow` has a fix? Yes, in the PR and release checks (operator, 2026-12-23; DD10).

### Design Decisions

**DD1. What is held back, and why.** Each hold gets a ceiling (or keeps its pin) in `pyproject.toml` with a one-line reason.

| Package | Held at | Reason | Lifted by |
|---|---|---|---|
| `mcp` | `==2.3.0` | 2.4 refreshes a stored sign-in only if it carries `bound_issuer` and `bound_client_id`, which we do not store, so users would sign in again. It also renames an error we match and changes tool schemas that models see (eval run). | its own sortie |
| `model2vec` | `<0.10` | 0.10 removed `tokenize(max_length=)`; embedding any text over 512 characters raises `TypeError`, and no unit test notices. | its own sortie |
| `tokenizers` | `<1` | `model2vec` 0.9 cannot load its model on 1.0. | with `model2vec` |
| `readability-lxml` | `<0.9` | 0.9 pins `chardet<6`, a downgrade from 0BSD to LGPL in the installers, and may change extracted page text. | a decision on both |
| `usearch` | `<2.26.5` | recall bug (squawks 0225, 0241) | unchanged |
| `pywebview` | `<6` | overrides our title-bar theme | unchanged |
| `ruff`, `playwright` | exact pins | side effects of their own | own squawks |
| `pillow` | 13.0.0 | already the newest; see DD10 | a fixed release |

Two more follow a held package and are not held themselves: `mcp-types` (with `mcp`) and `pyee` 14 (`playwright` 1.64 requires `<15`). At landing, `uv pip list --outdated` with the same cutoff shows only these and the table's rows.

`anthropic` and `openai` keep their sortie 33 ranges. Build tools outside the lock (`pyinstaller`, its hooks, `uv`) do not move.

**DD2. One lock move, not groups.** The trial ran the exact set together and only two tests failed. Splitting it would repeat the gate for no new information. If the lock drifts from the trial's list, the difference is reported before it is kept.

**DD3. `run-tests.sh` isolates by default.** `THE_ONE_TEST_NETNS` gets three states:
- unset: on Linux the same as `1`, so a broken namespace is an error and never a quiet fallback; on other systems, run un-isolated and print one line saying so;
- `1`: isolate or exit 2, as today;
- `0`: run un-isolated, on purpose.

Any other value, including an empty one, exits 2 (today `true` silently runs un-isolated).
- `ci/tasks/browser.yml` sets `0` explicitly, because its container may refuse user namespaces.
- `--parallel` resolves the choice once in the parent, prints it there, and exports `1` or `0` to its children.
- `live` tests are caught by what was selected, not by reading arguments (the unit tier's own marker contains `not live`). The script exports a sentinel inside the namespace, and `conftest.py` stops after collection if a selected item is `live`. The message names `0` together with `THE_ONE_TEST_URL` and a dev instance, because that lane defaults to port 8484.
- `make test-bwrap` goes through the script too. `test_sandbox_network_allowed_when_network_allowed_true` would then skip for lack of a network, and it is the positive control for the sandbox's network switch, so it moves to `loopback_server()` in `tests/_sandbox_fixtures.py`.
- `make test-live` is unchanged. `scripts/ui_capture.py` reads the same variable and stays opt-in: it is a capture tool, not a test run. Its docstring says so.
- Trade-off: the namespace runs as uid 0, so five permission tests skip (17 skips instead of 12), as every gate on this host already does.

**DD4. A `conftest.py` guard covers bare `pytest`.** Outside `live` tests, the transports of `httpx` and `httpx2` (sync and async) refuse any non-loopback host by raising that library's own `ConnectError`. Loopback means `localhost`, `127.0.0.0/8` and `::1`.
- It is installed once in `pytest_configure`, before collection, and lifted only for `live` items. A per-test fixture would break three identity checks in `tests/test_evals_harness.py`, which captures the transport method at import, and would let a late background request out after teardown.
- In the trial a guard refused 188 requests from 170 tests (167 were `models.dev` lookups) with identical outcomes. That code was not kept, so leg 1 proves it again.
- Mock transports are unaffected, because the guard sits below them.
- It does not cover raw sockets, `websockets` (the Discord gateway), `urllib`, `requests`, or server subprocesses started by browser tests. Those rely on DD3.
- The existing 8484/8485 guard stays: it raises `AssertionError` on purpose.

**DD5. Tests that list routes walk included routers.** `fastapi` 0.168 no longer flattens them (156 routes become 109). `test_api_name_rule`, `test_secrets_api` and `test_seam_routes_403_sweep` share one helper, taken from `test_credential_gate`. The third still passes today but would silently miss a seam in a sub-router; the helper is proven by a test that such a route is found. No code in `the_one/` lists routes.

**DD6. `uvicorn`'s new WebSocket default is accepted.** `auto` now means `websockets-sansio`. Ping, 16 MiB message limit, compression, the 403 on refusal and our close codes are unchanged. Keeping the old one means a deprecated option.
- `::1` joins `127.0.0.1` as a trusted proxy. Nothing decides access from the client address or forwarded headers (Architect, by reading); the forwarded scheme reaches only the text of the handoff URL, after the credential check.
- The frozen Linux build opens one WebSocket as part of its check, because no packaging script does today.
- A path ending in `%0A` with a valid credential now gives 404 instead of 200. Without one it is 401, as before.

**DD7. Existing data is proven, not assumed.** On the current `main`, a script writes a scratch data directory. The upgraded app then opens the same directory and reads everything back. Dummy values only. It covers:
- all nine encrypted columns listed in `the_one/db/key_reconcile.py`, including connector secrets, agent overrides, tool configs and the Claude plan sign-in;
- a chat, found by search, and a knowledge base document, found by search;
- the files `api-credential`, `window-state.json` and `model_catalog.json`;
- a stored, expired MCP sign-in, which must refresh against a local stub rather than only read back.

**DD8. All three packages are built before merge.** Linux locally, with its `doctor`. Windows and macOS through their existing workflows in `lifecycle` mode on the sortie branch, because `pywin32`, `pywinpty`, `pythonnet` and `pyobjc` 13 cannot be tested here. `full` mode is not enough: it never opens a window, so it would not load `pyobjc`'s interface code. This also covers what sortie 33 left for the next release. The workflows publish no release and read no repository secrets; recent runs took about 10 minutes (Windows) and 6 (macOS). The repository is public and the installers stay downloadable from the run for 3 days or more.
- They run before the full browser suite, so a package held back because of them does not make that run stale.
- Each dispatch is its own command, after the pushed head is checked, with its run id recorded (crew file, "Outward steps").
- If a platform-only package fails there, it is held back like the rest.

**DD9. The full browser suite runs once, through `make gate-release`.** The operator agreed to this at charter, since the web framework sits under every page and the standard gate leaves about 212 of 266 browser files unrun. It closes the coding leg; later fixes close on the standard gate. It is not used to change lane budgets.

**DD10. (Operator decision) The audit check skips one advisory by name.** `pr-lint` has failed on every PR since 2026-12-22 because of `CVE-2026-137940` in `pillow`, which has no fixed release. The release workflow has the same check, so a release is blocked too. Proposed: `--ignore-vuln CVE-2026-137940` in both, with a comment and a squawk to remove it when a fix ships. The flaw is a crash in `ImageMath`, which nothing in `the_one/`, `packaging/` or `scripts/` uses. Any other finding still fails. The flag goes at the end of the command, because `tests/test_release_workflow.py` pins its beginning.

**DD11. A real TLS handshake is checked once.** `httpx2` 2.18 tightens certificate checks on Linux, and offline tests cannot see that. One request without a credential to each of `api.anthropic.com`, `api.openai.com` and `openrouter.ai` must fail with an HTTP status, not a TLS error. It uses no account and no quota.

**DD12. Warnings.** `asyncio_default_fixture_loop_scope = "fixture-scope"` is set in the pytest options, which `pytest-asyncio` 1.5 asks for. That value keeps today's behaviour; `function` would change wider-scoped fixtures. 1.3.0 does not know it, so it lands with the move and the floor becomes `pytest-asyncio>=1.5`. The `pyproject.toml` comment that names `pytest-base-url` goes, because that package does. The trial found no other new warning.

### Citation Audit
Checked by the trial on 2026-12-23 against `main` at `b9079c39`, unless noted.

| Claim | Status |
|---|---|
| Exact held set: 14,779 unit tests pass, 2 fail (both DD5); 1,161 Chromium tests in 8 lanes pass | verified |
| Tool schemas, tool results and prompt identical with `mcp` 2.3.0 | verified |
| Embeddings bit-identical; an index built before loads after | verified |
| A Fernet token and key from `cryptography` 50 open under 51 | verified |
| Default data directory string unchanged | verified for Linux and macOS; Windows only with a stubbed folder lookup, so DD8's build confirms it |
| `httpx2`'s new 1 MiB line cap is not on our path (MCP, Claude and OpenAI streams) | verified |
| `mcp` 2.3.0, `anthropic` and `openai` run on `httpx2` 2.18.1 | verified offline; TLS is DD11 |
| Credential gate, origin check and handoff behave the same over 185 odd requests, bar the `%0A` case | verified |
| `run-tests.sh` is called by the Makefile, `standard_gate.sh` and `ci/tasks/browser.yml` only | verified |
| CI's browser worker allows or refuses `unshare -rn` | **unverified**; DD3 sets `0` there |
| WebKit on the new set; Windows and macOS packages | **unverified**; DD8 and DD9 |

### Prerequisites
- [x] The move list is saved from the trial and becomes part of leg 2's spec.
- [x] Docker answers on this host, and the Linux build image is cached (sortie 33).
- [x] The host is quiet enough for the full browser run (load 0.80 at its start); the trial ran at a load of about 25 from another project.
- [x] (Not needed: locked on 2026-12-23.) If the lock is made on or after 2026-12-26, keep the same cutoff (`2026-12-19T00:00:00Z`), so it matches what was tested.

---

## In-Flight

### Technical Approach
1. Isolation first (DD3, DD4), on the current lock, so the move itself runs under it.
2. Write the old-data directory from the current `main` (DD7) before syncing.
3. Lock with the cutoff, then a plain `uv lock`; compare with the trial's list; sync.
4. Fix the route helpers and the pytest option; run the data check, the TLS check and the Linux build.
5. Update `CLAUDE.md`, `the_one/agents.md` and the crew file: isolation is now the default, so squawk 0543's wording gets shorter, and the held list is recorded.
6. Push the branch and run the Windows and macOS builds. Settle any hold they force.
7. `make gate-release` on the settled lock, with the review, then the PR.

No visible change is planned, so there is no mockup, no app guide edit and no guided check for the operator.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses.

- [x] `isolated-by-default` - DD3, DD4 and their docs, on today's packages. Closes on the standard gate.
- [x] `move-the-packages` - The lock move with its holds, test fixes, data check, TLS check, all three package builds and docs. Closes on `make gate-release`.

---

## Post-Flight

### Verification
- **Current versions**: `uv lock --check`; the lock's changes match the trial's list; every hold in DD1 has its reason in `pyproject.toml`.
- **Isolated by default**: with the variable unset, a test that tries an outside address through a raw socket fails to connect in a script run, and one that tries through `httpx` or `httpx2` is refused in a bare `pytest` run.
- **Nothing broke**: `make gate-release` passes in both engines; all three packages build and pass their `doctor`.
- **Existing data opens**: the DD7 check passes.
- `pip-audit` reports only the known `pillow` advisory.
