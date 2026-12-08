# Squawk 0482: App pool `take` leaks its claimed server if the refill raises

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-08
**Completed**: —

## Report
This was found by Mission 39 Flight 3's flight-end Reviewer (non-blocking).
- `Pool.take` claims a spare (`_claim`, which registers its credential), then calls
  `self.fill()` to start replacement spares.
- If `fill()` raises, the fixture never yields, so `release` never runs. That can happen
  from `start_app`, for example on `mkdir`, or a bad `THE_ONE_TEST_APP_READY_TIMEOUT`, though
  that would already have failed an earlier spawn.
- The claimed server and its registered credential then leak until `finish()` or the lane's
  process-group kill.
- It was not observed: the full pool-on run had 0 fallbacks and 0 kills.

## Evidence
- `tests/browser/_app_pool.py::Pool.take`: `result = self._claim(spare)`, then
  `self.fill()` at the end of the method.
- `tests/browser/_app_pool.py::Pool._claim`: registers the credential.

## Corrective Action
*(written at completion)* Call `fill()` before `_claim`. Alternatively, on a `fill()` error,
release the claimed server, then re-raise. Add a unit test with a fake `start_app` that
raises on refill, checking that nothing stays registered or alive.

## Verification
The new unit test in `tests/test_browser_app_pool.py`, plus `make gate`. The selector picks
FULL for this harness path.

## Sign-Off
*(written at completion)*
