"""The test usage map (Mission 39 / Flight 1 / Leg 1).

For every browser test file, which Python lines (test server and pytest process) and which JS
functions (every Chromium page) it executes. ``tests/browser/_test_map_recording.py`` writes
raw records during a recording run (``THE_ONE_TEST_MAP_RAW``); ``build`` merges them into one
map file; ``store`` is the read/write API a selector imports. See ``the_one/agents.md`` "Test
usage map (M39 F1)".

    python -m scripts.test_map record   # what `make test-map` runs
    python -m scripts.test_map build RAW_DIR ...
    python -m scripts.test_map show [MAP]
"""

from __future__ import annotations

SCHEMA_VERSION = 1
