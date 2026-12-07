# Squawk 0472: Move the Concourse CI image to a base whose SQLite is 3.45 or later

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
Mission 38 Flight 2's chat search index needs SQLite 3.45 (trigram `remove_diacritics` and FTS5
`secure-delete`; flight DD3a). The Concourse image ships 3.40.1, so every test marked
`requires_chat_search` skips in CI, unit and browser, and only the host gate runs them. CI then
never exercises the index or its delete guarantee.

## Evidence
- `ci/tasks/test.yml`, `browser.yml`, `bwrap.yml` — `repository: ghcr.io/astral-sh/uv`, `tag:
  "0.9.30-python3.12-bookworm"`; that image reports `sqlite3.sqlite_version` 3.40.1 (Mission 38
  Flight 2 design review, 2026-12-06).
- Debian trixie ships SQLite 3.46; the same uv tag has a `-trixie` variant to check.
- `missions/38-chats-you-can-keep-up-with/flights/02-search-and-filter/flight.md` DD3a.

## Corrective Action
*(written at completion)*

## Verification
The three tasks use an image whose Python reports SQLite 3.45 or later; the unit tier and the
browser lanes run green there with no `requires_chat_search` skips; the expected-skip note in
`CLAUDE.md` is updated. If the new base changes anything else (bwrap, apt packages, Playwright
dependencies), stop and escalate: that is beyond a squawk.

## Sign-Off
*(written at completion)*
