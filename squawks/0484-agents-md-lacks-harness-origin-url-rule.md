# Squawk 0484: agents.md lacks the harness origin rule for root-relative URLs

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-08
**Completed**: —

## Report
From the Mission 39 Flight 4 debrief (Recommendation 5).
- The combined harness document is served from the widget sink's http origin, so
  root-relative URLs in inlined assets resolve to the sink.
- WebKit fetched `/static/fonts/Geist-VF.woff2` at first text layout, which the escape
  battery counted as an escaped request (Flight 4, gate fix 1).
- `tests/browser/_harness_doc.py`'s docstring records the cause.
- `the_one/agents.md` does not state the rule: a test document served from an http origin
  must neutralize its root-relative URLs.

## Evidence
- `tests/browser/_harness_doc.py:neutralize_font_urls` rewrites `url(/static/fonts/...)` to
  `url(data:,)`. `tests/test_harness_doc.py::test_font_urls_never_reach_the_document` pins it.
- `the_one/agents.md`: the Flight 4 combined-document entry (search `_harness_doc`) has no
  origin or URL note.

## Corrective Action
*(written at completion)* Add one short paragraph beside the combined-document entry in
`the_one/agents.md`.

## Verification
*(written at completion)*

## Sign-Off
*(written at completion)*
