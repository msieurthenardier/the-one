# Squawk 0550: Update playwright

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
`playwright` is pinned at 1.64.0; 1.66.1 is the newest version that is at least 5 days old. Sortie 34 left it out because it brings new Chromium and WebKit builds, which can change browser test results on their own.

## Evidence
- `pyproject.toml` pins `playwright==1.64.0`. It also holds `pyee` below 15.
- It is a test tool only and ships in no installer.

## Corrective Action
`playwright` moved from 1.64.0 to 1.66.1 (uploaded 2026-12-18, not yanked, at least 5 days old at the check). `uv lock` also removed `pyee` 14.0.0, which 1.66.1 no longer depends on; nothing else in the lock moved for this squawk. No file in `ci/`, `scripts/` or `.github/` names a browser build (they run `playwright install`).

Browser builds added to the shared `~/.cache/ms-playwright` with `PLAYWRIGHT_SKIP_BROWSER_GC=1`, nothing removed: `chromium-1260`, `chromium_headless_shell-1260`, `webkit-2413` (Chromium 161.0.8219.4, WebKit 27.2). The local WebKit wrapper (`~/.cache/the-one-webkit-deps/webkit-wrapper.sh`) picks the newest `webkit-*` build, so another checkout on the old playwright now gets 2413 through it.

Three test-only changes the new builds needed:

- Chromium 161 aborts the whole browser (`FATAL: site_instance_impl.cc:1721 Check failed: has_site_`) with `--site-per-process` when an `about:blank` page (`set_content`) holds a sandboxed `srcdoc` frame. It failed every time, in headless shell and full Chromium, and broke the isolation probe in `test_flow_chat_widgets_isolated.py`. With an http parent, as the app is, it does not abort and the frame is still isolated, so the probe page is now served from a routed http URL.
- Chromium 161 reports computed `flex-start` / `flex-end` as `flow-start` / `flow-end` (layout unchanged; WebKit still says `flex-*`). The assertions now normalise the spelling.
- `test_the_header_counts_live_and_after_the_turn_and_after_a_reload` could leave its route handler running at teardown, which raised in the next test's setup (seen once, under load about 14). It now ends with `page.unroute_all`. Whether the old playwright had the same race was not tested.

Files:
- `pyproject.toml`
- `uv.lock`
- `the_one/agents.md` ("Held packages" row for `ruff` and `playwright`)
- `tests/browser/test_ui_message_contract.py`
- `tests/browser/test_flow_chat_routine_marker.py`
- `tests/browser/test_flow_chats_subagents_wake_frames.py`
- `tests/browser/test_flow_chat_peer_attribution.py`
- `tests/browser/test_flow_chat_composer.py`
- `tests/browser/test_flow_chats_subagent_tool_line.py`
- `tests/browser/test_flow_chat_widgets_isolated.py`
- `tests/test_nav_helper.py` (one raw-`goto` allowance for that probe page, which loads no app)

To back out: revert these, `uv sync --all-extras --frozen`. The added browser builds can stay.

Local pixel baselines were not regenerated.

## Verification
**Most browser test files have not run on the new playwright.** What ran, both engines:

- Lane `contracts-widget`: 156 passed, 2 skipped (WebKit focus-steal skips).
- Lane `contracts-chat`: first run 1 failure (the `flow-end` spelling); after the fix 422 passed.
- Lane `chats-subagents`: first run 1 failure (the spelling), second 1 teardown-race error; after both fixes 40 passed.
- The chat routine-marker, peer-attribution and composer files: 21 passed.
- `test_flow_chat_widgets_isolated.py` (Chromium only): failed before the probe change, passed after it.

Standard gate (`make gate`, both engines): the first run failed on the `about:blank` abort, the second on the raw-`goto` guard, the third passed: unit 14,911 passed, 17 skipped; 100 browser items (floor 38, edited 13, ranked 49; 229 of 266 ranked files not reached). Tree fingerprint `c392edd814ba62ee6152a1c2399259b4c1424899c85ca47aa1753c4e01ef460d`, the same before and after.

Three of the files run needed a change or an isolation-probe fix, so more may be found in the files not run. Suggested: `make test-browser` in both engines before the next release tag (`make gate-release` covers it). The Reviewer read the browser tests that were not run and found no other comparison the `flow-*` spelling would break, and no other file that uses `--site-per-process`.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet)
**Verdict**: confirmed, with the full browser run skipped by the operator
**Commit**: branch `squawk/turnaround-2026-12-23-b`
