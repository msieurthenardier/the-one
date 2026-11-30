# Squawk 0463: A Discord reply over 2,000 characters is dropped

**Status**: completed
**Type**: defect
**Severity**: grounding
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
An agent's reply to a Discord message never reaches Discord when it is longer than 2,000 characters, Discord's cap on a message's `content`. Discord answers 400 (`code 50035`, `BASE_TYPE_MAX_LENGTH`). Auto-delivery logs an ERROR and leaves the reply operator-only, so the person on Discord sees nothing, and neither the operator nor the agent is told. `send_to_platform_channel` and the visual fallback resend go through the same call and fail the same way.

Seen on the operator's Windows install: a 2,231-character reply in a channel chat ("How's Monday looking?") was dropped, and the app log has 7 `BASE_TYPE_MAX_LENGTH` failures in all (2026-11-28 12:57:48 and 2026-11-29 21:48:10 among them).

Expected: a reply over the cap goes out as several messages, in order, each at most 2,000 characters. The text is split at a paragraph or line break where it can be, else at a space, and only mid-word when a single run of text has no break. A split inside a fenced code block closes the fence at the end of that part and reopens it, with the same language tag, at the start of the next part. A reply under the cap is sent exactly as today, as one message.

## Evidence
- `the_one/connectors/discord/plugin.py:DiscordClient.send` — `message = await self._rest.create_message(channel_id, content)`: one POST, no length check. `send_visual_fallback` is the same (`clamped=True`). `send_visual` posts `content` with the images in one multipart message.
- `the_one/connectors/discord/_rest.py:RestClient.create_message` — `json={"content": content}`.
- Operator log `%LOCALAPPDATA%\the-one\logs\the-one-app.log`, 2026-11-29 21:48:10: `POST /channels/…/messages -> 400: {"message": "Invalid Form Body", "code": 50035, "errors": {"content": {"_errors": [{"code": "BASE_TYPE_MAX_LENGTH", "message": "Must be 2000 or fewer in length."}]}}}`.

Verify: unit tests on the Discord client against a fake REST client. A reply of 2,000 characters or fewer is one `create_message` call with the content unchanged. A longer one is several calls, in order, each at most 2,000 characters, which rejoin to the original text apart from the break and fence characters. A long fenced code block reopens its fence in the next part. `send_visual` with over-cap text still delivers every part, with the images attached once.

## Corrective Action
Added a pure helper `the_one/connectors/discord/_split.py::split_message` (parts of at most 2,000 characters; cut at a blank line, else a line break, else a space, else mid-run; a cut inside a ``` fence closes it and reopens it with the same info string, within the budget; text at or under the cap is returned as the one unchanged part). `DiscordClient.send` and `send_visual_fallback` post each part in order (fallback keeps `clamped=True`) and return the first part's id; a failing part raises as before, with no resend. `send_visual` attaches the images to the FIRST part, so a 4xx refusal happens before any text is posted and the delivery layer's whole-text fallback resend cannot double-post; the remaining parts follow as plain messages. The split lives in the connector package, so the shared protocol, delivery layer, Telegram and schema are untouched.
Update (squawk 0464): the splitter moved to the shared `the_one/connectors/text_split.py::split_message(text, limit, length=len)`; `discord/_split.py` is removed and the Discord plugin passes its 2,000 cap.

## Verification
- Splitter tests live in `tests/test_connector_text_split.py` (cap boundaries, paragraph > line > space preference, hard cut, rejoin, fenced block reopened with and without a language tag, a cap parameter, UTF-16 cases). The Discord client tests live in `tests/test_discord_split.py` (`send` / `send_visual_fallback` / `send_visual` over the cap, later-part failure with no resend, no text posted on a 4xx).
- Review fix: a cut landing on the newline right after a fence line lost the fence state (an unclosed fence, then a code body with no opener); fence state now counts the newline at the cut as ending the line, and a part that would end on a bare opener is cut before it. Over-cap whitespace-only text returned no parts (`send_visual` raised `ValueError`); `split_message` now always returns at least one part within the cap. New tests: two fence-boundary regressions and blank-text splitter cases in `test_connector_text_split.py`, and newline-only and space-only `send` / `send_visual` tests in `test_discord_split.py`. Each was falsified by editing its fix out (fails) and restored.
- Review round 2 fix: the splitter's final-part branch emitted a whitespace-only tail (Discord rejects blank content, so `send` posted part one and then raised); a blank tail is now dropped (the previous part is already fence-closed). New tests: four blank-tail repros, a blank tail inside a fence and a seeded 400-case invariant test in `test_connector_text_split.py`, and a 1999-character body plus `"\n  \n"` `send` test in `test_discord_split.py`; each falsified by editing the fix out and restored.
- Review round 3 fix: `split_message` hung at tiny caps with a fence open; it now raises `ValueError` below `MIN_LIMIT` (16) and `RuntimeError` if a cut makes no progress. Tests in `test_connector_text_split.py` (the sub-16 blank-tail cases were raised to cap 16); falsified by editing the guard out and restored.
- `ruff check` and `ruff format --check` clean; connector tests and `THE_ONE_TEST_NETNS=1 make test-unit` re-run after the review fix. Final run, after review round 3: `THE_ONE_TEST_NETNS=1 make test-unit` 12729 passed, 15 skipped, 0 failed; repo-wide `ruff check` and `ruff format --check` clean.

## Sign-Off
**Reviewer**: Reviewer agent (Haiku; no security-sensitive surface in the diff), one diff-scoped review of the 0463/0464 batch over four rounds. Round 1 found two blocking splitter defects: fence state was lost at a cut on a newline, and over-cap whitespace-only text gave no parts. Round 2 found a whitespace-only trailing part. Round 3 found a hang at caps of 8 or less with a fence open. Each was fixed with falsified regression tests. The final round confirmed:
- both hang repros raise `ValueError`
- a 3,000-case seeded probe at caps 16 to 24, 50 and 2000, under `len` and `utf16_len`, had no hang, no over-cap or blank part, balanced fences, and content preserved in order
- 201 connector tests pass
- `base.py`, `delivery.py`, the renderers, `_api.py`, `_rest.py` and schemas are untouched

The out-of-scope findings were logged as squawk 0465 (a unit-tier flake seen once, "MCP pool is shutting down", which passed on rerun) and squawk 0466 (fence openers at small caps).
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
