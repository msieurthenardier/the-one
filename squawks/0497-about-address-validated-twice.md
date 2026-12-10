# Squawk 0497: The About route validates the server address twice

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
`GET /api/about` checks the shape of `request.scope["server"]` before passing it on, and `gather_about`'s `_address` checks it again and falls back to the settings values. Two guards for one rule can drift apart. Keep `_address` as the single validator and pass the raw scope value through.

## Evidence
- `the_one/interfaces/web/about_api.py:37-45` — `server = request.scope.get("server")` followed by `isinstance(server, (tuple, list))` … `isinstance(server[1], int)` … `not isinstance(server[1], bool)`.
- `the_one/about.py::_address` — "The request socket's (host, port), or the settings values when it is unusable."
- `tests/test_about.py::test_an_unusable_address_falls_back_to_settings` covers the fallback; it was falsified in sortie 26.

## Corrective Action

## Verification
`tests/test_about.py` passes unchanged, including the address fallback cases, and the route reports the same address as before.

## Sign-Off
