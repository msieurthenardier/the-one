#!/usr/bin/env bash
# run-tests.sh — self-bounding, self-cleaning pytest wrapper.
#
# Why this exists:
#   Browser tests spawn a Playwright node driver + Chromium and a per-test
#   uvicorn subprocess. If a host-native pytest run is interrupted (Ctrl-C, an
#   agent's tool timeout, a killed shell), pytest's spawned Chromium subtree can
#   keep running unbounded — pegging a CPU core and leaving <defunct> zombies.
#   This wrapper makes every run self-bounding (wall-clock cap) and self-cleaning
#   (group SIGKILL on timeout OR on wrapper exit), so no run can orphan a subtree.
#
# Mechanism:
#   pytest runs in its OWN process group via `setsid`. All descendants
#   (pytest, conftest-spawned uvicorn, playwright node driver, chromium) inherit
#   that group. A plain `timeout`/single-pid kill does NOT reap grandchildren;
#   we kill the entire process GROUP (`kill -KILL -$pgid`), which does.
#
# Exit code: propagates pytest's real exit code (137 if timeout-killed).
set -euo pipefail

# --- Per-area browser test lanes (F5; re-mapped to destinations in M25 F2) ---
# `--lane <lane>` runs just one slice of the browser suite. The canonical lanes
# are chats, chats-transcript, chats-widgets, chats-list, gleepglorp-chat, gleepglorp-fill, gleepglorp-kinds, agents, agent-tabs, agent-routines, library, connectors, knowledge, mcp, mcp-connection, routing, settings, settings-tools, providers, contracts-overlay, contracts-chat, contracts-widget, contracts-widget-lifecycle, contracts-controls, layout and shared.
# Aliases (kept for muscle memory and older docs):
#   chat = chats + chats-transcript + chats-widgets + chats-list + gleepglorp-chat, studio = agents + agent-tabs + agent-routines + library + knowledge + mcp + mcp-connection,
#   system = settings + settings-tools + providers, gleepglorp = gleepglorp-chat + gleepglorp-fill + gleepglorp-kinds,
#   contracts = contracts-overlay + contracts-chat + contracts-widget + contracts-widget-lifecycle + contracts-controls.
# chats/agents/agent-tabs/library/mcp/settings-tools/providers are basename-glob buckets or explicit file
# lists over tests/browser/ (`agents` is the old studio globs MINUS the library,
# knowledge, mcp, mcp-connection, agent-tabs and agent-routines lists; `chats` is the chats globs MINUS the
# chats-transcript list). `routing` (M26 F1 L4) holds the router / leave-guard / client
# store files that used to be the long pole of `shared`. `contracts-overlay` and
# `contracts-chat` (M31 F6 L04) and `contracts-controls` (M25 F4 L1 squawk 0117; split in M31 F3 L01)
# hold the `App.ui` control-library contract files (`test_ui_*`): overlay and chat are explicit
# lists (chat: the six chat controls plus, since M35 F1 L1, the chart files), controls the rest.
# `shared` is the COMPLEMENT (every browser test file not claimed by the named
# lanes), so the lanes' union is always exactly the whole browser suite and no
# test file can be orphaned — a newly-added test file lands in `shared` until it
# is assigned a lane glob. `tests/test_run_tests_lanes.py` pins that the lanes
# partition the suite. The lane expands to `-m browser <files…>`.
# `--list` (with `--lane`) prints the lane's file paths and exits 0.
#
# --- Parallel mode (M26 F1 L4) ---
# `--parallel N` (no --lane) runs every canonical lane as its own child
# `run-tests.sh --lane <lane>` invocation, at most N at a time, longest budget
# first. Output goes to <dir>/<lane>.log and <dir>/<lane>.xml, where <dir> is
# $TEST_LANE_DIR or a fresh mktemp -d. `--plan` (with --parallel) prints the
# schedule and exits. Run `--help` for lanes, budgets and the host policy.
#
# Cleanup contract: the parent on EXIT/INT/TERM sends TERM to every live child
# (whose own EXIT trap group-kills its pytest and watchdog), waits up to 5 s,
# then KILLs the child groups and every pgid still listed in a <lane>.pgids
# file. The parent's watchdog sends USR1 (exit 137) at TEST_TIMEOUT. A SIGKILLed
# parent cannot clean up: each child's watchdog polls RUN_TESTS_PARENT_PID every
# second and group-kills its pytest if the parent is gone. Residual window: a
# parent SIGKILLed before its first child has started its watchdog (well under a
# second) can leak that one child's pytest group.

LANE_LIST="chats|chats-transcript|chats-widgets|chats-list|gleepglorp-chat|gleepglorp-fill|gleepglorp-kinds|agents|agent-tabs|agent-routines|library|connectors|knowledge|mcp|mcp-connection|routing|settings|settings-tools|providers|contracts-overlay|contracts-chat|contracts-widget|contracts-widget-lifecycle|contracts-controls|layout|shared"
CANON_LANES=(chats chats-transcript chats-widgets chats-list gleepglorp-chat gleepglorp-fill gleepglorp-kinds agents agent-tabs agent-routines library connectors knowledge mcp mcp-connection routing settings settings-tools providers contracts-overlay contracts-chat contracts-widget contracts-widget-lifecycle contracts-controls layout shared)

# Per-lane wall-clock budgets in seconds (M35 F1 L1: contracts-chat re-budgeted 90 to 120 s when the two chart contract files joined it, measured 83 s solo on a host at load 1.2-2.4, not a quiet --parallel 3 reading, so M35's closing gate re-measures it; earlier: M33 F3 leg 8 --parallel 3 run, start load 1.11, total 1885 s, 17 lanes: routing 720 and agents 630 re-budgeted for headroom; others within 15%; earlier: re-measured in the M31 F6 L09b --parallel 3 run (start load 0.94, total 1763 s, 16 lanes): chats 329 s, chats-transcript 191 s, contracts-controls 463 s, contracts-overlay 241 s, contracts-chat 71 s (budgeted purely from this run); every other lane moved under 15% and kept its budget; earlier rows from the M31 F6 L01 run 2 after the chats and mcp splits;  earlier rows from the M31 F5 L12 --parallel 3 run after moving the library-list file from mcp to library, and from the M31 F4 L11 run; earlier rows from the M31 F3 L09 and M31 F2 L11 --parallel 3
# gate run, plus about 25% headroom, rounded up to 30 s). Over budget is a warning, not a failure.
# QUIET-HOST RULE (squawk 0259): a budget reading counts only from a `--parallel 3` run with no
# other test process on the host (no other lanes, no unit suite, no other session's tests); a solo
# `--lane` run or a loaded host measures something else and must not move a budget.
declare -A BUDGET=(
  [chats]=540   # M36 F4 L8, 2026-11-23, wall 427 s, quiet --parallel 3 (was 420)
  [chats-transcript]=540   # M35 F1 closing gate quiet-host: measured 430 s
  [chats-widgets]=240   # M35 F2 L6 provisional (widgets in chat flow tests); re-measured at the closing gate
  [chats-list]=480   # M38 F2 L4 PROVISIONAL (was 300): four more files (search, filters, mark read, one 1,000-chat restart test); re-measure at the quiet-host gate (squawk 0470)
  [gleepglorp-chat]=330  # M36 F5 closing gate, 2026-11-24, wall 243 s, quiet --parallel 3 (provisional 330 confirmed)
  [gleepglorp-fill]=210   # M36 F5 closing gate, 2026-11-24, wall 145 s, quiet --parallel 3 (provisional 210 confirmed)
  [gleepglorp-kinds]=450   # M36 F5 closing gate, 2026-11-24, wall 352 s, quiet --parallel 3 (was 210 provisional)
  [agents]=780   # M36 F4 L8, 2026-11-23, wall 603 s, quiet --parallel 3 (was 630, measured 499 s)
  [agent-tabs]=750   # M36 F4 L8, 2026-11-23, wall 598 s, quiet --parallel 3 (was 600, measured 466 s)
  [agent-routines]=360   # M36 F4 L8, 2026-11-23, wall 279 s, quiet --parallel 3 (was 300, measured 236 s)
  [library]=570   # M36 F4 L8, 2026-11-23, wall 440 s, quiet --parallel 3 (was 480, measured 379 s)
  [connectors]=210   # squawk 0454, sortie 23 debrief quiet reading 2026-11-29, wall 150 s, quiet --parallel 3 (was 300 provisional)
  [knowledge]=420
  [mcp]=450   # M36 F4 L8, 2026-11-23, wall 350 s, quiet --parallel 3 (was 330)
  [mcp-connection]=390
  [routing]=810   # M36 F4 L8, 2026-11-23, wall 643 s, quiet --parallel 3 (was 720, measured 555 s)
  [settings]=480   # M36 F5 closing gate, 2026-11-24, wall 376 s, quiet --parallel 3 (was 360, over budget)
  [settings-tools]=330
  [providers]=420
  [contracts-overlay]=240   # M35 F1 closing gate quiet-host: measured 192 s
  [contracts-chat]=180   # M36 F4 L8, 2026-11-23, wall 140 s, quiet --parallel 3 (was 150, measured 100 s)
  [contracts-widget]=300   # M35 F2 L3 provisional (widget frame and card contract files); re-measured at the closing gate
  [contracts-widget-lifecycle]=150   # M36 F4 L8, 2026-11-23, wall 105 s, quiet --parallel 3 (was 300 provisional)
  [contracts-controls]=540   # M35 F1 closing gate quiet-host: measured 425 s
  [layout]=780   # squawk 0454, sortie 23 debrief quiet reading 2026-11-29, wall 611 s, quiet --parallel 3 (was 240 provisional; two engines)
  [shared]=420
)

usage() {
  cat <<EOF
usage: run-tests.sh [--lane LANE [--list]] [--parallel N [--plan]] [pytest args...]

  (no flags)          run pytest with the given args
  --lane LANE         run one browser lane ($LANE_LIST;
                      aliases: chat, studio, system, contracts, gleepglorp)
  --list              with --lane: print the lane's files and exit
  --parallel N        run every browser lane, at most N at a time (N >= 1),
                      longest budget first; per-lane logs and junit files go to
                      \$TEST_LANE_DIR (default: a fresh mktemp -d)
  --plan              with --parallel: print the schedule and exit
  --select FILE       with --parallel: run only the selection in FILE (the output of
                      \`python -m scripts.test_map select\`): the lanes holding a selected
                      file, each restricted to those files, then one selected-smoke child
                      for the node ids. A FULL line runs everything; no entries runs nothing.
                      Budget warnings are skipped (the lanes are partial).
                      A file whose first line is \`# capped\` (\`select --cap\`, \`test_map
                      floor\`) is run as up to three capped-N children of explicit item ids
                      under the engines its \`# engines:\` line names.
  --help              this text

Lane budgets (seconds of wall time in a --parallel 3 run; over budget warns):
EOF
  local l
  for l in "${CANON_LANES[@]}"; do printf '  %-18s %ss\n' "$l" "${BUDGET[$l]}"; done
  cat <<EOF

Host policy: at most 3 browser lanes run concurrently on a local host; the
unit suite runs outside the concurrent set; a local gate and a CI build never
run at the same time. Env: TEST_TIMEOUT (seconds; default 1200, or 2400 with
--parallel, where it bounds the whole run), TEST_LANE_DIR, PYTHON, THE_ONE_TEST_NETNS, THE_ONE_REQUIRE_WEBKIT,
THE_ONE_TEST_ENGINES.
THE_ONE_TEST_ENGINES (M39 F4) is a comma list of chromium and webkit; unset means both. A
Chromium-only run collects no WebKit params, so the contracts lanes and layout run in
Chromium alone. Anything else (set but empty, an empty element, another name) exits 2.
Lane budgets are both-engine readings (make gate-release); a Chromium-only run is faster.
Failure history (M40 F1): a top-level --parallel or --lane run records its failures, what later
fixed them and a run summary in <git common dir>/the-one-test-history/ (never changes the exit
code). THE_ONE_TEST_HISTORY=0 turns it off (as does THE_ONE_TEST_MAP_RAW); THE_ONE_TEST_HISTORY_DIR
redirects the store. Report: python -m scripts.test_history report.
doodlebug records: every top-level run (plain pytest, --lane, --parallel) writes a results record
into .doodlebug/results/ with doodlebug 0.2.0 or later (dbug begin before pytest, dbug record
--state after; commit that directory with your work). DOODLEBUG_RECORD=0 turns it off (as does
THE_ONE_TEST_MAP_RAW); THE_ONE_TEST_HISTORY=0 does not. DOODLEBUG_RUN_LABEL says who ran it (for
example agent:developer), DBUG names the executable and DOODLEBUG_TIMEOUT bounds each dbug call
(seconds, default 30; a hung dbug costs at most twice that). It never changes the exit code.
THE_ONE_GATE_KIND (standard or release) marks the record as a gate's: the record then carries
--selection=gate=<kind> and, for a capped --select file, cap=<N> and query=<text> (clipped to
200 characters) from the file's header. make gate sets standard and gate-release sets release
for its browser run; a caller's own export reaches a plain run too. Unset, nothing is added.
In a --parallel run that includes WebKit the contracts-* lanes and layout start with
THE_ONE_REQUIRE_WEBKIT=1 unless the caller's environment already sets it (any value,
including empty, wins); with WebKit out of the engines nothing sets it. --plan and the
PARALLEL_RESULT line show the engines.
EOF
}

lane=""
list=0
parallel=""
plan=0
select_file=""
pytest_args=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --lane) lane="${2:-}"; shift; [[ $# -gt 0 ]] && shift ;;
    --lane=*) lane="${1#--lane=}"; shift ;;
    --list) list=1; shift ;;
    --parallel)
      parallel="${2:-}"; shift; [[ $# -gt 0 ]] && shift
      if [[ ! "$parallel" =~ ^[1-9][0-9]*$ ]]; then
        echo "run-tests.sh: --parallel needs a positive integer" >&2
        usage >&2
        exit 2
      fi ;;
    --parallel=*)
      parallel="${1#--parallel=}"; shift
      if [[ ! "$parallel" =~ ^[1-9][0-9]*$ ]]; then
        echo "run-tests.sh: --parallel needs a positive integer" >&2
        usage >&2
        exit 2
      fi ;;
    --plan) plan=1; shift ;;
    --select) select_file="${2:-}"; shift; [[ $# -gt 0 ]] && shift
      if [[ -z "$select_file" ]]; then
        echo "run-tests.sh: --select needs a selection file" >&2
        usage >&2
        exit 2
      fi ;;
    --select=*) select_file="${1#--select=}"; shift
      if [[ -z "$select_file" ]]; then
        echo "run-tests.sh: --select needs a selection file" >&2
        usage >&2
        exit 2
      fi ;;
    --help) usage; exit 0 ;;
    *) pytest_args+=("$1"); shift ;;
  esac
done

# Engines (M39 F4 DD1): THE_ONE_TEST_ENGINES is a comma list of chromium and webkit; unset
# means both. Same rules as tests/browser/_ui_engines.py::engines_from_env (a test pins the
# two parsers together): set-but-empty (`${VAR+x}`), an empty element or any name other than
# lowercase chromium or webkit exits 2. Sets engines_list (canonical order, no duplicates, as
# printed in the plan and PARALLEL_RESULT) and engines_webkit (0/1). --help has already
# exited above; every other mode validates here, before doing anything else. The variable
# itself is inherited unchanged by the lane children (pytest imports _ui_engines under it).
parse_engines() {
  engines_list="chromium,webkit"
  engines_webkit=1
  if [[ -z ${THE_ONE_TEST_ENGINES+x} ]]; then return 0; fi
  local raw="$THE_ONE_TEST_ENGINES" part want_chromium=0 want_webkit=0
  local -a parts=()
  if [[ -z "$raw" || "$raw" == ,* || "$raw" == *, || "$raw" == *,,* ]]; then
    echo "run-tests.sh: THE_ONE_TEST_ENGINES='$raw': expected a comma list of chromium and webkit (no empty element)" >&2
    exit 2
  fi
  IFS=, read -ra parts <<< "$raw"
  for part in "${parts[@]}"; do
    part="${part#"${part%%[![:space:]]*}"}"
    part="${part%"${part##*[![:space:]]}"}"
    case "$part" in
      chromium) want_chromium=1 ;;
      webkit) want_webkit=1 ;;
      *)
        echo "run-tests.sh: THE_ONE_TEST_ENGINES='$raw': expected a comma list of chromium and webkit, got '$part'" >&2
        exit 2 ;;
    esac
  done
  if [[ "${#parts[@]}" -eq 0 ]]; then
    echo "run-tests.sh: THE_ONE_TEST_ENGINES='$raw': expected a comma list of chromium and webkit" >&2
    exit 2
  fi
  engines_list=""
  if [[ "$want_chromium" -eq 1 ]]; then engines_list="chromium"; fi
  if [[ "$want_webkit" -eq 1 ]]; then engines_list="${engines_list:+$engines_list,}webkit"; fi
  engines_webkit="$want_webkit"
}
engines_list=""
engines_webkit=1
parse_engines

if [[ -n "$parallel" && -n "$lane" ]]; then
  echo "run-tests.sh: --parallel runs every lane; it cannot be combined with --lane" >&2
  usage >&2
  exit 2
fi
if [[ -n "$select_file" && -z "$parallel" ]]; then
  echo "run-tests.sh: --select needs --parallel N (and cannot be combined with --lane)" >&2
  usage >&2
  exit 2
fi
if [[ -n "$select_file" && ( ! -f "$select_file" || ! -r "$select_file" ) ]]; then
  echo "run-tests.sh: --select file '$select_file' is missing or unreadable" >&2
  exit 2
fi
if [[ -n "$select_file" ]]; then
  select_file="$(realpath -- "$select_file")"
fi
if [[ "$plan" -eq 1 && -z "$parallel" ]]; then
  echo "run-tests.sh: --plan needs --parallel N" >&2
  usage >&2
  exit 2
fi
# Effective TEST_TIMEOUT: an explicit caller value always wins; otherwise 1200s for
# a single run and 2400s for --parallel (the parent's cap bounds the whole run;
# children inherit the exported value).
if [[ -n "$parallel" ]]; then
  TEST_TIMEOUT="${TEST_TIMEOUT:-2400}"
else
  TEST_TIMEOUT="${TEST_TIMEOUT:-1200}"
fi
export TEST_TIMEOUT

if [[ "$list" -eq 1 && -z "$lane" ]]; then
  echo "run-tests.sh: --list needs --lane {$LANE_LIST}" >&2
  exit 2
fi

browser_dir="tests/browser"
shopt -s nullglob

# Expand basename glob patterns ($@) into existing file paths under browser_dir.
expand_lane() {
  local p f
  for p in "$@"; do
    for f in "$browser_dir/"$p; do
      [[ -e "$f" ]] && printf '%s\n' "$f"
    done
  done
}

# Area lane globs. Files are cleanly area-prefixed; patterns stay single-
# quoted so the '*' survives array storage and expands only in expand_lane.
chats_pat=('test_flow_chat*' 'test_flow_markdown_chat.py' 'test_flow_new_chat.py' \
           'test_flow_streaming.py' 'test_flow_context_overlay_thresholds.py' \
           'test_flow_usage_restore.py' 'test_chats_helper.py')
# Chats-transcript (M31 F6 L01, squawk 0259, split from `chats` when it sat at its budget): an explicit
# list of the transcript, composer and streaming files; `chats` is `chats_pat` MINUS this list, so a
# new test_flow_chat_* file lands in `chats` by default. The `chat` alias expands both lanes.
chats_transcript_pat=('test_flow_chat_composer.py' 'test_flow_chat_image_attach.py' \
                      'test_flow_chat_queued_render.py' 'test_flow_chat_visibility_distinction.py' \
                      'test_flow_chat_peer_attribution.py' 'test_flow_chat_thinking_disclosure.py' \
                      'test_flow_chat_time_zone.py' 'test_flow_chat_routine_marker.py' 'test_flow_markdown_chat.py' \
                      'test_flow_streaming.py' 'test_flow_context_overlay_thresholds.py' \
                      'test_flow_usage_restore.py' 'test_flow_chat_transcript_library.py' \
                      'test_flow_chat_drafts.py' 'test_flow_chat_charts.py' 'test_flow_chat_turn_work.py' 'test_flow_chat_turn_work_states.py' \
                      'test_flow_chat_tool_image.py')
# GleepGlorp lane (M36 F4 L1b): the drawer, fill and proposal-card flow tests, an explicit list.
# The two chat files (test_flow_chat_gleepglorp.py, test_flow_chat_proposals.py) match the chats
# globs and sat in `chats-transcript` until now; `chats` and `chats-transcript` no longer carry
# them. The `chat` alias still expands `chats_pat`, so it still runs them.
# M36 F5 L1b (DD13): split into three canonical lanes; `gleepglorp` stays an alias of their union.
# `gleepglorp-kinds` is globs, so each later kind's fill and follow files join without an edit
# here (`test_flow_gleepglorp_fill.py` and `test_flow_gleepglorp_kinds.py` match neither glob).
gleepglorp_chat_pat=('test_flow_gleepglorp_drawer_chat.py' 'test_flow_gleepglorp_drawer_shell.py' \
                     'test_flow_chat_gleepglorp.py' 'test_flow_chat_proposals.py')
gleepglorp_fill_pat=('test_flow_gleepglorp_fill.py' 'test_flow_gleepglorp_kinds.py')
gleepglorp_kinds_pat=('test_flow_gleepglorp_fill_*.py' 'test_flow_gleepglorp_follow_*.py')
gleepglorp_pat=("${gleepglorp_chat_pat[@]}" "${gleepglorp_fill_pat[@]}" "${gleepglorp_kinds_pat[@]}")
# Chats-widgets (M35 F2 L6): the widgets-in-chat flow tests, an explicit list kept out of `chats`
# and `chats-transcript` (which sat at 430 s of 540 s at Flight 1). `chats` is `chats_pat` MINUS
# this list and the transcript list.
chats_widgets_pat=('test_flow_chat_widgets.py' 'test_flow_chat_widgets_scroll.py' 'test_flow_chat_widgets_canvas.py' 'test_flow_chat_widgets_isolated.py')
# Chats-list (M38 F1 L3, DD11): the unread / viewing flow tests, a glob so each later file joins
# without an edit. It matches `chats_pat` (test_flow_chat*), so `chats` subtracts it; the `chat`
# alias still expands `chats_pat` and so runs it.
chats_list_pat=('test_flow_chats_list_*.py')
# Library-owned files (explicit): connectors, library focus, and the
# smaller MCP files. Each name also matches a studio glob, so it runs in this
# lane only (agents = studio minus library and mcp).
library_pat=('test_flow_studio_mcp_navigation.py' 'test_mcp_test_connection_button.py' \
             'test_studio_connector_editor.py' 'test_flow_studio_secrets.py' \
             'test_flow_studio_library_focus.py' 'test_flow_studio_library_list.py')
# Connectors lane (sortie 23 L3, DD20): the Library connector page's Paired people and Channels
# and the agent Tools tab's Connectors section, a glob so each later file joins without an edit.
# It matches no studio glob (`test_flow_connectors_*` is neither `test_flow_studio_*` nor
# `test_flow_agent_*`), so no lane is shrunk; `shared` excludes it below.
connectors_pat=('test_flow_connectors_*')
# Knowledge lane (M31 F3 L09, split from library when it ran 1.32x over budget): the
# knowledge-base inventory file alone, about 60% of the old library lane's time.
knowledge_pat=('test_flow_studio_knowledge_inventory.py')
# MCP lanes (M26 F1 L4, split from library for balance; M31 F6 L01, squawk 0271, the one editor
# file split by concern and the lane in two): `mcp` is create, fields, chip lists and key/value;
# `mcp-connection` is sign-in and lifecycle, connection status, the Server section, and the
# review-fix and controller tests. Both are explicit lists; the shared helpers are _mcp_editor.py.
mcp_pat=('test_flow_studio_mcp_editor_create.py' 'test_flow_studio_mcp_editor_fields.py' \
         'test_flow_studio_mcp_editor_kv_chips.py')
mcp_connection_pat=('test_flow_studio_mcp_editor_signin_lifecycle.py' \
                    'test_flow_studio_mcp_editor_status.py' \
                    'test_flow_studio_mcp_editor_server_info.py' \
                    'test_flow_studio_mcp_editor_controller.py')
# Today's studio globs; `agents` is these minus the library and mcp lists. The
# agents list/detail files (M25 F3 L3) are `test_flow_agents_*` and
# `test_agents_*` (`test_flow_agent_*` does not match a plural "agents").
studio_pat=('test_flow_studio_*' 'test_studio_*' 'test_mcp_*' 'test_flow_agent_*' \
            'test_flow_agents_*' 'test_agents_*')
# Agent-tabs (M31 F2 L11, squawk 0217, split from `agents` when it ran 1.3x over
# budget): the self-configuration, Rules and notes, and Tools-override files, and the Tools
# tab's Secrets section and drawer group (sortie 10), and the editor following an approved
# GleepGlorp change (M36 F2 L7).
agent_tabs_pat=('test_studio_self_configuration_*' 'test_flow_agent_rules*' \
                'test_flow_agent_notes*' 'test_flow_studio_tools_*' \
                'test_flow_studio_tool_override*' 'test_flow_studio_time_tool.py' \
                'test_flow_agent_secrets.py' 'test_flow_agent_editor_follows_approval.py')
# Agent-routines (M33 F2 L5): the Routines tab and the Self-configuration Routines item. Split
# from `agent-tabs` with a 240 s budget set from the Batch B quiet-host gate. Its glob
# also matches the Flight 1 Routines tab files, which therefore leave `agent-tabs`.
agent_routines_pat=('test_flow_agent_routines*')
# Routing (M26 F1 L4): the router, leave guard and client store files.
routing_pat=('test_router_*' 'test_nav_guard*' 'test_store*')
# Settings: the admin pages, plus the Settings item pages' list/detail file
# (M25 F3 L5b). `settings` is these globs MINUS the Built-in tools list below.
settings_all_pat=('test_flow_admin_*' 'test_flow_settings_*')
# Settings-tools (M31 F4 L11, split from `settings` when it ran 1.3x over budget): the
# Built-in tools grid, editor and shared tool-config field files, and the Settings item
# pages' list/detail, focus and visible-fix files (all of which drive the tools page).
settings_tools_pat=('test_flow_admin_tools_*' 'test_flow_admin_tool_config_fields.py' \
                    'test_flow_settings_items.py' 'test_flow_settings_focus_after.py' \
                    'test_flow_settings_visible_fixes.py')
# Providers (sortie 02): the provider editor and the Library provider group.
providers_pat=('test_flow_provider_*')
# Contracts (M25 F4 L1, squawk 0117; split in M31 F3 L01): the `App.ui` control-library
# contract files. Overlay is an explicit list; controls is `test_ui_*` minus it. No other
# lane's glob matches `test_ui_*`. `contracts` stays an alias for their union.
contracts_overlay_pat=('test_ui_modal*' 'test_ui_menu*' 'test_ui_rail*' 'test_ui_list_pane_chats*' \
  'test_ui_search_list*' 'test_ui_drawer*' 'test_ui_nav_groups*' 'test_ui_confirm*' \
  'test_ui_focus_after*' 'test_ui_dialog_rule*' 'test_ui_dialog_scroll*')
# Contracts-chat (M31 F6 L04, flight DD15): the chat-control contract files, plus the chart
# contract (M35 F1 L1), the visual notice contract (M35 F2 L2) and the turn work group (sortie 16).
contracts_chat_pat=('test_ui_composer*' 'test_ui_message*' 'test_ui_thinking*' \
  'test_ui_telemetry*' 'test_ui_notice*' 'test_ui_chart*' 'test_ui_visual_notice*' 'test_ui_turn_work*' 'test_ui_change_table*' \
  'test_ui_tool_image*' 'test_ui_image_viewer*')
# Contracts-widget (M35 F2 L3): the widget frame and card contract files, split out of
# contracts-chat because the frame's escape battery, focus, link and pause tests are slow.
# Contracts-widget-lifecycle (M35 F2 L5): the lifecycle manager and hang guard contract files.
contracts_widget_pat=('test_ui_widget_frame*' 'test_ui_widget_card*')
contracts_widget_lifecycle_pat=('test_ui_widget_lifecycle*' 'test_ui_widget_hang*')
contracts_all_pat=('test_ui_*')
# Layout (sortie 21 L1): the narrow-window layout tests, a glob so each later leg's file joins
# without an edit here. Core assertions run in Chromium and WebKit: every --parallel run that
# includes WebKit (THE_ONE_TEST_ENGINES, M39 F4) starts it (and the contracts lanes) with
# THE_ONE_REQUIRE_WEBKIT=1 unless the caller already set it (M39 F1 L3, DD8); a single
# `--lane` run still leaves it to the caller.
layout_pat=('test_flow_narrow_*')

# Files matching the studio globs minus the library, knowledge, mcp, mcp-connection,
# agent-tabs and agent-routines lists, sorted.
agents_files() {
  comm -23 <(expand_lane "${studio_pat[@]}" | sort -u) \
           <(expand_lane "${library_pat[@]}" "${knowledge_pat[@]}" "${mcp_pat[@]}" "${mcp_connection_pat[@]}" "${agent_tabs_pat[@]}" "${agent_routines_pat[@]}" | sort -u)
}

# Files matching the chats globs minus the chats-transcript list, sorted.
chats_files() {
  comm -23 <(expand_lane "${chats_pat[@]}" | sort -u) \
           <(expand_lane "${chats_transcript_pat[@]}" "${chats_widgets_pat[@]}" "${chats_list_pat[@]}" "${gleepglorp_pat[@]}" | sort -u)
}

# Files matching the settings globs minus the settings-tools list, sorted.
settings_files() {
  comm -23 <(expand_lane "${settings_all_pat[@]}" | sort -u) \
           <(expand_lane "${settings_tools_pat[@]}" | sort -u)
}

# Files matching test_ui_* minus the overlay and chat lists, sorted.
contracts_controls_files() {
  comm -23 <(expand_lane "${contracts_all_pat[@]}" | sort -u) \
           <(expand_lane "${contracts_overlay_pat[@]}" "${contracts_chat_pat[@]}" "${contracts_widget_pat[@]}" "${contracts_widget_lifecycle_pat[@]}" | sort -u)
}

# Resolve lane $1 into the global array lane_files. Returns 1 for an unknown lane.
resolve_lane() {
  lane_files=()
  case "$1" in
    chats)         mapfile -t lane_files < <(chats_files) ;;
    chats-transcript) mapfile -t lane_files < <(expand_lane "${chats_transcript_pat[@]}" | sort -u) ;;
    chats-widgets) mapfile -t lane_files < <(expand_lane "${chats_widgets_pat[@]}" | sort -u) ;;
    chats-list)    mapfile -t lane_files < <(expand_lane "${chats_list_pat[@]}" | sort -u) ;;
    gleepglorp-chat) mapfile -t lane_files < <(expand_lane "${gleepglorp_chat_pat[@]}" | sort -u) ;;
    gleepglorp-fill) mapfile -t lane_files < <(expand_lane "${gleepglorp_fill_pat[@]}" | sort -u) ;;
    gleepglorp-kinds) mapfile -t lane_files < <(expand_lane "${gleepglorp_kinds_pat[@]}" | sort -u) ;;
    gleepglorp)    mapfile -t lane_files < <(expand_lane "${gleepglorp_pat[@]}" | sort -u) ;;
    chat)          mapfile -t lane_files < <(expand_lane "${chats_pat[@]}" | sort -u) ;;
    agents)        mapfile -t lane_files < <(agents_files) ;;
    agent-tabs)    mapfile -t lane_files < <(expand_lane "${agent_tabs_pat[@]}" | sort -u) ;;
    agent-routines) mapfile -t lane_files < <(expand_lane "${agent_routines_pat[@]}" | sort -u) ;;
    library)       mapfile -t lane_files < <(expand_lane "${library_pat[@]}" | sort -u) ;;
    connectors)    mapfile -t lane_files < <(expand_lane "${connectors_pat[@]}" | sort -u) ;;
    knowledge)     mapfile -t lane_files < <(expand_lane "${knowledge_pat[@]}" | sort -u) ;;
    mcp)           mapfile -t lane_files < <(expand_lane "${mcp_pat[@]}" | sort -u) ;;
    mcp-connection) mapfile -t lane_files < <(expand_lane "${mcp_connection_pat[@]}" | sort -u) ;;
    routing)       mapfile -t lane_files < <(expand_lane "${routing_pat[@]}" | sort -u) ;;
    settings)      mapfile -t lane_files < <(settings_files) ;;
    settings-tools) mapfile -t lane_files < <(expand_lane "${settings_tools_pat[@]}" | sort -u) ;;
    providers)     mapfile -t lane_files < <(expand_lane "${providers_pat[@]}" | sort -u) ;;
    system)        mapfile -t lane_files < <(expand_lane "${settings_all_pat[@]}" "${providers_pat[@]}" | sort -u) ;;
    studio)        mapfile -t lane_files < <(expand_lane "${studio_pat[@]}" | sort -u) ;;
    contracts-overlay)  mapfile -t lane_files < <(expand_lane "${contracts_overlay_pat[@]}" | sort -u) ;;
    contracts-chat) mapfile -t lane_files < <(expand_lane "${contracts_chat_pat[@]}" | sort -u) ;;
    contracts-widget) mapfile -t lane_files < <(expand_lane "${contracts_widget_pat[@]}" | sort -u) ;;
    contracts-widget-lifecycle) mapfile -t lane_files < <(expand_lane "${contracts_widget_lifecycle_pat[@]}" | sort -u) ;;
    contracts-controls) mapfile -t lane_files < <(contracts_controls_files) ;;
    layout)        mapfile -t lane_files < <(expand_lane "${layout_pat[@]}" | sort -u) ;;
    contracts)     mapfile -t lane_files < <(expand_lane "${contracts_all_pat[@]}" | sort -u) ;;
    shared)
      # Complement: all browser test files, minus the named lanes (agents +
      # library + mcp = studio_pat) and the pixel-only snapshot file (which
      # carries no @pytest.mark.browser tests).
      local _assigned _all f
      mapfile -t _assigned < <(
        expand_lane "${chats_pat[@]}" "${gleepglorp_pat[@]}" "${studio_pat[@]}" "${routing_pat[@]}" \
                    "${settings_all_pat[@]}" "${providers_pat[@]}" "${contracts_all_pat[@]}" \
                    "${layout_pat[@]}" "${connectors_pat[@]}" 'test_visual_snapshots.py' | sort -u)
      mapfile -t _all < <(for f in "$browser_dir/"test_*.py; do printf '%s\n' "$f"; done | sort -u)
      mapfile -t lane_files < <(comm -23 \
        <(printf '%s\n' "${_all[@]}") <(printf '%s\n' "${_assigned[@]}"))
      ;;
    *) return 1 ;;
  esac
}

# Canonical lanes ordered by budget, longest first (ties keep canonical order).
schedule_lanes() {
  local i=0 l
  for l in "${CANON_LANES[@]}"; do
    printf '%s %s %s\n' "${BUDGET[$l]}" "$i" "$l"
    i=$((i + 1))
  done | sort -k1,1nr -k2,2n | awk '{print $3}'
}

# Lanes that need WebKit (DD8): the contracts lanes and layout run both engines.
webkit_lane() {
  case "$1" in contracts-*|layout) return 0 ;; *) return 1 ;; esac
}

# --- Failure history recording (M40 F1 L2) ---
# A top-level --parallel or --lane run appends its failures and a run summary to the local
# failure store (python -m scripts.test_history; <git common dir>/the-one-test-history/).
# Off with THE_ONE_TEST_HISTORY=0, and always off for the test-map recorders
# (THE_ONE_TEST_MAP_RAW set). THE_ONE_TEST_HISTORY_DIR redirects the store. The recorder never
# changes this script's exit code: every hook is guarded and runs from the repo root under a
# time limit with all output on stderr. These helpers sit outside the lane-definition region
# that scripts/test_map/shell_lanes.py scans.
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
history_on() {
  if [[ "${THE_ONE_TEST_HISTORY:-1}" == "0" ]]; then return 1; fi
  if [[ -n "${THE_ONE_TEST_MAP_RAW:-}" ]]; then return 1; fi
  return 0
}
# history_py <args...>: run the recorder from the repo root; never fails, never writes stdout.
history_py() {
  # The recorder runs from the repo root, so a relative PYTHON with a slash is made absolute
  # against the caller's cwd first (callers do the same for the paths they pass).
  local hist_python="${PYTHON:-python3}"
  if [[ "$hist_python" == */* && "$hist_python" != /* ]]; then hist_python="$PWD/$hist_python"; fi
  ( cd "$repo_root" && timeout -k 5 60 "$hist_python" -m scripts.test_history "$@" ) >&2 || true
}

# --- doodlebug results records (flight DD9) ---
# Every top-level run (plain pytest, one --lane, or --parallel) captures the tested state with
# `dbug begin` before pytest and writes a results record with `dbug record --state` after it, into
# <repo>/.doodlebug/results/ (commit it with your work). Off with DOODLEBUG_RECORD=0 (and for the
# test-map recorders, THE_ONE_TEST_MAP_RAW); independent of THE_ONE_TEST_HISTORY. DBUG names the
# executable (tests), DOODLEBUG_TIMEOUT bounds each call (default 30 s), DOODLEBUG_RUN_LABEL says
# who ran it. Like the history hook it never changes the exit code or stdout (all dbug output goes
# to stderr). A hung dbug costs at most twice the timeout (begin, record). These helpers sit
# outside the lane-definition region that scripts/test_map/shell_lanes.py scans.
dbug_tmp=""          # this run's scratch directory (state file, and the junit path if we add one)
dbug_active=0        # 1 once a begin is due/done for this run
dbug_ok_val=""       # memoized dbug_ok: "", 1 or 0
run_junit=""         # the single --junitxml path of a plain or lane run (absolute)
run_junit_done=0
dbug_on() {
  if [[ "${DOODLEBUG_RECORD:-1}" == "0" ]]; then return 1; fi
  if [[ -n "${THE_ONE_TEST_MAP_RAW:-}" ]]; then return 1; fi
  return 0
}
# dbug_ok: dbug is on PATH and is 0.2.0 or later. Lazy and memoized; --version is bounded.
dbug_ok() {
  if [[ -n "$dbug_ok_val" ]]; then [[ "$dbug_ok_val" == "1" ]]; return; fi
  dbug_ok_val=0
  local exe="${DBUG:-dbug}" out ver
  if command -v "$exe" >/dev/null 2>&1; then
    if out="$(timeout -k 2 10 "$exe" --version 2>/dev/null)"; then
      ver="${out#doodlebug }"
      ver="${ver%%[[:space:]]*}"
      if [[ "$ver" =~ ^[0-9]+(\.[0-9]+)*$ ]] \
        && [[ "$(printf '%s\n%s\n' 0.2.0 "$ver" | sort -V | head -n 1)" == "0.2.0" ]]; then
        dbug_ok_val=1
      fi
    fi
  fi
  [[ "$dbug_ok_val" == "1" ]]
}
# dbug_run <args...>: run dbug from the repo root; never fails, never writes stdout.
dbug_run() {
  local limit="${DOODLEBUG_TIMEOUT:-30}"
  if [[ ! "$limit" =~ ^[1-9][0-9]*$ ]]; then limit=30; fi
  ( cd "$repo_root" && timeout -k 5 "$limit" "${DBUG:-dbug}" "$@" ) >&2 || true
}
dbug_cleanup_tmp() {
  if [[ -n "$dbug_tmp" ]]; then rm -rf "${dbug_tmp:?}" || true; fi
  dbug_tmp=""
}
# dbug_skip_args: the pytest args ask for no run (collection, help, a listing, no junit plugin).
dbug_skip_args() {
  local a
  for a in "${pytest_args[@]}"; do
    case "$a" in
      --co|--collect-only|--version|-h|--help|--markers|--fixtures|--fixtures-per-test) return 0 ;;
      --setup-plan|--trace-config|no:junitxml|-pno:junitxml) return 0 ;;
    esac
  done
  return 1
}
# dbug_args_whole: the pytest args leave every listed file whole (no deselection, no early stop).
dbug_args_whole() {
  local a
  # PYTEST_ADDOPTS can carry any of the options below unseen. (The ini addopts holds only the
  # default -m, which a lane's own -m browser overrides, and --import-mode: nothing deselects.)
  if [[ -n "${PYTEST_ADDOPTS:-}" ]]; then return 1; fi
  for a in "${pytest_args[@]}"; do
    case "$a" in
      -k*|-m*|--deselect*|--lf*|--last-failed*|--ff*|--failed-first*|--sw*|--stepwise*) return 1 ;;
      --maxfail*|--exitfirst) return 1 ;;
      --*) ;;
      *::*) return 1 ;;
      -*x*) return 1 ;;  # a short-flag cluster holding x (-x, -vx)
    esac
  done
  [[ -z "${THE_ONE_FLOOR_CASES:-}" ]]
}
# ensure_junit <default-path>: the one --junitxml of a single run, shared by the history and the
# doodlebug hook. A caller's own path (any --junitxml/--junit-xml form, the last wins) is used
# and made absolute; otherwise <default-path> is added to pytest_args. The first caller decides.
ensure_junit() {
  if [[ "$run_junit_done" -eq 1 ]]; then return 0; fi
  run_junit_done=1
  run_junit=""
  local hi
  for ((hi = 0; hi < ${#pytest_args[@]}; hi++)); do
    case "${pytest_args[$hi]}" in
      --junitxml=*|--junit-xml=*) run_junit="${pytest_args[$hi]#*=}" ;;
      --junitxml|--junit-xml) run_junit="${pytest_args[$((hi + 1))]:-}" ;;
    esac
  done
  if [[ -z "$run_junit" ]]; then
    run_junit="$1"
    pytest_args+=("--junitxml=$run_junit")
  elif [[ "$run_junit" != /* ]]; then
    run_junit="$PWD/$run_junit"  # dbug runs from the repo root
  fi
}
# dbug_prepare: a top-level run decides whether it records and makes its scratch directory. The
# directory is outside the repository; the EXIT traps remove it.
dbug_prepare() {
  dbug_active=0
  if [[ -n "${RUN_TESTS_PARENT_PID:-}" ]]; then return 0; fi
  dbug_on || return 0
  if dbug_skip_args; then return 0; fi
  dbug_ok || return 0
  dbug_tmp="$(mktemp -d)" || dbug_tmp=""
  if [[ -z "$dbug_tmp" ]]; then return 0; fi
  dbug_active=1
}
# dbug_begin <junit...>: capture the tested state (the junit files are kept out of it).
dbug_begin() {
  if [[ "$dbug_active" -ne 1 ]]; then return 0; fi
  local jargs=() j
  for j in "$@"; do jargs+=(--junit "$j"); done
  dbug_run begin --out-state "$dbug_tmp/state.json" --repo "$repo_root" "${jargs[@]}"
}
# dbug_record <complete 0|1> <engines|-> <junit...>: record the run. A missing or empty junit is
# not listed (and a run missing one is never complete); with none left nothing is recorded.
dbug_record() {
  if [[ "$dbug_active" -ne 1 ]]; then return 0; fi
  local complete="$1" engines="$2" f listed=() skipped=0
  shift 2
  trap '' TERM INT USR1
  for f in "$@"; do
    if [[ -s "$f" ]]; then listed+=("$f"); else skipped=$((skipped + 1)); fi
  done
  if [[ ${#listed[@]} -eq 0 ]]; then
    echo "run-tests.sh: doodlebug: no junit file was written; nothing recorded" >&2
    return 0
  fi
  if [[ "$skipped" -gt 0 ]]; then
    complete=0
    echo "run-tests.sh: doodlebug: $skipped lane(s) left no junit file; not listed, run not complete" >&2
  fi
  local args=(record "${listed[@]}" --label "${DOODLEBUG_RUN_LABEL:-runner}" --repo "$repo_root")
  if [[ "$engines" != "-" ]]; then args+=("--selection=--engines=$engines"); fi
  # A gate says so (THE_ONE_GATE_KIND set by standard_gate.sh and the gate-release recipe); the
  # cap and the query come from the capped file's header. doodlebug clips a value at 200 chars.
  if [[ -n "${THE_ONE_GATE_KIND:-}" ]]; then
    args+=("--selection=gate=$THE_ONE_GATE_KIND")
    if [[ -n "$cap_value" ]]; then args+=("--selection=cap=$cap_value"); fi
    if [[ -n "$cap_query" ]]; then args+=("--selection=query=${cap_query:0:200}"); fi
  fi
  if [[ -s "$dbug_tmp/state.json" ]]; then args+=(--state "$dbug_tmp/state.json"); fi
  if [[ "$complete" -eq 1 ]]; then args+=(--complete); fi
  dbug_run "${args[@]}"
}
# dbug_log_whole <log>: the log's last pytest summary line exists and deselected nothing.
dbug_log_whole() {
  local last
  if [[ ! -r "$1" ]]; then return 1; fi
  last="$(grep -E ' in [0-9]+(\.[0-9]+)?s' "$1" | tail -n 1)" || last=""
  [[ -n "$last" && "$last" != *deselected* ]]
}

# Selection file (M39 F1 L2 format): one entry per line, a test file path, a node id
# (path::name) or a single `FULL <reason>` line; `#` comments and blank lines are ignored.
# Fills sel_full (0/1), sel_files (assoc: path -> 1) and sel_nodes (array).
sel_full=0
declare -A sel_files=()
sel_nodes=()
parse_selection() {
  local line
  sel_full=0
  sel_files=()
  sel_nodes=()
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    [[ -z "$line" || "$line" == \#* ]] && continue
    if [[ "$line" == FULL || "$line" == "FULL "* ]]; then
      sel_full=1
    elif [[ "$line" == *::* ]]; then
      sel_nodes+=("$line")
    else
      sel_files["$line"]=1
    fi
  done < "$1"
}

# Capped selection file (M40 F3 DD11): the first non-blank line is `# capped`, then `# engines:`
# (a comma list), `# query:`, optionally `# floor-cases`, and `# child 1..3` groups of item ids,
# one per line, verbatim. Any other `#` line is a comment. Fills cap_engines, cap_floor and the
# arrays cap_items_1..3 (never a joined string: an id may hold a space). Exit 2 on a malformed
# file: no `# engines:` line, a child other than 1-3, an id before its child line, a FULL line.
is_capped_file() {
  local line
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" ]] && continue
    [[ "$line" == "# capped"* ]] && return 0
    return 1
  done < "$1"
  return 1
}
cap_engines=""
cap_value=""   # the file's `# cap:` number (empty: none), recorded with a gate
cap_query=""   # the file's `# query:` text (empty: none), recorded with a gate
cap_floor=0
cap_items_1=()
cap_items_2=()
cap_items_3=()
parse_capped() {
  local line cur=0
  cap_engines=""; cap_value=""; cap_query=""
  cap_floor=0; cap_items_1=(); cap_items_2=(); cap_items_3=()
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    [[ -z "$line" ]] && continue
    if [[ "$line" == \#* ]]; then
      case "$line" in
        "# engines:"*) cap_engines="${line#"# engines:"}"
          cap_engines="${cap_engines#"${cap_engines%%[![:space:]]*}"}" ;;
        "# cap:"*) cap_value="${line#"# cap:"}"
          cap_value="${cap_value#"${cap_value%%[![:space:]]*}"}" ;;
        "# query:"*) cap_query="${line#"# query:"}"
          cap_query="${cap_query#"${cap_query%%[![:space:]]*}"}" ;;
        "# floor-cases") cap_floor=1 ;;
        "# child "*)
          cur="${line#"# child "}"
          if [[ ! "$cur" =~ ^[1-3]$ ]]; then
            echo "run-tests.sh: capped file '$1': '$line' (only child 1, 2 and 3 exist)" >&2
            exit 2
          fi ;;
      esac
      continue
    fi
    if [[ "$line" == FULL || "$line" == "FULL "* ]]; then
      echo "run-tests.sh: capped file '$1' holds a FULL line (a capped file never does)" >&2
      exit 2
    fi
    if [[ "$cur" -eq 0 ]]; then
      echo "run-tests.sh: capped file '$1': item '$line' comes before any '# child N' line" >&2
      exit 2
    fi
    local -n bucket="cap_items_$cur"
    bucket+=("$line")
    unset -n bucket
  done < "$1"
  if [[ -z "$cap_engines" ]]; then
    echo "run-tests.sh: capped file '$1' has no '# engines:' line" >&2
    exit 2
  fi
}

# Restrict the global lane_files to the selection's whole-file entries.
intersect_selection() {
  local kept=() f
  for f in "${lane_files[@]}"; do
    if [[ -n "${sel_files[$f]:-}" ]]; then kept+=("$f"); fi
  done
  lane_files=("${kept[@]}")
}

# ---------------------------------------------------------------------------
# Parallel mode
# ---------------------------------------------------------------------------
if [[ -n "$parallel" ]]; then
  mapfile -t sched < <(schedule_lanes)

  # Selection mode (M39 F1 L3, DD3/DD5): keep the lanes holding a selected file, restricted to
  # those files, plus one selected-smoke child for the node ids. A FULL selection falls through
  # to the normal full run.
  sel_active=0
  declare -A sel_count=()
  smoke_webkit=0
  capped=0
  if [[ -n "$select_file" ]] && is_capped_file "$select_file"; then
    # Capped mode (M40 F3 DD11): the file's items run as up to three capped-N children. Its
    # `# engines:` header is authoritative for what the ids were picked under, so it replaces
    # the caller's engines (same rules, exit 2 on a bad value) before the plan and the record.
    capped=1
    parse_capped "$select_file"
    caller_engines_set=0
    if [[ -n ${THE_ONE_TEST_ENGINES+x} ]]; then caller_engines_set=1; fi
    caller_engines="${THE_ONE_TEST_ENGINES-}"
    THE_ONE_TEST_ENGINES="$cap_engines"
    parse_engines
    if [[ "$caller_engines_set" -eq 1 ]]; then
      THE_ONE_TEST_ENGINES="$caller_engines"
      if [[ "$caller_engines" != "$engines_list" ]]; then
        echo "run-tests.sh: warning: THE_ONE_TEST_ENGINES='$caller_engines' differs from the capped file's engines ($engines_list); the file wins" >&2
      fi
    else
      unset THE_ONE_TEST_ENGINES
    fi
    sched=()
    for n in 1 2 3; do
      declare -n group="cap_items_$n"
      if [[ ${#group[@]} -gt 0 ]]; then sched+=("capped-$n"); fi
      unset -n group
    done
    if [[ ${#sched[@]} -eq 0 ]]; then
      echo "run-tests.sh: no browser tests selected"
      exit 0
    fi
  elif [[ -n "$select_file" ]]; then
    parse_selection "$select_file"
    if [[ "$sel_full" -eq 1 ]]; then
      echo "run-tests.sh: selection is FULL ($(grep -m1 -E '^FULL( |$)' "$select_file")): running every lane"
    else
      sel_active=1
      declare -A owner=()
      declare -A claimed=()
      kept_sched=()
      for l in "${sched[@]}"; do
        resolve_lane "$l" || true
        for f in "${lane_files[@]}"; do owner["$f"]="$l"; done
        intersect_selection
        sel_count[$l]="${#lane_files[@]}"
        for f in "${lane_files[@]}"; do claimed["$f"]=1; done
        if [[ "${#lane_files[@]}" -gt 0 ]]; then kept_sched+=("$l"); fi
      done
      for f in "${!sel_files[@]}"; do
        if [[ -z "${claimed[$f]:-}" ]]; then
          echo "run-tests.sh: warning: selected file '$f' is in no canonical lane; ignored" >&2
        fi
      done
      kept_nodes=()
      for nid in "${sel_nodes[@]}"; do
        nf="${nid%%::*}"
        if [[ -z "${owner[$nf]:-}" ]]; then
          echo "run-tests.sh: warning: selected node '$nid' is in no canonical lane; ignored" >&2
          continue
        fi
        kept_nodes+=("$nid")
        if webkit_lane "${owner[$nf]}" && [[ "$engines_webkit" -eq 1 ]]; then smoke_webkit=1; fi
      done
      sel_nodes=("${kept_nodes[@]}")
      sched=("${kept_sched[@]}")
      if [[ ${#sel_nodes[@]} -gt 0 ]]; then sched+=(selected-smoke); fi
      if [[ ${#sched[@]} -eq 0 ]]; then
        echo "run-tests.sh: no browser tests selected"
        exit 0
      fi
    fi
  fi

  if [[ "$plan" -eq 1 ]]; then
    if [[ "$capped" -eq 1 ]]; then
      echo "run-tests.sh: parallel plan (capped) — up to $parallel child(ren) at a time"
      echo "  effective TEST_TIMEOUT=${TEST_TIMEOUT}s"
      echo "  engines: ${engines_list}"
      n=1
      for l in "${sched[@]}"; do
        declare -n group="cap_items_${l#capped-}"
        wk=""
        if [[ "$engines_webkit" -eq 1 ]]; then wk=" webkit=required"; fi
        printf '  %d. %-10s items=%d%s\n' "$n" "$l" "${#group[@]}" "$wk"
        unset -n group
        n=$((n + 1))
      done
      exit 0
    fi
    if [[ "$sel_active" -eq 1 ]]; then
      echo "run-tests.sh: parallel plan (selection) — up to $parallel lane(s) at a time, longest budget first, selected-smoke last"
    else
      echo "run-tests.sh: parallel plan — up to $parallel lane(s) at a time, longest budget first"
    fi
    echo "  effective TEST_TIMEOUT=${TEST_TIMEOUT}s"
    echo "  engines: ${engines_list}"
    n=1
    for l in "${sched[@]}"; do
      wk=""
      if [[ "$l" == selected-smoke ]]; then
        if [[ "$smoke_webkit" -eq 1 ]]; then wk=" webkit=required"; fi
        printf '  %d. %-10s nodes=%d%s\n' "$n" "$l" "${#sel_nodes[@]}" "$wk"
      else
        if webkit_lane "$l" && [[ "$engines_webkit" -eq 1 ]]; then wk=" webkit=required"; fi
        if [[ "$sel_active" -eq 1 ]]; then
          printf '  %d. %-10s budget=%ss files=%d%s\n' "$n" "$l" "${BUDGET[$l]}" "${sel_count[$l]}" "$wk"
        else
          resolve_lane "$l" || true
          printf '  %d. %-10s budget=%ss files=%d%s\n' "$n" "$l" "${BUDGET[$l]}" "${#lane_files[@]}" "$wk"
        fi
      fi
      n=$((n + 1))
    done
    exit 0
  fi

  # The parent's TEST_TIMEOUT (set above) bounds the whole run; children inherit
  # the same exported value, so the parent's watchdog is the binding cap.

  lane_dir="${TEST_LANE_DIR:-}"
  if [[ -z "$lane_dir" ]]; then
    lane_dir="$(mktemp -d)"
  else
    mkdir -p "$lane_dir"
  fi
  # Absolute, so the recorder (which runs from the repo root) resolves it as the caller meant.
  if [[ "$lane_dir" != /* ]]; then lane_dir="$PWD/$lane_dir"; fi

  # History (M40 F1 DD5): the fingerprint and run.json, before the first child. A reused
  # TEST_LANE_DIR must not leave an old pair for the recorder.
  history_run=0
  if history_on; then
    rm -f "${lane_dir:?}/fingerprint.json" "${lane_dir:?}/run.json" || true
    hist_mode=full
    hist_capped=()
    if [[ "$sel_active" -eq 1 ]]; then hist_mode=select; fi
    # A capped run hands the file's path (never its text) to the recorder, which reads the query
    # and the items from it.
    if [[ "$capped" -eq 1 ]]; then hist_mode=capped; hist_capped=(--capped "$select_file"); fi
    hist_lanes="$(IFS=,; echo "${sched[*]}")" || hist_lanes=""
    history_py fingerprint --out "$lane_dir/fingerprint.json" --run-out "$lane_dir/run.json" \
      --mode "$hist_mode" --engines "$engines_list" --lanes "$hist_lanes" "${hist_capped[@]}"
    if [[ -s "$lane_dir/run.json" && -s "$lane_dir/fingerprint.json" ]]; then history_run=1; fi
  fi

  declare -A running=()     # pid -> lane
  declare -A lane_rc=()
  declare -A lane_start=()
  declare -A lane_wall=()
  queue=("${sched[@]}")
  par_watchdog=""
  summary_done=0

  alive() {
    local s
    s="$(ps -o stat= -p "$1" 2>/dev/null)" || return 1
    [[ -n "$s" && "$s" != Z* ]]
  }

  parallel_cleanup() {
    local code=$?
    trap '' INT TERM USR1
    local p f pg i any l joined
    for p in "${!running[@]}"; do kill -TERM "$p" 2>/dev/null || true; done
    for i in $(seq 50); do
      any=0
      for p in "${!running[@]}"; do
        if alive "$p"; then any=1; fi
      done
      if [[ "$any" -eq 0 ]]; then break; fi
      sleep 0.1
    done
    for p in "${!running[@]}"; do kill -KILL -- "-$p" 2>/dev/null || true; done
    for f in "${lane_dir:?}"/*.pgids; do
      [[ -e "$f" ]] || continue
      while read -r _ pg; do
        if [[ -n "$pg" ]]; then kill -KILL -- "-$pg" 2>/dev/null || true; fi
      done < "$f"
    done
    if [[ -n "$par_watchdog" ]]; then
      kill -KILL -- "-$par_watchdog" 2>/dev/null || true
    fi
    if [[ "$summary_done" -eq 0 ]]; then
      local unfinished=()
      for l in "${running[@]}" "${queue[@]}"; do unfinished+=("$l"); done
      joined="-"
      if [[ ${#unfinished[@]} -gt 0 ]]; then
        joined="$(IFS=,; echo "${unfinished[*]}")"
      fi
      echo "run-tests.sh: parallel run aborted (exit $code) after ${SECONDS}s; logs in $lane_dir"
      echo "PARALLEL_RESULT rc=$code total=${SECONDS}s lanes=${#sched[@]} engines=$engines_list failed=$joined"
    fi
    dbug_cleanup_tmp
    exit "$code"
  }
  trap parallel_cleanup EXIT
  trap 'exit 143' TERM
  trap 'exit 130' INT
  trap 'exit 137' USR1

  echo "run-tests.sh: parallel $parallel — ${#sched[@]} lanes; engines: $engines_list; logs in $lane_dir"

  # doodlebug records (DD9): the tested state, before the first child (after the exits above and
  # the cleanup trap, so an aborted run leaves no scratch directory and records nothing).
  dbug_prepare
  dbug_junits=()
  for l in "${sched[@]}"; do dbug_junits+=("$lane_dir/$l.xml"); done
  dbug_begin "${dbug_junits[@]}"

  # Parent watchdog: own session, `sleep 1` loop. Exits when the parent is gone
  # (so a SIGKILLed parent leaves no orphaned sleep); at TEST_TIMEOUT sends USR1
  # to the parent and SIGKILLs it only if it is still alive 15 s later.
  setsid bash -c '
    parent=$1; limit=$2; el=0
    while kill -0 "$parent" 2>/dev/null; do
      sleep 1; el=$((el + 1))
      if (( el >= limit )); then
        kill -USR1 "$parent" 2>/dev/null || true
        for _ in $(seq 15); do
          sleep 1
          kill -0 "$parent" 2>/dev/null || exit 0
        done
        kill -KILL "$parent" 2>/dev/null || true
        exit 0
      fi
    done
  ' _ "$$" "$TEST_TIMEOUT" &
  par_watchdog=$!

  use_wait_p=0
  if (( BASH_VERSINFO[0] > 5 || (BASH_VERSINFO[0] == 5 && BASH_VERSINFO[1] >= 1) )); then
    use_wait_p=1
  fi

  launch_lane() {
    local l="${1:?}" pid
    # Clear stale per-lane files so a reused TEST_LANE_DIR cannot satisfy the
    # missing-junit rule with an old file.
    rm -f "${lane_dir:?}/${l}.xml" "${lane_dir:?}/${l}.log" \
          "${lane_dir:?}/${l}.pgids" "${lane_dir:?}/${l}.pgids.parent-died"
    # Child environment (env keeps the pid: it execs setsid). A lane child gets the selection
    # file through RUN_TESTS_SELECT_FILE (its argv stays `--lane <lane> ...`); the contracts
    # lanes and layout get THE_ONE_REQUIRE_WEBKIT=1 unless the caller already set it (DD8),
    # and only when WebKit is among the engines (M39 F4 DD1).
    local envs=(RUN_TESTS_PARENT_PID="$$" RUN_TESTS_PGID_FILE="$lane_dir/$l.pgids")
    local cmd=() want_webkit=0
    if [[ "$l" == capped-* ]]; then
      # A capped child (DD11): explicit item ids (a bash array, so an id with a space stays one
      # argument), the file's engines set explicitly (the header is authoritative), the case
      # filter when the file is the floor fallback's.
      local -n group="cap_items_${l#capped-}"
      cmd=(-m browser "${group[@]}" -p no:cacheprovider "${pytest_args[@]}")
      envs=(-u RUN_TESTS_SELECT_FILE "${envs[@]}" THE_ONE_TEST_ENGINES="$cap_engines")
      if [[ "$engines_webkit" -eq 1 ]]; then want_webkit=1; fi
      if [[ "$cap_floor" -eq 1 ]]; then envs+=(THE_ONE_FLOOR_CASES=1); fi
    elif [[ "$l" == selected-smoke ]]; then
      cmd=(-m browser "${sel_nodes[@]}" -p no:cacheprovider "${pytest_args[@]}")
      want_webkit="$smoke_webkit"
      envs=(-u RUN_TESTS_SELECT_FILE "${envs[@]}")
    else
      cmd=(--lane "$l" -p no:cacheprovider "${pytest_args[@]}")
      if webkit_lane "$l" && [[ "$engines_webkit" -eq 1 ]]; then want_webkit=1; fi
      if [[ "$sel_active" -eq 1 ]]; then
        envs+=(RUN_TESTS_SELECT_FILE="$select_file")
      else
        envs=(-u RUN_TESTS_SELECT_FILE "${envs[@]}")
      fi
    fi
    if [[ "$want_webkit" -eq 1 && -z ${THE_ONE_REQUIRE_WEBKIT+x} ]]; then
      envs+=(THE_ONE_REQUIRE_WEBKIT=1)
    fi
    env "${envs[@]}" setsid bash "$0" "${cmd[@]}" \
        --junitxml="$lane_dir/$l.xml" > "$lane_dir/$l.log" 2>&1 &
    pid=$!
    running[$pid]="$l"
    lane_start[$l]=$SECONDS
    echo "run-tests.sh: started $l (pid $pid) at +${SECONDS}s"
  }

  while [[ ${#queue[@]} -gt 0 || ${#running[@]} -gt 0 ]]; do
    while [[ ${#queue[@]} -gt 0 && ${#running[@]} -lt $parallel ]]; do
      launch_lane "${queue[0]}"
      queue=("${queue[@]:1}")
    done
    if [[ ${#running[@]} -eq 0 ]]; then break; fi

    done_pid=""
    rc=0
    if [[ "$use_wait_p" -eq 1 ]]; then
      wait -n -p done_pid "${!running[@]}" || rc=$?
    else
      while [[ -z "$done_pid" ]]; do
        for p in "${!running[@]}"; do
          if ! alive "$p"; then done_pid="$p"; break; fi
        done
        if [[ -z "$done_pid" ]]; then sleep 0.5; fi
      done
      wait "$done_pid" || rc=$?
    fi
    # An empty done_pid means the wait was interrupted by a trapped signal.
    if [[ -z "$done_pid" ]]; then continue; fi
    l="${running[$done_pid]}"
    unset "running[$done_pid]"
    lane_rc[$l]=$rc
    lane_wall[$l]=$((SECONDS - lane_start[$l]))
    echo "run-tests.sh: finished $l rc=$rc wall=${lane_wall[$l]}s"
  done

  # --- Summary and exit code (deterministic: schedule order) ---
  final=0
  timeout_seen=0
  failed=()
  echo ""
  echo "run-tests.sh: parallel summary (logs in $lane_dir)"
  for l in "${sched[@]}"; do
    rc="${lane_rc[$l]}"
    note=""
    if [[ "$rc" -eq 137 || "$rc" -eq 143 ]]; then
      timeout_seen=1
      note=" (timeout or killed)"
    fi
    if [[ "$rc" -eq 0 && ! -s "$lane_dir/$l.xml" ]]; then
      rc=1
      note=" (junit xml missing or empty)"
    fi
    if [[ "$rc" -ne 0 ]]; then
      failed+=("$l")
      if [[ "$final" -eq 0 ]]; then final="$rc"; fi
    fi
    over=""
    if [[ "$l" == selected-smoke || "$l" == capped-* || "$sel_active" -eq 1 ]]; then
      # Partial lanes (and the smoke and capped children) have no budget: no over-budget warning.
      printf '  %-10s rc=%-3s wall=%4ss%s\n' "$l" "$rc" "${lane_wall[$l]}" "$note"
      continue
    fi
    if [[ "${lane_wall[$l]}" -gt "${BUDGET[$l]}" ]]; then over="  OVER BUDGET"; fi
    printf '  %-10s rc=%-3s wall=%4ss budget=%ss%s%s\n' \
      "$l" "$rc" "${lane_wall[$l]}" "${BUDGET[$l]}" "$over" "$note"
  done
  if [[ "$timeout_seen" -eq 1 ]]; then final=137; fi
  failed_str="-"
  if [[ ${#failed[@]} -gt 0 ]]; then failed_str="$(IFS=,; echo "${failed[*]}")"; fi
  echo "run-tests.sh: total wall ${SECONDS}s; logs in $lane_dir"
  echo "PARALLEL_RESULT rc=$final total=${SECONDS}s lanes=${#sched[@]} engines=$engines_list failed=$failed_str"
  # History (M40 F1 DD5): the raw lane rcs (not the summary loop's rewritten rc). summary_done
  # is set first, so a signal during the recorder cannot print a false "aborted" result; the
  # signals are ignored for the recorder (bounded by its 60 s limit), so the exit code stands.
  hist_rcs=()
  for l in "${sched[@]}"; do hist_rcs+=("$l=${lane_rc[$l]:-}"); done
  summary_done=1
  if [[ "$history_run" -eq 1 ]]; then
    trap '' TERM INT USR1
    history_py record --dir "$lane_dir" --rc "${hist_rcs[@]}"
  fi
  # doodlebug (DD9): every lane's junit that exists; --complete only when each listed file ran
  # whole (no selection nodes, not capped, no deselecting argument, both engines, every lane rc
  # 0 or 1 and its log's last summary line without "deselected").
  if [[ "$dbug_active" -eq 1 ]]; then
    dbug_complete=1
    if [[ "$capped" -ne 0 || ${#sel_nodes[@]} -gt 0 || "$engines_list" != "chromium,webkit" ]]; then
      dbug_complete=0
    fi
    if ! dbug_args_whole; then dbug_complete=0; fi
    for l in "${sched[@]}"; do
      if [[ "${lane_rc[$l]:-}" != 0 && "${lane_rc[$l]:-}" != 1 ]]; then dbug_complete=0; fi
      if ! dbug_log_whole "$lane_dir/$l.log"; then dbug_complete=0; fi
    done
    dbug_record "$dbug_complete" "$engines_list" "${dbug_junits[@]}"
  fi
  dbug_cleanup_tmp
  exit "$final"
fi

# ---------------------------------------------------------------------------
# Single run (plain pytest, or one lane)
# ---------------------------------------------------------------------------
hist_tmp=""
hist_junit=""
if [[ -n "$lane" ]]; then
  if ! resolve_lane "$lane"; then
    echo "run-tests.sh: unknown lane '$lane' (want: $LANE_LIST; aliases: chat|studio|system|contracts|gleepglorp)" >&2
    exit 2
  fi

  if [[ ${#lane_files[@]} -eq 0 ]]; then
    echo "run-tests.sh: lane '$lane' matched no test files" >&2
    exit 2
  fi

  if [[ "$list" -eq 1 ]]; then
    printf '%s\n' "${lane_files[@]}"
    exit 0
  fi

  # A --parallel --select parent hands its selection to the lane child here (the child's argv
  # stays `--lane <lane>`); a direct `--lane` run never sees it unless the var is exported.
  if [[ -n "${RUN_TESTS_SELECT_FILE:-}" ]]; then
    if [[ ! -r "$RUN_TESTS_SELECT_FILE" ]]; then
      echo "run-tests.sh: RUN_TESTS_SELECT_FILE '$RUN_TESTS_SELECT_FILE' is unreadable" >&2
      exit 2
    fi
    parse_selection "$RUN_TESTS_SELECT_FILE"
    if [[ "$sel_full" -eq 0 ]]; then
      intersect_selection
      if [[ ${#lane_files[@]} -eq 0 ]]; then
        echo "run-tests.sh: lane '$lane' has no selected files in $RUN_TESTS_SELECT_FILE" >&2
        exit 2
      fi
    fi
  fi

  echo "run-tests.sh: lane '$lane' — ${#lane_files[@]} browser test file(s)" >&2

  # History (M40 F1 DD5): only a top-level lane run records (a --parallel child has
  # RUN_TESTS_PARENT_PID set; the parent records for it and owns its junit path). The
  # fingerprint is taken before pytest starts; a caller's own junit path is honored.
  if [[ -z "${RUN_TESTS_PARENT_PID:-}" ]] && history_on; then
    hist_tmp="$(mktemp -d)" || hist_tmp=""
    if [[ -n "$hist_tmp" ]]; then
      # One --junitxml for both hooks: history adds its path first, doodlebug reuses it.
      ensure_junit "$hist_tmp/lane.xml"
      hist_junit="$run_junit"
      history_py fingerprint --out "$hist_tmp/fingerprint.json" --mode lane \
        --engines "${THE_ONE_TEST_ENGINES:-}"
    fi
  fi
  dbug_prepare
  if [[ "$dbug_active" -eq 1 ]]; then ensure_junit "$dbug_tmp/run.xml"; fi
  set -- -m browser "${lane_files[@]}" "${pytest_args[@]}"
else
  dbug_prepare
  if [[ "$dbug_active" -eq 1 ]]; then ensure_junit "$dbug_tmp/run.xml"; fi
  set -- "${pytest_args[@]}"
fi

pgid=""
watchdog=""
timed_out=0
pgid_file="${RUN_TESTS_PGID_FILE:-}"

# Defensive cleanup: if the wrapper exits for ANY reason (normal, signal,
# error), SIGKILL the whole process group so nothing is left behind. Also
# group-kill the watchdog so its `sleep` child can't reparent to PID 1 and
# linger (holding inherited fds, e.g. a pipe write-end) for the full timeout.
cleanup() {
  if [[ -n "$pgid" ]] && kill -0 "-$pgid" 2>/dev/null; then
    kill -KILL "-$pgid" 2>/dev/null || true
  fi
  if [[ -n "$watchdog" ]]; then
    kill -KILL "-$watchdog" 2>/dev/null || true
  fi
  # The scratch directories of the recorders: a signal or an `exit 2` below must not leak them.
  if [[ -n "$hist_tmp" ]]; then rm -rf "${hist_tmp:?}" || true; fi
  dbug_cleanup_tmp
  # Only a crashed or still-live lane leaves its pgid record behind.
  if [[ -n "$pgid_file" ]]; then
    rm -f "${pgid_file:?}"
  fi
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

# Launch pytest in its own session/process group. setsid makes the child a
# process-group leader whose PID == PGID, so we can signal the whole tree.
if [[ "${THE_ONE_TEST_NETNS:-}" == "1" ]]; then
  # Opt-in loopback-only network namespace (WSL2 mirrored networking reflects
  # Windows' rotating IPv6 addresses; Chromium's NetworkChangeNotifier then
  # aborts in-flight loopback requests with ERR_NETWORK_CHANGED). Fail loudly
  # rather than silently running un-isolated.
  if ! unshare -rn sh -c 'ip link set lo up' >/dev/null 2>&1; then
    echo "run-tests.sh: THE_ONE_TEST_NETNS=1 but 'unshare -rn' + 'ip link set lo up' is unavailable here (need util-linux unshare, iproute2 ip, and unprivileged user namespaces). Unset THE_ONE_TEST_NETNS to run without isolation." >&2
    exit 2
  fi
fi

# doodlebug records (DD9): the tested state, after the traps and the checks above (every early
# exit has passed), right before pytest starts.
dbug_begin "$run_junit"

if [[ "${THE_ONE_TEST_NETNS:-}" == "1" ]]; then
  echo "run-tests.sh: running pytest in an isolated loopback-only network namespace" >&2
  setsid unshare -rn sh -c 'ip link set lo up && exec "$@"' sh \
    "${PYTHON:-python3}" -m pytest "$@" &
else
  setsid "${PYTHON:-python3}" -m pytest "$@" &
fi
pgid=$!
if [[ -n "$pgid_file" ]]; then printf 'pytest %s\n' "$pgid" >> "$pgid_file"; fi

# Watchdog: a `sleep 1` loop under its OWN setsid, so the watchdog bash is a
# process-group leader (PID == PGID) whose `sleep` child shares its group and
# can be group-killed below (a bare kill of the bash would orphan the sleep to
# PID 1). It kills the pytest group at TEST_TIMEOUT. When run as a parallel
# child (RUN_TESTS_PARENT_PID set) it also checks every second that the parent
# is alive; if the parent is gone (SIGKILLed) it writes a marker and
# group-kills pytest, so children never outlive a SIGKILLed parent.
parent_marker=""
if [[ -n "$pgid_file" ]]; then parent_marker="$pgid_file.parent-died"; fi
setsid bash -c '
  pg=$1; limit=$2; par=$3; marker=$4; el=0
  while :; do
    sleep 1; el=$((el + 1))
    kill -0 -- "-$pg" 2>/dev/null || exit 0
    if [[ -n "$par" ]] && ! kill -0 "$par" 2>/dev/null; then
      [[ -n "$marker" ]] && : > "$marker"
      kill -KILL -- "-$pg" 2>/dev/null || true
      exit 0
    fi
    if (( el >= limit )); then
      kill -KILL -- "-$pg" 2>/dev/null || true
      exit 0
    fi
  done
' _ "$pgid" "$TEST_TIMEOUT" "${RUN_TESTS_PARENT_PID:-}" "$parent_marker" &
watchdog=$!
if [[ -n "$pgid_file" ]]; then printf 'watchdog %s\n' "$watchdog" >> "$pgid_file"; fi

# Wait for the pytest group leader and capture its real exit status.
rc=0
wait "$pgid" || rc=$?

# Tear down the watchdog. Group-kill (`-$watchdog`) so the watchdog bash AND
# its `sleep` child are both reaped — a bare `kill "$watchdog"` would signal
# only the bash, leaving the sleep to reparent to PID 1 and linger.
kill -KILL "-$watchdog" 2>/dev/null || true
wait "$watchdog" 2>/dev/null || true
watchdog=""

# rc 137 == 128+SIGKILL: the watchdog reaped us at the cap (or the parent died).
if [[ "$rc" -eq 137 ]]; then
  if [[ -n "$parent_marker" && -e "$parent_marker" ]]; then
    echo "run-tests.sh: parent process gone — killed process group" >&2
  else
    timed_out=1
  fi
fi

if [[ "$timed_out" -eq 1 ]]; then
  echo "run-tests.sh: TIMEOUT after ${TEST_TIMEOUT}s — killed process group" >&2
fi

# doodlebug (DD9): record after pytest, never for a timed-out run. It goes before the history
# block, whose cleanup may remove the junit file (history's path is the one shared). A plain
# pytest run is never --complete (the unit tier deselects by marker); a lane run is, when no
# argument deselects, pytest ended normally (rc 0 or 1) and both engines ran.
if [[ "$dbug_active" -eq 1 && "$timed_out" -eq 0 ]]; then
  dbug_complete=0
  dbug_engines="-"
  if [[ -n "$lane" ]]; then
    dbug_engines="$engines_list"
    if [[ ("$rc" -eq 0 || "$rc" -eq 1) && "$engines_list" == "chromium,webkit" \
      && ${#sel_nodes[@]} -eq 0 ]] && dbug_args_whole; then
      dbug_complete=1
    fi
  fi
  dbug_record "$dbug_complete" "$dbug_engines" "$run_junit"
fi

# History (M40 F1 DD5): a top-level lane run records after pytest; a timed-out run is not
# recorded (like an aborted parallel run). The temp dir is removed here, not by the EXIT trap.
if [[ -n "$hist_tmp" ]]; then
  if [[ "$timed_out" -eq 0 ]]; then
    # Signals are ignored for the recorder (bounded by its 60 s limit), so the pytest rc stands.
    trap '' TERM INT USR1
    history_py record --mode lane --junit "$hist_junit" --fingerprint "$hist_tmp/fingerprint.json" \
      --lane "$lane" --engines "${THE_ONE_TEST_ENGINES:-}" --rc "$rc"
  fi
  rm -rf "${hist_tmp:?}" || true
  hist_tmp=""
fi
dbug_cleanup_tmp

# pgid already reaped by `wait`; clear it so the EXIT trap is a no-op on the
# normal path (and a safety net if anything lingers).
exit "$rc"
