# Squawk 0475: Promote Mission 38 Flight 2's patterns to `the_one/agents.md`

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
Flight 2's debrief names patterns and limits that live only in the flight log and debrief.
Record them in `the_one/agents.md` (Project Conventions, or the chat search section), separate
from squawk 0469's Flight 1 list:
1. Derived data written at the repository seam in the same transaction, with a guard test that
   enumerates every SQL site that must clear it and a synthetic proof it can fail.
2. A destructive bulk path runs in time-bounded chunks of whole chats, never one transaction;
   what the agent delete now guarantees (partial progress, `partial_chat_ids`, retry finishes).
3. The FTS5 `secure-delete` cost model (cost scales with the index, lands on the deleter) and the
   chosen `usermerge=2` / 1024-page merge settings.
4. The measured 10x limits and the deferred, bounded erasure candidate.
5. The background maintenance task helper (`start`/`stop`/`clear_for_test`, dirty flag).
6. A script that touches a data directory validates what `settings` resolved, not its argument.
7. Layout tests assert content fits its box (`scrollWidth <= clientWidth`), not only outer-box
   overlap.

## Evidence
- `missions/38-chats-you-can-keep-up-with/flights/02-search-and-filter/flight-debrief.md`,
  Documentation and Technical.
- `the_one/db/_chat_search.py`, `_chat_chunks.py`, `_chat_search_backfill.py`;
  `tests/test_chat_search_erasure.py` (the AST guard, from `_string_of`).

## Corrective Action
*(written at completion)*

## Verification
Each of the seven items appears in `the_one/agents.md` with a code citation that resolves;
`tests/test_gleepglorp_guide.py` and any agents.md link checks stay green.

## Sign-Off
*(written at completion)*
