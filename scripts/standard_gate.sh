#!/usr/bin/env bash
# The browser half of the standard gate (`make gate`; M39 F1 L6, capped by M40 F3 L4): ask the
# selector for a capped selection (at most 100 items: the floor, the change's own edited tests,
# the code the change touches, and 30 slots reserved for the query), say what it picked and what
# it left out, then run only those, 3 children at a time.
#
# Fails safe: when `select --cap` exits non-zero or its JSON cannot be read, the gate runs the
# floor alone (`python -m scripts.test_map floor`, both engines, one case each), never the full
# suite and never an empty file read as "nothing to run". A FULL change (a harness or
# dependency edit, an unmapped path) still runs a capped set; the gate then says, last, that
# `make gate-full` is needed before merge.
#
# Engines: the capped file's `# engines:` line wins over the environment, so the gate exports
# THE_ONE_TEST_ENGINES equal to the selection's engines (the cap stage reads the same variable
# from `make gate`, which passes chromium; a harness change asks for both).
#
# Env: PYTHON (interpreter), GATE_SELECT_ARGS (passed to `select`, e.g. "--range A..B"),
# QUERY (what the change is about; passed as one argument, never interpolated), RUN_TESTS
# (path of the runner; overridable so a test can stub it), TEST_TIMEOUT, THE_ONE_TEST_NETNS
# (read by the runner).
set -u

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2
PYTHON="${PYTHON:-python}"
RUN_TESTS="${RUN_TESTS:-scripts/run-tests.sh}"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
sel="$work/selection.txt"
json="$work/selection.json"

select_args=(--cap 100 --output "$sel" --json)
if [[ -n "${QUERY:-}" ]]; then
  select_args+=("--query=$QUERY")
fi
# shellcheck disable=SC2086  # GATE_SELECT_ARGS is a word list on purpose
"$PYTHON" -m scripts.test_map select "${select_args[@]}" ${GATE_SELECT_ARGS:-} >"$json"
rc=$?

# One block reads the JSON: it prints the gate's lines and writes the values the shell needs
# (item count, engines, FULL flag and reason) to files; the shell never evals them.
if [[ $rc -eq 0 ]]; then
  "$PYTHON" -c '
import json, sys
d = json.load(open(sys.argv[1]))
work = sys.argv[2]
picks, counts = d["picks"], d["counts"]
engines = d["engines"]
for w in d.get("warnings", []):
    print(f"standard gate: warning: {w}")
kinds = ("floor", "edited", "change", "in-file", "query", "score")
parts = ", ".join(f"{s} {counts.get(s, 0)}" for s in kinds)
cap, query, joined = d["cap"], d.get("query"), ",".join(engines)
print(f"standard gate: capped: {len(picks)} item(s) of at most {cap} ({parts})")
left_out = d.get("left_out")
if left_out:
    print(f"standard gate: {left_out}")
if len(engines) > 1:
    why = (d.get("selection") or {}).get("engines_reason") or "the selection asked for both"
    print(f"standard gate: engines: {joined} ({why})")
else:
    print(f"standard gate: engines: {joined}")
if query:
    print(f"standard gate: query: {query}")
for name, value in (
    ("count", str(len(picks))),
    ("engines", joined),
    ("full", "1" if d["full"] else "0"),
    ("full_reason", d.get("full_reason") or ""),
):
    with open(work + "/" + name, "w", encoding="utf-8") as fh:
        fh.write(value)
' "$json" "$work" || rc=$?
fi

if [[ $rc -ne 0 ]]; then
  echo "standard gate: the selector failed (exit $rc); running the floor alone"
  "$PYTHON" -m scripts.test_map floor --output "$sel"
  frc=$?
  if [[ $frc -ne 0 ]]; then
    echo "standard gate: the floor fallback failed (exit $frc)"
    exit "$frc"
  fi
  PYTHON="$PYTHON" THE_ONE_FLOOR_CASES=1 THE_ONE_TEST_ENGINES=chromium,webkit \
    bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
  floor_rc=$?
  # The gate cannot know whether this change was FULL, so it says what the floor alone proves.
  echo "standard gate: the selector failed, so this gate ran the floor alone; run \`make gate-full\` before merge"
  exit "$floor_rc"
fi

count="$(<"$work/count")"
engines="$(<"$work/engines")"
full="$(<"$work/full")"
full_reason="$(<"$work/full_reason")"
full_line="standard gate: FULL change ($full_reason): this gate ran a capped set; run \`make gate-full\` before merge"

if [[ "$full" == 1 ]]; then
  echo "$full_line"
fi
if [[ "$count" -eq 0 ]]; then
  if [[ "$full" == 1 ]]; then
    echo "standard gate: a FULL change selected no browser tests (the floor is missing)"
    echo "$full_line"
    exit 1
  fi
  echo "standard gate: no browser tests selected"
  exit 0
fi

PYTHON="$PYTHON" THE_ONE_TEST_ENGINES="$engines" \
  bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
runner_rc=$?
if [[ "$full" == 1 ]]; then
  echo "$full_line"
fi
exit "$runner_rc"
