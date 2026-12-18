# Squawk 0516: Editor sections are not named groups for a screen reader

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-17
**Completed**: —

## Report
The sections of an editor page (on an agent's Tools tab: Secrets, Sub-agents, MCP servers, Connectors, Built-in tools) are plain `div`s with a heading inside. Nothing ties the section to its heading, so a screen-reader user can move between the headings but cannot move between the sections as named regions, and a control inside a section is not announced as belonging to it. Found by the Accessibility Reviewer in the Mission 41 Flight 1 review; the new Sub-agents section copies the shared pattern faithfully, so it is not that flight's defect.

## Evidence
- `the_one/interfaces/web/static/js/ui/editor.js` — `App.ui.section(opts) -> {el, body, setTitle(text)}` builds a `div` with a title element (`titleTag`) and a body; it sets no `role`, no `aria-labelledby` and uses no `<section>` element.
- The project convention `landmark-elements-over-aria-roles` (`the_one/agents.md` "Project Conventions") prefers the element to the role.

## Corrective Action
*(written at completion)*

Suggested direction: in the one factory, give the title an id and the section `aria-labelledby` that id, as a `<section>` element if no stylesheet or test selects the `div` by tag, else `role="group"` on the existing `div`. Check the control inventory row and the contract tests for `App.ui.section`. If the tag change touches selectors in more than the factory's own tests, this is no longer a squawk: escalate it to a sortie.

## Verification
A contract test on `App.ui.section`: a section with a title exposes a named group or region whose name is the title; a section without a title sets no `aria-labelledby`. The accessibility audit lanes stay green in both engines.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
