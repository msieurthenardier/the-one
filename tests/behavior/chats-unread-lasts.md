# Behavior Test: Unread chats last and every window agrees

**Slug**: `chats-unread-lasts`
**Status**: ready
**Created**: 2026-12-05
**Last Run**: never

## Intent

Verifies Mission 38 Flight 1 end to end against a real server and real browsers: a web chat
whose reply finishes while the operator is elsewhere becomes unread; the unread state shows on
the Chats row and the Chats rail count; it survives a page reload and a server restart; reading
the chat in one window clears it in another window without a reload; a reply that finishes while
the chat is on screen stays read; and a GleepGlorp drawer conversation read in the drawer clears.
Unit and browser tests cover each piece; only a real restart with two live windows shows that the
state is durable and shared, which is what the operator reported broken.

Finalized against the shipped build in Flight 1 Leg 4, `rail-count` (DD12): the selectors, the
rail copy and the seeding calls below are the shipped ones.

Selectors used by the steps: the Chats rail link `[data-testid="rail-chats"]` and its badge
`[data-testid="rail-chats"] .ui-rail-badge` (hidden at 0, otherwise the count, "99+" above 99);
a chat's row `[data-testid="chat-row"][data-id="<session id>"]`, whose unread mark is
`.ui-list-pane-activity--new` (a dot, a semibold `.ui-list-pane-label`) and whose accessible
name ends ", Unread" (", Working" while its reply runs, the working ring is
`.ui-list-pane-activity--working`); the drawer button `[data-testid="gg-corner-button"]` and the
drawer `#gleepglorp-drawer`.

## Preconditions

- A scratch instance per `CLAUDE.md` "Behavior-test credential convention": port 8490 or higher
  (check it is free with `ss -ltn`), a scratch data directory under `$HOME` (never the operator's
  default data directory, never 8484 or 8485), `THE_ONE_DEV_MODE=true`, started with `exec` from
  a scratch working directory, PID recorded and confirmed to own the port.
- The API credential exists in the scratch data directory (`the-one rotate-api-credential`
  with `THE_ONE_DATA_DIR` set); every REST call carries it as a bearer token, never printed.
- Seeded through REST (bearer credential, scratch instance with `THE_ONE_DEV_MODE=true`):
  `POST /api/providers` `{"name":"unread-mock","type":"mock","base_url":"","config":
  {"models":["mock-default"],"delay_ms":1500,"response":{"content":"Probe reply"}}}` (201, keep
  the `id`); `POST /api/agents` `{"name":"Unread Probe","provider_config_id":"<id>",
  "llm_model":"mock-default","system_prompt":"mock"}` (201); `PUT /api/gleepglorp`
  `{"enabled":true,"provider_config_id":"<id>","model":"mock-default","web_access":true,
  "memory":true,"retention_days":30}` (200) so GleepGlorp is ready; `POST /api/chat/sessions`
  `{"agent_name":"Unread Probe","title":"Bystander","created_at":"<one hour ago, ISO UTC>",
  "updated_at":"<same>"}` (201: a chat created before step 1, so it is read and older than every
  chat the steps create). Record its id from the response.
- Read a chat's state with `GET /api/chat/sessions`: each row carries `id`, `unread` and
  `reply_seq`. The GleepGlorp chat is the row with `platform` null that is not the Bystander and
  not the "Unread Probe" chat (it appears after step 10).
- Chats opens the newest chat when it arrives with nothing open, and a chat on screen is read
  (flight DD4a). A window that must see an unread row without reading it therefore enters Chats
  by the deep link `#chats/<Bystander id>`, never by the rail.
- Two browser contexts ("window A", "window B"), viewport 1440x900, each signed in with its own
  handoff mint.

## Observables Required

- **browser**: headless Chromium over CDP with real key and pointer input (Playwright), two
  contexts. Reads: the Chats rail link's accessible name (`get_by_role('link', name='Chats, 1
  unread', exact=True)`) and its visible badge text; each Chats row's unread state (the
  `ui-list-pane-activity--new` slot and its ", Unread" run); the GleepGlorp drawer's open state.
- **http**: `GET /api/chat/sessions` with the bearer credential (each row's `unread` and
  `reply_seq`), via `curl`.
- **shell**: stopping the instance by its recorded PID and starting it again on the same port and
  data directory; `ss -ltnp` to confirm the new PID owns the port.

## Steps

| # | Actions | Expected Results |
|---|---------|------------------|
| 1 | Window A: navigate to `#chats/<Bystander id>`. Window B: open Settings. | Both windows: the Chats rail link's name is "Chats" with no count, and no badge is visible. No error messages. [a11y] |
| 2 | Window A: choose New chat, pick "Unread Probe", send "first". As soon as the working ring shows on the row, go to Settings. | Window A is on Settings. The row was working when A left. |
| 3 | (Wait point) | Within 5 s of the reply finishing: in both windows the Chats rail badge reads "1" and the link's name is "Chats, 1 unread". `GET /api/chat/sessions` shows the chat with `unread: true` and `reply_seq: 1`. [a11y] |
| 4 | Window B: navigate to `#chats/<Bystander id>`. Do not open the "Unread Probe" chat. | Window B shows Bystander. Its row for the "Unread Probe" chat shows the unread dot and its title is semibold; its accessible text includes "Unread". The working ring is gone. The rail badge still reads "1" in both windows. |
| 5 | Window A: reload the page and wait for it to load (stay on Settings). | Window A's rail badge reads "1" after the reload. |
| 6 | Stop the instance by its recorded PID. Start it again on the same port and data directory; confirm the new PID owns the port. Do not reload either window. | Within 15 s both windows have reconnected: the rail badge reads "1" in both, window B's row still shows unread, and the REST list still shows `unread: true`, `reply_seq: 1`. No error messages remain on screen. |
| 7 | Window A: navigate to the bare address `/` (no hash), as the desktop app does at start, and wait for Chats to load. | Window A lands on Chats and opens "Unread Probe", the newest chat. Within 3 s, without a reload: both windows' badges are hidden and their rail names are "Chats"; window B's "Unread Probe" row no longer shows unread. REST shows `unread: false`. |
| 8 | Window B: open the "Unread Probe" chat. | Window B shows the chat. No unread dot on its row; both badges stay hidden. |
| 9 | Window B (chat still open and on screen): send "second". Wait for the reply to finish. | The reply shows in window B. No unread dot appears on the row at any point after the reply finishes; window A's badge stays hidden. REST shows `reply_seq: 2`, `unread: false`. |
| 10 | Window A: go to Agents. Open the GleepGlorp drawer and send "hello". Close the drawer while the reply is still running. | The drawer is closed; window A is on Agents. |
| 11 | (Wait point) | Within 5 s of the reply finishing: both windows' badges read "1". Window B's Chats list shows the GleepGlorp chat as unread. |
| 12 | Window A: open the GleepGlorp drawer. | Within 3 s, both windows' badges are hidden and window B's GleepGlorp row is no longer unread, without a reload. |
| 13 | Window B: go to Settings. Window A: navigate to `#chats/<Bystander id>`, then open the "Unread Probe" chat from the list. Send "third", then go to Library before the reply finishes. Wait for it to finish. | Both badges read "1". REST shows the "Unread Probe" chat with `reply_seq: 3`, `unread: true`. |
| 14 | Through REST, `POST /api/chat/sessions/read` with the body `{"sessions":[{"id":"<that chat's id>","reply_seq":3}]}`. | The response is `{"marked":1}` (1 marked). Within 3 s both badges are hidden without a reload. Repeating the same call responds `{"marked":0}` (0 marked). |
| 15 | Stop the instance by its recorded PID. | The port is free and the scratch data directory is intact; nothing touched the operator's instance or default data directory. |

## Out of Scope

- Error marks unread and cancel does not: unit tests on the turn-end hook (the viewer is always
  present when the operator cancels, so the distinction is not observable here).
- Connector chats never count: unit tests on the record and projection (needs a fake platform).
- The desktop app's minimize and tray-hide behavior (DD4's empirical premise): the Leg 3 (`unread-client`) probe
  and Mission 38's Alignment flight.
- Search, filters and the Mark read button: Flight 2's specs.
