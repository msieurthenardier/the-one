# Squawk 0493: Fake-platforms seam accepts an IPv4-mapped loopback on Python 3.13

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
On Python 3.13, `fake_platform_urls` accepts `http://[::ffff:127.0.0.1]:8490`, which it refuses on 3.12. `requires-python = ">=3.12"` allows 3.13, so the seam's refusal depends on the interpreter. It came to light in sortie 26, when a worktree venv was built on 3.13. The seam is dev-mode only and loopback only, so there is no security hole; it is an inconsistency.

## Evidence
- `the_one/connectors/fake_platforms_seam.py::fake_platform_urls` — `if not addr.is_loopback:`. In 3.13, `IPv6Address.is_loopback` unwraps IPv4-mapped addresses (`::ffff:127.0.0.1`), so the check passes; in 3.12 it does not.
- On 3.13.12, `tests/test_fake_platforms_seam.py::test_refuses[http://[::ffff:127.0.0.1]:8490]` fails: it returns `FakeUrls(...)` instead of `Refused`. It passes on 3.12.3.
- Suggested fix: refuse `addr.version == 6 and addr.ipv4_mapped is not None` explicitly, before the loopback check (for example, "use 127.0.0.1 or ::1"). The existing test then holds on both versions.

## Corrective Action

## Verification
The test case above passes on 3.12 and on 3.13 (`uv run --no-project` or a scratch `UV_PROJECT_ENVIRONMENT`; never rebuild the repo `.venv` for this).

## Sign-Off
