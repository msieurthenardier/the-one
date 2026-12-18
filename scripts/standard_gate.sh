#!/usr/bin/env bash
# The browser half of the standard gate (`make gate`; M39 F1 L6, capped by M40 F3 L4): ask the
# selector for a capped selection (at most 100 items: the floor, the change's own edited tests,
# the code the change touches, and 30 slots reserved for the query), say what it picked and what
# it left out, then run only those, 3 children at a time.
#
# Fails safe: when `select --cap` exits non-zero or its JSON cannot be read, the gate runs the
# floor alone (`python -m scripts.test_map floor`, both engines, one case each), never the full
# suite and never an empty file read as "nothing to run", and it exits non-zero (the runner's
# code, otherwise 1): what ran does not gate the change. A FULL change (a harness or dependency
# edit, an unmapped path, no usable map) closes on the capped set: the last line says what ran
# and asks for nothing more (the full suite runs only at the release gate, `make gate-release`).
# The line is chosen by the JSON's `full_kind` (never by the reason's words): `harness`,
# `unmapped`, `change` and `map` end on a FULL line; `error` (the selector's own failure) runs the
# capped set it gave and ends on the selector-failure line. A FULL change that selects no
# browser test exits 1 without calling the runner (the floor is missing).
#
# Engines: the capped file's `# engines:` line wins over the environment, so the gate exports
# THE_ONE_TEST_ENGINES equal to the selection's engines (the cap stage reads the same variable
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
"$PYTHON" -m scripts.test_map select "${select_args[@]}" ${GATE_SELECT_ARGS:-} >"$json"
rc=$?
fail_reason=""
[[ $rc -ne 0 ]] && fail_reason="exit $rc"

# One block reads the JSON: it prints the gate's lines and writes the values the shell needs
# (item count, engines, FULL flag, kind and reason) to files; the shell never evals them.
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
picker = d.get("picker")
if isinstance(picker, dict):  # an older or stubbed selector has none: no line, no failure
    pv, pm, pr = picker.get("version"), picker.get("mode"), picker.get("reason")
    pn, pw = picker.get("ranked", 0), picker.get("without_vectors", 0)
    if picker.get("name") == "doodlebug":
        print(f"standard gate: picker: doodlebug {pv} ({pm}), {pn} files ranked, {pw} without vectors")
    else:
        print(f"standard gate: picker: none ({pr})")
for name, value in (
    ("count", str(len(picks))),
    ("engines", joined),
    ("full", "1" if d["full"] else "0"),
    ("full_reason", d.get("full_reason") or ""),
    # a FULL JSON with no kind (an older selector, a stub) is worded like a harness change
    ("full_kind", (d.get("full_kind") or "harness") if d["full"] else ""),
):
    with open(work + "/" + name, "w", encoding="utf-8") as fh:
        fh.write(value)
' "$json" "$work" || fail_reason="selection JSON unreadable"
fi

# The selector failed (a crash, or JSON that cannot be read): the floor alone, and a non-zero
# exit whatever ran (the runner's code, otherwise 1).
if [[ -n "$fail_reason" ]]; then
  echo "standard gate: the selector failed ($fail_reason); running the floor alone"
  "$PYTHON" -m scripts.test_map floor --output "$sel"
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
full="$(<"$work/full")"
full_reason="$(<"$work/full_reason")"
full_kind="$(<"$work/full_kind")"

# The lines come from `full_kind`, never from the reason's words. `before` says what is about to
# run, `after` what ran; neither asks for another gate.
before="" after=""
if [[ "$full" == 1 ]]; then
  case "$full_kind" in
    error)
      before="standard gate: the selector failed ($full_reason): running the capped set it gave"
      after="standard gate: the selector failed ($full_reason): what ran does not gate this change; fix the selector and run the gate again"
      ;;
    map)
      before="standard gate: FULL change ($full_reason): running the capped set in $engines"
      after="standard gate: FULL change ($full_reason): ran the capped set in $engines"
      ;;
    *)  # harness, unmapped, change (and a kind this script does not know)
      before="standard gate: FULL change ($full_reason): running the capped set in $engines"
      after="standard gate: FULL change ($full_reason): ran the capped set in $engines; the full suite next runs at the release gate"
      ;;
  esac
fi

if [[ "$count" -eq 0 ]]; then
  if [[ "$full" == 1 ]]; then
    if [[ "$full_kind" == error ]]; then
      echo "standard gate: the selector gave no browser tests, so nothing ran"
      echo "$after"
    else
      echo "standard gate: FULL change ($full_reason): it selected no browser tests, so nothing ran and the floor is missing"
    fi
    exit 1
  fi
  echo "standard gate: no browser tests selected"
  exit 0
fi

[[ -n "$before" ]] && echo "$before"
PYTHON="$PYTHON" THE_ONE_GATE_KIND=standard THE_ONE_TEST_ENGINES="$engines" \
  bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
runner_rc=$?
[[ -n "$after" ]] && echo "$after"
if [[ "$full_kind" == error && $runner_rc -eq 0 ]]; then
  runner_rc=1
fi
exit "$runner_rc"
