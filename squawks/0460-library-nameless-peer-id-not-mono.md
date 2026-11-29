# Squawk 0460: In Library, a nameless peer's id renders in the normal face, not mono

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
On a connector's Library page, a paired person or bot that has neither a name nor a username yet shows its bare id in the normal text face. The agent's Tools → Connectors tile and the approved sortie 24 mockup show a bare id in mono, and so does a nameless channel on the same Library page. To reproduce, add a bot by id whose name is not yet known (fake platforms, sortie 24 behavior step 30) and look at the Paired people row.

Expected: a peer row with no name and no username renders its id in mono (`connector-entry-mono`), as a nameless channel does.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/connector-entries.js:76` — `className: 'connector-entry-name' + (kind === 'channel' && !channelName(row) ? ' connector-entry-mono' : '')`. Only channels get mono.
- `the_one/interfaces/web/static/js/areas/studio/agent-connectors.js:249` — `mono: !row.name && !uname` (the agent tile, correct).
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-19-51-42.md` — Orchestrator Notes, "UI observation (step 30)". Raised in `sorties/24-add-bots-by-id/flight-debrief.md`, UI oddity 1.

Verify: one browser assertion in the `connectors` lane (a nameless peer row carries `connector-entry-mono`). Then reword step 30 of `tests/behavior/connectors-per-agent-fake-platforms.md` to expect mono (see squawk 0462).

## Corrective Action

## Verification

## Sign-Off
