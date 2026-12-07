# Flight Log: Alignment

**Flight**: [Alignment](flight.md)

## Summary

*(Planning.)*

---

## Planning Notes

- **2026-12-06.** Designed at `e6e57c49` after Flight 2 merged (#417), when the operator said
  "merged, plan and implement the next flight".
  - Sources:
    - the mission's optional Flight 3;
    - the Flight 2 debrief's HAT action item: the narrow-window list, the Agent menu with
      counts, Mark read, search with accents, delete followed by a search, and the partly
      failed agent delete;
    - the Flight 1 debrief's Recommendation 4 and Key Learnings: the minimized window, Enter
      while a chat is opening, the newest chat read at start, and the double `reply_seq` raise.
- **Reconnaissance.** Each carried item was checked against the code at `e6e57c49`; all four are
  live.
  - Viewing still needs only `visibilityState` (`chat-viewing.js` line 49).
  - `send.js` line 122 still returns in `joining`.
  - The agent delete dialog still shows a generic error toast.
  - `reply_seq` behavior is unchanged.
  - None is retired.
- **Operator answers (2026-12-06).**
  - Check the minimized window on the Linux desktop window and in the Windows browser only. The
    Windows desktop app is recorded as not checked, and nothing writes to the Windows drive.
  - Focus: "Nothing specific"; walk everything.

---

- **Design review (Architect, Opus, 2026-12-06): approve with changes.** All 16 DD4 testids and
  7 citations checked out. Every fix below was applied to the flight plan and the leg.
  - **Four high-severity issues:**
    - `the-one quit`/`app` without `THE_ONE_PORT` contact 8484. Every command now sets the port,
      the data directory and dev mode through the helper scripts.
    - Welcome seeded before the unread turns would not be newest. Welcome is now seeded last.
    - The default 30-day retention would purge the older seeded chats after 24 h. Agents are
      now created with 365 days.
    - Step 4's second window would read the newest chat on arrival. Windows now enter by the
      Welcome deep link.
  - **Medium-severity issues:**
    - Closing the desktop window only hides it. The restart is now `quit-app` + `start-app`.
    - Step 8 cannot be reproduced by hand. It is now explained, not walked.
    - The desktop recipe now sets dev mode, waits for the port to be free and confirms the PID.
    - Each step now says which server runs it.
    - At least two unread chats are now seeded on Analyst, so step 12 has an N.
  - **Low-severity items:**
    - Step 7(b) is phrased as an expectation to record.
    - Connector chats are explained, not seeded.
    - Seeding details are pinned (an ISO offset, "marmalade" in the Long chat, unique Planner
      titles).
    - The 640x360 desktop minimum is checked at 7(c).
    - "Looks unavailable" replaces "disabled".
    - Five citations were added.
  - No second review cycle: the changes are corrections to the walk's setup and wording, not
    new design.

## Leg Progress

*(none yet)*

---

## Flight Director Notes

- Risk tier for `hat`: interactive leg, with no autonomous implementation. Fixes are tiered at
  the time they come up (flight DD3).

---

## Decisions

*(Operator decisions on the carried questions, recorded at their walk steps.)*

---

## Anomalies

*(none yet)*
