# Squawk 0461: The fake Discord inject sets the display name as the username

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
The fake platforms' Discord message inject builds the author from one `author_name` field and uses it as both `username` and `global_name`. A test or behavior step that wants a bot with a display name ("Other Bot") and a different handle ("otherbot") cannot express it. In the sortie 24 behavior run, step 24's inject replaced the handle learned by the lookup with "Other Bot", so steps 27 and 28 showed "@Other Bot" instead of "@otherbot". Sortie 23's run hit the same limit ("user-4242").

Expected: the inject accepts an optional `author_username`. When it is absent, `username` defaults to `author_name`, so every existing caller is unchanged.

## Evidence
- `scripts/fake_platforms.py:491` — `author = {"id": author_id, "username": author_name, "global_name": author_name}`.
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-19-51-42.md` — Orchestrator Notes, "Fake artifact (steps 27 and 28)". Raised in `sorties/24-add-bots-by-id/flight-debrief.md`, UI oddity 2.

Verify: one fake-platform unit test (an inject with `author_username` delivers that `username` and the `author_name` as `global_name`; one without it is unchanged). Squawk 0462 then uses it in the behavior spec.

## Corrective Action

## Verification

## Sign-Off
