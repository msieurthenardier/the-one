# Squawk 0464: A Telegram reply over 4,096 characters is dropped

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
Found while logging squawk 0463, which is the same defect on Discord. Telegram caps a message's text at 4,096 characters. The Telegram client retries a rejected formatted send once as plain text, which heals HTML that grew past the cap during rendering, but it never splits the text. A reply whose plain text is over 4,096 characters is rejected on both attempts, and auto-delivery leaves it operator-only, so the person on Telegram sees nothing. Not yet seen in the operator's logs.

Expected: as squawk 0463 for Discord. Over the cap, the reply goes out as several messages in order, each within 4,096 characters after rendering. A reply under the cap is unchanged.

## Evidence
- `the_one/connectors/telegram/plugin.py` — the send path: a `parse_mode="HTML"` attempt, then `self._api.send_message(chat_id=chat_id, text=content, ...)`, one plain-text message with no length check. The comment there says the retry "heals HTML-inflation past the 4096-char limit"; there is no split.

Verify: Telegram client unit tests against a fake API, mirroring squawk 0463's.

## Corrective Action
Moved squawk 0463's pure splitter to a shared module, `the_one/connectors/text_split.py::split_message(text, limit, length=len)` (plus `utf16_len`); the Discord plugin now calls it with its 2,000 cap (behaviour unchanged) and `discord/_split.py` is gone. `TelegramClient._send_text` splits the SOURCE markdown at 4,096 UTF-16 code units before rendering, then sends each part through the unchanged per-part path (render with its no-raise guarantee, HTML send, one plain-text retry), now `_send_part`. The first part's `platform_message_id` is returned; a failing part raises and earlier parts are not resent. Text at or under the cap is one part, the same calls as before. `send`, `send_visual` (all text parts go before any photo) and `send_visual_fallback` (clamped retry-after kept) share the path. `base.py`, `delivery.py`, the converter and `_api.py` are untouched. README send notes updated.

## Verification
- New `tests/test_telegram_split.py` (9 tests) and `tests/test_connector_text_split.py` (the moved pure-splitter tests at the 2,000 cap, plus a cap parameter and UTF-16 cases); `tests/test_discord_split.py` keeps the Discord client tests.
- Falsified by editing the fix out: split disabled (6 of 7 Telegram tests fail), measure changed to `len` (emoji test fails), later-part failure swallowed (later-part test fails), plain retry removed (retry and later-part tests fail), fast path forced in `_fit` (2 splitter and 1 Telegram emoji test fail); each restored.
- Review fix (shared splitter): fence state at a cut on a newline, and over-cap whitespace-only text yielding no parts (Telegram `send` hit an `assert`; it now takes the first part by unpacking, with no assert). New tests: the fence-boundary and blank-text cases in `tests/test_connector_text_split.py`, and newline-only and space-only `send` in `tests/test_telegram_split.py`; each falsified by editing its fix out and restored.
- Review round 2 fix (shared splitter): the final-part branch emitted a whitespace-only tail, which Telegram would also reject; a blank tail is now dropped. Tests: the blank-tail repros and a seeded invariant test in `tests/test_connector_text_split.py` (shared with 0463); each falsified by editing the fix out and restored.
- Review round 3 fix (shared splitter): `split_message` hung at tiny caps with a fence open; it now raises `ValueError` below `MIN_LIMIT` (16) and `RuntimeError` if a cut makes no progress. Tests in `tests/test_connector_text_split.py` (shared with 0463); falsified by editing the guard out and restored. Probe at caps 16 to 24 under `len` and `utf16_len` found no hang.
- Final run, after review round 3: `THE_ONE_TEST_NETNS=1 make test-unit` 12729 passed, 15 skipped, 0 failed; repo-wide `ruff check` and `ruff format --check` clean.

## Sign-Off
**Reviewer**: Reviewer agent (Haiku; no security-sensitive surface in the diff). It reviewed the 0463/0464 batch together, over four rounds; see 0463's Sign-Off for the rounds and the findings fixed. For 0464 it confirmed:
- the source is split before rendering, at 4,096 UTF-16 units
- each part keeps its render, then HTML send, then single plain-text retry
- the first part's id is returned, and a failing part is not resent
- `send_visual` sends every text part before any photo, and its per-image fallback texts also split
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
