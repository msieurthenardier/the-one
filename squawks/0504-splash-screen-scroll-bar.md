# Squawk 0504: Splash screen shows a scroll bar

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-11
**Completed**: 2026-12-11

## Report
The desktop app's boot splash (the frameless window shown while the server starts) shows a
scroll bar. Reported by the operator; reproduce by launching the desktop app and watching the
splash before the main window appears.

## Evidence
- `the_one/interfaces/desktop/shell.py:run` — `webview.create_window("GleepGlorp AI — starting", ..., width=400, height=300)`.
- `the_one/interfaces/desktop/shell.py:_splash_html` — content stacks a 240 px logo (`.logo img { width: 240px; height: auto; }` on the square 320×320 `static/brand/gleepglorp_splash.png`), an 18 px gap, the 2 px bar, an 18 px gap and the ~15 px status line: about 295 px inside a 300 px window.
- Neither `_splash_html` nor `_SPLASH_TEXT_ONLY_TEMPLATE` sets `overflow` on `html, body`, so a border (Windows `splash_border`), DPI rounding or a taller line-height pushes the document past the viewport and the webview draws a scroll bar.

## Corrective Action
Added `overflow: hidden;` to the `html, body` rule in both splash templates
(`_SPLASH_TEXT_ONLY_TEMPLATE` and the `_splash_html` f-string) in
`the_one/interfaces/desktop/shell.py`, and shrank the splash logo from 240 px to 200 px wide.
Why this fix: the content stacked to about 295 px inside a 300 px window, so any border, DPI
rounding or line-height pushed the document past the viewport. `overflow: hidden` removes the
scroll bar outright, and the smaller logo (40 px less height; the PNG is square) leaves real headroom so
nothing is clipped. The window size was left alone, since resizing the frameless splash
would be a wider change than the defect needs.

## Verification
Tests skipped at the operator's direction (inconsequential CSS-only change); verified by reading the diff.

## Sign-Off
**Reviewer**: Reviewer agent (Haiku tier: not a security-sensitive surface), read-only review, no test runs per the operator
**Verdict**: confirmed (one non-blocking wording fix applied: logo height saving is 40 px, not 55 px)
**Commit**: the `squawk/0504` commit on branch `squawk/0504-splash-screen-scroll-bar`
