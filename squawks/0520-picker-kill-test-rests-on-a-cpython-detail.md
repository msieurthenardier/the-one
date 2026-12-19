# Squawk 0520: The picker's kill test rests on a CPython detail

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-18
**Completed**: —

## Report
The test that proves the picker kills its child on any failure, not only on a timeout, triggers that failure by passing an infinite time limit and expecting `OverflowError`. That `communicate(timeout=inf)` raises `OverflowError` is how CPython happens to behave, not something `subprocess` promises. A Python upgrade that changes it would turn the test into a false failure, or into a hang on a child that is told to hang. Found at sortie 31's flight review (cycle 2, not taken) and again by the debrief's Developer.

## Evidence
- `tests/test_test_history_picker.py::test_any_failure_while_waiting_kills_the_child_not_only_a_timeout` — `with pytest.raises(OverflowError):  # communicate(timeout=inf): not the timeout we catch` around `picker._run([...], dict(os.environ), float("inf"))`, with the rig's `hang` set.
- `scripts/test_history/picker.py::_run` — `except BaseException:  # any other failure must not leave the child running` calls `_kill_group(proc)` and re-raises. This is the behaviour under test.
- Production never passes a non-finite limit: `picker._seconds` returns the default unless the value is finite and non-negative.

## Corrective Action
*(written at completion)*

Suggested direction: make the failure explicit. Keep the recording `Popen` subclass the test already has and give it a `communicate` that raises a plain `RuntimeError` on its first call (the timed wait), then assert the `RuntimeError` reaches the caller and the recorded child is gone. Pass an ordinary finite limit.

## Verification
The test passes with a finite limit. Falsify it: with the `except BaseException` branch's `_kill_group(proc)` removed from `picker._run`, the test fails because the child is still alive.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
