#!/usr/bin/env bash
# The browser half of the standard gate (`make gate`, M39 F1 L6): ask the selector which browser
# tests the change touches, say which tier is running, then run only those (plus smoke).
#
# Fails safe: the decision keys off the selector's EXIT CODE, never the selection file. `select`
# turns ordinary trouble (no map, bad range, harness paths) into a `FULL <reason>` selection and
# exits 0; a non-zero exit is a hard crash (import error, traceback), and the gate then runs the
# full browser suite instead of reading an empty file as "nothing to run".
#
# Env: PYTHON (interpreter), GATE_SELECT_ARGS (passed to `select`, e.g. "--range A..B"),
# RUN_TESTS (path of the runner; overridable so a test can stub it), TEST_TIMEOUT,
# THE_ONE_TEST_NETNS (read by the runner).
set -u

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2
PYTHON="${PYTHON:-python}"
RUN_TESTS="${RUN_TESTS:-scripts/run-tests.sh}"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
sel="$work/selection.txt"
json="$work/selection.json"

# shellcheck disable=SC2086  # GATE_SELECT_ARGS is a word list on purpose
"$PYTHON" -m scripts.test_map select --output "$sel" --json ${GATE_SELECT_ARGS:-} >"$json"
rc=$?

if [[ $rc -ne 0 ]]; then
  echo "standard gate: selector failed (exit $rc); running the full suite"
  PYTHON="$PYTHON" bash "$RUN_TESTS" --parallel 3 --tb=short
  exit $?
fi

"$PYTHON" -c '
import json, sys
d = json.load(open(sys.argv[1]))
for w in d.get("warnings", []):
    print(f"standard gate: warning: {w}")
files, lanes, smoke, reason = d["files"], d["lanes"], d["smoke"], d["reason"]
if d["full"]:
    print("standard gate: FULL (" + reason + ")")
elif not files and not smoke:
    print("standard gate: no browser tests selected")
else:
    print("standard gate: %d files in %d lanes + %d smoke" % (len(files), len(lanes), len(smoke)))
' "$json"

PYTHON="$PYTHON" bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
exit $?
