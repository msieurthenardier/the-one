# Squawk 0509: Document why connector turns don't release image bytes

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-15

## Report
The web chat frees tool-image bytes at each new turn's start with `repair_and_release_images`. The connector inbound path (Discord, Telegram) deliberately doesn't call it, because it rebuilds the agent from the database for every message, so no bytes outlive the turn. That reason is recorded only in the sortie 29 flight log. A later change that keeps a connector agent alive across messages would silently start holding image bytes in memory. Found in the sortie 29 debrief.

## Evidence
- `the_one/interfaces/web/app.py:1432` and `app.py:2867` — `repair_and_release_images(session.agent.messages)`.
- `the_one/connectors/inbound.py:37` — imports only `repair_unanswered_tool_calls`.
- `the_one/agents.md` "Tool images (sortie 29)", "The window" bullet — describes `repair_and_release_images` without the connector exception.

## Corrective Action
*(to fill. Add one sentence to the `agents.md` "Tool images" section: connector inbound turns don't release, because the agent is rebuilt from the database per message; an agent kept across connector messages must call `repair_and_release_images` at turn start.)*

## Verification
*(to fill)*
