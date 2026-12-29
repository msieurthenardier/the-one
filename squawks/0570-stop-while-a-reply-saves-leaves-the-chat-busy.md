# Squawk 0570: Stop while a reply is being saved can leave the chat looking busy

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-29

## Report
In an ordinary chat, pressing Stop in the moment between the last message and the end of the turn can stop the turn without telling the window. The chat then keeps showing Stop and holds new messages until a reload.

## Evidence
- `the_one/interfaces/web/app.py::_process_and_broadcast` saves after its `try`, outside the `CancelledError` branch, and before `done`.
- `_spawn_message_processing` sends `cancelled` only for a task that is not in `_running_tasks`, and this one is.
- Read in the code by the sortie 40 Architect, not reproduced. Sortie 40 closed the same hole for a turn that resumes after a sign-in and for a turn that pauses.
- A second Stop has the same effect: it can interrupt `_save_and_notify_cancel` before it sends `cancelled`, and the interrupted save loses the finished part. The sortie 40 leg 01 review reproduced this for a resumed turn and read it for the ordinary one.
- Do squawk 0569 first. The sortie 40 debrief suggests one small sortie that gives ordinary and resumed turns a single settle and Stop step, taking this and squawk 0566. `_resume._uninterrupted` is the part to reuse. If it needs design choices, it is not a squawk.

## Corrective Action

## Verification
A test stops a turn during its save, and another stops it twice. Exactly one `cancelled` arrives and the reply is stored.
