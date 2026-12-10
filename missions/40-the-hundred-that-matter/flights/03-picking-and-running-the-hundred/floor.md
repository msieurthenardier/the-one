# The floor and the replay: the operator's checkpoint (Mission 40, Flight 3, Leg 3)

This document presents decisions with recommendations. It decides nothing. Leg 3 is `landed`;
the Flight Director brings this to the operator, and the leg ends at the operator's approval.

**Operator decisions (2026-12-10), all recommendations accepted:**
1. Accept the failed bar: the cap is a ceiling that can miss on a broad change, and `gate-full`
   before merge stays the safety net. Leg 4 goes ahead. The unmet mission criterion is recorded.
   A per-file diversity rule for step 2 goes to a later flight with its own replay.
2. The floor is kept as proposed.
3. Both flagged contracts are added: the chart-corpus parse test and the JS API error-shape
   tests.
4. Markdown `cases=` keeps the sorted-first payload.
5. The step-2 default is `hits`. `query` stays selectable.
6. The query constants are kept as they are.
7. Step 4's scope is kept: positive scores on FULL only.
8. The "no run record" reading is kept: missing evidence is a miss.

**Headline: the frozen bar FAILED under both step-2 orders.** `hits` caught 2 of 10, `query`
caught 0 of 10 (bar 7). This is an Adaptation Criterion; nothing was tuned to move it. The
contribution table is in section 3.

## 1. Decisions asked of the operator

1. **The bar failed under both orders: what now?** (see 3 and 6). The replay shows that on this
   range step 2 (measured hits, 2,232 candidates) fills the cap's 77 free slots before 3a or 3b
   run, and the targets sit at step-2 ranks 45-542. No constant in the floor, 3a or 3b can move
   that. Options, all outside this leg: (a) accept the cap as a ceiling that misses on a broad
   change and rely on `gate-full` before merge (the printed FULL instruction); (b) a different
   step-2 key (not among the two built; targets rank 45-542 under `hits`, 113-409 under
   `query`); (c) raise the cap (costs time: C1 ran 100 items in 94 s); (d) per-file diversity in
   step 2 (one test per file first), a new rule that needs its own design and its own replay.
   *Recommendation:* (a) plus a design decision on (d) in a later flight; do not raise the cap
   to chase 10 cases that are one fixing commit and 2 fix events.
2. **The floor list** (section 2). *Recommendation:* as proposed. None of its 22 functions is a
   replay target (floor-credited 0 of 10), so the floor neither leaks nor helps the replay.
3. **The two flagged contracts** (not marked today):
   - the chart-corpus check, `test_ui_chart_contract.py::test_parse_accepts_every_valid_corpus_file_and_refuses_with_the_exact_sentence`:
     1 item per engine, 0.58 s Chromium / 0.41 s WebKit (2 items, about 1.0 s);
   - the JS API error shapes, `test_ui_api_errors.py::test_field_errors_tools_shape` (0.19 /
     0.28 s) and the default case of `test_fetch_json_error_properties` (1.26 / 0.58 s): 4
     items, about 2.3 s.

   *Recommendation:* add both (6 items, about 3.3 s under both engines, 36 items of 100 under
   both engines): the cost is small and both guard contracts every page consumes.
4. **The markdown-sanitization `cases=` choice** (Leg 2: the sorted-first payload only, 1 + 1
   items, about 0 s each, or more at 5 + 4 items). *Recommendation:* keep the sorted-first
   payload; the items are near free, so 5 + 4 is also acceptable if the operator wants every
   payload.
5. **The step-2 order, `hits` or `query`.** On the replay `hits` caught 2 (targets #8 and #10,
   ranks 45 and 69) and `query` caught 0; targets' step-2 ranks, `hits` / `query`: 154/134,
   381/119, 404/220, 408/113, 317/230, 212/170, 542/242, 45/409, 119/171, 69/521. `query` ranks
   seven of ten targets better but none inside the 77 slots; it ranks the two `hits`-caught
   ones far worse (409, 521). The backtest column (hindsight, no bar) favours `query`: 11 of 19
   failing files hit under `query`, 7 of 19 under `hits`. *Recommendation:* `hits` as the default
   (it is the only order that caught anything on the real catches, and it needs no model), and
   keep `query` selectable; the replay cannot separate them with 10 cases from one commit.
6. **The query constants** (`INFILE_PER_FILE` 5, `QUERY_PER_FILE` 3, `QUERY_MAX_ITEMS` 40).
   *Recommendation:* keep them. The replay never reached 3a or 3b (in-file 0, query 0 on every
   replay), so it gives no evidence for them (section 6).
7. **Step 4's scope** (positive scores on FULL only, as now). *Recommendation:* keep. Scores
   are nearly all 0 or -1 as of the cases' dates, so it has nothing to order by elsewhere.
8. **The reading of "no run record"** (DD14 says a failing run with no run record is not
   counted as a pass; all 10 cases are `backfill` failures with no run record, so a literal
   reading voids the set). The leg read it as: missing evidence is never scored as caught; a
   target not in the catalog, an uncomputable change or a replay error is a **miss**, never a
   pass and never dropped. *Recommendation:* keep this reading. It did not change this result
   (all 10 targets are in the catalog; none was a miss for that reason).

## 2. The proposed floor (Leg 2): 22 functions, 30 items under both engines

Kind, name, test (seconds per item; items under both engines). A floor-target flag would mark
an entry that is a replay target: **no entry is one** (floor-credited 0 under both orders).

- area chats `test_flow_chat.py::test_chat_send_receives_mock_response` (1.9; 1)
- area agents `test_flow_agent_crud.py::test_studio_agent_crud_flow` (2.3; 1)
- area library `test_flow_studio_library_focus.py::test_mcp_save_cancel_and_test` (3.9; 1)
- area settings `test_flow_admin_navigation.py::test_admin_picker_click_from_tools_redirects_to_appearance` (1.4; 1)
- area knowledge `test_flow_studio_knowledge_inventory.py::test_knowledge_grid_renders_real_inventory_no_stub` (3.8; 1)
- area connectors `test_flow_connectors_library.py::test_sections_are_in_the_designed_order_and_create_mode_has_no_lists` (3.4; 1)
- area gleepglorp `test_flow_chat_gleepglorp.py::test_a_gleepglorp_chat_starts_replies_and_shows_its_row_header_and_drawer` (2.3; 1)
- area shell `test_router_route_change.py::test_a_commit_notifies_once_after_the_area_mounted` (1.7; 1)
- area providers `test_flow_provider_setup.py::test_first_start_provider_setup_flow` (1.7; 1)
- area mcp `test_flow_studio_mcp_editor_create.py::test_mcp_created_toast_survives_the_remount` (4.3; 1)
- area ui-contracts `test_ui_notice_contract.py::test_muted_is_the_default_and_text_is_set_as_text` (0.6/0.4; 2)
- area ui-contracts `test_ui_modal_dialog_rule.py::test_a_stacked_escape_peels_one_layer_each` (0.7/0.6; 2)
- security widget-sandbox `test_ui_widget_frame_contract.py::test_the_frame_is_inserted_sandboxed_then_srcdoc_is_assigned` (1.1/1.3; 2)
- security widget-sandbox `...::test_a_full_document_source_cannot_loosen_the_policy` (0.8/0.8; 2)
- security widget-sandbox `...::test_forged_and_malformed_messages_are_ignored` (1.3/1.4; 2)
- security widget-links `test_ui_widget_frame_links.py::test_hostile_replacements_cannot_lift_the_link_wrappers` (0.1/0.3; 2)
- security widget-links `...::test_link_route_opens_no_connection` (2.9/3.0; 2)
- security oauth-callback `test_flow_oauth_callback_cross_site.py::test_oauth_callback_reachable_cross_site_with_no_cookie` (2.3; 1)
- security oauth-callback `test_flow_chat_widgets.py::test_a_widgets_forged_oauth_message_arrives_with_origin_null` (1.0; 1)
- security credential-wiring `test_app_spawn_credential_wiring.py::test_page_authorization_header_matches_the_app_navigated_to` (5.6; 1)
- security credential-wiring `test_flow_studio_tools_mcp_credentials.py::test_the_main_save_of_a_credentialed_agent_keeps_its_credentials` (1.0; 1)
- security markdown-sanitization `test_markdown.py::test_markdown_xss_body_is_inert_text` and `...::test_markdown_href_injection_and_encoded_schemes_regression` (about 0; 1 each)

Under Chromium only the floor is 23 items (the replay's figure); under both engines 30.

## 3. The replay result and tables (both orders side by side)

Run on a scratch copy of the real history dir (`THE_ONE_TEST_HISTORY_DIR`), 160.1 s wall, host
load (1 min) 18.4 at start and 13.3 at end (a loaded host: other sessions' tests). Output of
`python -m scripts.test_history replay --write-capped DIR`:

```
replay: the real catches through the gate's cap stage (Mission 40 Flight 3 DD14)
classifier version 1; breadth: 1 fixing commit(s), 2 fix event(s), areas chats
cases 10 in 2 shared-input group(s); freshness base 8d2555d22
frozen rules (DD14): bar 7 of 10; range <commit>..<fixing commit>, source-only; freshness against
today's merge-base; new_rev = the fixing commit; scores and churn see only history before the
failure (the case's cutoff); added files get no per-test hit; query = the fixing commit's subject
with its label stripped; engines chromium unless the selector sets them; cap 100; candidates are
today's catalog. Missing evidence (target not in the catalog, change not computable, replay
error) is a miss.

RESULT
  step 2 order hits: caught 2 of 10 (bar 7): FAIL; floor-credited 0; without the floor 2 of 10 (FAIL)
  step 2 order query: caught 0 of 10 (bar 7): FAIL; floor-credited 0; without the floor 0 of 10 (FAIL)

PER CASE (step 2 rank is the target's place in step 2's order; every case: step 2 size 2232 =
749 function-level + 1483 file-level; fallback lines 121 in 2 paths: socket.js and router.js)
  #   target (test)                                                                    hits               query
  1   test_flow_chat.py::test_chat_message_log_has_live_region (group 1, 09:40:48Z)    MISS, rank 154     MISS, rank 134
  2   test_flow_chat_build_failed.py::test_a_joined_build_failed_chat_shows_...        MISS, rank 381     MISS, rank 119
  3   test_flow_chat_live_updates.py::test_a_re_join_keeps_an_unpinned_reader_...      MISS, rank 404     MISS, rank 220
  4   test_flow_chat_live_updates.py::test_an_open_connector_chat_shows_a_new_turn_... MISS, rank 408     MISS, rank 113
  5   test_flow_chat_live_updates.py::test_joining_mid_turn_ends_the_running_work_...  MISS, rank 317     MISS, rank 230
  6   test_flow_chat_live_updates.py::test_web_turn_after_a_connector_turn_keeps_...   MISS, rank 212     MISS, rank 170
  7   test_flow_chat_pane.py::test_empty_state_has_hello_the_prompt_and_new_chat       MISS, rank 542     MISS, rank 242
  8   test_flow_new_chat.py::test_delete_last_session_returns_to_welcome               CAUGHT (change) 45 MISS, rank 409
  9   test_flow_new_chat.py::test_empty_state_new_chat_opens_the_picker_and_starts...  MISS, rank 119     MISS, rank 171
  10  test_flow_new_chat.py::test_session_delete_confirm_lapse_is_visually_distinct    CAUGHT (change) 69 MISS, rank 521
  (groups 2-9 share cutoff 09:47:22Z; #1 is its own group)

PER-STEP COUNTS (items picked per step, every distinct replay, both orders)
  floor 23, change 77, in-file 0, query 0, score 0   (100 items)

CONTRIBUTIONS (the step that picked the target)
           floor   change  in-file    query    score     none
  hits         0        2        0        0        0        8
  query        0        0        0        0        0       10

SENSITIVITY (not the bar)
  without the floor, hits: 2 of 10; no case changed        (query: 0 of 10; no case changed)
  non-source-only (tests/ paths kept), hits: 2 of 10; no case changed   (query: 0 of 10)
  added files leaking (the store recorded these files after the failure), hits: 2 of 10; no
  case changed   (query: 0 of 10; no case changed). The leak adds 8 file-level hits (6 added
  files were listed in `added` without it) and moves no target into the 77 slots.

BACKTEST (written in hindsight; no bar; hit = a picked item from a failing file)
  hits 7 of 19; query 11 of 19 (test gone counted in none). By case, hits/query:
  s10-library-groups: agents_root_heading MISS/hit, studio_navigation MISS/hit,
    provider_library MISS/MISS, studio_mcps_tab MISS/hit, admin_encryption_page MISS/MISS
  m38f2-disclosure-names: ui_disclosure_contract MISS/MISS
  m38f2-list-pane-input: flow_chat_list MISS/hit
  m38f1-boot-get: store hit/hit, flow_jump_to hit/hit
  m36f3-shell: shell_rail MISS/MISS, flow_jump_to hit/hit
  m36f3-drawer-chat: flow_chat_gleepglorp hit/hit
  m36f1-default-agent: chat_list MISS/MISS, chat_pane MISS/MISS, jump_to hit/hit,
    chat_drawer MISS/MISS, chat_picker MISS/MISS
  m35f2-chart-notice-selectors: flow_chat_charts hit/hit
  m35f2-util-keys: ui_library_contract hit/hit

WARNINGS (distinct, over the main replays)
  x4 map commit 8203c985 is not an ancestor of the base [expected on every replay]
replay wall time 160.1s; host load (1 min) 18.41 at start, 13.32 at end
```

(The full verbatim output is in the session scratchpad, `replay1.txt`; the report above is the
same data with the per-case lines shortened.)

**Contributions, per case:** only #8 and #10 were picked, both by `change` (step 2) under
`hits`; nothing was picked by floor, in-file, query or score; eight cases picked by none.

## 4. Time

- **C1, the hand run** of the replay's 9-case `query`-order capped file (100 items, Chromium):
  `THE_ONE_TEST_NETNS=1 run-tests.sh --parallel 3 --select <file>`, rc 0, 0 failures; capped-1
  89 s, capped-2 90 s, capped-3 94 s; total wall 94 s. Host load (1 min) 13.2 at start and
  about 22.7 a minute in: other sessions' work was on the host, so this is not the quiet reading
  (Leg 4's DD15). Under the 300 s bar even loaded.
- **Leg 2's E3/E4:** the FULL-class capped file (40 items, both engines) 32 s total wall (27 /
  24 / 31 s); the floor alone (30 items, both engines) 24 s total wall (24 / 14 / 19 s).
- **Cap stage with a query** (A7; `select --cap 100 --range 3aa9ea94..0163769d --source-only
  --query=...`, scratch copy, host load 12-14): cold vectors cache 9.5 s; warm 3.5 s and 3.9 s
  (bar 15 s). The replay's own stage runs were about 3.7 s each.

## 5. Samples

`--explain` of the replay's own `Capped` (the 9-case group, `query` order), summary lines:

```
warning: map commit 8203c985 is not an ancestor of the base
cap: 100 item(s) of at most 100  (floor 23, change 77, in-file 0, query 0, score 0)
gate engines: chromium
query: batch A — chat instance factory, GleepGlorp drawer and its chat
measured hits: 749 function-level, 1483 file-level; resolver fallback lines 121, added files 6
cap stage time: 3.7s
child 1: 32 item(s), ~61s
child 2: 31 item(s), ~61s
child 3: 37 item(s), ~61s
  change change:0/12f/0.70 tests/browser/test_flow_gleepglorp_drawer_chat.py::test_chats_and_the_drawer_keep_separate_conversations
  change change:0/10f/0.70 tests/browser/test_flow_gleepglorp_drawer_chat.py::test_deleting_the_conversation_from_chats_resets_the_drawer
  change change:0/4f/0.69 ...::test_new_chat_starts_a_pending_chat_and_a_reload_opens_pending
```

The gate's own summary prints the same counts per step line (`cap: N item(s) ... (floor, change,
in-file, query, score)`), the engines and either `query: <text>` or the warning `no query
given: in-file picks ordered by score and duration`; a failed search prints `query ranking
unavailable: <reason>; using the no-query order`. The final `make gate`'s line is in the flight
log.

## 6. What the replay can and cannot tell

- **It can tell:** on a broad, flight-sized change whose measured hits number in the
  thousands, the cap is decided by step 2's order, and neither built order puts these targets
  inside the free 77 slots. The `hits` order catches 2 of 10, `query` catches 0. The leg-design
  no-query probe caught 3 of 10; the targets' step-2 ranks moved between that probe (63, 64, 71,
  126, ...) and this run (45, 69, 119, ...) because the store, the catalog and the cutoffs differ;
  a run without the cutoff gives 15, 16, 71, 72, 187, ... so the picture is the same: two or
  three targets near the top and the rest in the hundreds.
- **It cannot tell:** (1) anything about 3a, 3b and their constants: in-file 0 and query 0 on
  every replay because step 2 fills the cap; (2) anything general: 10 cases are one fixing
  commit, 2 fix events and one area (chats), so the result is closer to one observation than
  ten; (3) the floor's value: no floor entry is a target.
- **What the constants rest on instead:** design reasoning only (DD8): 5 a file a pass so one
  large file (the largest hold 73, 65 and 64 functions) cannot take the remaining slots or
  unbalance a child; 3 a file and 40 items for 3b so the query's slot is a small, bounded
  addition; the unit tests pin the limits. They are tuned at this checkpoint by the operator, not
  by the replay. The Mission 39 backtest column (hindsight, titles often name what broke, so
  it flatters the query) shows `query` hitting 11 of 19 failing files against `hits` 7 of 19,
  which is the only evidence for the query order and the weakest kind.
