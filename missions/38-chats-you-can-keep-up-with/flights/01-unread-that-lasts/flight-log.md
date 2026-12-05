# Flight Log: Unread that lasts

**Flight**: [Unread that lasts](flight.md)

## Summary

*(Planning.)*

---

## Planning Notes

- **2026-12-05.** Designed at `aefe859a` on the operator's approval of Mission 38. The design
  questions came from ATC on the operator's behalf: what is stored, what counts as viewing (the
  Chats pane and the GleepGlorp drawer, with the server deciding at turn end), how reads sync
  across windows and reconnects, and that a read must not bump `updated_at`. Leg 1 makes room
  first.
- No per-flight HAT leg: the mission's Flight 3 (Alignment) covers both flights (operator,
  2026-12-05).
- Behavior spec drafted: `tests/behavior/chats-unread-lasts.md` (DD12).
- **Design review, cycle 1 (Architect, Opus): approve with changes.** Two high issues:
  - Chats' idle rule auto-opens the newest chat, so a window arriving at Chats reads it. Now
    DD4a, with "on screen is read" as the default for the operator to confirm; the behavior
    spec enters Chats by deep link.
  - `_resume_paused_session` (the MCP sign-in resume) finishes a reply outside `track_turn`. It
    now records directly (DD2).

  Medium issues, all applied:
  - routine timeouts record (DD2, operator to confirm);
  - the hook's cancel window (nested `finally`);
  - the viewed check moved under the write lock, and a seen-free `mark_viewed` (DD2, DD5);
  - a degraded join is tracked as *shows* (DD3);
  - `/reset` clears through `clear_unread`, never `update` (DD7);
  - the name-rule step dropped (DD5);
  - lane mechanics and the gate list (DD11);
  - the guide is at 594/600 words (Leg 4 trims);
  - DD10's re-export claim and the listener's import cycle;
  - Leg 2 split into server and client;
  - the visibility premise pinned per GDK backend (DD4);
  - the test consumer list (DD8).

  Low issues applied: the 768 px trigger, the refusal recorded as a reply, the REST cap raised
  to 5,000, and the counters kept out of input models.
- **Design review, cycle 2 (Architect, Opus): approve with changes.** Every cycle-1 issue was
  checked against the code and is resolved, except the auto-open.
  - **High issue.** The cycle-1 default ("on screen is read", newest chat auto-opened) clears
    the newest unread chat on every app start, because the desktop window loads `/` and idle
    Chats opens `list[0]`. That fails the mission's "still unread after an app restart". The
    default was reversed (DD4a): the automatic open skips unread chats. The behavior spec gained
    a bare-`/` step (step 7).
  - **Medium issues, applied:**
    - Ceilings get a stated reserve in Leg 1 and are lowered to final counts in the last leg
      (DD10).
    - *Shows* mirrors every assignment to the WS loop's `session` (DD3).
    - The counters are stripped from the create and PUT input (DD1).
  - **Low issues, applied:**
    - The resume records once, after its save (DD2).
    - The routine record is conditioned on `started` (DD2).
    - The `test_window_routes.py` consumer (DD10).
    - The `== 59` pin count (DD8).
    - The `contracts-controls` lane added to the gate.
    - The stale leg reference in the spec.
  - **Suggestions adopted:**
    - The `viewing` mark runs after `session_joined` as a tracked task (DD5).
    - The drawer refetches `'sessions'` on its first open (DD6).
    - `approved_no_turn` records nothing (`TurnHandle.record`, DD2).
    - The shutdown-cancel loss is stated as accepted (DD2).
  - Two cycles are the maximum; nothing is left unresolved except the operator's three
    confirmations.
- **Operator answers (2026-12-05).**
  - **Auto-open:** keep opening the newest chat and count it as read. The operator's reading:
    a chat is unread until Chats is opened, so one unread chat shows "1" on the Chats icon
    until the operator clicks it. This reverses cycle 2's default.
    - DD4a is rewritten to match.
    - The behavior spec's step 7 now expects the bare `/` load to read the newest chat in every
      window.
    - The mission's restart criterion is annotated.
  - **Routine timeout records:** accepted.
  - **Sign-in prompt and resumed reply records:** accepted.
- **Design approved (operator, 2026-12-05).** Flight marked `ready`. The operator handed the
  flight to ATC to run through landing; the operator joins at Mission 38's Flight 3 (Alignment).
  The two open prerequisites are sequenced inside the flight: Leg 1's headroom before Leg 2, and
  the behavior-test apparatus probed at the leg that runs it.

---

## Leg Progress

*(none yet)*
