"""The failure history (Mission 40 / Flight 1).

A compact, local store of test failures, what later fixed them and run summaries
(``<git common dir>/the-one-test-history/``). ``store`` is the read/write API; ``changes``
builds change maps; ``classify`` holds the id helpers and says whether a failure was authoring;
``reflog`` finds the commits; ``record`` records a run (called by ``scripts/run-tests.sh``);
``episodes`` and ``report`` read the store; ``catalog`` keeps the per-worktree test catalog. The
one-time transcript backfill that seeded ``backfill.jsonl`` is gone: nothing reads transcripts.

    python -m scripts.test_history fingerprint | record | report | catalog
"""

from __future__ import annotations
