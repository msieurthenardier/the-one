# Squawk 0468: Tighten the `chats-unread-lasts` behavior spec wording

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
The spec passed 15/15, but two checkpoints needed apparatus reruns because of spec wording, and
the Validator listed seven notes. Apply them before the spec is reused (Flight 2 and later
regression runs).

## Evidence
`tests/behavior/chats-unread-lasts/runs/2026-12-06-03-44-12.md`, "Validator closing":
1. Steps 3 and 11: name the observable for "the reply finishing" (REST `reply_seq` advancing).
2. Step 11: sample from the drawer send in one script (the split caused the checkpoint-11 rerun).
3. Step 9: name the method (per-sample dot, ", Unread" run and REST; not a text pattern, which
   matched the agent name "Unread Probe").
4. Step 13: wait for the join before sending (`areas/chat/send.js` drops sends during `joining`).
5. Step 15: name an ISO `-newermt` timestamp with `Z`.
6. Say whether to close the drawer left open from step 12.
7. Steps 7, 12 and 14: name the window-marker technique for "without a reload".
Also: the probe chat's title becomes its first message ("first"); address it by id.

## Corrective Action
*(written at completion)*

## Verification
The spec reads unambiguously on each point above; no step's semantics change (a re-run is not
required to close this squawk).

## Sign-Off
*(written at completion)*
