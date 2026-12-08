# Ledger: Less Dead Weight (flight DD3)

> **Note (2026-12-08).** The 41 `merge` rows below were landed in the pilot, measured, and then
> reverted by the operator's decision ("Revert, keep ledger"). The three test files equal `HEAD`
> again. The decisions here are a record of the pilot, not of the current tree.

One row per original test (node id without the file prefix). **Leg 2 (`merge-pilot`)** covers three
files; later legs append their files. The "baseline s" column is `baseline-f1.json` (the Flight 1
closing run, per-test junit). The leg's own before and after measurement is in the flight log
("### merge-pilot").

**Decisions:** `merge` (the test is now a `_check_*` helper called as a subtest block of the
test in `into`, its body byte-identical to HEAD); `keep` (unchanged); `delete-covered` and
`delete-uncovered` (none in the pilot: no exact duplicate was found, and no test was judged
uncovered).

**Isolation arguments (merge rows).**
- **Fill group (`F`)**: every check opens its own `credentialed_context`; `_reset_world` deletes
  all agents and providers (providers with `force`) before each check, so `_world` re-seeds its
  fixed names (`mock`, `plain`); fills are keyed to the check's own chat session.
- **Proposal groups (`P`)**: as `F`, plus MCP sources are deleted; proposals are keyed to the
  check's own chat session.
- **Transcript groups (`T`)**: every check opens its own context; every agent and provider a
  check creates has a random or otherwise unique name (`_agent()`, `_step_limit_agent()`, fixed
  names used by exactly one check in the file); no fixed shared world.

## tests/browser/test_flow_gleepglorp_fill.py (lane `gleepglorp-fill`)

Before: 42 tests, 114.4 s (baseline file); 107.5 s in the leg's own before run. After: 37 tests,
101.2 s in the leg's own after run (setup + call + teardown, parent call only; see the flight log
for why the junit figure double-counts). 6 merged into 1.

| original node id | decision | into | baseline s | reason / isolation |
|---|---|---|---|---|
| `test_a_receipt_is_held_during_the_turn_then_follows_every_status_in_place` | merge | `test_fill_receipts_in_chats_merged` | 3.41 | F |
| `test_a_reload_draws_every_status_through_the_snapshot` | merge | `test_fill_receipts_in_chats_merged` | 2.67 | F |
| `test_a_proposal_and_a_fill_of_one_turn_keep_their_tool_call_order_live_and_reloaded` | merge | `test_fill_receipts_in_chats_merged` | 2.14 | F |
| `test_a_reload_orders_a_fill_and_a_proposal_by_their_tool_calls[True]` | keep | - | 2.22 | parametrized (the pilot merges non-parametrized tests only) |
| `test_a_reload_orders_a_fill_and_a_proposal_by_their_tool_calls[False]` | keep | - | 2.25 | parametrized |
| `test_an_untrusted_fill_shows_the_check_this_flag_with_its_sources` | merge | `test_fill_receipts_in_chats_merged` | 2.17 | F |
| `test_the_drawer_offers_fill_now_for_the_retry_cases_and_chats_never` | keep | - | 2.67 | `_drawer_world` boots a drawer with its own provider; the Chats group is already at the cap of six |
| `test_chats_shows_the_same_receipts_without_buttons` | merge | `test_fill_receipts_in_chats_merged` | 2.04 | F |
| `test_a_change_fill_from_library_opens_the_editor_and_writes_unsaved_edits` | keep | - | 2.89 | `_bworld`: provider `delay_ms` 25000 (rule 2) |
| `test_a_mounted_editor_on_another_destination_is_navigated_to_and_keeps_the_values[library]` | keep | - | 2.93 | parametrized; `_bworld` delay |
| `test_a_mounted_editor_on_another_destination_is_navigated_to_and_keeps_the_values[settings]` | keep | - | 2.90 | parametrized; `_bworld` delay |
| `test_an_editor_already_open_on_agents_is_written_without_navigating` | keep | - | 2.19 | `_bworld` delay |
| `test_one_fill_carries_every_field_type_then_cancel_restores_and_save_stores` | keep | - | 3.09 | `_bworld` delay |
| `test_a_create_fill_fills_the_name_and_a_disabled_only_fill_never_widens_the_whitelist` | keep | - | 2.60 | `_bworld` delay |
| `test_provider_and_model_leave_the_editor_dirty_after_the_list_loads_and_cancel_restores` | keep | - | 2.83 | `_bworld` delay |
| `test_a_model_only_fill_keeps_the_provider_and_a_provider_only_fill_keeps_the_model` | keep | - | 2.54 | `_bworld` delay |
| `test_a_fill_whose_provider_was_deleted_still_writes_the_model` | keep | - | 2.46 | `_bworld` delay |
| `test_the_operators_unsaved_prompt_is_kept_and_the_receipt_names_it` | keep | - | 2.62 | `_bworld` delay |
| `test_a_filled_receipt_announces_its_field_count` | keep | - | 2.61 | `_bworld` delay |
| `test_a_toggled_tool_the_operator_changed_is_kept` | keep | - | 2.52 | `_bworld` delay |
| `test_a_second_fill_over_the_first_one_writes_and_is_filled` | keep | - | 2.78 | `_bworld` delay |
| `test_each_filled_control_has_a_note_that_coexists_with_an_approved_change_note` | keep | - | 2.34 | `_bworld` delay |
| `test_the_notes_go_after_a_patch_a_cancel_a_save_and_when_the_editor_closes` | keep | - | 2.71 | `_bworld` delay |
| `test_a_note_whose_control_the_operator_then_edited_is_not_redrawn` | keep | - | 2.29 | `_bworld` delay |
| `test_a_filled_control_is_described_by_its_note_and_loses_it_when_the_note_goes` | keep | - | 2.48 | `_bworld` delay |
| `test_a_filled_tab_item_toggle_is_described_by_its_note` | keep | - | 2.96 | `_bworld` delay |
| `test_only_the_window_that_owns_the_turn_applies_a_fill` | keep | - | 3.84 | two-window test (rule 2); `_bworld` delay |
| `test_a_fill_delivered_after_done_is_not_applied` | keep | - | 3.40 | `_bworld` delay |
| `test_fills_delivered_together_apply_in_id_order_one_at_a_time` | keep | - | 2.52 | `_bworld` delay |
| `test_a_fill_that_arrives_in_chats_is_not_filled_and_fill_now_applies_it_on_agents` | keep | - | 2.53 | `_bworld` delay |
| `test_a_dirty_editor_and_stay_means_stay_nothing_written_and_focus_back_in_the_drawer` | keep | - | 2.49 | `_bworld` delay |
| `test_a_leave_guard_dialog_already_open_means_the_fill_does_not_navigate` | keep | - | 2.48 | `_bworld` delay |
| `test_a_fill_for_an_agent_that_no_longer_exists_is_target_gone` | keep | - | 2.26 | `_bworld` delay |
| `test_a_settle_timeout_and_an_unavailable_mcp_id_are_editor_unavailable_with_nothing_written` | keep | - | 3.28 | `_bworld` delay |
| `test_after_a_reload_a_sent_fill_can_be_filled_now_and_names_the_stale_field` | keep | - | 4.20 | `_bworld` delay (1200 ms) |
| `test_fill_now_on_a_fill_another_window_is_applying_says_so` | keep | - | 3.91 | `_bworld` delay (1200 ms) |
| `test_a_busy_receipt_marks_busy_on_the_body_never_above_the_status_node` | merge | `test_fill_receipts_in_chats_merged` | 2.19 | F |
| `test_a_create_fill_keeps_focus_in_the_drawer_and_the_next_new_agent_focuses_the_name` | keep | - | 3.01 | `_bworld` delay |
| `test_a_create_fill_that_stayed_does_not_leak_the_suppression_to_the_next_new_agent` | keep | - | 2.88 | `_bworld` delay |
| `test_a_change_fill_leaves_focus_where_it_was` | keep | - | 2.92 | `_bworld` delay |
| `test_keys_outside_the_allowlist_are_ignored_with_one_console_warning` | keep | - | 2.60 | `_bworld` delay |
| `test_a_second_create_fill_on_the_open_create_form_applies_without_clearing` | keep | - | 2.54 | `_bworld` delay |

## tests/browser/test_flow_chat_proposals.py (lane `gleepglorp-chat`)

Before: 22 tests, 52.9 s (baseline file); 51.6 s in the leg's own before run. After: 8 tests,
32.7 s in the leg's own after run. 17 merged into 3.

| original node id | decision | into | baseline s | reason / isolation |
|---|---|---|---|---|
| `test_every_state_renders_with_its_testids_and_tone` | merge | `test_proposal_card_states_and_placement_merged` | 2.45 | P |
| `test_a_long_value_is_clamped_in_the_card` | merge | `test_proposal_card_states_and_placement_merged` | 2.00 | P |
| `test_live_order_is_group_reply_card_and_a_stopped_turn_still_shows_its_card` | merge | `test_proposal_card_states_and_placement_merged` | 2.21 | P |
| `test_a_status_change_updates_the_card_in_place` | merge | `test_proposal_card_states_and_placement_merged` | 2.04 | P |
| `test_a_reload_redraws_the_cards_in_place_through_the_snapshot` | merge | `test_proposal_card_states_and_placement_merged` | 2.45 | P |
| `test_approve_folds_the_card_and_the_approval_turn_shows_the_quiet_line` | keep | - | 3.94 | provider `delay_ms` 1200 (rule 2) |
| `test_a_repeated_frame_for_the_same_status_leaves_one_card` | merge | `test_proposal_approve_stale_failed_and_withdrawn_merged` | 2.51 | P |
| `test_scripted_approval_marks_busy_and_the_other_marks_draw_the_right_lines` | merge | `test_proposal_approve_stale_failed_and_withdrawn_merged` | 2.27 | P |
| `test_stored_approval_dismissal_and_no_turn_marks_replay_as_lines_and_nothing` | merge | `test_proposal_approve_stale_failed_and_withdrawn_merged` | 2.08 | P |
| `test_a_stale_proposal_shows_the_panel_and_approve_anyway_applies` | merge | `test_proposal_approve_stale_failed_and_withdrawn_merged` | 2.56 | P |
| `test_a_failed_apply_keeps_the_card_open_with_try_again_and_dismiss_works` | merge | `test_proposal_approve_stale_failed_and_withdrawn_merged` | 2.66 | P |
| `test_deleting_the_agent_withdraws_the_card_after_a_reload` | merge | `test_proposal_approve_stale_failed_and_withdrawn_merged` | 2.45 | P |
| `test_refused_clicks_show_neutral_lines_and_a_closed_answer_refetches` | keep | - | 2.50 | `page.route` (rule 2) |
| `test_a_snapshot_during_an_in_flight_join_draws_busy_buttons_until_the_turn_ends` | keep | - | 2.08 | `route_web_socket` script (a routed test, rule 2) |
| `test_busy_buttons_stay_focusable_and_ignore_the_keyboard` | keep | - | 2.49 | `route_web_socket` script |
| `test_the_card_is_not_a_live_region_and_one_status_node_speaks_each_state` | merge | `test_proposal_status_node_mcp_cards_and_replacement_merged` | 2.35 | P |
| `test_an_applying_card_marks_busy_on_the_body_never_above_the_status_node` | keep | - | 2.40 | `page.route` (rule 2) |
| `test_a_card_drawn_from_the_snapshot_is_silent` | merge | `test_proposal_card_states_and_placement_merged` | 2.11 | P |
| `test_an_mcp_card_shows_one_row_per_key_the_warning_and_counts_rows` | merge | `test_proposal_status_node_mcp_cards_and_replacement_merged` | 2.36 | P (the MCP source it creates is deleted by the next reset) |
| `test_an_applied_mcp_create_links_to_the_new_server_by_its_applied_id` | merge | `test_proposal_status_node_mcp_cards_and_replacement_merged` | 2.31 | P (its `len(made) == 1` read needs no other `Fresh` server: reset) |
| `test_a_replaced_proposal_folds_its_card_live_without_a_reload` | merge | `test_proposal_status_node_mcp_cards_and_replacement_merged` | 2.33 | P (scripted provider replies are per provider, which is new for each check) |
| `test_a_pushed_fold_of_the_focused_card_moves_focus_off_the_body` | merge | `test_proposal_status_node_mcp_cards_and_replacement_merged` | 2.35 | P |

## tests/browser/test_flow_chat_transcript_library.py (lane `chats-transcript`)

Before: 30 tests, 75.6 s (baseline file); 70.5 s in the leg's own before run. After: 15 tests,
49.0 s in the leg's own after run. 18 merged into 3.

| original node id | decision | into | baseline s | reason / isolation |
|---|---|---|---|---|
| `test_model_loading_interval_stops_on_a_log_wipe` | keep | - | 2.65 | `add_init_script` (rule 2) |
| `test_model_loading_dots_are_static_under_reduced_motion` | keep | - | 2.34 | `add_init_script` |
| `test_the_working_label_and_its_static_dots` | keep | - | 2.34 | provider `delay_ms` 3000 |
| `test_a_late_context_window_response_for_another_session_is_dropped` | keep | - | 2.93 | `page.route` |
| `test_a_deleted_agents_chat_makes_no_context_window_request` | merge | `test_transcript_replay_and_error_notices_merged` | 2.64 | T (creates no agent; its session names an agent that never existed) |
| `test_a_restored_count_is_never_zeroed_by_a_zero_maximum` | merge | `test_transcript_frames_and_counters_merged` | 2.10 | T |
| `test_copy_reply_copies_the_stored_content_live_and_on_replay` | keep | - | 3.92 | provider `delay_ms` 350 |
| `test_a_code_block_copy_announces_in_the_shared_node_outside_the_log` | keep | - | 2.79 | provider `delay_ms` 50 |
| `test_an_empty_reply_has_no_copy_and_delivered_results_have_none` | merge | `test_transcript_frames_and_counters_merged` | 2.30 | T |
| `test_a_stopped_turn_keeps_every_received_character_inside_the_group` | merge | `test_transcript_frames_and_counters_merged` | 2.25 | T |
| `test_thinking_work_group_precedes_its_reply_live_and_on_replay` | merge | `test_transcript_replay_and_error_notices_merged` | 2.66 | T |
| `test_each_iterations_thinking_sits_above_its_own_narration_live` | merge | `test_transcript_frames_and_counters_merged` | 2.15 | T |
| `test_each_iterations_thinking_sits_above_its_own_narration_on_replay` | merge | `test_transcript_replay_and_error_notices_merged` | 2.17 | T (fixed names `pr`, `replayer` used by this check only) |
| `test_stop_shows_stopped_and_a_discarded_held_message` | keep | - | 2.48 | `_slow_turn`: provider `delay_ms` 700 |
| `test_stop_without_a_held_message_shows_only_stopped_and_consumes_the_flag` | keep | - | 2.43 | `_slow_turn` delay |
| `test_a_cancel_from_elsewhere_with_a_held_message_discards_it_too` | keep | - | 2.30 | `_slow_turn` delay |
| `test_stop_with_several_held_messages_reports_the_count` | keep | - | 2.26 | `_slow_turn` delay |
| `test_an_agent_error_discards_the_whole_queue_and_sends_nothing` | keep | - | 3.94 | `_slow_turn` delay |
| `test_an_agent_error_is_a_danger_notice_with_technical_details` | merge | `test_transcript_replay_and_error_notices_merged` | 2.21 | T (fixed names `dead`, `dead-agent` used by this check only) |
| `test_operator_only_is_a_chip_and_the_work_group_names_its_tool_calls` | merge | `test_transcript_replay_and_error_notices_merged` | 2.21 | T (fixed names `po`, `op-agent` used by this check only) |
| `test_timestamps_are_full_strength_and_the_telemetry_focus_offset_is_two_pixels` | merge | `test_transcript_frames_and_counters_merged` | 2.32 | T |
| `test_the_step_limit_notice_links_to_the_agent_and_is_not_stored` | merge | `test_step_limit_notice_and_continue_merged` | 2.37 | T |
| `test_the_step_limit_link_goes_to_the_agent_settings` | merge | `test_step_limit_notice_and_continue_merged` | 2.45 | T |
| `test_the_step_limit_notice_for_a_deleted_agent_is_plain_text` | merge | `test_transcript_replay_and_error_notices_merged` | 1.84 | T (its `gone-agent` session is opened by id) |
| `test_continue_sends_exactly_one_message_and_the_button_goes` | merge | `test_step_limit_notice_and_continue_merged` | 2.44 | T |
| `test_a_double_click_on_continue_sends_once` | merge | `test_step_limit_notice_and_continue_merged` | 2.32 | T |
| `test_continue_keeps_the_draft_and_focuses_the_message_box` | merge | `test_step_limit_notice_and_continue_merged` | 2.38 | T |
| `test_a_frame_from_elsewhere_or_a_typed_message_removes_the_button` | merge | `test_transcript_frames_and_counters_merged` | 2.60 | T |
| `test_a_blocked_chat_renders_no_continue_button` | merge | `test_step_limit_notice_and_continue_merged` | 2.12 | T (its `gone-agent` session is opened by id) |
| `test_no_continue_button_when_a_message_is_queued` | keep | - | 3.66 | provider `delay_ms` 600 |

## Totals (pilot)

| | tests before | tests after | merged | baseline-file s before | leg's own run s before | leg's own run s after |
|---|---|---|---|---|---|---|
| `test_flow_gleepglorp_fill.py` | 42 | 37 | 6 into 1 | 114.4 | 107.5 | 101.2 |
| `test_flow_chat_proposals.py` | 22 | 8 | 17 into 3 | 52.9 | 51.6 | 32.7 |
| `test_flow_chat_transcript_library.py` | 30 | 15 | 18 into 3 | 75.6 | 70.5 | 49.0 |
| **Total** | **94** | **60** | **41 into 7** | **242.8** | **229.6** | **182.9** |

No `delete-covered` or `delete-uncovered` rows: no exact duplicate pair was found in the three files.
