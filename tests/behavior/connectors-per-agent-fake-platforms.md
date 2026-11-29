# Behavior Test: Connectors Per Agent, Against the Fake Platforms

**Slug**: `connectors-per-agent-fake-platforms`
**Status**: active
**Created**: 2026-11-29
**Last Run**: 2026-11-29 (partial: 15/16 pass, step 5's toast clause inconclusive, `connectors-per-agent-fake-platforms/runs/2026-11-29-08-52-37.md`)
**Updated**: 2026-11-29 (sortie 23: wording fixed from the first run: the fake records Discord paths without the `/discord/api/v10` prefix; steps 2, 3, 9, 18, 19 and 21 match the shipped behavior; every inject carries a stable author name)

> Authored at Sortie 23 Leg 3 (`connectors-on-library-and-agents`). Not yet run: the Flight Director runs it, with `stub-connector-round-trip`, after the leg lands. The premises below were traced against the code at authoring time (the audit is in the flight log, Leg 3 entry).

## Intent
This test checks that the operator can choose, on each agent's Tools tab, which people and channels that agent answers, and that a real inbound message reaches only the agent that has the sender or channel switched on. It runs against the local fakes of Discord and Telegram (`scripts/fake_platforms.py`), so the app's real Discord and Telegram clients, the add box that lists channels by name, the Save of the Connectors section and the routing all run for real.

What it proves, end to end:
- a Discord channel is picked by name (no id typed) on one agent's Tools tab and saved; a message injected in that channel reaches that agent and its reply is sent back to the channel;
- a message in a thread of that channel routes the same way, and the reply goes to the thread;
- a Discord DM from a person who is paired for another agent goes to that other agent;
- a Telegram group added by pasting its id shows the title `getChat` returns;
- the channel's Always listen setting decides whether a message without a mention is answered;
- a Take over moves a channel on Save, and the next message there reaches the new owner in a fresh chat while the old agent's chat stays;
- a message in a channel nobody has switched on is dropped.

It is a behavior test because the chain spans the browser, the routes, the connector manager, both real platform clients, the agent loop and the stored chats. Unit tests pin each piece with mocks; this proves they compose in a running app. The fakes prove what the app sends and receives, not what Discord or Telegram show.

## Preconditions
Every command is a shell command. Nothing here touches port 8484, 8485 or the operator's default data directory (CLAUDE.md "SAFETY RULE"); the instance and the fake use their own ports (8490 or higher) and a scratch data directory under `$HOME`. Never print the credential.

1. **Variables** (use these in every later command; pick other ports of 8490 or higher if these are taken, and a different `S` if it exists and is not yours):
   ```bash
   export R=~/projects/the-one S=$HOME/s23l3-scratch PORT=8492 FPORT=8493
   export DATA=$S/data B=http://127.0.0.1:$PORT F=http://127.0.0.1:$FPORT
   export BOT=900000000000000001 GENERAL=810000000000000001 THREAD=820000000000000001 RANDOM_CH=810000000000000011
   mkdir -p $S/cwd $S/fake-files $DATA
   api() { curl -sS -H "Authorization: Bearer $(cat $DATA/api-credential)" -H 'Content-Type: application/json' "$@"; }
   ```
   The fixture ids are the constants of `scripts/fake_platforms.py`: guild Alpha holds `#general` (`$GENERAL`), `#announcements` and a voice channel; the thread `release-planning` is `$THREAD`, its parent is `#general`; guild Beta holds `#random` (`$RANDOM_CH`) and `#dev-chat`; the Discord bot's own user id is `$BOT`; Telegram knows the supergroup `-1001000000001` ("Fake Supergroup") and the group `-4000000002` ("Fake Group").
2. **The fake platforms**, started first, from the scratch working directory:
   ```bash
   cd $S/cwd
   $R/.venv/bin/python $R/scripts/fake_platforms.py --port $FPORT --save-dir $S/fake-files >fake.log 2>&1 &
   echo $! > $S/cwd/fake.pid
   curl -s $F/_control/health     # -> {"ok":true}
   ```
3. **The credential, then the dev instance** (same scratch cwd; the fake's URL is read from the process environment and only with dev mode on):
   ```bash
   THE_ONE_DATA_DIR=$DATA $R/.venv/bin/the-one rotate-api-credential >/dev/null
   cd $S/cwd
   THE_ONE_PORT=$PORT THE_ONE_DATA_DIR=$DATA THE_ONE_DEV_MODE=true \
     THE_ONE_FAKE_PLATFORMS_URL=$F $R/.venv/bin/the-one serve >serve.log 2>&1 &
   echo $! > $S/cwd/serve.pid
   until curl -sf $B/api/live >/dev/null; do sleep 1; done
   ```
4. **Credential verification** (an unauthenticated 401 here means a missing or wrong credential, not a regression):
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' $B/api/agents                                  # -> 401 (no credential)
   api -s -o /dev/null -w '%{http_code}\n' $B/api/agents                                   # -> 200
   ```
5. **Seeding.** Two mock providers whose scripted reply names the agent, two agents, one Discord and one Telegram connector (bodies are built by Python so the JSON is never hand-escaped):
   ```bash
   S=$S $R/.venv/bin/python - <<'EOF'
   import json, os
   S = os.environ["S"]
   def w(name, body):
       open(f"{S}/{name}.json", "w").write(json.dumps(body))
   for agent in ("writer", "editor"):
       w(f"prov-{agent}", {"name": f"mock-{agent}", "type": "mock", "base_url": "",
                           "config": {"response": {"content": f"Reply from {agent}"}}})
   w("disc", {"id": "disc1", "name": "Home Discord", "type": "discord",
              "secrets": {"token": "fake-discord-token"}, "config": {}})
   w("tg", {"id": "tg1", "name": "Home Telegram", "type": "telegram",
            "secrets": {"token": "123456:fake-telegram-token"}, "config": {}})
   EOF
   for A in writer editor; do
     api -X POST $B/api/providers -d @$S/prov-$A.json > $S/prov-$A.out
     PID=$($R/.venv/bin/python -c "import json;print(json.load(open('$S/prov-$A.out'))['id'])")
     api -X POST $B/api/agents -d "{\"name\":\"$A\",\"provider_config_id\":\"$PID\",\"llm_model\":\"mock-default\",\"system_prompt\":\"You are a test agent.\"}"   # 201 each
   done
   api -X POST $B/api/connectors -d @$S/disc.json    # 201
   api -X POST $B/api/connectors -d @$S/tg.json      # 201
   ```
6. **Start-up check** (a seam failure is caught here, before step 1):
   - `grep -c "connectors use the fake platforms at http://127.0.0.1:$FPORT" $S/cwd/serve.log` prints `1`.
   - `api -X POST $B/api/connectors/disc1/test` and `api -X POST $B/api/connectors/tg1/test` both answer `"status":"ok"`.
7. **Pairing the people** (a person only ever enters by pairing, as an operator would do it; the pairing reply is not sent, so the check is the connector record). Pair three people, each with a code made for an agent, then a direct message from that person carrying the code:
   - Discord `4242` ("Priya") for `writer`: `CODE=$(api -X POST $B/api/connectors/disc1/pairing-code -d '{"agent":"writer"}' | $R/.venv/bin/python -c "import json,sys;print(json.load(sys.stdin)['code'])")`, then `curl -s -X POST $F/_control/discord/inject -H 'Content-Type: application/json' -d "{\"author_id\":\"4242\",\"author_name\":\"Priya\",\"content\":\"$CODE\"}"`.
   - Discord `4343` ("Marcus") for `editor`, the same way (a new code for `editor`, author `4343`).
   - Telegram `5151` for `editor`: a code from `POST $B/api/connectors/tg1/pairing-code {"agent":"editor"}`, then `curl -s -X POST $F/_control/telegram/inject -H 'Content-Type: application/json' -d "{\"from_id\":5151,\"first_name\":\"Tomas\",\"text\":\"$CODE\"}"`.
   Check with `api $B/api/connectors/disc1` and `api $B/api/connectors/tg1`: `peers` lists 4242 with agent `writer` and 4343 with agent `editor` on `disc1`, and 5151 with agent `editor` on `tg1`; `channels` is empty on both.
8. **The browser** is authenticated the way CLAUDE.md "Behavior-test credential convention" section 2 describes: mint a one-time handoff with `POST $B/api/session/handoff` (Bearer credential) and open the `url` it returns; each fresh tab or context needs its own mint.
9. Record both PIDs (`$S/cwd/fake.pid`, `$S/cwd/serve.pid`) and stop both by PID afterwards (`kill $(cat ...)`); never stop anything by name. (Start each process from a plain `cd` line, as above, not `cd … && cmd &`, which records a subshell's PID, not the server's.)

## Observables Required
- browser: the Library connector page and the agent Tools tab (rendered rows, chips, buttons, their accessible names, the page's header message), driven through the app's UI
- http: the app's `GET $B/api/connectors/{id}` (`peers`, `channels` with `agent`, `always_listen`, `name`), `GET $B/api/chat/sessions` and `GET $B/api/chat/sessions/{id}` (the connector chats), via curl in the shell
- http: the fake's `GET $F/_control/received` (`{"records": [...]}`, one per send: `seq`, `platform`, `method`, `path`, `json`, `fields`, `status`), and its `POST $F/_control/discord/inject` / `POST $F/_control/telegram/inject`
- shell: `$S/cwd/serve.log`

## Steps

| # | Actions | Expected Results |
|---|---------|------------------|
| 1 | In the browser, open the Library, then the connector "Home Discord". Read the page from top to bottom. | The sections are, in order, Identity, Setup steps, Pairing, Paired people, Channels, Diagnostics and the Danger zone. Under Pairing a **Pair with** choice offers "No agent yet", "editor" and "writer". Paired people lists "Priya" with the chip "writer" and "Marcus" with the chip "editor". Channels shows "No channels yet." and an add box. [a11y] Each row's trash button is named "Unpair Priya" and "Unpair Marcus". |
| 2 | In Channels, type "gen" into the add box. Read the options, then clear the box and read them all. | Typing "gen" shows only Fake Guild Alpha / "#general". After clearing, the full list is grouped by server: "Fake Guild Alpha" holds "#general" and "#announcements" (the voice channel is not offered); "Fake Guild Beta" holds "#random" and "#dev-chat". No option shows an owner or "Already added" (those markers appear only once a channel is added or owned). |
| 3 | Open the Agents list, then "writer", then its Tools tab. Open the "Home Discord" tile. | The Connectors section sits after MCP servers and before Built-in tools. The tile's count reads "1 peer · 0 channels" with the expand label "2 peers, 0 channels for Home Discord". Peers lists "Priya" switched on; "Marcus" has its switch off and disabled (the name text is not dimmed) below the line "On for other agents. Switch them off on that agent first, or take them over here.", with the chip "editor" and a **Take over** button. [a11y] The switch for Priya is named "Priya on Home Discord". |
| 4 | In the tile's add box type "gen" and choose "#general". | A "#general" row appears under Channels, switched on, with **Always listen** checked and enabled; **Save** is enabled and no request has been sent yet. |
| 5 | Choose **Save**. Then reload the page (a hard reload), open the Tools tab and the tile again. | The page shows "Agent saved". After the reload "#general" is still under Channels, switched on, with **Always listen** checked; **Save** is disabled. [mixed-frame] `api $B/api/connectors/disc1` shows the channel `$GENERAL` named "general" in group "Fake Guild Alpha", agent `writer`, `always_listen` true (the saved choice is only visible as a stored row). |
| 6 | Reset the fake: `curl -s -X POST $F/_control/reset`. Inject a message in the channel from a person who is not paired: `curl -s -X POST $F/_control/discord/inject -H 'Content-Type: application/json' -d "{\"author_id\":\"7777\",\"channel_id\":\"$GENERAL\",\"content\":\"hello from the channel\"}"` with `"author_name":"Stranger"` added to the body. | (setup) |
| 7 | (wait up to 30 s, polling `GET $F/_control/received`) | The fake has received exactly one Discord `POST` to `/channels/$GENERAL/messages` (the fake records Discord paths without the `/discord/api/v10` prefix) whose `json.content` contains "Reply from writer". [mixed-frame] `GET $B/api/chat/sessions` has a Discord session for agent `writer` (note its id as `W1`); the browser cannot show which agent a platform message went to until the Chats list is opened. |
| 8 | Reset the fake. Inject a message in the thread: `curl -s -X POST $F/_control/discord/inject -H 'Content-Type: application/json' -d "{\"author_id\":\"7777\",\"channel_id\":\"$THREAD\",\"content\":\"and in the thread\",\"author_name\":\"Stranger\"}"`. | (setup) |
| 9 | (wait up to 30 s) | The fake has received exactly one Discord `POST` to `/channels/$THREAD/messages` (the reply goes to the thread) whose `json.content` contains "Reply from writer". The thread message creates a second writer session (expected). [mixed-frame] `GET $B/api/chat/sessions` has no session for agent `editor`: the thread routed to its parent channel's owner. |
| 10 | Reset the fake. Inject a direct message from Marcus, who is paired for `editor`: `curl -s -X POST $F/_control/discord/inject -H 'Content-Type: application/json' -d '{"author_id":"4343","author_name":"Marcus","content":"hi, direct"}'`. Then inject one from Priya: the same with `"author_id":"4242","author_name":"Priya"`. | (setup) |
| 11 | (wait up to 30 s) | The fake has received two Discord `POST`s, each to the sender's own DM channel: the first (Marcus) has `json.content` containing "Reply from editor", the second (Priya) "Reply from writer". A person's DMs go to the agent that person is switched on for, whichever agent owns the channels. |
| 12 | Reset the fake. Inject a message in `#random`, which no agent has switched on: `curl -s -X POST $F/_control/discord/inject -H 'Content-Type: application/json' -d "{\"author_id\":\"4242\",\"channel_id\":\"$RANDOM_CH\",\"content\":\"anyone there?\",\"author_name\":\"Priya\"}"`. Wait 10 s. | The fake's `GET $F/_control/received` has no records: a message nobody answers is dropped without a reply, even from a paired person. |
| 13 | In the browser open the Agents list, then "editor", then its Tools tab, and open the tile "Home Telegram". Choose **Paste an id**, enter `-1001000000001` and choose **Add**. | A row appears under Channels, switched on with **Always listen** checked, showing the id `-1001000000001` in a monospace face and the words "name not known yet". **Save** is enabled. |
| 14 | Choose **Save**. Reload the page (a hard reload), open the Tools tab and the tile again. | The page shows "Agent saved". After the reload the row shows the name "Fake Supergroup" (the title the fake's `getChat` returns) instead of the id; it is switched on. |
| 15 | Reset the fake. Inject a Telegram message in that group: `curl -s -X POST $F/_control/telegram/inject -H 'Content-Type: application/json' -d '{"from_id":5151,"first_name":"Tomas","chat_id":-1001000000001,"chat_type":"supergroup","text":"hello group"}'`. | (setup) |
| 16 | (wait up to 30 s) | The fake has received one Telegram `sendMessage` with `json.chat_id` -1001000000001 whose `json.text` contains "Reply from editor". |
| 17 | In the browser open "writer", its Tools tab and the tile "Home Discord". Uncheck **Always listen** on "#general" and choose **Save**. Reset the fake. Inject a message in `#general` without a mention (as in step 6, with `"author_name":"Stranger"`). Wait 10 s. Then inject the same with the bot mentioned: add `"mentions":["900000000000000001"]` to the body. | After **Save** the page shows "Agent saved". The unmentioned message gets no reply: `GET $F/_control/received` has no records after the wait. The mentioned message gets one Discord `POST` to `/channels/$GENERAL/messages` whose `json.content` contains "Reply from writer" (within 30 s). |
| 18 | In the browser open "editor", its Tools tab and the tile "Home Discord". In the Channels list, find "#general" under the line about other agents (it is writer's), with the chip "writer" and **Take over**. Choose **Take over**. | The row switches on and **Always listen** becomes checked and enabled; the line "Moves from writer when you save. writer stops answering here." appears; the button now reads **Undo** and keeps focus (evidenced by `document.activeElement`; there is no visible focus ring). [a11y] The button's accessible name is "Undo take over of #general on Home Discord". **Save** is enabled; `api $B/api/connectors/disc1` still shows `$GENERAL` for `writer` (nothing was sent). |
| 19 | Choose **Save**. Reload the page (a hard reload) and open the tile again. Then open "writer" and its Tools tab. | On "editor" the "#general" row is now among its own channels, switched on, without a chip. On "writer" it is under the line about other agents, its switch off and disabled (the name text is not dimmed), with the chip "editor" and **Take over**. [mixed-frame] `api $B/api/connectors/disc1` shows `$GENERAL` with agent `editor` and `always_listen` true. |
| 20 | Reset the fake. Inject a message in `#general` as in step 6 (with `"author_name":"Stranger"`), with the bot mentioned. | (setup) |
| 21 | (wait up to 30 s) | The fake has received exactly one Discord `POST` to `/channels/$GENERAL/messages` whose `json.content` contains "Reply from editor". [mixed-frame] `GET $B/api/chat/sessions` has a new Discord session for agent `editor` for this channel (a fresh chat, not `W1`), and `W1` still exists, under `writer`, holding the step 7 and step 17 exchanges and nothing later. |

## Out of Scope
- What Discord or Telegram show to a reader, the platforms' real rate limits and their behavior on a bad token: the fakes cannot prove them. The real-platform checks are operator instruments after merge (`tests/behavior/discord-live-round-trip.md`, "Last Run: never (post-merge, operator)").
- The upgrade of an existing database (the v58 migration): unit tests in `tests/test_db_migration.py`.
- The send, history and lookup tools' authorization matrix: unit tests (`tests/test_connector_send_tool.py`, `tests/test_connector_history_tool.py`, `tests/test_connector_lookup_tool.py`).
- The stub connector's records and the reply round-trip through a real model: `stub-connector-round-trip`.
- Charts and widgets on a platform: `charts-reach-platforms`.

## Variants (optional)
- Run steps 13 to 16 with the group `-4000000002` ("Fake Group") to see a plain group instead of a supergroup.
- Delete a person with the Library trash (two presses) and send a DM from them: the message is dropped, as in step 12.
