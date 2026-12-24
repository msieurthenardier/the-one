# Leg: hat-reconnect

**Status**: completed
**Sortie**: [One-click MCP reconnect](../flight.md)

## Objective
The operator tries the new MCP server page on a scratch copy and keeps it or asks for changes.

## Setup
A scratch app on its own port with its own data directory and home, and local stand-in servers: one that needs a sign-in, one that is open and can be stopped, and one local program. No real sign-in, provider or running app is used.

## Checklist
**A. The open server and the local program**
- [x] The Library list shows the MCP logo.
- [x] Reconnect: "Connecting…", then "Connected" with the time, and the tools.
- [x] Change a value: Reconnect is held, with "Save to reconnect". Save: it connects by itself.
- [x] The same for the local program.

**B. The sign-in server**
- [x] Reconnect opens the sign-in window; after it, the line says "Connected" and Sign out appears.
- [x] Reconnect again: no sign-in is asked for.
- [x] Rename and save: still signed in.
- [x] Change the address and save: signed out, "Sign-in needed"; Reconnect opens the sign-in window (changed in the HAT).
- [x] Cancel on the sign-in page, or close its window: "Sign-in was cancelled.", no error (added in the HAT). Cancel: passed. Closing the window: accepted; the operator finds it a little awkward.
- [x] Sign out asks first, then the line says "Not connected".

**C. A failure**
- [x] Stop the open server, then Reconnect: "Couldn't connect · last connected …", the reason, and the old tools still listed.
- [x] Start it again, then Reconnect: connected.

**D. Overall**
- [x] Wording, spacing and speed feel right.
