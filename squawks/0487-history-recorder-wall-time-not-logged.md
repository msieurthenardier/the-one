# Squawk 0487: run-tests.sh does not log the history recorder's wall time

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 1 debrief. The debrief could not measure the recorder's overhead
on a real run: it could only estimate "a few seconds, under 0.3%". `run-tests.sh` prints
`test_history: recorded N failure(s), M resolution(s)` but not how long the `record` step took.

The fix: add the seconds to the stderr line the recorder path already writes, so every
recorded run shows its own overhead. This must keep the hook's contract:
- no stdout;
- the exit code unchanged;
- outside the `shell_lanes` region.

## Evidence
- `scripts/run-tests.sh:832`: `history_py record --dir "$lane_dir" --rc "${hist_rcs[@]}"`
  (the parallel path).
- `scripts/run-tests.sh:1007`: `history_py record --mode lane ...` (the single-lane path).
- `scripts/run-tests.sh:history_py`: output goes to stderr and the call ends in `|| true`.

## Corrective Action
*(written at completion)*

## Verification
- A hook test in the history hook tests asserts the timing appears on stderr, and stdout stays
  empty.
- The existing exit-code and order pins pass.

## Sign-Off
*(written at completion)*
