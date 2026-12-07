# Squawk 0474: Name `GET /api/chat/search` in SECURITY-MODEL.md

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
Mission 38 Flight 2 added `GET /api/chat/search`, which returns chat ids with snippets of
message text. `SECURITY-MODEL.md` covers the search index's erasure but never names the route,
while it does name the comparable knowledge-base search route. A reader auditing what returns
chat text cannot find it there. Add it beside the knowledge-base route: credential-gated like
every route, returns web and connector chats' message snippets (not tool output), and returns
`available: false` below SQLite 3.45.

## Evidence
- `SECURITY-MODEL.md:1056` — "`/api/knowledge-bases/{kb_id}/search` — the route Studio's Knowledge…"
- `SECURITY-MODEL.md:465` — "**The chat search index (Mission 38 Flight 2)** is covered by the same statement…"
  (erasure only; `grep -c "chat/search" SECURITY-MODEL.md` is 0).
- `the_one/interfaces/web/chat_search_api.py` — the route.

## Corrective Action
*(written at completion)*

## Verification
`grep "api/chat/search" SECURITY-MODEL.md` finds the new text; its claims match
`chat_search_api.py` and `the_one/db/_chat_search.py` (read by the Reviewer).

## Sign-Off
*(written at completion)*
