# Squawk 0466: The message splitter can cut a fence opener at very small caps

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
Found by the Reviewer of the 0463/0464 squawk turnaround and left out of that batch's scope. At very small caps, `split_message` in `the_one/connectors/text_split.py` can split a code-fence opener line across two parts. The reopened fence can also lose its language tag. Example: `'\n```python 3\nxxxxxxxxxx\n```\ntail tail tail tail tail '` at limit 12 gives `['\n```pyth', 'on 3', 'xxxxxxxxxx', ...]`. At limit 14 the tag is cut mid-word.

This can't happen at the caps in use (Discord 2,000, Telegram 4,096): it needs a fence opener longer than about half the cap. It matters only if a future caller passes a small cap, or a reply carries a pathological fence info string.

Update (0463/0464 turnaround): `split_message` now refuses caps below `MIN_LIMIT` (16) with `ValueError`. What remains is a fence opener longer than about half the cap, which now needs a pathological info string.

## Evidence
- `the_one/connectors/text_split.py:_fence_after` ignores a trailing partial line, so an opener cut mid-run isn't seen as a fence.
- The reopen-prefix fallback, which uses a bare fence when the reopen exceeds `limit // 2`, drops the language tag.

Verify: a splitter test at caps of 10 to 20 with long fence openers. No part may end inside an opener line, and every reopened fence must keep its tag, or the splitter must document a minimum cap and refuse to go below it.

## Corrective Action

## Verification

## Sign-Off
