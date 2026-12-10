# Flight Log: An About page

**Flight**: [An About page](flight.md)

## Summary
Charter agreed 2026-12-09 (operator). Planning in its own worktree, apart from the Mission 40 flight 2 work in the main checkout. Mockup approved (version 2 is the reference: About under General). One Architect review cycle, approve with changes, all incorporated. Operator approved; status `ready`.

Executed 2026-12-09/10. Leg 1 `about-page` was committed as `e99660dd` (draft PR #428) after one review fix pass. The standard gate is green. Leg 2 `hat` passed, with no fixes. Status `landed`; the debrief is next.

Debriefed 2026-12-10 ([flight-debrief.md](flight-debrief.md)):
- PR #428 merged before the debrief, so the debrief rides branch `debrief/sortie-26-an-about-page`; the operator says a separate debrief PR is fine.
- Fresh run on merged main `3b405ade`: unit 13,634 passed, 41 skipped; browser `PARALLEL_RESULT rc=0 total=2237s lanes=26`.
- Squawks 0493-0500 logged.
- Status `completed` (a Flight Director call under the operator's standing rule on debrief bookkeeping).

### Flight Director Notes
- Qualification: one outcome (an About page), one design cluster (which facts, where they come from, how they show), one flight, no new subsystem. No overlap with open sorties 12 and 25 or Mission 40.
- Operator rulings, 2026-12-09: charter agreed; no "Run diagnostics" button in this sortie; links to the release notes, the repository and the license; a HAT leg.
- Mockup version 1 approved as drawn. The operator then moved About into the General group, after Encryption (revising "own group, last"); mockup version 2 shows it there. The "App" group of version 1 is dropped.
- Flight Director calls: facts come from a new `GET /api/about` in its own router; the start time is captured when `the_one.about` is imported, so `app.py` does not grow; Copy details leaves the links out and keeps the data folder.
- Worktree: `.claude/worktrees/sortie-26-an-about-page`, branch `sortie/26-an-about-page` from main `2383852d` (operator, 2026-12-09: another session is working in the main checkout).
- Follow-up candidates: run `the-one doctor` from the UI; GleepGlorp answering which version is running (a read-tool change, needs an eval run).
- Design review cycle 1 (Architect, Opus): approve with changes, two high (the address source; the missing router row and page pins), four medium, three low; all incorporated (flight.md "Design Review"). Second cycle skipped: precise, non-structural fixes.
- Gate re-check: still one design cluster, one implementation leg plus the HAT. Stays a sortie.
- Operator approved the spec 2026-12-09 ("approved from my end"); status `ready`.
- Execution start (2026-12-09): `/mission-control:agentic-workflow sortie 26`; status `in-flight`. Crew file `.flightops/agent-crews/leg-execution.md` loaded (Developer Sonnet; Reviewer Sonnet for security-adjacent diffs, Haiku otherwise; Accessibility Reviewer Sonnet for UI). Two legs: `about-page` (autonomous), `hat`.
- Environment: the worktree got its own `.venv` (`uv sync --all-extras --frozen`, exit 0); it imports the worktree's `the_one`. The main checkout's `.venv` would import the other session's code, so crew never use it. The other session shares the host: crew check `ps` for running test processes before a browser run or gate (host policy: at most 3 lanes, one gate at a time).
- Leg 1 `about-page` risk tier: **high**. It adds a new credentialed route that returns a host path, and it changes a shared interface (`App.admin.renderPage`, four callers). Developer design review runs before implementation.
- Leg 1 design review (Developer, Sonnet): approve with changes, all incorporated (leg "Design Review"). Flight Director call: Jump to's empty list is capped at 8, so with About it shows New chat plus the first seven Settings pages and Knowledge indexing drops off until the operator types; accepted (an existing rule, one query away) and the pinning test updated rather than the cap changed. Second review skipped: precise fixes. Leg 1 implementation spawned (Developer, Sonnet).
- Leg 1 Developer report: **partial**. The code and every registration are in, and the unit tests, pins, guide, app guard, static JS/CSS guards and ruff pass. The browser tests and `make gate` were not run: the other session's standard gate held the host the whole time (load average about 15, three lanes). Falsification is still to do. The leg stays `in-flight`. The Flight Director waits for the host to go quiet, then has the Developer finish the browser runs, falsification and gate.
- Leg 1 `[LAND:leg]` received. The one unit failure (`test_fake_platforms_seam.py::test_refuses[http://[::ffff:127.0.0.1]:8490]`) was the worktree venv, not the sortie: `uv sync` had built it on Python 3.13.12, and the project runs on 3.12.3 (the main checkout's venv). Python 3.13's `ipaddress` counts an IPv4-mapped loopback as loopback, so the seam accepts it. The venv was rebuilt with `uv sync --all-extras --frozen --python 3.12`, and the test passes (40 passed). The latent 3.13 difference is a follow-up candidate for the debrief. Because `make gate` stopped at that failure (`-x`), the unit tier never ran in full, so the Flight Director reran `THE_ONE_TEST_NETNS=1 make gate` on 3.12 on a quiet host.
- The `evals/checks.py` digest re-pin is accepted. It is DD8's planned `_SETTINGS_SECTIONS` entry, a route allow-list only, with no check or score change. No eval run is needed, because this is not platform prompt text.
- Flight review: Reviewer on **Sonnet**, because the diff adds a credentialed route that returns a host path. Accessibility Reviewer on Sonnet (UI flight). Both run in parallel and read only; the Flight Director's gate covers the tests.
- Reviewer (Sonnet): `[HANDOFF:confirmed]`, no blocking issues; ruff clean; credential gate, read-only and no-secret checks pass. Non-blocking findings taken into the fix pass:
  - the browser test of the nav order repeats the settings-nav and keyboard pins, so trim it to its title check;
  - the one-GET-route test overlaps the 405 assertion, so keep one;
  - `SECURITY-MODEL.md` gets one sentence on `/api/about`, since the doc records credentialed routes that disclose host facts;
  - the release-link label comes from the server, not a regex in the page.

  Noted only: the guide's `settings.md` rewording to fit the 600-word cap is not purely additive.
- Accessibility Reviewer (Sonnet): `[HANDOFF:confirmed]`, no blocking issues. Non-blocking findings taken into the fix pass:
  - the failure is not announced (4.1.3), so the page gets a persistent live region;
  - the loading state is not exposed, so the page gets `aria-busy` while pending;
  - a time-zone repaint rebuilt every facts list and lost focus on a link (2.4.3), so only the Started value updates.
- The Flight Director stopped its own gate run (unit tier about 24%). The fix pass edits files that run reads, so its result would have described neither state. The fix Developer's `make gate` is the gate of record. Fix pass spawned (Developer, Sonnet) with all seven items.
- Fix pass re-review. Both reviewers confirmed (`[HANDOFF:confirmed]`); the Reviewer was Sonnet. The Reviewer read the 405 assertion as still present, but the Flight Director checked: `tests/test_about.py` has no 405 assertion, so finding 2 is resolved. Focus kept on a time-zone change (item 7) has no test; the HAT covers it.
- Review passed and the gate is green. Leg 1 is set to `completed`, and the commit is spawned (Developer, Sonnet). The HAT leg follows on the same branch.
- Committed `e99660dd` (`sortie/26: An About page in Settings`, 36 files). Pushed; draft PR #428.
- HAT leg designed (`legs/02-hat.md`, H1-H9). Apparatus:
  - scratch instance on port 8490, data directory `~/the-one-s26-hat/data`, dev mode, scratch working directory, worktree `.venv`;
  - PID 2516876, confirmed as the owner of the port;
  - credential minted with `rotate-api-credential`;
  - `/api/about` checked by curl (1.3.0, source, schema 61, the scratch folder, 127.0.0.1:8490);
  - the handoff link written to a scratchpad file and not printed.

---

## Leg Progress

### Leg 1 `about-page`: landed (Developer, 2026-12-09)
- Implemented per the leg: `the_one/about.py`, `about_api.py` (attached in `api.py`, ceiling 5048 -> 5053), `about-page.js`, `renderPage` opts, page table, router row, admin registration, guide, registry, inventory, agents.md, every page-list pin.
- Waited: the other session's `run-tests.sh --parallel 3` gate was running for about 30 minutes, so browser runs and the gate waited for it (unit-only and static work went on meanwhile).
- `tests/browser/test_flow_settings_about.py`: 5 passed. Fixed my own test assumptions (document title is "Settings — About · GleepGlorp AI"; failed state hides, not removes, nodes).
- Static guards, ruff check and format: green. `tests/test_time_getters_static.py` rejected `Intl.DateTimeFormat()` in the page; it now shows the zone name only when `App.time.zone()` is set.
- `standard gate: 189 files in 27 lanes + 6 smoke` (Chromium). Unit tier (`make gate`, second run): 13380 passed, 1 failed (`tests/test_fake_platforms_seam.py::test_refuses[http://[::ffff:127.0.0.1]:8490]`). Browser tier (`standard_gate.sh` run directly, since `make gate` stops at the unit failure): all lanes rc=0 except `agent-tabs`, one failure in `test_flow_studio_tools_mcp_credentials.py::test_an_unchanged_server_row_keeps_the_server_value_and_sends_no_override`, which passes in isolation (32 passed): accepted as a flake.

### Leg 1 review fix pass (Developer, 2026-12-09)
- Fixed all seven items: redundant nav test removed (title assertion folded into the facts test); `test_the_router_has_exactly_one_get_route` kept and the 405 assertion dropped; `SECURITY-MODEL.md` sentence for `GET /api/about`; the server now names the release link (`links.release_notes` is `{name, url}` via `release_link`, regex gone); `about-error` goes into a `role="alert"` region present from the start; `aria-busy="true"` on `.about-page` until the request settles; a time-zone change rewrites only the Started value.
- Falsified: `test_release_link_carries_the_label_the_page_shows` (yes), the alert-region assertion in the failed-request test (yes), `test_the_page_is_busy_while_the_request_is_pending` (yes); the release-link label assertion in the links test and the extra `aria-busy` absence assertions (no); the key-set pin is unchanged.
- Browser file: 5 passed. Gate: unit tier of `make gate` 13382 passed, 0 failed (first run failed `test_no_raw_goto_in_browser_tests` on my own raw `page.goto`, fixed with `_nav.goto`). `standard gate: 189 files in 27 lanes + 6 smoke`; the browser tier was still running (settings lane in flight, earlier lanes rc=0) when this entry was written.
- Final gate result (Flight Director, from the gate log): `PARALLEL_RESULT rc=0 total=1781s lanes=23 engines=chromium failed=-`. Every lane and the smoke run were rc=0, with no flake. Unit tier: 13382 passed, 40 skipped. Run on Python 3.12.3.

### Leg 2 `hat`: completed (operator with the Flight Director, 2026-12-10)
- Scratch instance on port 8490, with its data directory under `$HOME`, in dev mode, run from the worktree `.venv`. It was stopped by its recorded PID afterwards, and its folder removed.
- H1-H7 passed: the page and its facts, the three links, Copy details, the other theme, a narrow window, Jump to and the keyboard order, and the time-zone change.
- H8 (the error state) was skipped by the operator and accepted on the automated failure-state browser test.
- H9: the operator signed off with "all good". No inline fixes, so no further gate was needed.
- Handoff links:
  - The first link, written to a file, was not used.
  - The operator asked for a link in chat. That one expired before it was opened, and the next one worked.
  - This fits the documented few-minute lifetime.
  - Worth a debrief note: give the HAT link only when the operator is ready to open it.

---

## Decisions
- `tests/test_evals_freeze.py` pins a digest of `evals/checks.py`; the leg's `_SETTINGS_SECTIONS` edit changed it, so the digest was re-pinned with a comment (route allow-list entry only, no check or score logic).
- Falsified by editing the fix out and back: the address fallback (4 unit cases failed), the release-link rule (`test_release_links` failed), the browser failure state (section-hiding removed: `test_a_failed_request_keeps_the_version_and_hides_the_rest` failed). Other new tests were not falsified.

---

## Deviations

---

## Anomalies

---

## Session Notes
