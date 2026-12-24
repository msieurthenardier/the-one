# Leg: hat-reconnect

**Status**: ready
**Sortie**: [One-click MCP reconnect](../flight.md)

## Objective
The operator tries the new MCP server page on a scratch copy and keeps it or asks for changes.

## Setup
A scratch app on its own port with its own data directory and home, and local stand-in servers: one that needs a sign-in, one that is open and can be stopped, and one local program. No real sign-in, provider or running app is used.

## Checklist
**A. The open server and the local program**
- [ ] The Library list shows the MCP logo.
- [ ] Reconnect: "Connecting…", then "Connected" with the time, and the tools.
- [ ] Change a value: Reconnect is held, with "Save to reconnect". Save: it connects by itself.
- [ ] The same for the local program.

**B. The sign-in server**
- [ ] Reconnect opens the sign-in window; after it, the line says "Connected" and Sign out appears.
- [ ] Reconnect again: no sign-in is asked for.
- [ ] Rename and save: still signed in.
- [ ] Change the address and save: signed out, "Sign-in needed" with a Sign in button.
- [ ] Sign out asks first, then the line says "Not connected".

**C. A failure**
- [ ] Stop the open server, then Reconnect: "Couldn't connect · last connected …", the reason, and the old tools still listed.
- [ ] Start it again, then Reconnect: connected.

**D. Overall**
- [ ] Wording, spacing and speed feel right.
