# Sortie: Connectors per agent

**Status**: completed

## Charter

### Outcome
The operator sets up a chat-platform bot once in Library, then chooses on each agent's Tools tab which paired people and which channels that agent talks to, with no default agent and no channel ids to type.

### Why Now
The operator found the Library connector page the wrong home for routing (2026-11-28 planning conversation). The Mission 23 binding (one `default_agent` plus a `channel_map`, with a connector-level allowlist) cannot cleanly express several agents sharing one bot, and it makes the operator manage raw platform ids.

### Success Criteria
- [x] A connector's Library page has no Binding, Admission or Channel → agent map; it shows Pairing (with an optional **Pair with** agent), a **Paired people** list and a **Channels** list, each row with its agent's pill and a trash button that removes it from every agent.
- [x] An agent's Tools tab has a **Connectors** section: one tile per connector, every peer and channel a switch, channels with **Always listen** (checked by default); entries on another agent sit at the bottom with **Take over**, which moves them on Save.
- [x] A DM or channel message reaches only the agent that has that peer or channel switched on, and is dropped when no agent does; only that agent can send to, read the history of and look up those peers and channels. *(Met on the stub and fake platforms; the real-platform check is post-merge and operator-only, see [flight-debrief.md](flight-debrief.md).)*
- [x] Adding a Discord channel never needs an id, a Telegram group the bot has seen is added by name, and on upgrade each existing connector's allowlisted peers and channels convert with their old agent; setups the new model does not express are left for the operator to set up again (operator ruling 2026-11-28, DD18).

### Constraints
- One-time conversion, no compatibility layer: nothing reads the old config keys afterward.
- Connector secrets keep their masking contract (`SECURITY-MODEL.md` "Connector Channel Contract"). Any check against a real bot needs a token the operator enters (ATC never handles secrets); this flight has no HAT (operator, 2026-11-28), so it verifies with the stub connector and recorded fakes.
- A change to the send, history or lookup tool descriptions is platform prompt text: it lands with an eval run compared against its baseline. The operator approved **one** run, in leg 1 (2026-11-28); a re-run needs a new approval.
- The GleepGlorp connector views and the app guide (`the_one/gleepglorp/guide/`) change in the same flight.

### Approved mockup
Operator-approved mockup, version 4 (2026-11-28): https://claude.ai/artifact/1tJyMxDkGZhoLpfmuonCJj (private to the operator). Crew work from DD14-DD17, which restate it in full. It is a layout and behavior reference drawn in the app's tokens, not in the product's control factories; the build uses the existing `App.ui` factories.

---

## Pre-Flight

### Objective
Move connector routing from the connector's config onto agents. A connector keeps its account (identity, token, enabled, setup steps, pairing, diagnostics) and gains two connector-level lists, paired peers and channels; each entry is switched on for at most one agent, which alone receives its messages and alone may send to it, read its history and look it up. The Library connector page shows the two lists; the agent's Tools tab gets a Connectors section to switch entries on, take them over and add channels by name. A one-time migration converts every existing `default_agent` / `channel_map` / `allowlist` / `always_listen` config.

### Open Questions
- [x] Who answers a DM now that there is no default agent? → DD1
- [x] Pair per agent or select per agent? → DD6 (pair the connector; optional **Pair with** shortcut)
- [x] What happens to a message no agent claims? → DD4 (dropped)
- [x] Can two agents share a peer or channel? → DD1 (no; operator ruling after reviewing shared models)
- [x] What does a taken entry look like on another agent? → DD15
- [x] Where does Always listen live, and what happens on a move? → DD2 (reset to checked when the owner changes; operator choice)
- [x] Library list actions: immediate or on Save? → DD14 (immediate; trash is a two-step confirm; operator choice)
- [x] Does a moved channel keep the old agent's chat? → DD5 (no)
- [x] Discord threads? → DD3 (route as their parent channel)
- [x] HAT leg? → none (operator, 2026-11-28)
- [x] Criterion 4 and the upgrade's narrowings → accepted: "accept and break, just clean up; if certain things break and need to be re-set up that's fine" (operator, 2026-11-28; DD18, criterion 4 reworded)
- [x] Three legs instead of two → three legs, stays a sortie (operator, 2026-11-28)

### Design Decisions

**DD1. One answering agent per entry.** A paired peer and a channel on a connector each have at most one owning agent. The owner receives that peer's DMs or that channel's messages; no owner means dropped.
- Rationale: one bot account carries every agent's traffic and a message carries no agent marker (operator ruling after reviewing "everyone answers", "address by name", "switch command" and "send-only extras"). Several agents in one place is done with one bot per agent (one connector each).
- Trade-off: no shared channels; an agent cannot post into another agent's channel.

**DD2. Storage: two tables, not connector config.** New tables in schema v58, following the v42 rule that every agent-keyed table declares `ON UPDATE CASCADE` (and the `pending_approvals` precedent for the connector key):
- `connector_peers(connector_id TEXT NOT NULL REFERENCES connectors(id) ON DELETE CASCADE, peer_id TEXT NOT NULL, agent_name TEXT NULL REFERENCES agents(name) ON DELETE SET NULL ON UPDATE CASCADE, paired_at TEXT NOT NULL, PRIMARY KEY (connector_id, peer_id))`
- `connector_channels(connector_id TEXT NOT NULL REFERENCES connectors(id) ON DELETE CASCADE, channel_id TEXT NOT NULL, agent_name TEXT NULL REFERENCES agents(name) ON DELETE SET NULL ON UPDATE CASCADE, always_listen INTEGER NOT NULL DEFAULT 1, added_at TEXT NOT NULL, PRIMARY KEY (connector_id, channel_id))`
- `connector_directory` gains a nullable `group_name TEXT` (the Discord server name), written by DD13's `list_channels` / `describe_channel`, and a nullable `parent_id TEXT` (a Discord thread's parent channel), written whenever a thread-type channel is upserted (DD3).

Display names come from `connector_directory` (kind `peer` / `channel`, joined on `platform_id`); a row with no directory name shows its id (DD17). `always_listen` belongs to the current ownership: whenever `agent_name` changes to an agent (a switch-on of an unowned row, a Take over, or the migration), it is set from the request (default `1`); switching off sets `agent_name = NULL`. `Connector.config` becomes closed over `{"enabled"}` only (`models.py::_validate_connector_config`). A new repository module under `the_one/db/` holds the entry queries (not `repositories.py`, which is at its size ceiling).
- Rationale: `update_connector` replaces the whole config dict, so agent-side writes inside config would race connector-page saves; the primary key gives one owner per entry; the foreign keys make agent delete (owner cleared), agent rename (owner follows) and connector delete (rows go) automatic and race-free, including for `evals/tokens.py`'s `ConnectorRepository.delete` teardown.
- Trade-off: two tables plus two directory columns; the closed config validator loses most of its keys.

**DD3. Threads route as their parent channel.** Telegram already sends a topic as `channel_id` = group, `thread_id` = topic. Discord sends a thread's own id as `channel_id` (and `thread_id`) (`discord/plugin.py::_translate_message_create`). Discord's translation therefore resolves a thread to its parent: the plugin caches `parent_id` from `get_channel` next to `channel_type_cache` and emits `channel_id` = parent, `thread_id` = thread. Admission, routing, authorization and the chat key then treat a thread as its parent's entry, with the thread kept in the chat key (`thread_id`) and in send targets. The parent mapping is also **stored**: the thread's directory row carries `parent_id` (DD2), so it survives a restart and the DB-side checks can use it:
- `authorized_agent_for` resolves a `channel_id` with no channel row through the directory's `parent_id` (an explicit thread id from lookup or history authorizes as its parent);
- lookup scoping (DD7) joins owned rows on `COALESCE(parent_id, platform_id)`, so threads of owned channels stay findable;
- `DiscordClient._resolve_channel_id` (which feeds `send`, `send_visual`, `send_visual_fallback` and `history`) returns `target.thread_id` when it is set, so thread sends and history reach the thread.

`fetch_channel_history`'s schema is unchanged: a thread is read by passing its id as `channel_id`, which now authorizes through `parent_id`. Existing Discord thread chats re-key from (thread, thread) to (parent, thread) and start a new chat after the upgrade (accepted breakage, DD18).
- Rationale: today a paired peer in a Discord thread is admitted by the peer-OR-channel union; without this every Discord thread message would be dropped and every thread send refused.
- Trade-off: one more cached field and a thread-aware send target in the Discord plugin.

**DD4. Inbound admission and routing.** In `dispatch_inbound`:
- A **DM** routes to the owner of `envelope.peer_id`'s row. A DM from a peer with no row, **or a row with no owner**, whose text is the live pairing code pairs (DD6); any other such DM is dropped. The peer directory upsert runs only for a peer that has a row (owned or not), never for a stranger, so the SECURITY-MODEL rule holds: the only thing an unadmitted sender can cause is a pairing.
- A **channel message** is admitted when `envelope.channel_id` has a row with an owner; it routes to that owner. Peer rows play no part in channel admission. `should_reply` for a channel = `mentions_bot` OR the row's `always_listen`.
- Order: admission and agent resolution come first; the `/new` interception moves after resolution (it needs the routed agent for DD5's lookup); an unowned target drops before `/new`. The step-limit line is unchanged.
- Rationale: one rule per surface, replacing `is_admitted`'s peer-OR-channel union, under which a paired person was answered in any channel the bot sat in (a deliberate narrowing, DD18).

**DD5. Connector chats are keyed by agent too.** `ChatSessionRepository.find_most_recent_by_external_key` gains a required `agent_name` filter; both callers (`inbound.py` `/new` and `resolve_session`) pass the routed agent. An entry that moves to another agent starts that agent's own chat; the old chat stays, under its agent. Tests pin `THE_ONE_SESSION_CONTINUATION_SECONDS` (read from the environment at call time). DD-11 send-target defaulting reads the session row's own keying and is unchanged; its target is then authorized by DD7.
- Rationale: today the lookup ignores `agent_name`, so after a move inside the continuation window the new agent loads and saves into the old agent's chat.

**DD6. Pairing.** `POST /api/connectors/{id}/pairing-code` takes an optional body `{"agent": "<name>"}` (unknown → 422; a reserved name → the name-rule 422). `ConnectorManager.generate_pairing_code(connector_id, agent_name=None)` stores the agent with the code; `consume_pairing_code` returns the stored agent name or `None` for "no agent", and a distinct value for "no match" (shape left to the leg; never a bare `bool`). Consumption, inside one write transaction: insert the peer with `agent_name` = the code's agent if that agent still exists (re-checked; a renamed or deleted agent → `NULL`, never an FK error); a peer already present keeps its owner unless it has none (re-pairing never takes over). The peer directory row is upserted with the sender's name at pairing. TTL, one live code per connector and the atomic check-and-delete are unchanged.

**DD7. Authorization for the three tools.** One helper, `async delivery.authorized_agent_for(conn, connector_id, *, channel_id=None, peer_id=None) -> str | None`, reads the entry rows at call time: a channel target (a thread resolves to its parent per DD3) is authorized for the channel's owner, a peer target for the peer's owner. `send_to_platform_channel` and `fetch_channel_history` both call it (history stops duplicating the rule). `find_platform_destination` scopes `ConnectorDirectoryRepository.search` to directory rows of entries **owned by the calling agent** (per-target, replacing the connector-level ruling of 2026-09-02, which existed only because the old binding had no per-target owner). No row, or another agent's row, is the existing `[error] [constraint] ...` string.
- Rationale: charter criterion 3; closes today's gap where the default agent could send to any channel id.

**DD8. Tool descriptions (platform prompt text) and the eval.** Change only what became false: the send description's last sentence ("You may DM any allowlisted peer ... bounded by the connector's allowlist") becomes one saying the agent may DM or post to the people and channels switched on for it, including first contact. History and lookup descriptions change only where a phrase is now false. Parameter schemas are unchanged. Eval seeding (`evals/tokens.py` `CONNECTOR_VARIANTS`, `connector_row`) seeds entry rows owned by the variant's agent, so the agent stays connector-bound (like-for-like with the baseline); `evals/harness.py`'s now-dead `bindings` parameter goes. Leg 1 runs `make eval ARGS="measure-prompt"` then `compare --baseline evals/baselines/notes-platform.json` once (operator-approved). A failed compare stops the leg for an operator decision.

**DD9. Who gets the connector tools.** `agent_names_in_use` (factory seeding, `factory.py:696-753`; also `evals/harness.py`) becomes "owns at least one peer or channel row" (`SELECT DISTINCT agent_name` across both tables). `connector_bindings` is deleted. The fail-open on a sqlite/value error stays.

**DD10. Delete and rename.** Handled by DD2's foreign keys: `SQLiteAgentStore.delete` and `rename` drop their `default_agent` / `channel_map` rewriting (`repositories.py:476-498`, `:581-604`) and need no entry code; name repair inherits it through `rename`. The existing chat deletion on agent delete is unchanged. Tests assert the cascade through the store, not by hand.

**DD11. Write paths and atomicity.** Every entry write (pairing consumption, each Library route, the agent route) is one repository method whose checks and writes run inside one `db/_write_lock.py::write_transaction` (the process-global writer lock), so check-then-write is atomic against every other writer, including agent delete/rename and connector delete. No per-connector lock. The agent route also holds `agent_write_lock(name)` (outermost) so the agent cannot be renamed or deleted between validation and write. No network call (`describe_channel`) runs inside either lock: the route calls it first, best-effort, with a short timeout, and passes the learned name in.

**DD12. HTTP surface.**
- `GET /api/connectors` and `GET /api/connectors/{id}` add `peers: [{peer_id, name, username, agent, paired_at}]` and `channels: [{channel_id, name, group, agent, always_listen}]` (`null` when unknown). Secrets masking unchanged.
- `DELETE /api/connectors/{id}/peers/{peer_id}` and `DELETE /api/connectors/{id}/channels/{channel_id}` (Library trash; 404 unknown).
- `POST /api/connectors/{id}/channels` `{channel_id, agent?}` (Library add; an existing row is a 409).
- `GET /api/connectors/{id}/channel-options` → `{options: [{channel_id, name, group, agent}], source: "platform" | "observed"}` (DD13); the client filters by name, so no `q`.
- `PUT /api/agents/{name}/connectors` — the agent page's Save. Body `{"<connector_id>": {"peers": {"<peer_id>": bool}, "channels": {"<channel_id>": {"on": bool, "always_listen": bool}}, "take_over": {"peers": {"<peer_id>": "<expected_owner>"}, "channels": {"<channel_id>": "<expected_owner>"}}}}`; entries left out are unchanged.
  - Switching on a row with no owner sets this agent. Switching on a row owned by another agent is a 409 unless it is in `take_over` with that exact current owner; a different current owner is a 409 too (no silent steal from a third agent).
  - Switching off is conditional (`WHERE agent_name = :this_agent`): it never clears another agent's row; a row that is no longer this agent's is a no-op reported in the response.
  - An unknown peer is a 422 (peers only come from pairing); an unknown channel id is created (the agent page's add box).
  - The path `{name}` is a 404 when unknown and the name-rule refusal when reserved.
  - All-or-nothing across connectors: every check runs first, then every write, in one `write_transaction`; any 409/422 writes nothing. Errors carry `loc` naming the connector and row.
  - Returns the updated connectors list.
- Name validation elsewhere: the Library `POST /channels` `agent` and the pairing-code `agent` are a 422 when unknown and the name-rule 422 when reserved. `tests/test_api_name_rule.py` classifies the agent PUT, the `POST /channels` route and the changed pairing-code body (each EXEMPT with a reason: none sets a name).
- A pasted id that `describe_channel` reports as a thread is stored as its parent channel (the row would otherwise never receive anything); a DM channel id is refused with a 422 ("That's a direct message, not a channel"). Without a live client the id is stored as given.
- `PUT /api/connectors/{id}`: the `allowlist_peers_base` merge (squawk 0288) and `_reject_reserved_binding`'s connector use go with the keys they guarded; the closed validator 422s any old key.
- `_connector_doctor_warnings`: "nothing on this connector is switched on for an agent" replaces the `default_agent` warnings; an owner without the send tool enabled is still warned.

**DD13. Channel options by name.** Two OPTIONAL client methods, discovered with `getattr` like `history`:
- `list_channels() -> list[ChannelOption]` — Discord: `GET /users/@me/guilds` (new `_rest.py` call) then the existing `get_guild_channels` per guild; text and announcement channel types only, grouped by server; results upsert the directory (name and `group_name`). Channels the bot cannot view may appear (no permission computation; out of scope) — choosing one simply never receives messages, and the doctor is the diagnostic. Telegram: absent.
- `describe_channel(channel_id) -> ChannelOption | None` — Discord: existing `get_channel` (plus the guild name); Telegram: new `getChat` call in `telegram/_api.py`. Used when an id is pasted or a channel is created unknown; result upserts the directory.

`channel-options` uses `list_channels` when the connector has a live client that has it (`source: "platform"`), else the directory's observed channel rows (`source: "observed"`). **Degradation contract:** no live client, or a live client whose `list_channels` / `describe_channel` raises (401, 403, 429, timeout, transport error), falls back to `source: "observed"` and never returns an error; the add box always offers **Paste an id**; a failed `describe_channel` leaves the name unknown. Assumption (documented by Discord): a bot token can call `GET /users/@me/guilds` with no OAuth scope. Platform calls are covered by unit tests against recorded fakes (`test_discord_plugin` / `test_telegram_plugin` style) and end to end by the fake-platforms run (Verification).

**Fake platforms.** `scripts/fake_platforms.py` (a FastAPI app driven through the `THE_ONE_FAKE_PLATFORMS_URL` seam, precedent `tests/behavior/charts-reach-platforms.md`) gains `GET /users/@me/guilds`, `GET /guilds/{id}/channels`, a thread channel (type 11 with `parent_id`) from `GET /channels/{id}`, Telegram `getChat`, a fixed guild/channel/thread fixture (or a `_control` seeding endpoint), and a `mentions` option on the Discord inject (today it always sends `mentions: []`; the spec otherwise relies on the default Always listen). `tests/test_fake_platforms.py` pins them. Leg 2 scope.

**DD14. Library connector page.** Sections in order: Identity, Setup steps (rewritten: no "Set a default agent", no Admission), Pairing (an `App.ui.select` **Pair with** — "No agent yet" plus each non-reserved agent — beside Generate pairing code; the code line names the agent), **Paired people** (one row per peer: name, `@username` or id, an `App.ui.chip` with the owner's name or a warning chip "No agent, DMs dropped", an icon-only trash with `App.ui.confirm`), **Channels** (same row shape; "No agent, messages dropped"; the add box from DD17, adding with no agent), Diagnostics, Danger zone. Binding, Admission and the Channel → agent map are removed. List actions apply immediately (operator choice), refresh the page's copy and invalidate the `connectors` store, and never mark the page dirty. Create mode shows no Pairing, Paired people or Channels. Empty lists show `App.ui.emptyState` lines ("No paired people yet. Generate a pairing code above." / "No channels yet."). The Library list row's "N agents" meta (`store.js::App.usage.connectorAgents`, `library-pane.js`) counts distinct owners from the new `peers` / `channels` fields.

**DD15. Agent Tools tab: Connectors section — layout.** A fourth section, **Connectors**, after MCP servers and before Built-in tools, with its own host div (the composite in `agent-editor.js` `case 'tools'`), built by a new module. With no connectors in Library it shows one empty state: "No connectors yet. Set one up in Library." (link). Otherwise one `App.ui.groupTile` per connector, disabled connectors included with their status:
- Master: tristate; on = switch on every row with no owner (never takes over); off = switch off every row this agent owns; disabled when every row belongs to another agent. Count chip "N peers · M channels" (this agent's). The expand button uses `expandLabel` / `toolLabel` ("3 peers, 4 channels"), not "N tools".
- Body: **Peers** — every paired peer as a row with a switch (name, `@username`); then, after a hint line ("On for other agents. Switch them off on that agent first, or take them over here."), rows owned by another agent, greyed, with the owner chip and a **Take over** button. **Channels** — the same, plus an **Always listen** checkbox per row (enabled only while on; checked on switch-on), then the add box (DD17). A connector with no peers: "No paired people yet. Pair someone in Library." (link).
- Take over stages: the row switches on, its Always listen checks, a line reads "Moves from {agent} when you save. {agent} stops answering here.", and the button becomes Undo.
- Controls carry no `data-field`.
- Narrow window (sortie 21): rows wrap as tool rows do; the owner chip and Take over drop below the name. One `test_flow_narrow_*` case covers it (`layout` lane).

**DD16. Agent Tools tab: Connectors section — Save, Cancel, dirty and create.** The section is staged and saved with the page (operator's mockup: Take over "moves them on Save"). This is a deliberate departure from the sortie 09 MCP credentials tile, which saves itself through its own route: the connector switches are part of the agent's configuration the operator edits alongside its tools, and Cancel must undo them with the rest. The section exposes a handle `{isDirty(), payload(), reconcile(connectorsResponse), revert(), setError(loc, msg), destroy()}`:
- Dirty: `agent-form-data.js::checkDirty` becomes `state.dirty = snapshotDiffers || sectionHandle.isDirty()`, so the leave guard, Save/Cancel state and the follow module see staged switches.
- Save (edit): capture `payload()` → rename (if any) → agent PUT → if the section was dirty, `PUT /api/agents/{name}/connectors` (the new name after a rename). The connector PUT's failure is **caught locally**, not by `onSaveError_`, so the normal post-save path always runs (`loadAll`, `renderEditor`, `writeUrl_`, the snapshot rebase), for the agent fields that did save.
  - Success: the section reconciles from the response on the (patched or, after a rename, new) mount; the `connectors` store is invalidated.
  - 409/422: after the post-save path, the section — patched in place, or rebuilt because a rename changed the mount key (`renderEditor` keys by `'edit:' + agent.name`) — is given the captured payload back through a `staged` option on the section builder, then `setError(loc, msg)` and `checkDirty()`; the editor shows "Saved the agent; connector changes were not saved: …". The agent PUT is not undone.
- Save (create): create → connector PUT with `payload()` → then `replaceWithAgent_` (the remount). A connector-PUT failure after a successful create is shown on the new mount as a flash ("Agent created; connector changes were not saved: …") and the section starts from the server state; when the operator leaves instead (`stayed` false) the flash still shows.
- Cancel: `revert()` alongside the form's baseline restore. The follow/fill/self-configuration baseline rebases leave the section alone unless it is clean, in which case it reconciles from the fresh `connectors` store.
- Every path that sets `state.dirty = false` directly (Cancel, delete, create, edit save — controller around :333, :360, :522, :602) reverts or reconciles the section handle in the same step, so the OR in `checkDirty` never goes stale.
- The create form shows the Connectors section, Take over included (its payload goes out after the create, as above).
- Remount side-effect inventory (Mission 31 F3 recommendation 2), recorded in the leg: what Save, a Library list action and a Take over refetch, re-render or leave.

**DD17. Channel add box.** An `App.ui.searchList` combobox. `channel-options` is fetched once when the box opens, cached for the open, and filtered client-side by the synchronous `source(query)`, with `refresh()` after the fetch lands (no request per keystroke). Grouped by server (Discord) or one "Groups the bot has seen" group (Telegram); an owned option shows its owner chip (choosing one on the agent page stages a Take over). A **Paste an id** link button sits below the box, composed outside the factory (no factory change), opening a small inline text input. On the Library page, options that already have a row are shown disabled (no 409 round trip). A row whose name is unknown shows its id in mono with "name not known yet"; it shows the name once `describe_channel` or a first inbound message records one (on the next fetch; no live push).

**DD18. Migration v58 (frozen) and what it narrows.** In `ensure_schema`, `if version < 58:`, idempotent, literals frozen, each table-existence guarded (v53 precedent, `schema.py:3445-3493`):
1. Create both tables and the two directory columns if absent.
2. For each `connectors` row (unparseable JSON: warn and skip; a wrong-shaped but parseable part — `allowlist` not a dict, `peers` not a list, and so on — is skipped by `isinstance` checks, as v53 does). A valid agent = present in `agents` and not `default` / `GleepGlorp`.
   - Each `allowlist.peers` id → peer row, owner = `default_agent` if valid else NULL.
   - Each `allowlist.channels` id → channel row, owner = `channel_map[id]` if valid, else `default_agent` if valid, else NULL; `always_listen` = id in `always_listen`.
   - Each `channel_map` key not in `allowlist.channels` → channel row with owner NULL, `always_listen` = key in `always_listen`.
   - `always_listen` ids in neither list are dropped.
   - Config rewritten to `{"enabled": <value>}` when `enabled` was a bool, else `{}`.
3. `INSERT OR IGNORE INTO schema_version (58)`; commit. `schema.py` is at its size ceiling (3662/3662): the leg raises `tests/test_python_module_size.py`'s `ALLOWANCE` ceiling with a reason (sortie 20 precedent).

Converted channels keep their always-listen value (no channel starts answering un-mentioned messages because of the upgrade). **Accepted breakage** (operator, 2026-11-28: "accept and break, just clean up; if certain things break and need to be re-set up that's fine"):
- (a) a `channel_map`-only channel answered only paired people; it converts with no agent (giving it an owner would open it to everyone in it);
- (b) a paired person posting in a channel nobody listed was answered by the default agent; DD4 no longer admits it;
- (c) the default agent could send to any channel id; DD7 limits sends to owned channels;
- (d) existing Discord thread chats re-key (DD3) and continue as a new chat;
- (e) a bot on the old peer allowlist converts as a paired peer, but a new bot cannot be paired afterward (both plugins drop foreign bots before dispatch, so a bot never sends a pairing code, and peers have no add-by-id); bot peers survive only through the migration.

No upgrade warnings or notices are built for these; the operator re-sets them up on the new pages. The ordinary doctor warning (DD12) still names a connector with nothing switched on.

Tests: `TestSchemaV58` in `tests/test_db_migration.py` covering each bullet, rewind-and-rerun idempotence, a dangling and a reserved `default_agent`, wrong-shaped parts and unparseable JSON.

**DD19. GleepGlorp.** `connectors_view` detail replaces `default_agent` and `channel_bindings` with `channels: [{channel, agent}]` and `peer_count`; peers stay out of the view, as the allowlist did. Provenance, stated per path (the M36 F2 L3 rule):
- `connectors.detail.channels[].channel` — **outside** (a directory display name the platform writes: anyone who can rename a Discord channel or retitle a Telegram group controls it; falls back to the id);
- `connectors.detail.channels[].agent` — operator;
- `connectors.detail.peer_count` — operator (a count, no platform text).

`ALLOWED`, `OPERATOR_PATHS`, `REVIEWED_ALLOWED` and `tests/_gleepglorp_seed.py` follow. The view field list is not prompt text, so no GleepGlorp eval. Guide: `connectors.md` "Who the bot answers" is rewritten for Pairing / Paired people / Channels; `agent-tools.md` gains the Connectors section (leg 3, against the built labels).

**DD20. Browser lane.** New browser tests for the agent section are named `test_flow_connectors_*.py` in a new canonical lane `connectors` (glob), with a provisional budget re-measured on a quiet host; `agent-tabs` (728/750 s) must not absorb them. Library-page tests stay in `test_studio_connector_editor.py` (`library`). `tests/test_run_tests_lanes.py` and the lane table follow. New test ids go into `docs/ui-testid-registry.md`.

**DD21. Retired with the old keys.** `is_admitted`'s union, `_resolve_agent_name`, `_pair_peer`'s allowlist append, `connector_bindings`, the `allowlist_peers_base` merge and its stale-save test intent (the race it guarded leaves with the field), `_reject_reserved_binding`'s connector branch, and the old seeds (`tests/browser/seeders.py::seed_connector` / `seed_stub_connector`, `tests/_routine_app.py`, `tests/_gleepglorp_seed.py`, `scripts/ui_capture.py`, `evals/tokens.py`). The plugins' connect-time `allowlist.peers` snapshot (it lets allowlisted bots through) becomes a connect-time snapshot of paired peers, read by the manager and passed in; it goes stale between reconnects, which is harmless because `dispatch_inbound` is the real gate (and new bots cannot be paired at all, DD18 (e)). Removing-dead-code convention: no shims, no aliases.

### Citation Audit

Verified against the working tree at `3a3f8535` (2026-11-28): recon by an Explore agent, key rows re-checked by the Flight Director, and the Architect's cycle 1 and cycle 2 spot-checks (no stale rows). Cycle 2 also confirmed the cascades fire: `SQLiteAgentStore.rename` is an in-place `UPDATE agents SET name`, `delete` ends with `DELETE FROM agents`, `ConnectorRepository.delete` is a plain `DELETE FROM connectors`, and the template DBs enable foreign keys. Re-checked at execution start against `main` `1aeec56d`: no change in the cited files; `CURRENT_VERSION` still 57.

| Citation | Status |
|---|---|
| `the_one/db/schema.py::CURRENT_VERSION` — 57; `if version < N:` blocks in `ensure_schema`; v53 rewrites connector config in place (:3445-3493) | verified |
| `the_one/db/schema.py` v42 rule — future agent-keyed tables declare `ON UPDATE CASCADE`; `pending_approvals.connector_id` FK precedent (:1545) | verified (Architect) |
| `the_one/db/connection.py` — `PRAGMA foreign_keys=ON` on the shared connection (:58) | verified |
| `the_one/db/schema.py` — `connectors.id TEXT PRIMARY KEY` (v39 rebuild, :2770) | verified |
| `the_one/db/models.py::Connector._validate_connector_config` — closed key set (:231) | verified |
| `the_one/interfaces/web/connectors_api.py::update_connector` — whole-dict `merged.update(data)` (:257); `allowlist_peers_base` (:243) | verified |
| `the_one/db/repositories.py::ChatSessionRepository.find_most_recent_by_external_key` — no agent filter; callers `inbound.py:145`, `:196` | verified |
| `the_one/connectors/inbound.py` — `is_admitted` (:113), `should_reply` (:121), `_pair_peer` (:131), `resolve_session` (:174), `_resolve_agent_name` (:320); `/new` (:395) runs before agent resolution (:402) | verified |
| `the_one/connectors/manager.py` — `generate_pairing_code(connector_id) -> str` (:76), `consume_pairing_code(...) -> bool` (:83) | verified |
| `the_one/connectors/delivery.py::authorized_agent_for(connector, *, channel_id)` (:40); `tools/connector_history.py:73-86` duplicates the rule | verified |
| `the_one/connectors/discord/plugin.py` — thread types set `thread_id = channel_id` (:153, :200); `channel_type_cache` (:70); `DiscordClient._resolve_channel_id` ignores `target.thread_id` (feeds send, send_visual, send_visual_fallback, history) | verified / verified (Architect) |
| `the_one/connectors/discord/plugin.py` (:185) and `telegram/plugin.py` (:114) — foreign bots dropped before dispatch | verified (Architect) |
| `the_one/interfaces/web/static/js/areas/studio/agent-editor-controller.js::renderEditor` — mount keyed `'edit:' + agent.name` (:187) | verified (Architect) |
| `the_one/agent/factory.py` — `connector_bound = ... agent_names_in_use(conn)` (:700), fail-open (:703) | verified |
| `the_one/agent/service.py::agent_write_lock(name)` (:113); `the_one/db/_write_lock.py::write_transaction` process-global, non-re-entrant | verified / verified (Architect) |
| `the_one/db/repositories.py::SQLiteAgentStore.delete/rename` — `default_agent` / `channel_map` rewrites (:476-498, :581-604) | verified |
| `the_one/connectors/discord/_rest.py::get_guild_channels` (:210), unused; no list-guilds call | verified |
| `the_one/connectors/telegram/_api.py` — no `getChat` | verified |
| `the_one/interfaces/web/static/js/ui/search-list.js::App.ui.searchList` (:90) — synchronous `source(query)`, no footer action | verified (Architect) |
| `the_one/interfaces/web/static/js/areas/studio/agent-form-data.js` — `collectFormData` sweeps `[data-field]` (:86-112); `checkDirty` compares the snapshot only | verified (Architect) |
| `the_one/interfaces/web/static/js/areas/studio/agent-editor-controller.js::save` — edit path clears dirty then `renderEditor`/patch; create path `replaceWithAgent_` remounts | verified (Architect) |
| `the_one/interfaces/web/static/js/store.js::App.usage.connectorAgents` reads `default_agent` / `channel_map`; used by `library-pane.js:267` | verified (Architect) |
| `the_one/gleepglorp/view_core.py::ALLOWED` connectors detail (:143); `read_tool.py` description names no fields (:30-34) | verified |
| `evals/tokens.py` — seeds `{"default_agent": agent_name}` (:41-49, :420-441); `evals/harness.py:854` calls `agent_names_in_use` | verified (Architect) |

### Prerequisites
- [x] Sortie 21 is on `main` (#402; its PR #393 closed unmerged). This sortie branches from `main` `1aeec56d` as `sortie/23-connectors-per-agent` (renumbered from 22: `main` took sortie 22, #405, during planning).
- [ ] Eval plan token present at `~/.config/the-one-evals/plan-token` before leg 1's eval step (existence only, never printed); re-verified at leg 1.
- [ ] Behavior-spec runs (leg 3): a dedicated dev instance (port ≥ 8490, scratch data dir under `$HOME`, `THE_ONE_DEV_MODE=true` with the stub-connector seam), and the fake-platforms server started first on its own port ≥ 8490 (per `charts-reach-platforms` Preconditions); never 8484/8485; re-verified at leg 3.

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete
- [ ] Prerequisites verified (per leg, at execution)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
**Leg 1** replaces the data model and everything that reads it, leaving the tree green: v58 and the entry repository; the closed validator; Discord thread-to-parent resolution; inbound admission, routing, pairing with an agent and the agent-keyed chat lookup; the authorization helper and the three tools, their descriptions, the eval seeding and the one eval run; factory seeding; the plugins' paired-peer snapshot; the GleepGlorp view and provenance; `peers` / `channels` on the connector GETs; the DD12 entry **write** routes (Library `POST` / `DELETE` for peers and channels, and the agent `PUT /api/agents/{name}/connectors` with DD11 atomicity) — they are in leg 1 because the re-written seeders and the Library list "N agents" test seed owned channels through the API, and the re-authored behavior specs name them in Preconditions; the `connectorAgents` switch; a one-line removal of the Binding / Admission text from the guide's `connectors.md` (the full rewrite is leg 3); removal of the Library editor's Binding, Admission and Channel → agent map sections and their tests, plus every old-key seed and selector (squawk 0334 grep: `default_agent|channel_map|allowlist|always_listen|connectorAgents` across `the_one/`, `tests/`, `scripts/`, `evals/`); `SECURITY-MODEL.md` "Connector Channel Contract"; the behavior specs that encode the old keys (`stub-connector-round-trip`, `directory-lookup-send`, `discord-live-round-trip`, and the specs seeding `default_agent` in Preconditions). Between legs the editor has no peer or channel lists; pairing still works (it pairs with no agent).

**Leg 2** adds channel discovery: DD13 channel options (Discord guilds and channels, Telegram `getChat`, the degradation contract), the `channel-options` route, pasted-id handling (thread → parent, DM refused), the fake-platforms extensions, the doctor warnings, and the README / `agents.md` / `docs/connector-setup.md` route and contract docs (with the post-merge Telegram checklist). Purely additive.

**Leg 3** builds the UI on legs 1-2: the Library page (DD14), the agent section and its Save integration (DD15-DD16), the add box (DD17), the guide (DD19), the `connectors` lane and testid registry (DD20), control-inventory rows for any new factory, and the remount side-effect inventory. It closes with the full gate (`make gate`, every lane, `THE_ONE_TEST_NETNS=1`, plus `ruff check` and `ruff format --check`), a run of `stub-connector-round-trip`, and a run of the new fake-platforms spec (Verification) on a dev instance. `discord-live-round-trip` is re-authored in leg 1 but **not run in-flight** (it needs a real token): it is marked "Last Run: never (post-merge, operator)".

### Checkpoints
- [x] v58 converts a seeded legacy database correctly and the unit tier is green (leg 1)
- [x] Stub round trip (unit): a DM routes to its owner, an unowned peer's DM drops, a moved channel starts a new chat, a Discord thread routes as its parent (leg 1)
- [x] Eval compare within the gate against `notes-platform.json` (leg 1)
- [x] Agent PUT: take over, conditional switch-off and all-or-nothing pinned by tests (leg 1)
- [x] Channel options: platform, observed and degraded paths pinned against recorded fakes; fake-platforms extensions pinned (leg 2)
- [x] Library page and agent section save, take over and add by name (observed path on the stub, platform path on the fakes); full gate green; `stub-connector-round-trip` and the fake-platforms spec pass on a dev instance (leg 3)

### Adaptation Criteria

**Divert if**:
- The eval compare fails its gate (stop; operator decides; no second run without approval).
- The fake-platforms run shows the DD13 wiring cannot deliver a channel picked by name end to end — re-plan the add box with the operator. (A real-bot refusal after merge is covered by the degradation contract and logged as a squawk.)
- Any leg cannot leave the tree green without the next leg's work — re-cut, do not ship a red leg.

**Acceptable variations**:
- Exact module names and file splits; response field names if an established naming convention applies.
- Copy wording within the mockup's meaning.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses.

- [x] `routing-on-the-agent` - v58 and conversion, entry repository, thread-to-parent (stored), inbound routing and agent-keyed chats, pairing with an agent, tool authorization and descriptions (+ the one eval run), factory seeding, GleepGlorp view, connector GETs, the entry write routes and the agent connectors PUT, retire the old keys, editor sections and seeds, SECURITY-MODEL, behavior specs
- [x] `channel-options` - Discord guild/channel listing, Telegram `getChat`, the `channel-options` route and degradation contract, pasted-id handling, fake-platforms extensions, doctor, route docs
- [x] `connectors-on-library-and-agents` - Library Pairing / Paired people / Channels, agent Connectors section with Save integration and Take over, add box, guide, `connectors` lane; full gate and the stub and fake-platforms behavior specs

No HAT leg (operator, 2026-11-28). Three legs, one over the sortie's soft limit of two build legs (the slot the HAT would have used): the Architect's cycle 1 split leg 1 because it was too large to build and review in one pass. The decisions remain one cluster; the operator kept it a sortie (2026-11-28).

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [x] Tests passing (unit tier and every browser lane, `THE_ONE_TEST_NETNS=1`; lint + format check)
- [x] Documentation updated (connectors README, SECURITY-MODEL, agents.md, connector-setup, app guide, ui-testid-registry)

### Verification
- Unit: migration (DD18), threads (DD3: inbound as parent, an explicit thread target authorized through the stored `parent_id`, lookup finding threads of owned channels, `_resolve_channel_id` posting to the thread), inbound routing and drops (DD4, including no directory row written for a stranger's DM), agent-keyed chats (DD5), pairing with/without an agent and the deleted-agent case (DD6), the send/history/lookup authorization matrix (DD7), factory seeding (DD9), FK cascades on agent delete/rename and connector delete (DD10), every DD12 route including 409/422, take-over owner mismatch, conditional switch-off and all-or-nothing, channel options with and without a live client against recorded fakes (DD13), GleepGlorp provenance (DD19), the name-rule classification.
- Unit (DD13 degradation): `channel-options` falls back to `observed` when `list_channels` raises 401 / 403 / 429 / timeout with a live client.
- Eval: one `measure-prompt` + `compare` against `evals/baselines/notes-platform.json` (DD8).
- Browser: `library` (Library page), `connectors` (agent section), `layout` (narrow case), `routing` (store and guard tests), and every lane the squawk 0334 grep matches.
- Behavior: `stub-connector-round-trip` re-authored and run on a dev instance (leg 3).
- Behavior, fake platforms (new spec, slug `connectors-per-agent-fake-platforms`, apparatus: browser + the fake-platforms inject/`received` log, as `charts-reach-platforms`; drafted here, authored at leg 3 design; about 8 steps). Key observables: a Discord channel picked by name (`source: "platform"`) on an agent and saved; a gateway-injected message in it reaches that agent and the reply appears in the fake's `received` log; a thread message in that channel routes the same way; a Discord DM from a peer owned by another agent goes to that agent, not this one; a Telegram group added by pasted id shows its `getChat` title; a Take over moves a channel and the next message reaches the new owner in a fresh chat.
- Real platforms, post-merge, **operator only** (needs bot tokens; ATC does not run these): `tests/behavior/discord-live-round-trip.md` re-authored with a guild-listing add and a thread step, and a short Telegram checklist added to `docs/connector-setup.md` (add by id via `getChat`, add a seen group by name, a DM to the owning agent, the privacy-mode caveat). A failure is logged as a squawk, not reopened as this flight; the debrief records whether the checks ran.

### Accepted risk
Even with the fakes, these are only seen against real platforms: Discord's real payload shapes and permissions (channels the bot cannot view, announcement and forum types, rate limits across many servers); Telegram's real `getChat` behavior for groups the bot left, supergroup id migration, and privacy mode limiting which groups the bot has "seen"; real-model behavior for the changed send description on a platform (the one eval run covers it off-platform). Low to moderate with the degradation contract in place.
