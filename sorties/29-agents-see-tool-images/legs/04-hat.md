# Leg: hat

**Status**: completed
**Flight**: [Agents see tool images](../flight.md)

## Objective
The operator confirms, on a live scratch instance, that agents see the images their tools return, can show them, and that images go away with their chat. The Flight Director guides one step at a time; a failure is diagnosed and fixed (fix-vs-feature gate), then that step is re-run.

## Setup (Flight Director; test and setup details are the Flight Director's call)
- Scratch instance from the flight commit: port 8490, data directory `$HOME/the-one-s29-hat/data`, working directory `$HOME/the-one-s29-hat/cwd`, `THE_ONE_DEV_MODE=true`, started with `exec` and its PID recorded (CLAUDE.md "Behavior-test credential convention"). The API credential is created with `the-one rotate-api-credential` against the scratch data directory only; the operator opens the app through a handoff URL the Flight Director mints, and the token is never printed.
- Local models: a small Ollama vision model is pulled (`qwen2.5vl:3b`, about 3 GB; fallback `gemma3:4b`), and `qwen3:4b-instruct-2507-q4_K_M` (already present, no vision) serves as the text-only model.
- **Operator-only steps** (secrets; ATC and the Flight Director cannot do these): adding the Claude provider's credential in the scratch app, and adding goldfinch as an MCP server with its key.
- Goldfinch has a page open with recognisable content (any public page the operator chooses).

## Steps (state transitions; each step lists what must be seen, and what must not)
0. **[setup] DD6 live probe** (Flight Director, with the operator's Claude provider in the scratch app): two turns in one chat with thinking on, the first ending with a tool image; the second turn succeeds (no "thinking block" or prefix error in the log); then an unclosed loop (stop a turn after a tool call with an image, send another message): the turn succeeds. Record the result in the flight log.
1. **[no chat] -> [Claude saw a page]**: a Claude agent with goldfinch, asked "take a screenshot of the open tab and tell me what's on it": it calls `captureScreenshot` and describes what the page actually shows. The tool card shows the placeholder line (`[image img_…, W×H …. To show it…]`), no thumbnail, no error.
2. **[saw] -> [shown]**: "show me that screenshot": the reply draws the preview card (320 px, caption "Image from a tool · W × H", View); while it streams, "Adding an image" shows instead of the fence; no raw `img_` id or fence text visible.
3. **[shown] -> [viewer]**: View opens the viewer at Fit; zoom in and out by buttons and `+`/`-`, 100% and Fit by buttons and `1`/`0`, drag to pan and arrow keys to pan when zoomed in, the level reads as a percentage; Esc closes and focus returns to View. Resize the window while open: it stays at Fit. (Screen reader users: the zoom level is announced after the first zoom, not on open.)
4. **[viewer closed] -> [reloaded]**: reload the page and reopen the chat: the card is still there and View still works. Restart the server (Flight Director) and reload: still there.
5. **[reloaded] -> [made-up id]**: "show the image img_0123456789abcdef" (or any id not in the chat): the card shows "Image not available" with the id in monospace; no View button.
6. **[Claude] -> [local vision model]**: switch the agent's model (or a second agent) to the Ollama vision model; screenshot and describe: the description matches the page (quality may be low; the point is that the image arrived). Showing it works as in step 2.
7. **[vision] -> [text-only model]**: the text-only Ollama model takes a screenshot: the turn completes with the placeholder, no error banner; the model may say it cannot see the image.
8. **[many images] -> [lazy chat]** (optional, if the operator wants): a chat with ten or more shown images opens at the latest reply without loading every image (Flight Director checks the server log's image requests), and scrolling up loads them.
9. **[chat with images] -> [deleted]**: note an image id from the chat (the card's `data-image-id` or the tool card), delete the chat: the image route returns 404 for that id (Flight Director, curl with the credential), and the scratch database has no `chat_images` rows for that chat.
10. **[teardown]**: the Flight Director stops the scratch instance by its recorded PID. The scratch data directory is kept until the debrief, then deleted.

## Acceptance
Every step passes, or the operator accepts a failure as a known issue (recorded in the flight log with the disposition). Keep-or-change calls during the HAT are the operator's.
