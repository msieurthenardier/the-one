#!/usr/bin/env bash
# The browser half of the standard gate (`make gate`; M39 F1 L6, capped by M40 F3 L4, picked
# without the test map by sortie 32): ask the selector (`python -m scripts.gate select`) for a
# capped selection (at most 100 items: the floor when the change touches app or harness code, the
# change's own edited tests, then doodlebug's ranking for the query), print the selector's lines,
# then run only those, 3 children at a time.
#
# Fails safe: when `select` exits non-zero, its JSON cannot be read or its `error` is set, the
# gate runs the floor alone (`python -m scripts.gate floor`, both engines, one case each), never
# the full suite and never an empty file read as "nothing to run", and it exits non-zero (the
# runner's code, otherwise 1): what ran does not gate the change. A selection of no browser tests
# (a change that reaches no browser test) exits 0 without calling the runner. The last line after
# a run says what ran and asks for nothing more (the full suite runs only at the release gate,
# `make gate-release`).
#
# Engines: the capped file's `# engines:` line wins over the environment, so the gate exports
# THE_ONE_TEST_ENGINES equal to the selection's engines (the gate stage reads the same variable
# from `make gate`, which passes chromium; a harness change asks for both).
#
# Env: PYTHON (interpreter), GATE_SELECT_ARGS (passed to `select`, e.g. "--range A..B"),
# QUERY (what the change is about; passed as one argument, never interpolated), RUN_TESTS
# (path of the runner; overridable so a test can stub it), TEST_TIMEOUT, THE_ONE_TEST_NETNS
# (read by the runner). The runner calls carry THE_ONE_GATE_KIND=standard, which makes the
# doodlebug record say it was a gate (with the capped file's cap and query).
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
"$PYTHON" -m scripts.gate select "${select_args[@]}" ${GATE_SELECT_ARGS:-} >"$json"
rc=$?
fail_reason=""
[[ $rc -ne 0 ]] && fail_reason="exit $rc"

# One block reads the JSON: it prints the selector's lines and writes the values the shell needs
# (item count, engines, per-step counts, the reason nothing was picked) to files; the shell never
# evals them. An `error` in the JSON writes `reason` and exits 3; any other unreadable shape
# (a missing key, bad JSON) exits 1.
if [[ $rc -eq 0 ]]; then
  "$PYTHON" -c '
import json, sys
d = json.load(open(sys.argv[1]))
work = sys.argv[2]


def put(name, value):
    with open(work + "/" + name, "w", encoding="utf-8") as fh:
        fh.write(value)


if d.get("error"):
    put("reason", "selector error: " + str(d["error"]))
    sys.exit(3)
counts, engines, lines = d["counts"], d["engines"], d["lines"]
count = d["count"]
for line in lines:
    print(f"standard gate: {line}")
why = "no reason given"
for line in lines:
    if line.startswith("ranked: none (") and line.endswith(")"):
        why = line[len("ranked: none ("):-1]
put("count", str(count))
put("engines", ",".join(engines))
put("why", why)
fl, ed, rk = counts["floor"], counts["edited"], counts["ranked"]
put("steps", f"floor {fl}, edited {ed}, ranked {rk}")
' "$json" "$work"
  prc=$?
  if [[ $prc -eq 3 ]]; then
    fail_reason="$(<"$work/reason")"
  elif [[ $prc -ne 0 ]]; then
    fail_reason="selection JSON unreadable"
  fi
fi

# The selector failed (a crash, JSON that cannot be read, or an `error`): the floor alone, and a
# non-zero exit whatever ran (the runner's code, otherwise 1).
if [[ -n "$fail_reason" ]]; then
  echo "standard gate: the selector failed ($fail_reason); running the floor alone"
  "$PYTHON" -m scripts.gate floor --output "$sel"
  frc=$?
  if [[ $frc -ne 0 ]]; then
    echo "standard gate: the floor fallback failed (exit $frc)"
    exit "$frc"
  fi
  PYTHON="$PYTHON" THE_ONE_GATE_KIND=standard THE_ONE_FLOOR_CASES=1 \
    THE_ONE_TEST_ENGINES=chromium,webkit \
    bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
  rc=$?
  [[ $rc -eq 0 ]] && rc=1
  echo "standard gate: the selector failed ($fail_reason): what ran does not gate this change; fix the selector and run the gate again"
  exit "$rc"
fi

count="$(<"$work/count")"
engines="$(<"$work/engines")"
why="$(<"$work/why")"
steps="$(<"$work/steps")"

if [[ "$count" -eq 0 ]]; then
  echo "standard gate: no browser tests selected ($why)"
  exit 0
fi

PYTHON="$PYTHON" THE_ONE_GATE_KIND=standard THE_ONE_TEST_ENGINES="$engines" \
  bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
runner_rc=$?
echo "standard gate: ran $count browser test item(s) ($steps); nothing more to run"
exit "$runner_rc"
