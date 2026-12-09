# Squawk 0482: App pool `take` leaks its claimed server if the refill raises

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-08
**Completed**: 2026-12-08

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
Mission 39 Flight 4 Leg 1 (`engine-tiers`). `Pool.take` now wraps its trailing `self.fill()`
in `try/except BaseException`: on an exception it calls `self.release(proc, base_url)` on the
result it produced (the claimed spare, the fallback spawn or the direct spawn), then re-raises.

Not "fill before `_claim`": that would leak the spare already popped from `spares` (it would be
in neither `spares` nor the fixture), and it would reorder the fallback and direct branches.

## Verification
Three unit tests in `tests/test_browser_app_pool.py`
(`test_a_raising_refill_releases_the_{claimed,fallback,direct}_server`) use a `start` that raises
on its Nth call. After the raise, each asserts the produced server's base URL is in
`unregistered` and its process got SIGTERM and sits on `pool.dying` (a stubborn fake process
stays there). Falsified: with the `release` call removed, all three fail. The selector picks FULL
for this harness path; the flight's own full runs exercise it.

## Sign-Off
- **Fixed in:** Mission 39 Flight 4, Leg 1 (`engine-tiers`), as part of that flight's
  checkpoint commit for Legs 1 and 2 (subject `flight/4: engine tiers and combined harness
  (Mission 39)`).
- **Reviewer:** Mission 39 Flight 4's flight-end Reviewer (Haiku). It confirmed that
  `Pool.take` releases the produced server on every branch and re-raises. Verdict:
  `[HANDOFF:confirmed]`.
- **Gate:** `make gate-release` passed: unit 13,268 passed, 15 skipped; browser `rc=0`, both
  engines, every `[app-pool]` line with 0 fallbacks and 0 kills.
