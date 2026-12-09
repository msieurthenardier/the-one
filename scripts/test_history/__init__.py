"""The failure history (Mission 40 / Flight 1).

A compact, local store of test failures, what later fixed them and run summaries, kept beside
Mission 39's test-map store (``<git common dir>/the-one-test-history/``). ``store`` is the
read/write API; ``changes`` builds change maps; ``classify`` scores a failure's resolution;
``reflog`` finds the commits; ``record`` records a run (called by ``scripts/run-tests.sh``);
``episodes``, ``report`` and ``cases`` read the store; ``squawks`` labels flaky tests. The
one-time transcript backfill that seeded ``backfill.jsonl`` is gone: nothing reads transcripts.

    python -m scripts.test_history report | cases | import-squawks | seed-durations
"""

from __future__ import annotations
