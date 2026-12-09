#!/usr/bin/env bash
# The browser half of the standard gate (`make gate`, M39 F1 L6): ask the selector which browser
# tests the change touches, say which tier is running, then run only those (plus smoke).
#
# Fails safe: the decision keys off the selector's EXIT CODE, never the selection file. `select`
# turns ordinary trouble (no map, bad range, harness paths) into a `FULL <reason>` selection and
# exits 0; a non-zero exit is a hard crash (import error, traceback), and the gate then runs the
# full browser suite instead of reading an empty file as "nothing to run".
#
# Engines: the runner inherits THE_ONE_TEST_ENGINES (`make gate` passes chromium); a selection
# that names both engines (engine harness or dependency changes) and the crash fallback below
# run `chromium,webkit` whatever the caller exported.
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
  # A crash is not a Chromium-only change: the fallback runs both engines (M39 F4 DD9).
  PYTHON="$PYTHON" THE_ONE_TEST_ENGINES=chromium,webkit bash "$RUN_TESTS" --parallel 3 --tb=short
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

# Engines (M39 F4 DD9): the selector sets `engines` only when the change can break WebKit (the
# engine-harness set); absent or null means the caller's THE_ONE_TEST_ENGINES stands (Chromium
# only from `make gate`). `.get`, so a payload without the key works. A payload this step
# cannot read runs both engines (fail safe).
engines_out="$("$PYTHON" -c '
import json, sys
d = json.load(open(sys.argv[1]))
e = d.get("engines")
print(",".join(e) if e else "")
print(d.get("engines_reason") or "")
' "$json")" || engines_out="chromium,webkit
selection unreadable"
engines="${engines_out%%$'\n'*}"
engines_reason="${engines_out#*$'\n'}"

if [[ -n "$engines" ]]; then
  echo "standard gate: both engines ($engines_reason)"
  PYTHON="$PYTHON" THE_ONE_TEST_ENGINES="$engines" bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
else
  PYTHON="$PYTHON" bash "$RUN_TESTS" --parallel 3 --select "$sel" --tb=short
fi
exit $?
