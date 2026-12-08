"""``python -m scripts.test_map record --per-test`` (M39 F2 L1): record every test that can spawn
a server, one test at a time, and build ``per-test.json.gz`` beside the map. Never touches the
map itself (``map.json.gz``)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scripts.test_map import grain, per_test, spawners, store, testfiles, tree_check

GAP_LIMIT = 0.02
DEFAULT_TEST_TIMEOUT = "7200"


def collect_ids(repo: Path, files: list[str]) -> list[str]:
    """The node ids ``pytest --collect-only -q -m browser`` finds in *files* (as the lanes run)."""
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", "browser", *files],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        timeout=900,
    )
    return [ln.strip() for ln in done.stdout.splitlines() if "::" in ln and not ln.startswith(" ")]


def smoke_check(collected: list[str], recorded: list[str]) -> tuple[float, list[str], list[str]]:
    """``(gap fraction, collected but not recorded, recorded but not collected)``."""
    missing = sorted(set(collected) - set(recorded))
    extra = sorted(set(recorded) - set(collected))
    return (len(missing) / len(collected) if collected else 0.0), missing, extra


def cmd(args: argparse.Namespace, repo: Path, common: Path) -> int:
    reasons, harness = tree_check.check_clean(repo)
    if reasons:
        for reason in reasons:
            print(f"test-map: refusing: {reason}", file=sys.stderr)
        return 1
    in_scope, excluded = spawners.derive(repo)
    print(f"test-map: per-test: {len(in_scope)} files in scope, {len(excluded)} excluded")
    store.store_dir(common).mkdir(parents=True, exist_ok=True)
    raw = Path(
        tempfile.mkdtemp(
            prefix=f"raw-pertest-{time.strftime('%Y%m%d-%H%M%S')}-", dir=store.store_dir(common)
        )
    )
    (raw / "junit").mkdir()
    (raw / grain.GRAIN_FILE).write_text(json.dumps({"grain": "test"}), encoding="utf-8")
    selection = raw / "selection.txt"
    selection.write_text("\n".join(in_scope) + "\n", encoding="utf-8")
    env = {
        **os.environ,
        "THE_ONE_TEST_MAP_RAW": str(raw),
        "THE_ONE_TEST_MAP_GRAIN": "test",
        "TEST_LANE_DIR": str(raw / "junit"),
        "TEST_TIMEOUT": os.environ.get("TEST_TIMEOUT", DEFAULT_TEST_TIMEOUT),
    }
    env.setdefault("PYTHON", sys.executable)
    start = time.monotonic()
    done = subprocess.run(
        [
            "bash",
            "scripts/run-tests.sh",
            "--parallel",
            "3",
            "--select",
            str(selection),
            "--tb=short",
        ],
        cwd=repo,
        env=env,
        check=False,
    )
    wall = time.monotonic() - start
    print(f"test-map: per-test recording run exited {done.returncode} after {wall:.0f}s")
    return build_and_check(raw, repo, common, in_scope, excluded, done.returncode, args.out)


def build_and_check(
    raw: Path,
    repo: Path,
    common: Path,
    in_scope: list[str],
    excluded: dict[str, str],
    rc: int,
    out: str | None = None,
) -> int:
    """Build the store even when the run failed (the failures are flagged), then smoke-check."""
    target = Path(out) if out else store.per_test_path(common)
    stats = per_test.build_per_test(
        raw,
        repo,
        target,
        commit=tree_check.head_commit(repo),
        lane_of=testfiles.Lanes(repo).lane_of(),
        in_scope=in_scope,
        excluded=excluded,
    )
    print(f"test-map: wrote {target} ({target.stat().st_size} bytes)")
    for name in ("tests", "files", "outcomes", "function_scoped", "shared_server", "floor"):
        print(f"  {name}: {stats[name]}")
    print(f"  unattributed: {stats['unattributed']}  orphan keys: {stats['orphan_keys']}")
    if stats["not_passed"]:
        print(f"test-map: {len(stats['not_passed'])} test(s) did not pass (flagged in the store):")
        for nid in stats["not_passed"][:40]:
            print(f"  {nid}")
    if stats["incomplete"]:
        print(f"test-map: {len(stats['incomplete'])} test(s) incomplete (flagged in the store)")
    collected = collect_ids(repo, in_scope)
    gap, missing, extra = smoke_check(collected, stats["recorded_ids"])
    print(
        f"test-map: smoke check: collected {len(collected)}, recorded {len(stats['recorded_ids'])}"
        f", missing {len(missing)} ({100 * gap:.2f}%), extra {len(extra)}"
    )
    (raw / "smoke-check.json").write_text(
        json.dumps({"collected": len(collected), "missing": missing, "extra": extra}),
        encoding="utf-8",
    )
    if gap > GAP_LIMIT:
        print(f"test-map: FAIL: the recorder missed over {100 * GAP_LIMIT:.0f}% of the tests")
        return 1
    print(f"test-map: raw kept: {raw}")
    return rc
