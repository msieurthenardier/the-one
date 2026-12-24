# Sortie: One-click MCP reconnect

**Status**: completed

## Charter

### Outcome
MCP servers connect when the user saves them, one Reconnect button does the rest, and the app runs on `mcp` 2.4.0.

### Why Now
Sortie 34 held `mcp` at 2.3.0 because 2.4 stops renewing sign-ins the way we store them. While planning the update, the operator asked for a simpler page: resetting a connection takes Forget tools list and then Test, and a saved change does not connect (2026-12-24).

### Success Criteria
- [x] **One button.** Reconnect replaces Test, Forget tools list and Reset connection on the MCP server page. It starts fresh, connects and loads the new tools list. A sign-in, if needed, comes up in the same step.
- [x] **Saving connects.** Every save of an MCP server on its page reconnects it and shows the result.
- [x] **Current library.** The app runs on `mcp` 2.4.0. New sign-ins survive a restart and the end of their access. Connection errors are as clear as today.
- [x] **MCP logo.** It replaces the generic server icon where the app shows MCP servers.

### Constraints
- A saved sign-in is never sent to a server other than the one it was made for.
- No test uses the operator's real sign-ins or running app. Nothing uses plan quota without approval.
- Old sign-ins need not carry over: one new sign-in is accepted.

---

## Pre-Flight

### Objective
Move `mcp` to 2.4.0 with its two new sign-in fields stored, and rebuild the MCP page's connection controls around one action.

### Open Questions
- [x] Layout: Reconnect beside the status line (A) or in the header (B)? A (operator, 2026-12-24).
- [x] Keep the old tools list when a reconnect fails? Yes (operator, 2026-12-24).
- [x] 2.4.0 or 2.4.1? 2.4.0. It passed the 5-day soak on 2026-12-23 (uploaded 2026-12-18 23:43 UTC); 2.4.1 is one day old and changes server request parsing, logging and docs.
- [x] Is an eval run needed? No. The changed schemas are the self-configuration tools' only (titles gone), and no scenario under `evals/` uses them. DD3 pins the difference instead.

### Mockup (layout A, approved by the operator 2026-12-24)
```
┌ Connection ─────────────────────────────────────────┐
│ URL  [ https://mcp.example.com/mcp                ] │
│                                                     │
│ ● Connected · checked 3:42 PM   [Reconnect] Sign out│
└─────────────────────────────────────────────────────┘
```

| When | The line shows |
|---|---|
| A save or Reconnect is running | `Connecting…`; Reconnect disabled |
| Sign-in needed after Reconnect | the sign-in window opens; Reconnect stays usable and starts over (changed in the HAT) |
| Sign-in needed after a save | `Sign-in needed`; Reconnect opens the sign-in window (changed in the HAT: no Sign in button) |
| Sign-in cancelled, or its window closed | `Sign-in needed`, with "Sign-in was cancelled." below (changed in the HAT) |
| Failed | `Couldn't connect · last connected 3:42 PM`, with the reason below |
| Unsaved changes | Reconnect disabled, with the note "Save to reconnect" |
| Not signed in | no Sign out |

### Design Decisions

**DD1. `mcp==2.4.0`; the storage saves who issued a sign-in.** `MCPSourceTokenStorage` reads and writes `bound_issuer` and `bound_client_id`, and both join `OAUTH_MANAGED_SECRET_KEYS` (that set also keeps them out of request headers and API answers).
- `set_tokens` replaces the whole token set. A field the new tokens lack is removed, the refresh token included: 2.4 carries an unchanged refresh token forward itself, and keeping ours would label an old token with a new issuer (review finding).
- Sign-ins stored by 2.3 lack them. They work until their access ends and then need one sign-in. Not chosen: filling them in from the stored registration. It works (spike), but the operator does not need it, and it would be code for one upgrade.
- `TheOneOAuthClientProvider._initialize` stays: it stops an expired token from being sent. Its docstring says why it still exists under 2.4.
- Not chosen: the library's new `mcp.client.oauth`. `OAuthClientProvider` is deprecated in its docs but works and raises no warning.

**DD2. Match on types where 2.4 has them.** `_is_session_terminated` becomes `isinstance(exc, SessionNotFoundError)`. This also fixes a gap in 2.3: a server that answers a lost session with its own JSON error was not recognised, so the dead connection stayed in use. The registration check in `mcp_connection_flow.py` (`startswith("Registration failed:")`) accepts 2.4's new prefix. The unsupported-version and message-size texts, the "OAuth flow error" log filter and `_tool_manager` are unchanged in 2.4; their tests stay as the alarm. Tests that fake "Session terminated" raise the new type.

**DD3. The self-configuration tools' schemas change, and a test says how.** Under 2.4 the generated schemas have no `title`, and JSON results are compact. Names and descriptions are the same. The flight log records the diff; a test pins that no generated `title` returns. Stored tool lists are rewritten at startup, as today.

**DD4. Every connection check starts fresh.** `POST /api/mcp-sources/{id}/test/connect` first closes the server's open connections and forgets the remembered protocol, then finds everything out again. No separate "forget" step or flag is needed.
- What was stored is replaced by a new answer, never dropped beforehand (review finding). A known `auth_posture` does not skip the probe any more, but it is still used to tell a rejected key from a missing sign-in, so a wrong key on a server without sign-in never opens a sign-in window. The "set per agent" path keeps the stored posture, as today.
- `_cache.tools` and the per-agent tool lists are replaced or dropped on success and kept on failure, so a short outage does not empty them. The status line already says "last connected".
- **The sign-in is kept unless the server refuses it.** Today a server that does not answer in time also clears it (`TOKEN_FAILURE_MARKERS`). With a check on every save, a slow server would sign the user out, so only `MCPAuthRequired` clears it. With 2.4 a dead token raises that. The markers go if nothing else reads them.
- An agent in mid-call gets a plain "connection closed" tool error with no retry, as with Reset today; the tool may already have run. Closing can take up to 10 s for each stuck connection.
- Rows that belong to the self-configuration tools are refused, as `test/agent` refuses them.
- The route keeps its address and loses its optional body (testing unsaved values): only the page used it. `recordable` and `record_era` go with it, in leg 2.
- `POST .../test/agent` (an agent's own credentials) is unchanged.

**DD5. An answer about old settings is not recorded.** Two checks can overlap when the user saves twice. Each write a check makes (tools, posture, protocol, `last_check`, and clearing a refused sign-in) happens only if the row's type, configuration (without `_cache`) and operator secrets still equal what it connected with. The comparison and the write share one transaction (`merge_cache` and `update_in_txn` gain it). OAuth-managed keys are left out of the comparison, because a renewal changes them.
- The remembered protocol is recorded inside `MCPClient.connect` today; for this route it is recorded after the guarded write.
- The check compares again before it starts a sign-in. If the row has moved on, it answers `{"status": "superseded"}`, records nothing, and the page ignores it.
- On the page, a save cancels the running check or sign-in window, resets its state and starts a new check. One run number covers the answer, `settle` and `rerun`, so an old run can neither show a result nor release the button.

**DD6. Saving connects.** After a successful create or save, the page runs the same action as Reconnect, for local programs too (today only a new remote server does this).
- It runs in the page, not in the PUT route: a save must not wait for a slow server, and a sign-in needs the page.
- The save's click is over by then, so a sign-in shows a **Sign in** button (the existing `noAutoPopup` path) instead of a blocked window.
- Saving with nothing changed is not possible today (Save is disabled); Reconnect covers it.
- A change approved from GleepGlorp reconnects when that server's page is open and has no unsaved edits (wired in `mcp-editor-follow.js`, which does not pass through the save callback). Otherwise the server shows "Not connected" or its last state until the page is opened and reconnected; agents connect with the new settings on their next use, as today. Recorded as a limit, not built.

**DD7. A changed address or type signs out, and nothing can sign it back in late.** In the write path beside `_prune_cache_on_server_change` (and not inside its "has a cache" condition), a change of `type` or `url` also drops every key in `OAUTH_MANAGED_SECRET_KEYS`, and `_cache.tools` and server info. A changed local command or arguments drops `_cache.tools` too. Today the keys stay, so the old server's access token would be sent to the new address; DD6 would make that automatic.
- **Late writes are refused** (review finding). A sign-in or a renewal that started before the change could store the old server's token on the changed row, and its whole-row write could undo the save. `MCPSourceTokenStorage` is bound to the type and URL it was built for. It reads nothing and writes nothing when the row no longer matches, and it writes through `update_in_txn`.
- **Sign out has the same protection.** The storage also carries the server's in-memory sign-in number, which Sign out and a changed address raise; a storage with an old number is refused. In memory is enough: one process owns the database, and a sign-in does not outlive it.
- A refused write fails that sign-in with a plain message; it is never reported as signed in.
- Any change of the URL counts, not only the host: a token is made for one address, and a wrong guess leaks it.
- It covers all writers: the page, GleepGlorp's proposals and any other caller of `mcp/service.py`.
- **Headers and keys the user entered are kept**, Sensitive ones and per-agent ones included, and go to the new address, as today. They are the user's settings for this server, and moving a server to a new address with the same key is ordinary. GleepGlorp's approval card already warns about it (`WARN_URL`); its text drops the sign-in, which no longer follows. The page does not warn: the user is typing the address. A per-agent `Authorization` that a sign-in was holding back becomes active again after the sign-out; accepted for the same reason.
- The page says so: after such a save the line shows the new check's result, usually "Sign-in needed".

**DD8. Sign out replaces Reset connection.** Shown only for a signed-in remote server, with the same confirm step, on the existing `DELETE .../connection` route, which moves to `update_in_txn` (today it can write back a row read before a save). It also stops a sign-in in progress (DD7). After it the line says "Not connected" and focus goes to Reconnect. Forget tools list is removed.

**DD9. The MCP logo is one inline icon.** Added to `icons.js` as `mcp`, drawn with `currentColor` like the others, from the project's own SVG (`modelcontextprotocol/modelcontextprotocol`, `blog/assets/logo`; MIT and Apache-2.0), with source and licence in the file. It replaces `server` in the Library list, the only place that shows the generic icon. `server` is removed if nothing else uses it. A server's own icon on its page stays.

**DD10. Words.** Button "Reconnect"; "Connecting…" replaces "Testing connection…"; "Sign out". The agent's Tools tab keeps its Test button for the agent's own credentials. The app guide (`mcp-servers.md`), `the_one/mcp/README.md`, `agents.md`, the test id registry and the control inventory follow.

### Existing tests that change
About 17 browser files and 10 unit files name the old controls or the route body. Tests of Forget, Reset and testing unsaved values are inverted or removed with their feature; none is kept as a skip.

### Citation Audit
Checked 2026-12-24 at `2cb53210`.

| Claim | Status |
|---|---|
| Full unit tier on 2.4.0 without changes: 4 failures (2 app: the registration text; 2 test: storage without the bound fields) | verified by spike |
| With both fields stored, an expired token renews on a fresh provider with `interactive=False`; without them, `MCPAuthRequired` | verified by spike against the project's fake server |
| `_discard_credentials_not_for` drops a refresh token that has no `bound_issuer` | verified by reading 2.4.0 |
| 2.4 raises `SessionNotFoundError` for every lost-session 404 | verified by spike |
| `replace_mcp_source` keeps managed secrets on a URL change; only `last_check`, `auth_posture`, `protocol_fallback` are dropped | verified by reading |
| After a save only a **new remote** server connects by itself | verified (`mcp-glue.js` `onSaveSuccess`) |
| Only the page sends a body to `test/connect` | verified by search |
| `icon: 'server'` is used once, in `library-pane.js` | verified by search |
| Packaging collects the new submodules (`collect_submodules("mcp")`) | verified by reading; not built |

### Prerequisites
- [x] `mcp` and `mcp-types` 2.4.0 past the soak; no other package has to move (spike).
- [x] Layout chosen by the operator.

---

## In-Flight

### Technical Approach
Leg 1 changes the library and the server side and leaves the page working as it is. Leg 2 rebuilds the page's controls on it. Both land uncommitted; one review, one gate.

### Legs
- [x] `library-and-connect` - DD1, DD2, DD3, DD4 (except the body), DD5 server side, DD7. High risk: sign-in storage and what gets sent where.
- [x] `one-reconnect-button` - DD4's body removal, DD5 page side, DD6, DD8, DD9, DD10. High risk: state changes on a page with overlapping requests.
- [x] `hat-reconnect` (chosen by the operator) - the operator walks the page on a scratch instance.

---

## Post-Flight

### Verification
- A changed address never carries the old token: a test server at the new address records what it receives. Also with a sign-in and with a renewal in flight during the save, and after a sign-out.
- A server that does not answer keeps the sign-in.
- A rejected key on a server without sign-in never opens a sign-in window.
- An expired sign-in renews with no prompt after a restart (fake server).
- A save during a running check: the newer settings' result is the one shown and stored.
- Browser tests in both engines for: Reconnect on a connected, failed and signed-in server; save of a remote and a local server; sign-in after a save; sign out.
- Standard gate. No package build: nothing in packaging changes.
