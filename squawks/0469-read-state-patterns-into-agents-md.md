# Squawk 0469: Record the read-state patterns in `agents.md` Project Conventions

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
Mission 38 Flight 1 established patterns that live only in its flight log, debrief or a feature
section. Flight 2 builds on them; name them where conventions are looked up.

## Evidence
`missions/38-chats-you-can-keep-up-with/flights/01-unread-that-lasts/flight-debrief.md`,
"Documentation". Add to `the_one/agents.md` "Project Conventions" (short entries, pointing at
the existing Read state section rather than repeating it):
- The injected turn-end hook (`the_one/sessions/_locks.py:set_turn_end_hook`): keeps `_locks.py`
  DB-free; one slot, so a second consumer needs a registry.
- Client-reported presence (`static/js/areas/chat/chat-viewing.js`): leave synchronously, enter
  coalesced, gate on `joined`; the `off`, `join`, `on` wire order as a protocol invariant.
- The restartable browser app (`tests/browser/conftest.py` `app_restartable`, `_spawn_app(credential=)`).
- Sync Playwright delivers socket events only inside Playwright calls: wait with
  `page.wait_for_timeout`, never `time.sleep`.
- The persistent-navigation badge (`static/js/ui/rail.js`): `aria-hidden` count, `aria-label` on
  the link while n > 0, hidden at 0, "99+".
- Read-state accepted-loss edges: shutdown cancel during the hook's write; a routine interrupted
  by quitting; fill-mode cover counts as viewing; a minimized desktop window keeps viewing.

## Corrective Action
*(written at completion)*

## Verification
The entries exist and cite current code; `tests/test_gleepglorp_guide.py` and any docs drift tests
still pass.

## Sign-Off
*(written at completion)*
