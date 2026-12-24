# Squawk 0557: Overlapping MCP page tests

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-24

## Report
Sortie 36 left browser tests that seem to cover the same thing twice, and a file whose name no longer fits. They cost gate time: the gate can run only 100.

## Evidence
From the sortie's debrief, judged mostly by name. Read each pair before removing one. All under `tests/browser/`; line numbers at `d37f4781`.
- `test_flow_studio_mcp_editor_signin_lifecycle.py:156` and `test_ui_mcp_connection_line.py:338`
- `test_flow_studio_mcp_editor_status.py:521` and `:543`, and `test_ui_mcp_connection_line.py:239` and `:408`
- `test_flow_studio_mcp_editor_reconnect.py:159`, `:180` and `:197`, and `test_flow_studio_mcp_editor_create.py:368` and `test_ui_mcp_connection_line.py:172`, `:518` and `:545`
- `test_mcp_test_connection_button.py` tests no button any more: rename it or move its tests.

## Corrective Action

## Verification

## Sign-off
