# Flight Debrief: An About page

**Date**: 2026-12-10
**Flight**: [An About page](flight.md)
**Status**: landed (flight marked `completed` at this debrief)
**Duration**: 2026-12-09 - 2026-12-10
**Legs Completed**: 2 of 2 (`about-page`, `hat`)
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
A new Settings page, About, is the fifth page of the General group. It shows which build is running and where it lives:
- version, build kind, Python, OS, SQLite and the schema version;
- the data folder, start time, address and dev mode;
- links to this version's release notes, the repository and the MIT license;
- a Copy details button that puts the facts, but not the links, on the clipboard.

The facts come from a new credentialed, read-only `GET /api/about` (`the_one/about.py`, `the_one/interfaces/web/about_api.py`); `/api/config` is unchanged. Delivered:
- squash `3b405ade` (PR #428), which holds the code commit `e99660dd` and the HAT commit `69c70b92`;
- one review fix pass;
- a HAT with no inline fixes.

### Charter Criteria (sortie)

| Criterion | Result | Note |
|---|---|---|
| The version on `#settings/about` equals `__version__` | **Met** | Browser test `test_flow_settings_about.py`. HAT H1: 1.3.0, matching `the-one version`. |
| Each fact has a test id: build, Python, OS, SQLite, schema version, data folder, start time, address and dev mode, plus the three links | **Met** | Unit `tests/test_about.py` (every field, the link shapes); browser facts and links tests; HAT H1, H2. |
| Copy details copies the facts but not the links | **Met** | HAT H3: pasted text checked by the operator. The browser test asserts only "Copied", not the clipboard text (see Action Items). |
| The page is in the nav, Jump to, GleepGlorp page awareness, the guide and every page-list test | **Met** | `settings-pages.js`, `router.js`, `admin.js`, `page.py` `SETTINGS_LABELS`, guide `settings.md` and `overview.md`, about 11 test pins; HAT H6. |

Constraints held:
- read-only, with no secret shown (Reviewer check, plus the `SECURITY-MODEL.md` sentence);
- `/api/config` unchanged;
- no platform prompt text change, so no eval run;
- no doctor button.

### Was a sortie the right vehicle?
Yes:
- one outcome and one cluster of decisions: which facts, where they come from, and how they show;
- one autonomous leg plus the HAT;
- no second cluster surfaced in design or execution.

The only mid-planning change was placement (own group, then General). The operator says that was a change of mind, not a confusing question.

## What Went Well
- **The Architect's design review earned its cost.** Its high finding moved the address to the request socket, because `settings.port` is wrong under the browser harness. Its pin list named every page-list test before the Developer started (router `SECTIONS`, nav `GROUPS`, keyboard order, `evals/checks.py`, the registry row). The `evals/checks.py` digest freeze was the only surprise.
- **The leg design review caught the implementation hazards.** `scope["server"]` can be `("test", None)`. It also caught the circular import that the `_ApiModule` proxy solves, the app guard on test apps, and the Jump to cap. The address fallback was falsified: with the validation removed, 4 unit cases failed.
- **Table-driven registration absorbed the placement change cheaply.** Moving About from its own group into General changed table rows, not code.
- **The accessibility review found three real issues the design missed:**
  - no announcement on failure (WCAG 4.1.3);
  - no busy state while loading;
  - a whole-page repaint on a time-zone change that dropped focus on a link (2.4.3).

  All three were fixed in one pass and both reviewers re-confirmed.
- **The release link moved to the server** (`release_link()` returns `{name, url}`). The label rule now lives where the URL rule lives and is unit-tested; the page no longer needs a regex.
- **The Developer reported honestly.** It sent a "partial" report when the shared host blocked browser runs, and it listed which tests it falsified (3 of the new ones) rather than claiming all.
- **The HAT passed first time.** H1-H7 passed, H8 was skipped and accepted on automated coverage, and nothing needed an inline fix.

## What Could Be Improved

### Process
- **The worktree venv was built on the wrong Python.** `uv sync --all-extras --frozen` without `--python` picked 3.13.12, but the project runs 3.12.3.
  - That produced a false unit failure (`test_fake_platforms_seam.py::test_refuses[http://[::ffff:127.0.0.1]:8490]`).
  - Because `make gate` stops on the first failure (`-x`), the unit tier did not run in full until the venv was rebuilt.
  - Cost: one rebuild, one gate run lost, and a delayed verdict. Worktree setup must name `--python 3.12` (squawk 0494).
- **A fresh worktree silently skips about 25 GleepGlorp token-budget tests.**
  - `evals/.cache/tiktoken` is gitignored and absent in a new worktree, so those tests skip with "o200k_base is not cached". This explains the 40-41 skips against the documented 15-16 under netns.
  - The sortie's gate therefore never ran the prompt-budget guards. The Flight Director reran the six affected files on the merged tree with the cache copied in: 348 passed, no skips. Nothing regressed, but the net had a hole (squawk 0495).
- **The shared host cost about an hour of waiting.** Another session's gates held the host:
  - about 30 minutes before leg 1's browser runs;
  - about 35 minutes before the debrief's browser run.

  The host policy held, and no runs were overlapped.
- **The Flight Director's own gate run was wasted.** It started a gate while the reviews ran, then stopped it at about 24%, because the fix pass would edit the files under test. When review fixes are likely, start the gate after the fix pass, not alongside review.
- **The PR was merged before the debrief.** Landing marks the PR ready, and the operator merged it, so this debrief rides a separate branch and PR. The operator says a separate debrief PR is fine.
- **The HAT link expired.** One handoff link expired before use, which fits its few-minute lifetime. Give it only when the operator is ready to open it.

### Technical
- **The `_ApiModule` proxy now has 10 near-identical copies** across the web routers: about, secrets, routines, chat read, chat search, three MCP routers and two GleepGlorp routers. Each new router adds one. A shared proxy is a maintenance-flight chore, not a squawk, because it touches every router (Architect).
- **`api.py` ceiling creep.** It went from 5048 to 5053 to attach one router. Table-driven router attachment would make that cost zero and let the ceiling fall back. This is maintenance-flight material, paired with the proxy.
- **`evals/checks.py` freeze friction.** A route allow-list entry (`_SETTINGS_SECTIONS`) lives in a digest-frozen scoring file, so every new Settings page forces a re-pin. Moving the constant out keeps a real scoring change loud. It is a design call about the freeze boundary, so it is a recommendation rather than a squawk.
- **The guide is at its cap.**
  - `settings.md` is at 599 of 600 words and `overview.md` at 600. Six other topics sit at 595-600.
  - This sortie had to reword three unrelated `settings.md` paragraphs to fit.
  - The guide is GleepGlorp's answer source, so non-additive rewording carries a small behaviour risk.
  - Decide before the next Settings page: split `settings.md` by group, or raise the cap with an eval-backed reason.
- **The Jump to empty list is positional.**
  - With a cap of 8, About pushed Knowledge indexing out of the empty list.
  - The test hard-codes `SETTINGS_PAGES[:7]` (squawk 0498).
  - Which pages deserve an empty-list slot is an operator design choice, not something to leave to ordering.
- **Small debt:**
  - `REPO_URL` has three copies with no agreement test (squawk 0496).
  - `about_api.py` validates `scope["server"]`, and `about._address` validates it again (squawk 0497).
  - `STARTED_AT` is set at import, not at server ready. That is fine for a bug report, but a second consumer such as an uptime display would need a lifespan hook.
- **The Python 3.13 difference in the fake-platforms seam is a latent code defect, not only a test quirk** (squawk 0493).
  - `fake_platform_urls` refuses by `addr.is_loopback`. On 3.13 that unwraps IPv4-mapped addresses, so the seam's refusal depends on the interpreter, and `requires-python = ">=3.12"` allows 3.13.
  - Not a security hole: it is dev-mode only and loopback only.

### Documentation
- There is no single "new Settings page" checklist. The recipe is spread across this flight's DD list and its diff (squawk 0499). It covers:
  - the page table, router row and admin dispatch;
  - `SETTINGS_LABELS`, `_SETTINGS_SECTIONS` and the evals digest;
  - the guide (two files, at cap);
  - the registry, inventory and `agents.md`;
  - about 11 test pins and the Jump to cap.
- The CLAUDE.md expected unit skip count (15 under netns) does not describe a fresh worktree (squawk 0495).

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| Release link became `{name, url}` from the server; the page regex was dropped | Review: the label rule belongs with the URL rule | Yes: the server decides derived display labels when it already holds the rule |
| `role=alert` region, `aria-busy`, and a Started-only update on a time-zone change | Accessibility review (4.1.3, 2.4.3) | Yes: a page that loads once on open needs a live region for failure and a busy state; `onChange` updates the changed node, not the whole page |
| The zone name shows only when `App.time.zone()` is set | `test_time_getters_static.py` forbids `Intl.DateTimeFormat` | No. Name the guard in future designs that show times |
| `evals/checks.py` digest re-pinned | `_SETTINGS_SECTIONS` is inside the frozen file | No: move the constant out |
| Worktree venv rebuilt on 3.12 | `uv sync` picked 3.13 | Yes: worktree setup names `--python 3.12` |
| Flight Director's gate stopped mid-run | The fix pass would edit files under test | Yes: gate after the fix pass |
| HAT H8 (error state) skipped | Operator's call; covered by the automated failure-state test | No |

## Key Learnings
- An Architect pin list made a 36-file registration leg land without pin surprises. For a "new instance of a known kind" (a Settings page, a router, a lane), the pin list is most of the design work. Writing it down once as a checklist (squawk 0499) turns the next one into routine work.
- A design for a UI page that loads data needs its accessibility states designed in: loading, failure announcement, and focus across repaints. Here they came from review, which worked but cost a fix pass.
- The test environment can silently shrink the net. A missing gitignored cache turned about 25 guards into skips, and a wrong interpreter turned one guard into a false failure. A skip count above the documented number deserves a look before a gate is accepted.

## Test Metrics
Sources are named for each number. None is a lane-budget reading: none is a both-engine `make gate-release`, and no host was quiet (squawk 0259).
- **Sortie gate** (fix pass, pre-merge tree, Python 3.12.3, run under its own three-lane load, about 20):
  - `standard gate: 189 files in 27 lanes + 6 smoke`;
  - unit 13,382 passed, 40 skipped (about 25 of them tokenizer skips, see above);
  - `PARALLEL_RESULT rc=0 total=1781s lanes=23 engines=chromium failed=-`.
- **Debrief fresh run** on merged main `3b405ade` (sortie 26 on top of Mission 40 Flight 2; the two were never tested together before):
  - Unit, `THE_ONE_TEST_NETNS=1 make test-unit`: **13,634 passed, 41 skipped, 0 failed**, 236.0 s pytest. Load 4.3 at the start and 10-11 during the run, with another session's unit run overlapping.
  - Browser, `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 make test-browser` (Chromium, all lanes): **`PARALLEL_RESULT rc=0 total=2237s lanes=26 engines=chromium failed=-`**, no failures and no flakes. Load 1.05 at the start, mean about 21, peak 37.
  - Longest lanes: agents 378 s, routing 374 s, agent-tabs 361 s, chats 337 s, layout 324 s. `settings`, where About's tests live, took 306 s.
- **Token-budget guards** (the Flight Director, merged tree, with the tiktoken cache copied in): the six affected files gave 348 passed, 0 skipped.
- **Comparison:**
  - The browser total of 2,237 s is +604 s (+37%) on Mission 40 F1's debrief (1,633 s, load 0.95) and +325 s (+17%) on Mission 40 F2's debrief (1,912 s, loaded).
  - The same five lanes lead in the same order, at +2% to +14% over F2. The cause is load, not code. The sortie added five browser tests (an expected 10-20 s), which the noise hides.
  - Unit: 13,634 + 41 = 13,675 collected, against F2's 13,654, so the sortie adds about 21 tests.
- **Flakes:** `test_flow_studio_tools_mcp_credentials.py::test_an_unchanged_server_row_keeps_the_server_value_and_sends_no_override` (agent-tabs) failed once in leg 1's gate. It was clean in the fix-pass gate and in the debrief run: one failure in three runs.
- **Redundancy:** the review removed one redundant browser test (the nav order, already pinned twice) and an overlapping 405 assertion. The flight made no existing test redundant. Each new Settings page restates the page list in about 8 test files; a shared constant would cut that.

## Methodology Observations
Plugin version 1.2.6 for all of these.

1. **agentic-workflow, Phase 2b/2d: crew reports lost while a subagent has background work.**
   - What happened: a Developer that ran a long gate in the background stopped with background work still live. Its end-of-run text was not delivered, only an interim notice.
   - Expected: the report arrives when the work ends.
   - Cost: the Flight Director had to message the Developer and ask for a SendMessage report, and in one case waited about 30 minutes without knowing the leg's state.
   - Workaround used: every spawn prompt now ends with "send your full report with SendMessage".
   - This may be harness behaviour rather than the skill, but the skill's crew prompts could carry that line by default.
2. **sortie and agentic-workflow: no step for the execution environment of a worktree.**
   - What happened: the sortie ran in a worktree because another session held the main checkout. Neither skill covers building an isolated environment, so the Flight Director built the venv ad hoc and uv chose the newest Python.
   - Cost: a false failure, a venv rebuild and a lost gate run.
   - Expected: when the work runs in a worktree, a checklist line covering the interpreter version, dependency sync and gitignored caches.
   - Project-side fix: squawks 0494 and 0495.
3. **agentic-workflow, Phase 2d: gate and review ordering.**
   - What happened: the skill has the Reviewer evaluate the uncommitted changes, but does not say when the closing gate runs relative to review fixes.
   - The Flight Director started a gate in parallel with review, then had to stop it at about 24% when the fix pass began.
   - Cost: about 10 minutes of host time and a gate result that described neither tree.
   - Expected: "run the closing gate after the last fix pass".
4. **agentic-workflow, Phase 3 step 7: PR ready before the debrief.**
   - What happened: landing marks the PR ready and recommends the debrief before merging, but nothing prevents a merge in between. The operator merged first.
   - Cost: a separate debrief branch and PR. The operator accepts that as normal, so this is recorded only as a data point.
5. **Reviewer re-review misread the tree** (agentic-workflow, Phase 2d re-review via SendMessage).
   - What happened: the resumed code Reviewer said a removed 405 assertion was "still there". The Flight Director checked with grep: it was gone.
   - Cost: a few minutes. A resumed reviewer may answer from its first-read context, so a re-review should re-read the changed files.

## Recommendations
1. **Plan a "new Settings page" groundwork pass before the next page is added.** It covers:
   - the guide cap (split `settings.md` by group, or raise the cap with an eval);
   - the Jump to empty-list priority (an operator design choice);
   - `_SETTINGS_SECTIONS` moved out of the frozen `evals/checks.py`;
   - the checklist in `the_one/agents.md` (squawk 0499).

   Without it, the next page pays this sortie's friction again, and drops another page from Jump to.
2. **A maintenance flight for the router seam:** one shared `_ApiModule` proxy (10 copies today) and table-driven router attachment in `api.py`, so a new router costs zero `api.py` lines. Fold in the duplicate `scope["server"]` validation (squawk 0497) if it is still open.
3. **Fix the fresh-worktree environment:** pin Python 3.12 (squawk 0494) and populate or document the tiktoken cache (squawk 0495). Treat a unit skip count above the documented figure as a signal before accepting a gate.
4. **Follow-up sorties already identified:**
   - **Run diagnostics from the UI.** It is not read-only: it spawns a subprocess and needs a non-GET route, timeouts and a check of PATH disclosure. It is its own sortie, not a second route in `about_api.py`, whose test pins exactly one GET route.
   - **GleepGlorp answering which version is running.** Call `gather_about` from a read tool. This is a platform prompt text change, so it needs an eval run, and the data folder probably should not reach the model.
5. **Design accessibility states into data-loading pages:** a failure live region, `aria-busy`, and node-level updates on `App.time.onChange`. Audit the Encryption page, which this page's pattern came from, for the same gaps.

## Action Items
- [ ] Squawk 0493: the fake-platforms seam refuses IPv4-mapped addresses explicitly, the same on 3.12 and 3.13.
- [ ] Squawk 0494: fresh venvs on Python 3.12: pin the interpreter and say so in the worktree setup.
- [ ] Squawk 0495: a fresh worktree skips about 25 token-budget tests without the tiktoken cache. Document the skip count and how to populate the cache.
- [ ] Squawk 0496: a test that `about.REPO_URL` agrees with `packaging/product.toml`.
- [ ] Squawk 0497: one validator for the request's server address (drop the duplicate in `about_api.py`).
- [ ] Squawk 0498: the Jump to test derives its slice from the cap constant, not `[:7]`.
- [ ] Squawk 0499: a "new Settings page" checklist in `the_one/agents.md`.
- [ ] Squawk 0500: About page test gaps: assert the Copy details clipboard text, and focus kept on a link across a time-zone change.
- [ ] Near-term: the Settings-page groundwork (Recommendation 1), the router-seam maintenance flight (Recommendation 2), and the two follow-up sorties (Recommendation 4).
