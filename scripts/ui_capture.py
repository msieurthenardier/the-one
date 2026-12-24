#!/usr/bin/env python3
"""UI capture tool (Mission 31 Flight 1, DD10): before/after evidence PNGs.

Starts its OWN scratch dev instance (port 8490 or higher, a fresh data directory
under ``$HOME``, a scratch cwd, dev mode on), seeds it through the API, opens named
UI surfaces in a pinned browser environment (viewport, theme, time zone, locale,
fixed clock) in both themes and writes ``<surface>--light.png`` / ``--dark.png`` plus
``manifest.json`` to ``--out``.

The output is local flight-log evidence and is NEVER committed: ``--out`` inside the
repo is refused, and the operator approves each flight's set at the HAT.

Refusals (``check_capture_safety``): ports 8484/8485 and anything below 8490; a data
dir equal to, inside or containing the platformdirs default data dir or any
``THE_ONE_DATA_DIR`` named in the environment or the repo's ``.env``; an out dir
inside the repo.

``THE_ONE_TEST_NETNS=1`` re-runs the whole script inside a loopback-only network
namespace (``unshare -rn``, ``lo`` up) before anything starts, as
``scripts/run-tests.sh`` does: Chromium under WSL mirrored networking otherwise
aborts loopback requests with ``ERR_NETWORK_CHANGED``. Here it stays opt-in: this is a capture
tool, not a test run, so unlike ``run-tests.sh`` it isolates only when the variable is ``1``.

    THE_ONE_TEST_NETNS=1 .venv/bin/python scripts/ui_capture.py --out DIR
    .venv/bin/python scripts/ui_capture.py --list
    .venv/bin/python scripts/ui_capture.py --keep-running   # seed, print, leave it up

MCP surfaces (M31 F5 L01) need real MCP servers: when one is selected the tool also
starts three fixture servers (``tests/fixtures/mcp/rich_http_server.py``: a rich HTTP server, a
legacy-handshake one and a bare-401 one) as subprocesses on free loopback ports it reads back
(never 8484, 8485, 8491 or the instance's own port), seeds seven MCP servers, and stops every
child by its recorded PID in a ``finally``. This process still never imports ``the_one`` or
``mcp``.

``--keep-running`` (M31 F4 L01) starts the scratch instance, seeds it with the same
realistic data the captures use, prints its URL, port, data dir, PID and credential file,
and exits WITHOUT stopping the instance (the HAT reuses that seed; stop it by the printed
PID). It is the same instance under the same safety refusals, and it never re-runs in a
network namespace (a browser outside it could not reach the server).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parent.parent
MIN_PORT = 8490
FORBIDDEN_PORTS = {
    8484: "the operator's production instance",
    8485: "the Flight Director's preview instance",
}
# Fixture MCP servers (M31 F5 L01) never bind these: the two protected ports plus 8491, the
# Flight Director's long-lived scratch instance. (Inside the namespace 8491 is invisible, so
# this is policy, not a collision check.)
FIXTURE_FORBIDDEN_PORTS = {**FORBIDDEN_PORTS, 8491: "another session's long-lived scratch instance"}
NETNS_SENTINEL = "THE_ONE_UI_CAPTURE_IN_NETNS"
VIEWPORT = {"width": 1280, "height": 900}  # the first of SIZES (kept for the manifest)
# Every surface is captured at both widths (M31 F4): file names end --<theme>--<width>.
SIZES: dict[int, dict[str, int]] = {
    1280: {"width": 1280, "height": 900},
    1024: {"width": 1024, "height": 768},
    # The desktop minimum window and the 640px a half-screen gets at 1280 (sortie 21 DD9). The
    # default --widths stays 1280,1024; ask for these with --widths 624,640.
    640: {"width": 640, "height": 360},
    624: {"width": 624, "height": 321},
}
DEFAULT_WIDTHS = (1280, 1024)
# The scratch server's own system zone (tzlocal reads TZ), pinned so system mode is
# the same on every host. The browser zone is pinned per surface (Surface.tz).
SERVER_TZ = "America/Chicago"
# The operator zone the seed saves (zone mode); the default browser zone matches it so
# only the surfaces that mean to show the mismatch hint show it.
SEED_ZONE = "UTC"
THEMES = ("light", "dark")
FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc)
# The server stamps a plan token with the real clock; the capture rewrites the
# stamp so the "expires around" line is identical between runs (DD10 clock rule).
TOKEN_SET_AT = "2026-02-20T12:00:00+00:00"
TOKEN_EXPIRES_AROUND = "2027-02-20T12:00:00+00:00"
FIXED_CONSENT_URL = (
    "https://claude.ai/oauth/authorize?code=true&client_id=capture-fixed"
    "&response_type=code&state=capture-fixed-state&code_challenge=capture-fixed"
)

OLLAMA_CATALOG = {
    "models": [
        {"name": "llama3.2:1b", "size": 1321098329, "status": "ok"},
        {"name": "llama3.2:3b", "size": 2019377376, "status": "ok"},
        {"name": "nomic-embed-text", "size": 274302915, "status": "ok"},
    ]
}
# What the stubbed Ollama server reports: two installed models, one loaded.
OLLAMA_MODELS = [
    {"name": "llama3.2:1b", "size": 1321098329, "capabilities": ["completion", "tools"]},
    {"name": "llama3.2:3b", "size": 2019377376, "capabilities": ["completion"]},
    {"name": "nomic-embed-text", "size": 274302915, "capabilities": ["embedding"]},
]
OLLAMA_RUNNING = [{"name": "llama3.2:1b", "size": 1321098329, "size_vram": 1500000000}]
GENERIC_MODELS = [
    {"id": "model-one", "name": "model-one"},
    {"id": "model-two", "name": "model-two"},
]

# type -> (display name, POST body fields). Dummy keys and URLs only.
PROVIDERS: dict[str, tuple[str, dict]] = {
    "ollama": ("Capture Ollama", {"base_url": "http://127.0.0.1:11434"}),
    "openai-compatible": (
        "Capture OpenAI-compatible",
        {"base_url": "http://127.0.0.1:1234/v1", "api_key": "sk-capture-dummy"},
    ),
    "openai": ("Capture OpenAI", {"base_url": "https://api.openai.com/v1", "api_key": "sk-dummy"}),
    "anthropic": (
        "Capture Anthropic",
        {"base_url": "https://api.anthropic.com", "api_key": "sk-ant-dummy"},
    ),
    "anthropic-plan": ("Capture Claude Plan", {"base_url": "https://api.anthropic.com"}),
    "anthropic-plan-token": (
        "Capture Claude Token",
        {"base_url": "https://api.anthropic.com", "api_key": "sk-ant-oat01-capture-dummy"},
    ),
    "openrouter": (
        "Capture OpenRouter",
        {"base_url": "https://openrouter.ai/api/v1", "api_key": "sk-or-dummy"},
    ),
    "mock": (
        "Capture Mock",
        {"base_url": "http://mock.invalid", "config": {"models": ["mock-default", "mock-large"]}},
    ),
}
FLASH_PROVIDER = (
    "Capture Flash demo",
    {"base_url": "http://mock.invalid", "config": {"models": ["mock-default"]}},
)


class CaptureError(Exception):
    """A refusal or environment failure; the message goes to stderr, exit 2."""


# ── Safety ───────────────────────────────────────────────────────────────────


def _inside_or_equal(path: Path, root: Path) -> bool:
    path, root = path.resolve(), root.resolve()
    return path == root or root in path.parents


def check_capture_safety(
    port: int,
    data_dir: Path,
    out_dir: Path,
    default_dir: Path,
    env_data_dirs: list[Path],
    repo_root: Path,
) -> None:
    """Raise CaptureError when the run would touch a protected port, data
    directory or the repo. All path comparisons happen after ``resolve()``."""
    if port in FORBIDDEN_PORTS:
        raise CaptureError(f"refusing port {port}: that is {FORBIDDEN_PORTS[port]}.")
    if port < MIN_PORT:
        raise CaptureError(f"refusing port {port}: capture instances use {MIN_PORT} or higher.")
    protected = [("the default data directory", default_dir)]
    protected += [("a THE_ONE_DATA_DIR from the environment or .env", d) for d in env_data_dirs]
    for label, protected_dir in protected:
        if _inside_or_equal(data_dir, protected_dir) or _inside_or_equal(protected_dir, data_dir):
            raise CaptureError(
                f"refusing data directory {data_dir}: it is, is inside, or contains {label} "
                f"({protected_dir}). Use a scratch directory."
            )
    if _inside_or_equal(out_dir, repo_root):
        raise CaptureError(
            f"refusing --out {out_dir}: it is inside the repo ({repo_root}). Captures are "
            "local evidence and are never committed; write them outside the repo."
        )


def check_fixture_port(port: int, instance_port: int) -> None:
    """Raise CaptureError when a fixture MCP server bound a port it must never use: 8484, 8485,
    8491 or the scratch instance's own port. (A port-0 bind makes this a belt-and-braces check.)"""
    if port in FIXTURE_FORBIDDEN_PORTS:
        raise CaptureError(
            f"refusing fixture port {port}: that is {FIXTURE_FORBIDDEN_PORTS[port]}."
        )
    if port == instance_port:
        raise CaptureError(f"refusing fixture port {port}: that is the scratch instance's port.")


def collect_env_data_dirs(environ: dict[str, str], repo_root: Path) -> list[Path]:
    """THE_ONE_DATA_DIR values from the environment and the repo's ``.env``, parsed
    as text (the app's settings are never imported in this process)."""
    found: list[Path] = []
    value = environ.get("THE_ONE_DATA_DIR")
    if value:
        found.append(Path(value).expanduser())
    env_file = repo_root / ".env"
    if env_file.is_file():
        for raw in env_file.read_text(errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :].lstrip()
            key, sep, val = line.partition("=")
            if sep and key.strip() == "THE_ONE_DATA_DIR":
                val = val.strip().strip("'\"")
                if val:
                    found.append(Path(val).expanduser())
    return found


def _load_probe():
    spec = importlib.util.spec_from_file_location(
        "webkitgtk_probe", REPO_ROOT / "scripts" / "webkitgtk_probe.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def default_data_dir() -> Path:
    """The platformdirs default, derived by the app itself (never a literal)."""
    probe = _load_probe()
    try:
        return probe.default_data_dir()
    except probe.ProbeError as exc:
        raise CaptureError(str(exc)) from exc


# ── Surface table ────────────────────────────────────────────────────────────


@dataclass
class Ctx:
    """What a surface's prepare step can use."""

    page: object
    base_url: str
    ids: dict[str, str]  # provider type -> id; "flash" -> flash-demo provider id
    theme: str
    token: str = ""
    # Per-capture scratch shared by a surface's ``setup`` and ``prepare`` (the socket script).
    state: dict = field(default_factory=dict)


@dataclass
class Surface:
    name: str
    hash: str  # may contain {type} / {flash} placeholders resolved from ids
    ready: str  # CSS selector for the settled state
    description: str
    prepare: Callable[[Ctx], None] | None = None
    shot: str | None = None  # CSS selector of an element to shoot instead of the viewport
    stubs: tuple[str, ...] = ("models",)
    skipped: str | None = None
    tz: str = "UTC"  # the browser's time zone for this surface
    # Undoes server-side state the surface changed (called with base, token, ids after
    # EVERY theme/width capture, so the next one starts clean).
    restore: Callable[[str, str, dict[str, str]], None] | None = None
    # The widths this surface is taken at, intersected with --widths (None: all of them).
    widths: tuple[int, ...] | None = None
    # True: needs the MCP fixture servers and seed_mcp() (only then are they started).
    needs_mcp: bool = False
    # True: needs seed_chat() (providers, agents and dated sessions) and, for the instance, a
    # purge interval so long that no retention sweep runs during the capture (M31 F6 L01).
    needs_chat: bool = False
    # Called as ``setup(page, state)`` after the fixed clock and the provider routes and BEFORE
    # ``goto``: the only place a WebSocket route can be installed (M31 F6 L01).
    setup: Callable[[object, dict], None] | None = None


def widths_for(s: Surface, requested: list[int]) -> list[int]:
    """The widths to take ``s`` at: ``--widths`` intersected with the surface's own list."""
    return [w for w in requested if s.widths is None or w in s.widths]


def _ollama_stubs(page) -> None:
    page.route(
        "**/api/providers/*/models",
        lambda r: r.fulfill(json=OLLAMA_MODELS) if r.request.method == "GET" else r.continue_(),
    )
    page.route("**/api/providers/*/models/status", lambda r: r.fulfill(json=OLLAMA_RUNNING))


def _stub_test(status: str, detail: str):
    def prepare(ctx: Ctx) -> None:
        ctx.page.route(
            "**/api/providers/*/test",
            lambda r: r.fulfill(json={"status": status, "detail": detail}),
        )
        ctx.page.locator('[data-testid="test-connection-btn"]').click()
        result = ctx.page.locator(
            '[data-testid="provider-test-result"]:not([data-state="pending"])'
        )
        result.wait_for(timeout=10000)
        result.scroll_into_view_if_needed()

    return prepare


def _plan_awaiting_code(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-testid="plan-signin-btn"]').click()
    page.locator('[data-testid="plan-signin-consent"]').wait_for(timeout=10000)
    # The authorize URL carries a random state and challenge; pin it.
    page.evaluate(
        "u => { const i = document.querySelector('[data-testid=\"plan-signin-url\"]');"
        " if (i) i.value = u; }",
        FIXED_CONSENT_URL,
    )
    for extra in page.context.pages:  # the aborted claude.ai popup, if one opened
        if extra is not page:
            extra.close()


def _stub_mcp_tools(page) -> None:
    page.route(
        "**/api/mcp-sources/*/test/connect",
        lambda r: r.fulfill(
            json={
                "status": "ok",
                "tools": [{"name": n, "description": d} for n, d in CAPTURE_MCP_TOOLS],
            }
        ),
    )


def _mcps_expanded(ctx: Ctx) -> None:
    _stub_mcp_tools(ctx.page)
    ctx.page.locator(f'[data-testid="mcp-source-expand-{ctx.ids["mcpsrc"]}"]').click()
    ctx.page.locator('[data-testid^="mcp-tool-toggle-"]').first.wait_for(timeout=10000)


def _tools_override_open(ctx: Ctx) -> None:
    page = ctx.page
    tile = page.locator('.ui-group-tile[data-category="Filesystem"]')
    tile.locator(".ui-group-tile-expand").click()
    panel = page.locator('details.ui-tool-row[data-tool="read_file"]')
    panel.locator(".ui-tool-row-affordance").click()
    panel.locator(
        '.chip-list-editor[data-tool-override-field="path_denylist"] .chip'
    ).first.wait_for(timeout=10000)
    panel.scroll_into_view_if_needed()


def _routines_form_open(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-testid="routine-row"]').first.wait_for(timeout=15000)
    page.locator('[data-testid="routines-new-btn"]').click()
    page.locator('[data-testid="routine-form"]').wait_for(timeout=10000)
    page.locator('[data-testid="routine-form-name"]').fill("Friday digest")
    page.locator('[data-testid="routine-form-prompt"]').fill("List the week's open questions.")
    page.locator('[data-testid="routine-form-repeat"]').select_option("weekday")
    page.locator('[data-testid="routine-form"]').scroll_into_view_if_needed()
    _mask(page)


def _self_config_expanders_open(ctx: Ctx) -> None:
    """Open the Routines card's two expanders (collapsed on arrival, M33 F4 L06)."""
    page = ctx.page
    for testid in ("self-config-routines-waiting", "self-config-routines-history-details"):
        details = page.locator(f'[data-testid="{testid}"]')
        details.wait_for(timeout=15000)
        if details.get_attribute("open") is None:
            details.locator("> summary").click()
    _mask(page)


def _admin_tool_chips(ctx: Ctx) -> None:
    ctx.page.locator(".chip-list-editor .chip").first.wait_for(timeout=10000)


def _flash_after_save(ctx: Ctx) -> None:
    page = ctx.page
    page.locator("#pf-name").fill("Capture Flash demo (edited)")
    save = page.locator('[data-testid="save-provider-btn"]')
    save.click()
    page.locator(".app-flash.visible").wait_for(timeout=10000)


# ── Library surfaces (Mission 31 Flight 3, DD2) ──────────────────────────────

# MASK RULE (M31 F4 L01): a run-to-run value is replaced by a FIXED value of the SAME
# SHAPE, never by a label. A timestamp stays a timestamp in its real format (an ISO
# string stays an ISO string, a "Mar 1, 3:04 PM" stays that form), a duration keeps its
# unit, a score keeps its digit count, a pairing code keeps its length and character
# class. Replacing a whole element's text with a label ("Indexed (time masked)") hid the
# exact text the operator later objected to (Flight 3 debrief). Matching is done per text
# node inside known containers, so child structure is untouched; the observer re-applies
# the masks after a poll repaints. The run id inside the scratch folder path is pinned.
MASK_JS = r"""
() => {
  const MON = '(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)';
  const TIME_RULES = [
    [/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?/g,
      (m, frac, zone) => '2026-03-01T12:00:00' + (frac ? '.' + '0'.repeat(frac.length - 1) : '')
        + (zone || '')],
    [/\b(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day, [A-Z][a-z]+ \d{1,2}, \d{4}/g,
      () => 'Sunday, March 1, 2026'],
    [/\d{4}-\d{2}-\d{2}(?!T)/g, () => '2026-03-01'],
    [new RegExp('\\b(' + MON + ') \\d{1,2}(, \\d{4})?', 'g'),
      (m, mon, yr) => 'Mar 1' + (yr ? ', 2026' : '')],
    [/(?<![\dT+:-])\b\d{1,2}:\d{2}(:\d{2})?( ?[AP]M)?/g,
      // The meridiem is pinned too ("PM", the spacing kept): the real one flips with the
      // time of day the capture runs, which read as a difference between two runs.
      (m, sec, ap) => '12:00' + (sec ? ':00' : '') + (ap ? (/^ /.test(ap) ? ' ' : '') + 'PM' : '')],
    [/\b\d+(\.\d+)?( ?ms)\b/g,
      (m, frac, unit) => (frac ? '120.5' : '120') + unit],
  ];
  const DIGITS = [/\d/g, () => '0'];
  const TIME = [
    '.kb-item-indexed-at', '.kb-folder-indexed-at', '[data-testid="kb-item-indexed-at"]',
    '.connector-pairing-expiry', '[data-testid="connector-pairing-expiry"]',
    '[data-testid^="date-time-preview"]', '[data-testid="date-time-status"]',
    '[data-testid="routine-next"]', '[data-testid="routine-last"]',
  ].join(', ');
  const SCORE = '.kb-search-hit-score, [data-testid="kb-search-hit-score"]';
  const CODE = '[data-testid="connector-pairing-code"]';
  const HEX = '0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d';
  // The run id sits in the scratch folder path: pin everything up to library-docs.
  const PATHS = '.kb-folder-path, [data-testid="kb-folder-path"], '
    + '.kb-search-hit-path, [data-testid="kb-search-hit-path"], '
    + '[data-testid="kb-panel-file-path"], .kb-item-path, [data-testid="kb-item-path"], '
    + '[data-testid="kb-item-full-path"]';
  // MCP surfaces (M31 F5 L01): a fixture server's loopback port and the run id inside the
  // scratch path vary per run; each is replaced by a fixed value of the SAME length. The
  // "Last updated" line and the check's result keep their unit and digit count.
  const ANY_TEXT = [
    [/127\.0\.0\.1:(\d+)/g,
      (m, port) => '127.0.0.1:' + '49152'.padEnd(port.length, '0').slice(0, port.length)],
    [/(the-one-ui-capture\/)(\d{8}-\d{6}-)(\d+)/g,
      (m, dir, stamp, pid) => dir + '20260301-120000-' + '0'.repeat(pid.length)],
  ];
  const MCP_TIME = '[data-testid="mcp-tools-last-updated"], [data-testid="mcp-connection-result"]';
  const MCP_RELATIVE = [
    [/\d+ (?:second|minute|hour|day)s? ago/g, (m) => m.replace(/\d/g, '2')],
  ];
  const maskText = (str, rules) => {
    let out = str;
    for (const [re, fn] of rules) out = out.replace(re, fn);
    return out;
  };
  const eachText = (sel, rules) => {
    document.querySelectorAll(sel).forEach((n) => {
      if (n.tagName === 'INPUT') {
        const v = maskText(n.value, rules);
        if (v !== n.value) n.value = v;
        return;
      }
      const w = document.createTreeWalker(n, NodeFilter.SHOW_TEXT);
      let t;
      while ((t = w.nextNode())) {
        const v = maskText(t.nodeValue, rules);
        if (v !== t.nodeValue) t.nodeValue = v;
      }
    });
  };
  const apply = () => {
    document.querySelectorAll(PATHS).forEach((n) => {
      const t = n.textContent.replace(
        new RegExp('/[^ ]*?/library-docs'), '/home/capture/home/library-docs');
      if (t !== n.textContent) n.textContent = t;
    });
    eachText(TIME, TIME_RULES);
    // A routine's next run names a weekday that moves with the day the capture runs.
    eachText('[data-testid="routine-next"]',
      [[/^(?:Today|Tomorrow|Mon|Tue|Wed|Thu|Fri|Sat|Sun)/, () => 'Sun']]);
    eachText(MCP_TIME, TIME_RULES.concat(MCP_RELATIVE));
    eachText('body', ANY_TEXT);
    document.querySelectorAll('input, textarea').forEach((n) => {
      const v = maskText(n.value, ANY_TEXT);
      if (v !== n.value) n.value = v;
    });
    document.querySelectorAll('[title], [aria-label], [data-value]').forEach((n) => {
      for (const a of ['title', 'aria-label', 'data-value']) {
        const cur = n.getAttribute(a);
        if (cur === null) continue;
        const v = maskText(cur, ANY_TEXT);
        if (v !== cur) n.setAttribute(a, v);
      }
    });
    eachText(SCORE, [DIGITS]);
    // The derived tool name carries the knowledge base's random 8-hex id.
    eachText('[data-testid^="agent-knowledge-row-"]',
      [[/(?<=_)[0-9a-f]{8}(?=__)/g, () => '1e6d8d9b']]);
    eachText(CODE, [[new RegExp('[0-9a-f]+', 'g'), (m) => HEX.slice(0, m.length)]]);
  };
  if (window.__captureMask) window.__captureMask.disconnect();
  window.__captureMask = new MutationObserver(apply);
  window.__captureMask.observe(
    document.body, {childList: true, subtree: true, characterData: true});
  apply();
}
"""

LIBRARY_FILES = {
    "harbour-notes.txt": (
        "The harbour pelican keeps the ledger of tides.\nTides rise twice a day.\n"
    ),
    "orchard.txt": "Orchard rows are numbered from the east gate.\nPick apples before the frost.\n",
    "recipes.md": "# Recipes\n\nBread needs flour, water and time.\nSoup needs patience.\n",
    "sub/readme.txt": "A nested file, so the folder lists a relative path.\n",
}
LIBRARY_QUERY = "pelican"


# Capture-only stylesheet (never product CSS): a blinking caret, a fading overlay scrollbar
# and any transition or animation make two captures of the same page differ by a few pixels.
DETERMINISM_CSS = (
    "*, *::before, *::after { caret-color: transparent !important; "
    "transition: none !important; animation: none !important; "
    "scrollbar-width: none !important; } "
    "*::-webkit-scrollbar { display: none !important; }"
)
# Software raster with grayscale text: GPU/LCD raster rounding made rounded-corner and text
# edges differ by a pixel level or two between runs.
CHROMIUM_DETERMINISM_ARGS = [
    "--disable-gpu",
    "--disable-lcd-text",
    "--font-render-hinting=none",
    "--disable-font-subpixel-positioning",
    "--force-color-profile=srgb",
    "--num-raster-threads=1",
    "--disable-partial-raster",
]
DETERMINISM_JS = (
    "(function () { function add() { if (document.getElementById('capture-determinism')) return; "
    "var s = document.createElement('style'); s.id = 'capture-determinism'; "
    "s.textContent = %s; (document.head || document.documentElement).appendChild(s); } "
    "try { add(); } catch (e) {} "
    "document.addEventListener('DOMContentLoaded', add); })();" % json.dumps(DETERMINISM_CSS)
)


def _mask(page) -> None:
    page.evaluate(MASK_JS)


def _kb_ready(ctx: Ctx) -> None:
    page = ctx.page
    _mask(page)
    page.locator('[data-testid="kb-status-count"][data-status="indexed"]').wait_for(timeout=30000)


def _kb_expand(ctx: Ctx) -> None:
    page = ctx.page
    _kb_ready(ctx)
    folder = page.locator('[data-testid="kb-folder-panel"]')
    folder.locator('[data-testid="kb-folder-summary"]').click()
    page.locator('[data-testid="kb-item-row"]').first.wait_for(state="visible", timeout=15000)
    _mask(page)


def _kb_item_menu(ctx: Ctx) -> None:
    _kb_expand(ctx)
    row = ctx.page.locator('[data-testid="kb-item-row"]').first
    row.locator('[data-testid="kb-item-menu-btn"]').click()
    row.locator('[data-testid="kb-item-menu"]').wait_for(state="visible", timeout=5000)


def _kb_chunks(ctx: Ctx) -> None:
    _kb_item_menu(ctx)
    ctx.page.locator('[data-testid="kb-item-chunks-btn"]').first.click()
    ctx.page.locator('[data-testid="kb-chunk-row"]').first.wait_for(timeout=15000)
    _mask(ctx.page)


def _kb_source(ctx: Ctx) -> None:
    _kb_item_menu(ctx)
    ctx.page.locator('[data-testid="kb-item-source-btn"]').first.click()
    ctx.page.locator('[data-testid="kb-source-text"]').wait_for(state="visible", timeout=15000)
    _mask(ctx.page)


def _kb_search(ctx: Ctx) -> None:
    page = ctx.page
    _kb_ready(ctx)
    page.locator('[data-testid="kb-search-input"]').fill(LIBRARY_QUERY)
    page.locator('[data-testid="kb-search-btn"]').click()
    page.locator('[data-testid="kb-search-hit"]').first.wait_for(timeout=20000)
    _mask(page)
    page.locator('[data-testid="kb-search-hit"]').first.scroll_into_view_if_needed()


def _kb_status(ctx: Ctx) -> None:
    page = ctx.page
    _kb_ready(ctx)
    page.locator('[data-testid="kb-reindex-all-btn"]').click()
    # Wait through the re-index on the API, then for the page's own poll to repaint.
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        st = _api(ctx.base_url, ctx.token, "GET", f"/api/knowledge-bases/{ctx.ids['kbl']}/status")
        if st["indexer"] == "idle" and st["items"].get("indexed") == len(LIBRARY_FILES):
            break
        time.sleep(0.5)
    else:
        raise CaptureError(f"kb-status: re-index did not settle: {st}")
    page.get_by_test_id("kb-indexer-state").filter(has_text="idle").wait_for(timeout=15000)
    _mask(page)
    page.locator('[data-testid="kb-status-summary"]').scroll_into_view_if_needed()


def _kb_danger_armed(ctx: Ctx) -> None:
    page = ctx.page
    _kb_ready(ctx)
    btn = page.locator(".danger-zone .delete-btn").first
    btn.scroll_into_view_if_needed()
    btn.click()
    page.locator(".danger-zone .confirm-delete").first.wait_for(timeout=5000)


def _connector_new(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('select[data-field="type"]').select_option("stub")
    page.locator('input[data-field="name"]').fill("Capture stub connector")


def _connector_edit(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-testid="connector-doctor-btn"]').click()
    page.locator('[data-testid="connector-doctor-result"]:not(:empty)').wait_for(timeout=15000)
    page.locator('[data-testid="connector-pairing-btn"]').click()
    page.locator('[data-testid="connector-pairing-code"]').wait_for(timeout=15000)
    _mask(page)
    page.locator('[data-testid="connector-pairing-result"]').scroll_into_view_if_needed()


# ── Settings surfaces (Mission 31 Flight 4, DD2) ─────────────────────────────

READ_FILE_ALLOWLIST = (
    "/home/capture/workspaces/project-archive/documentation/reference"
    "/yearly/2026/quarter-one/drafts/a"
)
assert len(READ_FILE_ALLOWLIST) == 97
READ_FILE_SIZE_CAP = 262_144  # "256KB", not the 1MB default
# Disabled globally in the seed so the Built-in tools grid shows off tiles.
GLOBALLY_DISABLED_TOOLS = ("grep", "python_exec")
SEED_KNOWLEDGE_SETTINGS = {
    "chunking": {"size_chars": 1800, "overlap_chars": 300},
    "monitoring": {"watch_enabled": False, "reconcile_interval_seconds": 900},
}
# The stubbed Test results (a real fetch cannot succeed under netns). Durations are
# fixed; the page prints them as "(142 ms)".
STUB_TEST_REFUSED = {
    "output": "[error] [constraint] host 'example.com' is not in the fetch allowlist",
    "elapsed_ms": 3.0,
    "outcome": "blocked",
}
STUB_TEST_OK = {
    "output": "<!doctype html><html><head><title>Example Domain</title></head>"
    "<body><h1>Example Domain</h1><p>This domain is for use in documentation.</p>"
    "</body></html>",
    "elapsed_ms": 142.0,
    "outcome": "ok",
}


def _put_time_settings(base: str, token: str, mode: str, zone: str | None = SEED_ZONE) -> None:
    _api(base, token, "PUT", "/api/time-settings", {"mode": mode, "zone": zone})


def _restore_zone_mode(base: str, token: str, ids: dict[str, str]) -> None:
    _put_time_settings(base, token, "zone")


def _restore_knowledge_settings(base: str, token: str, ids: dict[str, str]) -> None:
    _api(base, token, "PUT", "/api/knowledge-settings", SEED_KNOWLEDGE_SETTINGS)


def _datetime_system(ctx: Ctx) -> None:
    _put_time_settings(ctx.base_url, ctx.token, "system")
    ctx.page.reload()
    ctx.page.locator('[data-testid="date-time-mode-system"]').wait_for(timeout=15000)
    ctx.page.locator('[data-testid="date-time-preview-clock"]:not(:empty)').wait_for(timeout=15000)
    _mask(ctx.page)


def _datetime_ready(ctx: Ctx) -> None:
    ctx.page.locator('[data-testid="date-time-zone-row"]').first.wait_for(timeout=15000)
    ctx.page.locator('[data-testid="date-time-preview-clock"]:not(:empty)').wait_for(timeout=15000)
    _mask(ctx.page)


def _datetime_search(ctx: Ctx) -> None:
    page = ctx.page
    _datetime_ready(ctx)
    page.locator('[data-testid="date-time-search"]').fill("ber")
    page.wait_for_timeout(600)
    page.locator('[data-testid="date-time-zone-row"]').first.wait_for(timeout=10000)
    _mask(page)


def _prompts_ready(ctx: Ctx) -> None:
    page = ctx.page
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-testid=\"date-prompt-content\"]');"
        " return e && e.textContent.trim() && !/loading|failed/i.test(e.textContent); }",
        timeout=15000,
    )
    page.locator('[data-testid^="platform-section-"]').first.wait_for(timeout=15000)


def _encryption_armed(ctx: Ctx) -> None:
    ctx.page.locator('[data-testid="rotate-key-btn"]').click()
    ctx.page.locator('[data-testid="rotate-key-btn"].confirm-delete').wait_for(timeout=5000)


def _encryption_staged(ctx: Ctx) -> None:
    page = ctx.page
    # The real rotation re-encrypts every stored secret: never run it. Stub the route.
    page.route(
        "**/api/encryption/rotate",
        lambda r: r.fulfill(
            json={"status": "rotated", "key_file": "staged", "providers": "8"},
        ),
    )
    btn = page.locator('[data-testid="rotate-key-btn"]')
    btn.click()
    page.locator('[data-testid="rotate-key-btn"].confirm-delete').wait_for(timeout=5000)
    btn.click()
    page.locator('[data-testid="rotate-result"][data-state="warning"]').wait_for(timeout=10000)


def _tools_tab(tab: str):
    def prepare(ctx: Ctx) -> None:
        ctx.page.locator(f'[data-testid="tab-{tab}"]').click()
        ctx.page.locator(f'#tools-panel-{tab} [data-testid="tool-card"]').first.wait_for(
            state="visible", timeout=10000
        )

    return prepare


def _tool_editor_ready(ctx: Ctx) -> None:
    ctx.page.locator('[data-testid="save-tool-btn"]').wait_for(timeout=15000)
    ctx.page.wait_for_timeout(300)


def _tool_fetch_url_error(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-field="redirect_cap"]').fill("-3")
    page.locator('[data-testid="save-tool-btn"]').click()
    page.locator(
        '[data-field="redirect_cap"][aria-invalid="true"], '
        ".tools-editor-field .field-error:not([hidden])"
    ).first.wait_for(timeout=10000)


def _tool_test(payload: dict):
    def prepare(ctx: Ctx) -> None:
        page = ctx.page
        page.route(
            "**/api/tools/configs/fetch_url/test",
            lambda r: r.fulfill(json=payload),
        )
        page.locator('[data-testid="test-tool-btn"]').click()
        page.locator(
            '[data-testid="test-result"][data-state="success"], '
            '[data-testid="test-result"][data-state="warning"]'
        ).first.wait_for(timeout=10000)
        page.locator('[data-testid="test-tool-btn"]').scroll_into_view_if_needed()

    return prepare


def _tool_web_search_searxng(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-field="search_backend"]').select_option("searxng")
    page.locator('[data-field="searxng_base_url"]').wait_for(state="visible", timeout=5000)


KS_SIZE = '[data-testid="knowledge-size-chars-input"]'
KS_OVERLAP = '[data-testid="knowledge-overlap-chars-input"]'
KS_INTERVAL = '[data-testid="knowledge-reconcile-interval-input"]'


def _knowledge_ready(ctx: Ctx) -> None:
    ctx.page.wait_for_function(
        "() => { const i = document.querySelector('[data-testid=knowledge-size-chars-input]');"
        " return i && i.value !== ''; }",
        timeout=15000,
    )


def _knowledge_invalid(ctx: Ctx) -> None:
    page = ctx.page
    _knowledge_ready(ctx)
    page.locator(KS_SIZE).fill("50")
    page.locator(KS_OVERLAP).fill("5000")
    page.locator(KS_INTERVAL).fill("2")
    page.locator(KS_INTERVAL).press("Tab")
    page.locator('[data-testid="knowledge-size-chars-error"]').wait_for(timeout=5000)


def _knowledge_saved(ctx: Ctx) -> None:
    page = ctx.page
    _knowledge_ready(ctx)
    page.locator(KS_SIZE).fill("2000")
    page.locator(KS_OVERLAP).fill("200")
    page.locator(KS_INTERVAL).fill("600")
    page.locator('[data-testid="knowledge-settings-save-btn"]').click()
    page.locator('[data-testid="knowledge-settings-flash"] .ui-status').wait_for(timeout=10000)


SURFACES: list[Surface] = []
for _type in PROVIDERS:
    SURFACES.append(
        Surface(
            name=f"provider-edit-{_type}",
            hash=f"#library/providers/{{{_type}}}",
            ready='[data-testid="save-provider-btn"]',
            description=f"Provider editor, edit mode, {_type}",
            stubs=("ollama",) if _type == "ollama" else ("models",),
        )
    )
SURFACES += [
    Surface(
        "provider-create",
        "#library/providers/~new",
        '[data-testid="save-provider-btn"]',
        "Provider editor, create mode",
    ),
    Surface(
        "ollama-models-panel",
        "#library/providers/{ollama}",
        ".ui-model-row",
        "Ollama models panel: one loaded, two available, stubbed",
        shot=".provider-models",
        stubs=("ollama",),
    ),
    Surface(
        "provider-test-ok",
        "#library/providers/{openai-compatible}",
        '[data-testid="test-connection-btn"]',
        "Provider Test result, ok (stubbed)",
        prepare=_stub_test("ok", "Connected: 2 models available"),
    ),
    Surface(
        "provider-test-failed",
        "#library/providers/{openai-compatible}",
        '[data-testid="test-connection-btn"]',
        "Provider Test result, failed (stubbed)",
        prepare=_stub_test("error", "Connection refused: http://127.0.0.1:1234/v1"),
    ),
    Surface(
        "plan-signin-awaiting-code",
        "#library/providers/{anthropic-plan}",
        '[data-testid="plan-signin-btn"]',
        "Claude Plan (OAuth) sign-in block, awaiting the pasted code",
        prepare=_plan_awaiting_code,
        shot=".admin-pf-plan-signin",
    ),
    Surface(
        "plan-token-expiry",
        "#library/providers/{anthropic-plan-token}",
        '[data-testid="provider-token-expiry"]',
        "Claude Plan (Token) editor with the 'expires around' line (stamp and clock pinned)",
    ),
    Surface(
        "flash-after-save",
        "#library/providers/{flash}",
        '[data-testid="save-provider-btn"]',
        "The flash shown after a Save",
        prepare=_flash_after_save,
    ),
    Surface(
        "agent-general",
        "#agents/{agent}/general",
        '[data-testid="tab-general"][aria-selected="true"]',
        "Agent editor, General tab (description, system prompt filled)",
    ),
    Surface(
        "agent-rules-and-notes",
        "#agents/{agent}/rules-and-notes",
        '[data-testid="rules-row"]',
        "Agent editor, Rules and notes tab: two rules (one off), notes on, no notes",
    ),
    Surface(
        "agent-knowledge",
        "#agents/{agent}/knowledge",
        '[data-testid^="agent-knowledge-row-"]',
        "Agent editor, Knowledge tab: one knowledge base attached",
    ),
    Surface(
        "agent-mcps",
        "#agents/{agent}/tools",
        '[data-testid^="mcp-source-expand-"]',
        "Agent editor, Tools tab, MCP servers section: the source expanded, four tools (stubbed)",
        prepare=_mcps_expanded,
    ),
    Surface(
        "agent-tools",
        "#agents/{agent}/tools",
        '.ui-group-tile[data-category="Filesystem"]',
        "Agent editor, Built-in tools tab: Filesystem expanded, read_file Overrides open",
        prepare=_tools_override_open,
    ),
    Surface(
        "agent-routines",
        "#agents/{agent}/routines",
        '[data-testid="routine-row"]',
        "Agent editor, Routines tab: three routines (daily, weekly, interval off)",
    ),
    Surface(
        "agent-routines-form",
        "#agents/{agent}/routines",
        '[data-testid="routines-section"]',
        "Routines tab with the New routine form open: Weekly selected, Friday ticked",
        prepare=_routines_form_open,
    ),
    Surface(
        "agent-self-config-routines",
        "#agents/{agent}/self-configuration",
        '[data-testid="self-config-routines-waiting"]',
        "Agent editor, Self-configuration tab, Routines card: Routines on with approval, one "
        "pending create and one flagged routine applied, both expanders open (M33 F2 L5, F4 L06)",
        prepare=_self_config_expanders_open,
    ),
    Surface(
        "agent-self-configuration",
        "#agents/{agent}/self-configuration",
        '[data-testid="self-configuration-toggle-btn"]',
        "Agent editor, Self-configuration tab, enabled (no pending revision)",
    ),
    Surface(
        "agent-self-configuration-pending",
        "",
        "",
        "Self-configuration tab with a pending revision",
        skipped="a pending revision needs the agent to act (no operator API path creates one)",
    ),
    Surface(
        "agent-rules-and-notes-with-note",
        "",
        "",
        "Rules and notes tab with a kept note",
        skipped="notes are written only by the agent (no create route); seeding needs direct SQL",
    ),
    Surface(
        "admin-builtin-tool-editor",
        "#settings/tools/read_file",
        ".chip-list-editor",
        "Settings > Built-in tools, read_file editor (shared chip-list rules guard)",
        prepare=_admin_tool_chips,
    ),
    Surface(
        "library-start",
        "#library",
        '[data-testid="library-start"]',
        "Library start page: one card per type",
    ),
    Surface(
        "kb-new",
        "#library/knowledge/~new",
        '[data-testid="kb-create-name-input"]',
        "Knowledge base create form",
    ),
    Surface(
        "kb-detail",
        "#library/knowledge/{kbl}",
        '[data-testid="kb-folder-panel"]',
        "Knowledge base detail: folder expanded with its files",
        prepare=_kb_expand,
    ),
    Surface(
        "kb-item-menu",
        "#library/knowledge/{kbl}",
        '[data-testid="kb-folder-panel"]',
        "Knowledge base detail: an item's action menu open",
        prepare=_kb_item_menu,
    ),
    Surface(
        "kb-chunks",
        "#library/knowledge/{kbl}",
        '[data-testid="kb-folder-panel"]',
        "Knowledge base detail: the chunks panel of one item",
        prepare=_kb_chunks,
    ),
    Surface(
        "kb-source",
        "#library/knowledge/{kbl}",
        '[data-testid="kb-folder-panel"]',
        "Knowledge base detail: the extracted-source panel of one item",
        prepare=_kb_source,
    ),
    Surface(
        "kb-search",
        "#library/knowledge/{kbl}",
        '[data-testid="kb-folder-panel"]',
        "Knowledge base detail: search preview with hits (scores masked)",
        prepare=_kb_search,
    ),
    Surface(
        "kb-status",
        "#library/knowledge/{kbl}",
        '[data-testid="kb-folder-panel"]',
        "Knowledge base detail: status section after a full re-index",
        prepare=_kb_status,
    ),
    Surface(
        "kb-danger-armed",
        "#library/knowledge/{kbl}",
        '[data-testid="kb-folder-panel"]',
        "Knowledge base detail: the Danger Zone delete armed (first click)",
        prepare=_kb_danger_armed,
    ),
    Surface(
        "connector-new",
        "#library/connectors/~new",
        '[data-testid="connector-status-row"], select[data-field="type"]',
        "Connector create form, stub type chosen",
        prepare=_connector_new,
    ),
    Surface(
        "connector-edit",
        "#library/connectors/{conn}",
        '[data-testid="connector-doctor-btn"]',
        "Connector editor: doctor result, pairing code and two channel-map rows",
        prepare=_connector_edit,
    ),
    Surface(
        "mcp-consent-link",
        "",
        "",
        "The sign-in consent link in the MCP editor",
        skipped="leg 05's change is click feedback, which a static capture does not show",
    ),
]


def _settings(name, hash_, ready, description, **kw) -> Surface:
    return Surface(name, hash_, ready, description, **kw)


SURFACES += [
    _settings(
        "settings-appearance",
        "#settings/appearance",
        '[data-testid="theme-picker"]',
        "Settings > Appearance",
    ),
    _settings(
        "settings-datetime-system",
        "#settings/date-and-time",
        '[data-testid="date-time-mode-system"]',
        "Date and time, system mode (browser zone = server system zone)",
        prepare=_datetime_system,
        tz=SERVER_TZ,
        restore=_restore_zone_mode,
    ),
    _settings(
        "settings-datetime-zone",
        "#settings/date-and-time",
        '[data-testid="date-time-zone-row"]',
        "Date and time, zone mode with the zone list showing",
        prepare=_datetime_ready,
    ),
    _settings(
        "settings-datetime-search",
        "#settings/date-and-time",
        '[data-testid="date-time-search"]',
        "Date and time, a search with results",
        prepare=_datetime_search,
    ),
    _settings(
        "settings-datetime-mismatch",
        "#settings/date-and-time",
        '[data-testid="date-time-mismatch"]:not([hidden])',
        "Date and time, the mismatch hint (browser zone differs from the effective zone)",
        prepare=_datetime_ready,
        tz="Europe/Paris",
    ),
    _settings(
        "settings-prompts",
        "#settings/prompts",
        '[data-testid="platform-sections"]',
        "Settings > Prompts, full page",
        prepare=_prompts_ready,
    ),
    _settings(
        "settings-encryption",
        "#settings/encryption",
        '[data-testid="rotate-key-btn"]',
        "Settings > Encryption, default",
    ),
    _settings(
        "settings-encryption-armed",
        "#settings/encryption",
        '[data-testid="rotate-key-btn"]',
        "Settings > Encryption, Rotate armed (first click)",
        prepare=_encryption_armed,
    ),
    _settings(
        "settings-encryption-staged",
        "#settings/encryption",
        '[data-testid="rotate-key-btn"]',
        "Settings > Encryption, the staged-key warning (rotation route stubbed)",
        prepare=_encryption_staged,
    ),
    _settings(
        "settings-about",
        "#settings/about",
        '[data-testid="about-copy"]',
        "Settings > About, the loaded facts",
    ),
    _settings(
        "settings-startup",
        "#settings/startup",
        "#admin-startup-heading",
        "Settings > Startup (the dev server answers no_desktop, so no switch)",
    ),
    _settings(
        "settings-tools-filesystem",
        "#settings/tools",
        '[data-testid="tab-filesystem"]',
        "Built-in tools grid, Filesystem tab (grep disabled globally)",
        prepare=_tools_tab("filesystem"),
    ),
    _settings(
        "settings-tools-execution",
        "#settings/tools",
        '[data-testid="tab-execution"]',
        "Built-in tools grid, Execution tab (python_exec disabled globally)",
        prepare=_tools_tab("execution"),
    ),
    _settings(
        "settings-tool-read-file",
        "#settings/tools/read_file",
        ".chip-list-editor .chip",
        "read_file editor: 97-character allowlist path, 256KB read size, default denylist",
        prepare=_tool_editor_ready,
    ),
    _settings(
        "settings-tool-delete-file",
        "#settings/tools/delete_file",
        '[data-testid="save-tool-btn"]',
        "delete_file editor (the shared Filesystem fields)",
        prepare=_tool_editor_ready,
    ),
    _settings(
        "settings-tool-shell",
        "#settings/tools/shell",
        '[data-testid="save-tool-btn"]',
        "shell editor",
        prepare=_tool_editor_ready,
    ),
    _settings(
        "settings-tool-fetch-url-error",
        "#settings/tools/fetch_url",
        '[data-field="redirect_cap"]',
        "fetch_url editor with a validation error showing (redirect cap -3)",
        prepare=_tool_fetch_url_error,
    ),
    _settings(
        "settings-tool-fetch-url-refused",
        "#settings/tools/fetch_url",
        '[data-testid="test-tool-btn"]',
        "fetch_url, Test connection refused (stubbed)",
        prepare=_tool_test(STUB_TEST_REFUSED),
    ),
    _settings(
        "settings-tool-fetch-url-ok",
        "#settings/tools/fetch_url",
        '[data-testid="test-tool-btn"]',
        "fetch_url, Test connection ok (stubbed)",
        prepare=_tool_test(STUB_TEST_OK),
    ),
    _settings(
        "settings-tool-web-search",
        "#settings/tools/web_search",
        '[data-field="search_backend"]',
        "web_search with SearXNG selected (the show_if reveal)",
        prepare=_tool_web_search_searxng,
    ),
    _settings(
        "settings-tool-current-time",
        "#settings/tools/current_time",
        '[data-testid="editor-breadcrumb-link"]',
        "current_time editor (no configuration)",
    ),
    _settings(
        "settings-knowledge-default",
        "#settings/knowledge-indexing",
        KS_SIZE,
        "Knowledge indexing, seeded non-default values",
        prepare=_knowledge_ready,
    ),
    _settings(
        "settings-knowledge-invalid",
        "#settings/knowledge-indexing",
        KS_SIZE,
        "Knowledge indexing, field errors showing",
        prepare=_knowledge_invalid,
    ),
    _settings(
        "settings-knowledge-saved",
        "#settings/knowledge-indexing",
        KS_SIZE,
        "Knowledge indexing, after a Save",
        prepare=_knowledge_saved,
        restore=_restore_knowledge_settings,
    ),
]


# ── MCP editor surfaces (Mission 31 Flight 5, DD2) ───────────────────────────
#
# The before set for the flight: every state of the MCP server editor as it stands on `main`
# (the legs change the editor; these surfaces are re-run after them, so selectors that a leg
# retires are retargeted in that leg). Each state is produced by a REAL fixture server
# (seed_mcp): the connected ones by the check run once at seed time (it stores the tools cache
# the editor shows), a failed or rejected one by one Reconnect click in the surface's prepare
# (the reason is client-side state), Team calendar's sign-in states by a stubbed /test/connect
# answering auth_required, and a signed-in server by a changed answer of the list.

MCP_SIGNIN_URL = (
    "https://auth.example.com/oauth/authorize?client_id=the-one&state=capture-fixed"
    "&code_challenge=capture-fixed"
)
MCP_NAV_KEYS = ("mcp_stdio", "mcp_fail", "mcp_http", "mcp_legacy", "mcp_rej", "mcp_oauth")
MCP_STATUS_SETTLED = (
    "() => { const el = document.querySelector('[data-testid=\"mcp-connection-status\"]');"
    " const b = document.querySelector('[data-testid=\"mcp-reconnect-btn\"]');"
    " return !!el && el.dataset.mcpState !== 'connecting' && !!b && !b.ariaDisabled; }"
)


def _mcp_ready(ctx: Ctx) -> None:
    ctx.page.locator('[data-testid="mcp-connection-status"]').first.wait_for(state="attached")


def _mcp_reconnect(ctx: Ctx) -> None:
    """Click the page's Reconnect and wait for the result."""
    page = ctx.page
    page.locator('[data-testid="mcp-reconnect-btn"]').click()
    page.wait_for_function(MCP_STATUS_SETTLED, timeout=90000)
    details = page.locator('[data-testid="mcp-connection-error"] summary')
    if details.count():
        details.first.click()  # the raw text under "Technical details"


def _mcp_open_disclosures(ctx: Ctx) -> None:
    ctx.page.evaluate(
        "() => document.querySelectorAll('#main-content details').forEach(d => { d.open = true; })"
    )


def _mcp_dirty(ctx: Ctx) -> None:
    page = ctx.page
    page.locator("#mf-name").fill("Hello tools (local, edited)")
    add_row = page.locator('[data-testid="mcp-args-add-row-btn"]')
    if add_row.count():
        add_row.click()
        page.locator('[data-testid="mcp-args-input"]').last.fill("--verbose")
    page.locator('[data-testid="editor-unsaved"]').first.wait_for(state="attached")
    page.wait_for_timeout(200)


def _mcp_save_error(ctx: Ctx) -> None:
    page = ctx.page
    page.locator("#mf-name").fill("self-configuration")  # a reserved name: the server refuses
    page.locator('[data-testid="save-mcp-source-btn"]').click()
    page.locator("#main-content .editor-error:not(:empty)").first.wait_for(timeout=15000)


def _mcp_signed_in(ctx: Ctx) -> None:
    """Open the page again on a list that says every remote server is signed in."""
    page = ctx.page

    def answer(route) -> None:
        rows = route.fetch().json()
        for row in rows:
            if row["type"] == "streamable-http":
                row.update(oauth_active=True, has_access_token=True)
        route.fulfill(json=rows)

    page.route("**/api/mcp-sources", answer)
    page.reload()
    page.locator('[data-testid="mcp-sign-out-btn"]').wait_for(timeout=15000)


def _mcp_sign_out_armed(ctx: Ctx) -> None:
    _mcp_signed_in(ctx)
    button = '[data-testid="mcp-sign-out-btn"]'
    ctx.page.locator(button).click()
    ctx.page.locator(button + ".confirm-delete").wait_for(timeout=5000)


def _mcp_failed_dirty(ctx: Ctx) -> None:
    _mcp_reconnect(ctx)
    _mcp_dirty(ctx)


def _mcp_danger_armed(ctx: Ctx) -> None:
    btn = ctx.page.locator('[data-testid="delete-mcp-source-btn"]')
    btn.scroll_into_view_if_needed()
    btn.click()
    ctx.page.locator("#main-content .danger-zone .confirm-delete").first.wait_for(timeout=5000)


def _stub_signin(ctx: Ctx) -> None:
    """Team calendar's /test/connect answers auth_required with a pinned consent URL."""
    ctx.page.context.route("https://auth.example.com/**", lambda r: r.abort())
    ctx.page.on("popup", lambda p: p.close())
    ctx.page.route(
        "**/api/mcp-sources/*/test/connect",
        lambda r: r.fulfill(json={"status": "auth_required", "consent_url": MCP_SIGNIN_URL}),
    )


def _mcp_signin_manual(ctx: Ctx) -> None:
    _stub_signin(ctx)
    ctx.page.locator('[data-testid="mcp-reconnect-btn"]').click()
    ctx.page.locator('[data-testid="mcp-consent-link-url"]').wait_for(timeout=15000)
    ctx.page.wait_for_timeout(600)


def _mcp_signin_after_create(ctx: Ctx) -> None:
    page = ctx.page
    _stub_signin(ctx)
    page.locator("#mf-name").fill(MCP_TEMP_NAME)
    page.locator("#mf-type").select_option("streamable-http")
    page.locator("#mf-url").fill(f"http://127.0.0.1:{ctx.ids['mcp_dead_port']}/mcp")
    page.locator('[data-testid="save-mcp-source-btn"]').click()
    page.locator('[data-testid="mcp-sign-in-btn"]').wait_for(timeout=20000)


MCP_TEMP_NAME = "Capture temp server"


def _restore_mcp_temp(base: str, token: str, ids: dict[str, str]) -> None:
    """Delete the server a create-and-sign-in capture made, so the next one starts clean."""
    for row in _api(base, token, "GET", "/api/mcp-sources"):
        if row["name"] == MCP_TEMP_NAME:
            req = urllib.request.Request(
                f"{base}/api/mcp-sources/{row['id']}",
                method="DELETE",
                headers={"Authorization": f"Bearer {token}"},
            )
            urllib.request.urlopen(req, timeout=15).close()  # noqa: S310 - loopback


def _mcp_create_stdio(ctx: Ctx) -> None:
    ctx.page.locator("#mf-type").select_option("stdio")
    ctx.page.locator('[data-testid="mcp-command-runtime"]').wait_for(state="visible")


def _mcp_create_http(ctx: Ctx) -> None:
    ctx.page.locator("#mf-type").select_option("streamable-http")
    ctx.page.locator("#mf-url").wait_for(state="visible")


def _mcp_agent_tab_expanded(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-testid^="mcp-source-expand-"]').first.wait_for(timeout=15000)
    for key in ("mcp_http", "mcp_rej", "mcp_fail"):
        page.locator(f'[data-testid="mcp-source-expand-{ctx.ids[key]}"]').click()
    for key in ("mcp_http", "mcp_rej", "mcp_fail"):
        body = f'[data-testid="mcp-source-details-body-{ctx.ids[key]}"]'
        page.wait_for_function(
            "sel => { const b = document.querySelector(sel);"
            " return !!b && b.textContent.trim() !== '' && !b.querySelector('.loading'); }",
            arg=body,
            timeout=90000,
        )


def _ref_provider_long_error(ctx: Ctx) -> None:
    """A long editor error in a provider editor (A1's degenerate case): injected text."""
    ctx.page.evaluate(
        """(msg) => { const e = document.querySelector('#main-content .editor-error');
        if (e) e.textContent = msg; }""",
        LONG_EDITOR_ERROR,
    )


LONG_EDITOR_ERROR = (
    "'self-configuration' is reserved for the self-configuration surface; enable it from the "
    "owning agent's Self-configuration tab instead of creating or renaming an MCP source to "
    "this name."
)


def _ref_danger_armed(selector: str):
    def prepare(ctx: Ctx) -> None:
        btn = ctx.page.locator(selector)
        btn.scroll_into_view_if_needed()
        btn.click()
        ctx.page.locator("#main-content .danger-zone .confirm-delete").first.wait_for(timeout=5000)

    return prepare


_MCP_SAVE = '[data-testid="save-mcp-source-btn"]'


def _mcp(name, hash_, desc, ready=_MCP_SAVE, **kw) -> Surface:
    kw.setdefault("widths", (1280,))
    return Surface(name, hash_, ready, desc, needs_mcp=True, **kw)


def _ref(name, hash_, desc, ready, **kw) -> Surface:
    kw.setdefault("widths", (1280,))
    return Surface(name, hash_, ready, desc, **kw)


SURFACES += [
    _mcp(
        "mcp-create-empty",
        "#library/mcp/~new",
        "MCP editor, create form, nothing chosen yet",
        ready="#mf-type",
        widths=(1280, 1024),
    ),
    _mcp(
        "mcp-create-stdio",
        "#library/mcp/~new",
        "MCP editor, create form, stdio chosen (command, env table, sandbox)",
        ready="#mf-type",
        prepare=_mcp_create_stdio,
        widths=(1280, 1024),
    ),
    _mcp(
        "mcp-create-http",
        "#library/mcp/~new",
        "MCP editor, create form, streamable-http chosen (URL, headers table)",
        ready="#mf-type",
        prepare=_mcp_create_http,
        widths=(1280, 1024),
    ),
    _mcp(
        "mcp-edit-stdio",
        "#library/mcp/{mcp_stdio}",
        "MCP editor, Hello tools (local): connected stdio, 4 args (one 90 chars), env table "
        "(3 plain, 1 sensitive), network off, 2 writable paths (one 87 chars)",
        prepare=_mcp_ready,
        widths=(1280, 1024),
    ),
    _mcp(
        "mcp-edit-stdio-failed",
        "#library/mcp/{mcp_fail}",
        "MCP editor, Always fails (local): stdio, after a real check that errors",
        prepare=_mcp_reconnect,
    ),
    _mcp(
        "mcp-edit-failed-dirty",
        "#library/mcp/{mcp_fail}",
        "MCP editor, Always fails (local): failed, with unsaved changes ('Save to reconnect')",
        prepare=_mcp_failed_dirty,
    ),
    _mcp(
        "mcp-edit-http",
        "#library/mcp/{mcp_http}",
        "MCP editor, Docs search: connected streamable-http, headers table (1 plain, 1 sensitive)",
        prepare=_mcp_ready,
        widths=(1280, 1024),
    ),
    _mcp(
        "mcp-edit-http-open",
        "#library/mcp/{mcp_http}",
        "MCP editor, Docs search: tools, instructions and server-meta disclosures open",
        prepare=lambda ctx: (_mcp_ready(ctx), _mcp_open_disclosures(ctx)),
    ),
    _mcp(
        "mcp-edit-legacy",
        "#library/mcp/{mcp_legacy}",
        "MCP editor, Legacy wiki: connected through the older handshake",
        prepare=_mcp_ready,
    ),
    _mcp(
        "mcp-edit-rejected",
        "#library/mcp/{mcp_rej}",
        "MCP editor, Billing API: the server rejected the configured credentials (real check)",
        prepare=_mcp_reconnect,
    ),
    _mcp(
        "mcp-edit-signin",
        "#library/mcp/{mcp_oauth}",
        "MCP editor, Team calendar: sign in from Reconnect (connect stubbed)",
        prepare=_mcp_signin_manual,
    ),
    _mcp(
        "mcp-edit-signin-after-create",
        "#library/mcp/~new",
        "MCP editor, sign-in after create: the 'Sign in' button (connect stubbed)",
        ready="#mf-type",
        prepare=_mcp_signin_after_create,
        restore=_restore_mcp_temp,
    ),
    _mcp(
        "mcp-edit-dirty",
        "#library/mcp/{mcp_stdio}",
        "MCP editor, Hello tools: unsaved edits (name changed, one argument added)",
        prepare=_mcp_dirty,
    ),
    _mcp(
        "mcp-edit-save-error",
        "#library/mcp/{mcp_http}",
        "MCP editor, Docs search: a Save the server refuses (reserved name) shows its error",
        prepare=_mcp_save_error,
    ),
    _mcp(
        "mcp-edit-signed-in",
        "#library/mcp/{mcp_http}",
        "MCP editor, Docs search: connected and signed in (the sign-in stubbed)",
        prepare=_mcp_signed_in,
    ),
    _mcp(
        "mcp-edit-sign-out-armed",
        "#library/mcp/{mcp_http}",
        "MCP editor, Docs search: Sign out armed (first click; the sign-in stubbed)",
        prepare=_mcp_sign_out_armed,
    ),
    _mcp(
        "mcp-edit-danger-armed",
        "#library/mcp/{mcp_stdio}",
        "MCP editor, Hello tools: Delete armed (first click)",
        prepare=_mcp_danger_armed,
    ),
    _mcp(
        "agent-mcps-full",
        "#agents/{mcp_agent}/tools",
        "Agent editor, Tools tab, MCP section: Docs search, Billing API, Always fails (real tests)",
        ready='[data-testid^="mcp-source-expand-"]',
        prepare=_mcp_agent_tab_expanded,
    ),
    _mcp(
        "mcp-library-list",
        "#library",
        "Library list, MCP servers group (seven servers)",
        ready='[data-testid="mcp-source-card"]',
        shot='[data-testid="library-list"]',
    ),
    # Reference surfaces (A1, B7): the other editors' headers, long errors and danger zones.
    _ref(
        "ref-provider-long-error",
        "#library/providers/{openai-compatible}",
        "Provider editor header with a long editor error (injected text, A1's degenerate case)",
        '[data-testid="save-provider-btn"]',
        prepare=_ref_provider_long_error,
    ),
    _ref(
        "ref-provider-danger-armed",
        "#library/providers/{openai-compatible}",
        "Provider editor: Delete Provider armed (first click)",
        '[data-testid="save-provider-btn"]',
        prepare=_ref_danger_armed('[data-testid="delete-provider-btn"]'),
    ),
    _ref(
        "ref-connector-danger-armed",
        "#library/connectors/{conn}",
        "Connector editor: Delete Connector armed (first click)",
        '[data-testid="delete-connector-btn"]',
        prepare=_ref_danger_armed('[data-testid="delete-connector-btn"]'),
    ),
]
# The existing kb-detail, kb-danger-armed, provider-edit-* and connector-edit surfaces already
# show the other editors' headers and (for the knowledge base) the armed danger zone.


# ── Chat and model-picker surfaces (Mission 31 Flight 6, DD12) ───────────────

# What seed_chat() recorded (the session ids and the group each must land in) and what the
# Chats-list surface read back from the page; both go into the manifest.
CHAT_MANIFEST: dict = {}

CHAT_RICH_MD = """## Quarterly summary

Here is what I found. The `config.yaml` key is **deprecated**; see [the docs](https://example.com/docs/guide).

### Steps
1. Open the editor
2. Change the value
   - a nested bullet
3. Save

> Note: this blockquote spans a reasonably long line so the wrapping inside the reply can be seen.

| Name | Type | Used by | Description | Size | Updated | Owner |
|---|---|---|---|---|---|---|
| alpha | provider | 3 agents | A fairly long description cell that goes on for a while | 1.2 GB | 2026-10-01 | operations-team |
| beta-with-a-long-name | mcp | 0 | short | 12 MB | 2026-09-12 | nobody |

```python
def hello(name: str) -> str:
    return f"Hello, {name}! This line is deliberately long so the code block has to scroll sideways in a narrow reply."
```

Antidisestablishmentarianismsupercalifragilisticexpialidociouspneumonoultramicroscopicsilicovolcanoconiosis_with_more_characters_and_no_breaks_at_all_anywhere.

A bare URL: https://example.com/a/very/long/url/that/has/no/spaces/and/keeps/going/and/going/forever/and/ever
"""  # noqa: E501
CHAT_LONG_AGENT = "A very long agent name that keeps going to test truncation in ap"  # 64
CHAT_LONG_MODEL = "mock-large-model-with-a-very-long-identifier-v2-preview"
CHAT_RESEARCH = "Research assistant"
CHAT_STREAMER = "Streamer"
CHAT_STREAM_TEXT = (
    "Chunk one of a long streamed reply, which keeps arriving. "
    "Chunk two follows it with a little more text to read. "
    "Chunk three is where this capture stops, with no end in sight."
)
CHAT_ERROR_TEXT = "Agent error: could not reach the model provider (connection refused)."
CHAT_GROUP_LABELS = {
    "today": "Today",
    "yesterday": "Yesterday",
    "last7": "Last 7 days",
    "last30": "Last 30 days",
    "older": "Older",
}


def _chat_png() -> bytes:
    """A small valid PNG (a colour gradient) for the staged-image surfaces."""
    import struct
    import zlib

    w = h = 48
    raw = b"".join(
        b"\x00" + b"".join(bytes([(x * 5) % 256, 120, (y * 5) % 256]) for x in range(w))
        for y in range(h)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _ago(**delta) -> str:
    """An ISO timestamp relative to FIXED_NOW (never the real clock)."""
    return (FIXED_NOW - timedelta(**delta)).isoformat()


def _msg(role: str, content: str, at: str, **extra) -> dict:
    return {"role": role, "content": content, "created_at": at, **extra}


def _rich_history() -> list[dict]:
    t0 = FIXED_NOW - timedelta(minutes=25)

    def ts(m: int) -> str:
        return (t0 + timedelta(minutes=m)).isoformat()

    return [
        _msg("user", "Summarise the quarter, please. Include a table.", ts(0)),
        _msg(
            "assistant",
            "",
            ts(1),
            tool_calls=[
                {
                    "id": "c1",
                    "name": "read_file",
                    "arguments": {"path": "/home/user/reports/q3.md"},
                },
                {"id": "c2", "name": "fetch_url", "arguments": {"url": "https://example.com/q3"}},
            ],
            thinking=[
                {
                    "type": "thinking",
                    "thinking": "I will read the report first, then fetch the page.",
                    "signature": "s",
                }
            ],
        ),
        {
            "role": "tool",
            "content": "# Q3\nRevenue up 12%.\nCosts flat.",
            "tool_result": {
                "tool_call_id": "c1",
                "content": "# Q3\nRevenue up 12%.\nCosts flat.",
                "is_error": False,
            },
        },
        {
            "role": "tool",
            "content": "Error: connection refused (http://example.com/q3)",
            "tool_result": {
                "tool_call_id": "c2",
                "content": "Error: connection refused (http://example.com/q3)",
                "is_error": True,
            },
        },
        _msg(
            "assistant",
            CHAT_RICH_MD,
            ts(2),
            thinking=[
                {
                    "type": "thinking",
                    "thinking": "Now write the summary with a table.",
                    "signature": "s",
                }
            ],
            usage={"input_tokens": 150000, "output_tokens": 300},
        ),
        _msg("user", "Thanks! One more: a word with no breaks: " + "x" * 160, ts(3)),
        _msg("assistant", "Here it is: `" + "y" * 120 + "`", ts(4)),
    ]


def _peer_history() -> list[dict]:
    t0 = FIXED_NOW - timedelta(days=1, hours=1)

    def ts(m: int) -> str:
        return (t0 + timedelta(minutes=m)).isoformat()

    return [
        _msg(
            "user",
            "hey bot, what's the status of the build?",
            ts(0),
            peer_name="alice",
            channel_name="general",
        ),
        _msg("assistant", "The build is green.", ts(1)),
        _msg(
            "user",
            "and the deploy?",
            ts(2),
            peer_name="bob_the_builder_with_a_really_long_display_handle",
            channel_name="general",
        ),
        _msg(
            "assistant",
            "Deploy is scheduled for 5 PM. (operator-only note follows)",
            ts(3),
            visibility="operator",
        ),
        _msg("user", "Operator here: keep it short.", ts(4)),
        _msg("assistant", "Understood.", ts(5)),
    ]


def _short_history(at: str) -> list[dict]:
    return [_msg("user", "hi", at), _msg("assistant", "Sure. Done.", at)]


def seed_chat(base: str, token: str, ids: dict[str, str]) -> None:
    """The chat and model-picker seed (Flight 6 DD12). Mock providers (rich reply with thinking,
    streaming, slow), an unreachable openai-compatible provider at a dead loopback port, five
    agents (one with a long name), and sessions dated RELATIVE TO FIXED_NOW in SEED_ZONE so every
    Chats-list group shows. Records the sessions and their expected groups in CHAT_MANIFEST and
    asserts that every one is still listed (the retention purge must not have taken any)."""
    instance_port = int(base.rsplit(":", 1)[1])

    def mock(name: str, cfg: dict) -> str:
        cfg = dict(cfg)
        cfg.setdefault("models", ["mock-default", CHAT_LONG_MODEL])
        body = {"name": name, "type": "mock", "base_url": "http://mock.invalid", "config": cfg}
        return _api(base, token, "POST", "/api/providers", body)["id"]

    rich = mock(
        "Chat rich mock",
        {
            "response": {
                "content": CHAT_RICH_MD,
                "thinking": [
                    {"type": "thinking", "thinking": "Write the summary.", "signature": "s"}
                ],
            },
            "input_tokens": 150000,
        },
    )
    plain = mock("Chat plain mock", {"response": {"content": "Sure. Done."}, "input_tokens": 1200})
    stream = mock(
        "Chat streaming mock",
        {"response": {"content": ""}, "stream_chunks": ["Chunk. "] * 3, "delay_ms": 400},
    )
    slow = mock("Chat slow mock", {"response": {"content": "Finally."}, "delay_ms": 60000})
    broken = _api(
        base,
        token,
        "POST",
        "/api/providers",
        {
            "name": "Chat unreachable endpoint",
            "type": "openai-compatible",
            "base_url": f"http://127.0.0.1:{free_dead_port(instance_port)}/v1",
            "api_key": "sk-dummy",
        },
    )["id"]
    ids["chat_plain"] = plain
    agents = [
        (CHAT_RESEARCH, rich, "mock-default", "Answers questions with tables, code and links."),
        (
            CHAT_LONG_AGENT,
            plain,
            CHAT_LONG_MODEL,
            "An agent whose name is far too long, for truncation checks in the list, header, "
            "drawer and picker.",
        ),
        (CHAT_STREAMER, stream, "mock-default", "Streams a long reply slowly."),
        ("Slowpoke", slow, "mock-default", ""),
        ("Broken", broken, "gpt-4o", "Points at an endpoint that refuses connections."),
    ]
    for name, prov, model, desc in agents:
        _api(
            base,
            token,
            "POST",
            "/api/agents",
            {
                "name": name,
                "provider_config_id": prov,
                "llm_model": model,
                "system_prompt": "You are helpful.",
                "description": desc,
            },
        )
    ids["chat_research"] = quote(CHAT_RESEARCH, safe="")
    ids["chat_long_agent"] = quote(CHAT_LONG_AGENT, safe="")
    ids["chat_streamer"] = quote(CHAT_STREAMER, safe="")
    for text in (
        "Always answer in British English and keep replies under three hundred words.",
        "Cite sources.",
    ):
        _api(base, token, "POST", f"/api/agents/{ids['chat_research']}/rules", {"text": text})

    def session(key, agent, title, when, group, platform=None, messages=None):
        body = {
            "agent_name": agent,
            "title": title,
            "updated_at": when,
            "created_at": when,
            "platform": platform,
        }
        if messages is not None:
            body["messages"] = json.dumps(messages)
        sid = _api(base, token, "POST", "/api/chat/sessions", body)["id"]
        ids[key] = sid
        CHAT_MANIFEST.setdefault("sessions", {})[sid] = {
            "key": key,
            "title": title,
            "updated_at": when,
            "expected_group": CHAT_GROUP_LABELS[group],
        }

    at = _ago(minutes=20)
    session(
        "chat_s_rich",
        CHAT_RESEARCH,
        "Quarterly summary with tools",
        at,
        "today",
        messages=_rich_history(),
    )
    at = _ago(hours=2)
    session(
        "chat_s_long",
        CHAT_LONG_AGENT,
        "A very long session title that keeps going and going to see how the header and the "
        "list row truncate it",
        at,
        "today",
        messages=_short_history(at),
    )
    session(
        "chat_s_peer",
        CHAT_RESEARCH,
        "#general on Discord",
        _ago(days=1, hours=1),
        "yesterday",
        platform="discord",
        messages=_peer_history(),
    )
    at = _ago(days=3)
    session(
        "chat_s_week", CHAT_STREAMER, "Streaming test", at, "last7", messages=_short_history(at)
    )
    session("chat_s_untitled", "Broken", "", _ago(days=4), "last7")
    # An agent that never existed ("Ghost agent"): the foreign key was dropped, so the POST holds.
    at = _ago(days=5)
    session(
        "chat_s_ghost",
        "Ghost agent",
        "Chat with a deleted agent",
        at,
        "last7",
        messages=_short_history(at),
    )
    at = _ago(days=12)
    session("chat_s_month", None, "Default agent chat", at, "last30", messages=_short_history(at))
    at = _ago(days=60)
    session(
        "chat_s_old", CHAT_RESEARCH, "Old planning notes", at, "older", messages=_short_history(at)
    )
    listed = {s["id"] for s in _api(base, token, "GET", "/api/chat/sessions")}
    missing = [sid for sid in CHAT_MANIFEST["sessions"] if sid not in listed]
    if missing:
        raise CaptureError(f"seed_chat: sessions missing after seeding (purged?): {missing}")


class SocketScript:
    """One shared WebSocket helper for every live and sign-in surface. It connects the page's
    socket to the real server (so the join and its history are real), then:

    - ``processing``: rewrites the join reply to ``is_processing`` so Stop and the work
      group's "Working" line show, the way a turn in flight does;
    - ``empty_list``: blanks the session list frames (the empty and guidance states);
    - swallows every ``message`` and ``cancel`` the page sends, so nothing reaches the agent and
      no session is re-stamped with the real clock;
    - ``send(frame)`` injects a fixed frame (chunks, ``cancelled``, ``system``, ``auth_required``).
    """

    def __init__(self, processing: bool = False, empty_list: bool = False) -> None:
        self.processing = processing
        self.empty_list = empty_list
        self.pairs: list[tuple[object, object]] = []  # (page side, server side), per socket
        self.swallowed: list[str] = []

    def install(self, page) -> None:
        page.route_web_socket("**/ws", self._on_connect)

    def _on_connect(self, ws) -> None:
        server = ws.connect_to_server()
        self.pairs.append((ws, server))
        server.on_message(lambda message: ws.send(self._rewrite(message)))
        ws.on_message(lambda message: self._from_page(server, message))

    def _rewrite(self, message):
        try:
            data = json.loads(message)
        except (TypeError, ValueError):
            return message
        if not isinstance(data, dict):
            return message
        kind = data.get("type")
        if self.processing and kind == "session_joined":
            data["is_processing"] = True
            return json.dumps(data)
        if self.empty_list and kind in ("session_list", "sessions_changed"):
            data["sessions"] = []
            return json.dumps(data)
        return message

    def _from_page(self, server, message) -> None:
        try:
            data = json.loads(message)
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict) and ("message" in data or data.get("action") == "cancel"):
            self.swallowed.append(message if isinstance(message, str) else "<bytes>")
            return
        server.send(message)

    def send(self, frame: dict) -> None:
        """To every socket the page opened (the page ignores a superseded one's frames)."""
        for ws, _server in self.pairs:
            ws.send(json.dumps(frame))


def _chat_setup(processing=False, empty_list=False, oauth=False, empty_store=()):
    """A Surface.setup: runs after the clock and routes, before ``goto``."""

    def setup(page, state: dict) -> None:
        script = SocketScript(processing=processing, empty_list=empty_list)
        script.install(page)
        state["sock"] = script
        for name in empty_store:
            page.route(
                re.compile(rf".*/api/{name}(\?.*)?$"),
                lambda r: r.fulfill(json=[]) if r.request.method == "GET" else r.fallback(),
            )
        if empty_list:
            page.route(
                re.compile(r".*/api/chat/sessions(\?.*)?$"),
                lambda r: r.fulfill(json=[]) if r.request.method == "GET" else r.fallback(),
            )
        if oauth:
            page.add_init_script("window.open = function () { return null; };")
            page.route(
                "**/api/oauth/start",
                lambda r: r.fulfill(json={"status": "started"}),
            )

    return setup


CHAT_READY = '[data-testid="chat-header"]'
CHAT_MESSAGES = ".messages"


def _scroll_messages(page, where: str) -> None:
    js = {
        "top": "e => e.scrollTop = 0",
        "mid": "e => e.scrollTop = e.scrollHeight / 2.6",
        "bottom": "e => e.scrollTop = e.scrollHeight",
    }[where]
    page.locator(CHAT_MESSAGES).evaluate(js)


def _rich_scroll(where: str, open_disclosures: bool = False):
    def prepare(ctx: Ctx) -> None:
        page = ctx.page
        page.locator('[data-testid="message"]').first.wait_for(timeout=15000)
        if open_disclosures:
            page.evaluate(
                "() => document.querySelectorAll('.messages details').forEach(d => d.open = true)"
            )
        _scroll_messages(page, where)

    return prepare


def _picker_open(query: str | None):
    def prepare(ctx: Ctx) -> None:
        page = ctx.page
        page.locator('[data-testid="chats-new-btn"]').click()
        page.locator('[data-testid="agent-picker"]').wait_for(timeout=10000)
        if query is not None:
            page.locator('[data-testid="agent-picker-search"]').fill(query)
        page.wait_for_timeout(300)

    return prepare


def _chats_row_hover(ctx: Ctx) -> None:
    """Hover the oldest row. The list repaints once when the socket's first session list lands
    (a primed store), which can detach a located row mid-action, so the step retries."""
    page = ctx.page
    row_sel = f'[data-testid="chat-row"][data-id="{ctx.ids["chat_s_old"]}"]'
    page.locator(row_sel).wait_for(timeout=15000)
    page.wait_for_timeout(600)
    for attempt in range(4):
        try:
            row = page.locator("li").filter(has=page.locator(row_sel)).last
            row.scroll_into_view_if_needed(timeout=5000)
            row.hover(timeout=5000)
            break
        except Exception:
            if attempt == 3:
                raise
            page.wait_for_timeout(500)
    page.wait_for_timeout(200)
    ctx.state["row"] = row


def _chats_row_armed(ctx: Ctx) -> None:
    _chats_row_hover(ctx)
    ctx.state["row"].locator('[data-testid="chat-row-delete"]').click()
    ctx.page.locator(".confirm-delete").first.wait_for(timeout=5000)


def _check_chat_groups(ctx: Ctx) -> None:
    """Read each seeded row's group heading off the page and compare it with the seed's
    expectation (the manifest records both)."""
    page = ctx.page
    page.locator('[data-testid="chat-row"][data-id]').first.wait_for(timeout=15000)
    got = page.evaluate(
        """() => { const caps = Array.from(document.querySelectorAll(
          '[data-testid="chats-list"] .ui-list-pane-caption')); const out = {};
          document.querySelectorAll('[data-testid="chat-row"][data-id]').forEach((r) => {
            let label = null;
            caps.forEach((c) => {
              if (c.compareDocumentPosition(r) & Node.DOCUMENT_POSITION_FOLLOWING)
                label = c.textContent.trim();
            });
            out[r.dataset.id] = label; });
          return out; }"""
    )
    expected = {sid: v["expected_group"] for sid, v in CHAT_MANIFEST["sessions"].items()}
    bad = {sid: (got.get(sid), want) for sid, want in expected.items() if got.get(sid) != want}
    CHAT_MANIFEST["groups_on_page"] = {
        CHAT_MANIFEST["sessions"][sid]["key"]: label
        for sid, label in got.items()
        if sid in expected
    }
    if bad:
        raise CaptureError(f"chats-list: sessions in the wrong group (got, expected): {bad}")
    CHAT_MANIFEST["groups_checked"] = True


def _telemetry_expanded(ctx: Ctx) -> None:
    ctx.page.locator('[data-testid="chat-telemetry"]').hover()
    ctx.page.wait_for_timeout(500)


def _composer_focus(ctx: Ctx) -> None:
    ctx.page.locator('[data-testid="chat-input"]').click()


def _composer_multiline(ctx: Ctx) -> None:
    page = ctx.page
    lines = "\n".join(f"Line {n}" for n in range(1, 11))
    page.locator('[data-testid="chat-input"]').fill(lines)
    page.evaluate(
        "() => document.querySelector('[data-testid=chat-input]')"
        ".dispatchEvent(new Event('input', {bubbles: true}))"
    )
    page.wait_for_timeout(300)


def _composer_images(ctx: Ctx) -> None:
    png = _chat_png()
    ctx.page.locator('[data-testid="chat-image-input"]').set_input_files(
        [
            {
                "name": "screenshot-with-a-long-file-name-2026-10-26.png",
                "mimeType": "image/png",
                "buffer": png,
            },
            {"name": "b.png", "mimeType": "image/png", "buffer": png},
        ]
    )
    ctx.page.wait_for_timeout(600)


def _work_frames(ctx: Ctx) -> None:
    """A turn working, scripted: a thinking frame, a tool call that has no result yet (so the
    running tool's name shows), then three chunk frames of the pass's text. The captured state is
    the work line (count, tool name) and its two-line preview, with Stop visible and no ``done``:
    the page waits for the preview to hold the last chunk, never on a timer."""
    page = ctx.page
    sock: SocketScript = ctx.state["sock"]
    page.locator('[data-testid="chat-stop-btn"]').wait_for(state="visible", timeout=10000)
    sock.send({"type": "thinking", "content": "Read the report first, then summarise it."})
    sock.send(
        {
            "type": "tool_call",
            "name": "read_file",
            "arguments": {"path": "/home/user/reports/q3.md"},
            "tool_call_id": "cap-w1",
        }
    )
    for part in CHAT_STREAM_TEXT.replace(". ", ". |").split("|"):
        sock.send({"type": "assistant_chunk", "content": part})
    page.wait_for_function(
        "() => { const p = document.querySelector('[data-testid=\"turn-work-preview\"]');"
        " return p && !p.hidden && p.textContent.indexOf('no end in sight') !== -1; }",
        timeout=30000,
    )
    state = page.locator('[data-testid="turn-work"]').last.get_attribute("data-state")
    if state != "working":
        raise CaptureError(f"turn working: the group is {state!r}, not 'working'")
    _scroll_messages(page, "bottom")


def _turn_finished_open(ctx: Ctx) -> None:
    """A finished turn, scripted end to end: thinking, a narration pass, a tool call and its
    result, the reply as chunks, then ``done``. The reply lands as a normal bubble below the
    group; the group is then opened so its narration, thinking and tool rows show."""
    page = ctx.page
    sock: SocketScript = ctx.state["sock"]
    page.locator('[data-testid="chat-stop-btn"]').wait_for(state="visible", timeout=10000)
    sock.send({"type": "thinking", "content": "Read the report first, then summarise it."})
    sock.send({"type": "assistant", "content": "I'll start by reading the Q3 report."})
    sock.send(
        {
            "type": "tool_call",
            "name": "read_file",
            "arguments": {"path": "/home/user/reports/q3.md"},
            "tool_call_id": "cap-d1",
        }
    )
    sock.send(
        {
            "type": "tool_result",
            "content": "# Q3\nRevenue up 12%.\nCosts flat.",
            "is_error": False,
            "tool_call_id": "cap-d1",
        }
    )
    sock.send({"type": "assistant_chunk", "content": "Revenue rose 12% in Q3 and costs held flat."})
    sock.send({"type": "done"})
    group = page.locator('[data-testid="turn-work"]').last
    page.wait_for_function(
        "() => { const all = document.querySelectorAll('[data-testid=\"turn-work\"]');"
        " const g = all[all.length - 1];"
        " return !!g && g.getAttribute('data-state') === 'done'; }",
        timeout=15000,
    )
    page.locator('[data-testid="chat-stop-btn"]').wait_for(state="hidden", timeout=10000)
    group.locator("summary").click()
    if not group.locator("details").first.evaluate("d => d.open"):
        raise CaptureError("turn finished: the group did not open")
    _scroll_messages(page, "bottom")


def _turn_stopped(ctx: Ctx) -> None:
    """A stopped turn: the working frames, a real Stop click (swallowed by the helper), then an
    injected ``cancelled`` frame. The group folds its pending text into narration, reads
    "Stopped" and no reply bubble is built; the "Stopped." notice follows it."""
    page = ctx.page
    _work_frames(ctx)
    page.locator('[data-testid="chat-stop-btn"]').click()
    ctx.state["sock"].send({"type": "cancelled"})
    page.locator('[data-testid="chat-stop-btn"]').wait_for(state="hidden", timeout=10000)
    page.wait_for_function(
        "() => { const all = document.querySelectorAll('[data-testid=\"turn-work\"]');"
        " const g = all[all.length - 1];"
        " return !!g && g.getAttribute('data-state') === 'stopped'; }",
        timeout=10000,
    )
    page.wait_for_timeout(300)


def _queued(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-testid="chat-stop-btn"]').wait_for(state="visible", timeout=10000)
    page.locator('[data-testid="chat-input"]').fill(
        "A queued follow-up message that is long enough to be truncated with an ellipsis in the "
        "queued chip at narrow widths, surely."
    )
    page.keyboard.press("Enter")
    page.locator('[data-testid="pending-queued-region"]').wait_for(state="visible", timeout=10000)
    if ctx.state["sock"].swallowed:
        raise CaptureError("queued: a message reached the socket")


def _agent_error(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-testid="chat-stop-btn"]').wait_for(state="visible", timeout=10000)
    ctx.state["sock"].send({"type": "system", "content": CHAT_ERROR_TEXT})
    page.locator('[data-testid="chat-agent-error"]').last.wait_for(timeout=10000)
    page.locator('[data-testid="chat-stop-btn"]').wait_for(state="hidden", timeout=10000)
    _scroll_messages(page, "bottom")


def _signin_button(ctx: Ctx) -> None:
    page = ctx.page
    page.locator('[data-testid="message"]').first.wait_for(timeout=15000)
    ctx.state["sock"].send(
        {
            "type": "auth_required",
            "source_id": "src-docs",
            "source_name": "Docs server",
            "consent_url": None,
        }
    )
    page.locator(".login-required-btn").first.wait_for(timeout=10000)
    _scroll_messages(page, "bottom")


def _signin_consent(ctx: Ctx) -> None:
    page = ctx.page
    _signin_button(ctx)
    page.locator(".login-required-btn").first.click()
    page.wait_for_timeout(300)
    ctx.state["sock"].send(
        {
            "type": "auth_required",
            "source_id": "src-docs",
            "source_name": "Docs server",
            "consent_url": FIXED_CONSENT_URL,
        }
    )
    page.locator('[data-testid="chat-consent-link-open"]').wait_for(timeout=10000)
    _scroll_messages(page, "bottom")


def _code_copy(ctx: Ctx) -> None:
    page = ctx.page
    btn = page.locator(".markdown-copy-btn").first
    btn.wait_for(timeout=15000)
    btn.scroll_into_view_if_needed()
    btn.click()
    # Row 2 (A2/D1): the code Copy confirms in place (check icon, title "Copied"); no toast.
    page.locator('.markdown-copy-btn[title="Copied"]').first.wait_for(timeout=10000)


def _jump_to(ctx: Ctx) -> None:
    ctx.page.locator('[data-testid="message"]').first.wait_for(timeout=15000)
    ctx.page.keyboard.press("Control+k")
    ctx.page.locator('[data-testid="jump-to"]').wait_for(timeout=10000)
    ctx.page.wait_for_timeout(300)


OLLAMA_STREAM_JS = """() => { const of = window.fetch; window.fetch = function (u, o) {
  if (String(u).indexOf('/models/pull') !== -1) {
    const enc = new TextEncoder();
    const body = new ReadableStream({ start(c) { c.enqueue(enc.encode(
      'data: {"status":"pulling 6a0746a1ec1a","total":100,"completed":42}\\n')); } });
    return Promise.resolve(new Response(body, {status: 200}));
  }
  return of.apply(this, arguments); }; }"""


def _ollama_pull(confirm_only: bool):
    def prepare(ctx: Ctx) -> None:
        page = ctx.page
        page.route(
            "**/api/ollama-library/size*",
            lambda r: r.fulfill(json={"status": "ok", "size": 2019377376}),
        )
        page.evaluate(OLLAMA_STREAM_JS)
        sel = page.locator('[data-testid="admin-pf-pull-select"]')
        page.wait_for_function(
            "() => { const s = document.querySelector('[data-testid=admin-pf-pull-select]');"
            " return s && Array.from(s.options).some(o => o.value); }",
            timeout=15000,
        )
        val = sel.evaluate("s => Array.from(s.options).map(o => o.value).find(Boolean)")
        sel.select_option(val)
        page.wait_for_timeout(200)
        page.locator('[data-testid="admin-pf-pull-btn"]').click()
        page.locator('[data-testid="admin-pf-pull-confirm-go"]').wait_for(timeout=10000)
        if confirm_only:
            return
        page.locator('[data-testid="admin-pf-pull-confirm-go"]').click()
        page.locator('[data-testid="admin-pf-pull-cancel"]').wait_for(timeout=10000)
        page.wait_for_timeout(500)

    return prepare


CHAT_STREAMER_DESCRIPTION = "Streams a long reply slowly."


def _flash_agent(ctx: Ctx) -> None:
    page = ctx.page
    page.get_by_label("Description", exact=True).first.fill(CHAT_STREAMER_DESCRIPTION + " (edited)")
    page.locator('[data-testid="save-agent-btn"]').click()
    page.locator(".app-flash.visible").wait_for(timeout=10000)


def _restore_streamer(base: str, token: str, ids: dict[str, str]) -> None:
    row = _api(base, token, "GET", f"/api/agents/{ids['chat_streamer']}")
    row["description"] = CHAT_STREAMER_DESCRIPTION
    _api(base, token, "PUT", f"/api/agents/{ids['chat_streamer']}", row)


def _chat_surface(name, hash_, description, ready=CHAT_READY, **kw) -> Surface:
    return Surface(name, hash_, ready, description, needs_chat=True, **kw)


_ROUTE = "#chats/{chat_s_rich}"
SURFACES += [
    _chat_surface(
        "chats-guidance-noprovider",
        "#chats",
        "Chats, setup incomplete: no provider, no agent (store routes stubbed; seed untouched)",
        ready='[data-testid="chat-welcome"]',
        setup=_chat_setup(empty_list=True, empty_store=("providers", "agents")),
    ),
    _chat_surface(
        "chats-guidance-noagent",
        "#chats",
        "Chats, a provider but no agent (agents route stubbed; the seed is untouched)",
        ready='[data-testid="chat-welcome"]',
        setup=_chat_setup(empty_list=True, empty_store=("agents",)),
    ),
    _chat_surface(
        "chats-empty",
        "#chats",
        "Chats, agents present and no chat to open (the session list frames blanked)",
        ready='[data-testid="chat-empty-new-btn"]',
        setup=_chat_setup(empty_list=True),
    ),
    _chat_surface(
        "chat-agent-picker-open",
        "#chats",
        "The agent picker open: Recently used, then All agents",
        ready='[data-testid="chats-new-btn"]',
        prepare=_picker_open(None),
    ),
    _chat_surface(
        "chat-agent-picker-search",
        "#chats",
        "The agent picker with a search ('a')",
        ready='[data-testid="chats-new-btn"]',
        prepare=_picker_open("a"),
    ),
    _chat_surface(
        "chat-agent-picker-nomatch",
        "#chats",
        "The agent picker with a search that matches nothing",
        ready='[data-testid="chats-new-btn"]',
        prepare=_picker_open("zzzz"),
    ),
    _chat_surface(
        "chat-pending-new",
        "#chats/~new/{chat_research}",
        "A pending new chat (Research assistant)",
        ready='[data-testid="chat-new-state"]',
    ),
    _chat_surface(
        "chat-pending-long-name",
        "#chats/~new/{chat_long_agent}",
        "A pending new chat with a very long agent name and model",
        ready='[data-testid="chat-new-state"]',
    ),
    _chat_surface(
        "chat-joined-rich-top",
        _ROUTE,
        "A joined chat: rich markdown, and a collapsed work group (thinking, two tool calls) above "
        "its reply, scrolled to the top",
        prepare=_rich_scroll("top"),
    ),
    _chat_surface(
        "chat-joined-rich-mid",
        _ROUTE,
        "The rich chat, scrolled to the middle",
        prepare=_rich_scroll("mid"),
    ),
    _chat_surface(
        "chat-joined-rich-bottom",
        _ROUTE,
        "The rich chat, scrolled to the bottom",
        prepare=_rich_scroll("bottom"),
    ),
    _chat_surface(
        "chat-joined-rich-disclosures-open",
        _ROUTE,
        "The rich chat with its work group open (thinking and tool rows) and every other "
        "disclosure open",
        prepare=_rich_scroll("top", open_disclosures=True),
    ),
    _chat_surface(
        "chat-joined-long-names",
        "#chats/{chat_s_long}",
        "A joined chat with a very long agent name and session title",
    ),
    _chat_surface(
        "chat-joined-peer",
        "#chats/{chat_s_peer}",
        "A connector chat: peers, a long handle and an operator-only reply",
    ),
    _chat_surface(
        "chat-joined-ghost-agent",
        "#chats/{chat_s_ghost}",
        "A chat whose agent no longer exists (the drawer's context-window fetch 404s)",
    ),
    _chat_surface(
        "chat-joined-empty",
        "#chats/{chat_s_untitled}",
        "A joined chat with no messages and no title",
    ),
    _chat_surface(
        "chats-list-row-hover",
        _ROUTE,
        "The Chats list with a row hovered (its delete action shown)",
        prepare=_chats_row_hover,
    ),
    _chat_surface(
        "chats-list-delete-armed",
        _ROUTE,
        "The Chats list with a row's delete armed (first click)",
        prepare=_chats_row_armed,
    ),
    _chat_surface(
        "chat-composer-focused",
        _ROUTE,
        "The composer focused and empty",
        prepare=_composer_focus,
        shot=".ui-composer",
    ),
    _chat_surface(
        "chat-composer-multiline",
        _ROUTE,
        "The composer with ten lines (grown to its cap, then scrolling)",
        prepare=_composer_multiline,
        shot=".ui-composer",
    ),
    _chat_surface(
        "chat-composer-staged-images",
        _ROUTE,
        "The composer with two images staged",
        prepare=_composer_images,
    ),
    _chat_surface(
        "chat-telemetry-resting",
        _ROUTE,
        "The composer's telemetry readout at rest",
        shot=".ui-composer",
    ),
    _chat_surface(
        "chat-telemetry-expanded",
        _ROUTE,
        "The telemetry readout hovered (expanded)",
        prepare=_telemetry_expanded,
        shot=".ui-composer",
    ),
    _chat_surface(
        "chat-turn-working",
        "#chats/{chat_s_untitled}",
        "A turn working: the work line with a tool-call count and the running tool's name, and "
        "the two-line preview of the pass's text (scripted frames, never sent)",
        prepare=_work_frames,
        setup=_chat_setup(processing=True),
    ),
    _chat_surface(
        "chat-turn-finished-open",
        "#chats/{chat_s_untitled}",
        "A finished turn with its work group open: thinking, narration and a tool row, then the "
        "reply bubble (scripted frames, never sent)",
        prepare=_turn_finished_open,
        setup=_chat_setup(processing=True),
    ),
    _chat_surface(
        "chat-turn-stopped",
        "#chats/{chat_s_untitled}",
        "A stopped turn: the group reads Stopped with its text folded in and no reply bubble, "
        "then the Stopped. notice (cancelled frame injected)",
        prepare=_turn_stopped,
        setup=_chat_setup(processing=True),
    ),
    _chat_surface(
        "chat-live-working-empty",
        "#chats/{chat_s_month}",
        "The empty work line (Working, dots only) while a turn is in flight (join rewritten to "
        "is_processing)",
        ready='[data-testid="turn-work"]',
        setup=_chat_setup(processing=True),
    ),
    _chat_surface(
        "chat-live-queued",
        "#chats/{chat_s_week}",
        "A follow-up held while a turn runs: the queued region above the composer",
        prepare=_queued,
        setup=_chat_setup(processing=True),
    ),
    _chat_surface(
        "chat-live-agent-error",
        "#chats/{chat_s_untitled}",
        "An agent error ending a turn (a system frame injected)",
        prepare=_agent_error,
        setup=_chat_setup(processing=True),
    ),
    _chat_surface(
        "chat-code-copy-toast",
        _ROUTE,
        "A code block just after Copy (in-place confirmation; the page toast is retired, row 2)",
        prepare=_code_copy,
    ),
    _chat_surface(
        "chat-signin-button",
        _ROUTE,
        "The inline Log in button for an MCP source (injected auth_required frame)",
        prepare=_signin_button,
        setup=_chat_setup(oauth=True),
    ),
    _chat_surface(
        "chat-consent-link",
        _ROUTE,
        "The sign-in consent block in a chat: open button and copyable link (injected frames)",
        prepare=_signin_consent,
        setup=_chat_setup(oauth=True),
    ),
    _chat_surface(
        "chat-jump-to",
        _ROUTE,
        "Jump to open over a chat (Ctrl K)",
        prepare=_jump_to,
    ),
    _chat_surface(
        "ollama-pull-confirm",
        "#library/providers/{ollama}",
        "The Ollama panel's Pull confirm step (size lookup stubbed)",
        ready=".ui-model-row",
        prepare=_ollama_pull(confirm_only=True),
        stubs=("ollama",),
    ),
    _chat_surface(
        "ollama-pull-progress",
        "#library/providers/{ollama}",
        "The Ollama panel's Pull progress (a stubbed stream, held at 42%)",
        ready=".ui-model-row",
        prepare=_ollama_pull(confirm_only=False),
        stubs=("ollama",),
    ),
    _chat_surface(
        "provider-models-generic",
        "#library/providers/{chat_plain}",
        "A mock provider's editor with its generic models list (a long model id)",
        ready='[data-testid="save-provider-btn"]',
    ),
    _chat_surface(
        "agent-model-picker-long",
        "#agents/{chat_long_agent}/general",
        "Agent editor, General tab: a long agent name and a long model id",
        ready='[data-testid="tab-general"][aria-selected="true"]',
    ),
    _chat_surface(
        "flash-agent-saved",
        "#agents/{chat_streamer}/general",
        "The toast after saving an agent",
        ready='[data-testid="tab-general"][aria-selected="true"]',
        prepare=_flash_agent,
        restore=_restore_streamer,
    ),
    # LAST: after every live and state-changing surface, the Chats list must still show the seed
    # unchanged; its prepare also checks each session's group against the seed's expectation.
    _chat_surface(
        "chats-list-groups",
        _ROUTE,
        "The Chats list with every group (Today to Older), taken after all the live surfaces",
        ready='[data-testid="chats-list"]',
        prepare=_check_chat_groups,
        shot='[data-testid="chats-list"]',
    ),
]


def print_table() -> None:
    for s in SURFACES:
        tail = f"  SKIPPED: {s.skipped}" if s.skipped else ""
        print(f"{s.name:34} {s.hash or '-':44} {s.description}{tail}")


# ── MCP fixture servers (M31 F5 L01) ─────────────────────────────────────────

FIXTURE_MODULE = "tests.fixtures.mcp.rich_http_server"


class FixtureServers:
    """The fixture MCP servers, as subprocesses under this interpreter with the repo on
    ``sys.path``. Each binds port 0 and prints ``PORT <n>``; the port is read back from its
    log file and checked by ``check_fixture_port``. Every child is stopped by its recorded
    PID. Start AFTER ``maybe_reexec_in_netns`` so they live in the instance's namespace."""

    def __init__(self, log_dir: Path) -> None:
        self.log_dir = log_dir
        self.procs: dict[str, subprocess.Popen] = {}
        self.ports: dict[str, int] = {}

    def start(self, mode: str, instance_port: int) -> int:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        log = self.log_dir / f"fixture-{mode}.log"
        env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
        for key in [k for k in env if k.startswith("THE_ONE_") and k != NETNS_SENTINEL]:
            del env[key]
        logf = open(log, "wb")  # noqa: SIM115 - the child owns it until stop()
        proc = subprocess.Popen(
            [sys.executable, "-m", FIXTURE_MODULE, "--mode", mode, "--port", "0"],
            cwd=REPO_ROOT,
            env=env,
            stdout=logf,
            stderr=subprocess.STDOUT,
        )
        self.procs[mode] = proc  # recorded before anything can fail
        print(f"ui_capture: fixture '{mode}' pid {proc.pid}", file=sys.stderr)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise CaptureError(f"fixture '{mode}' exited early; see {log}")
            for line in log.read_text(errors="replace").splitlines():
                if line.startswith("PORT "):
                    port = int(line.split()[1])
                    check_fixture_port(port, instance_port)
                    self.ports[mode] = port
                    return port
            time.sleep(0.1)
        raise CaptureError(f"fixture '{mode}' did not report a port; see {log}")

    def stop(self) -> None:
        for mode, proc in self.procs.items():
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
        for mode, proc in self.procs.items():
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        if self.procs:
            pids = {m: p.pid for m, p in self.procs.items()}
            print(f"ui_capture: fixtures stopped (pids {pids})", file=sys.stderr)
        self.procs.clear()


def free_dead_port(instance_port: int) -> int:
    """A loopback port nothing listens on (bound, then released), never a forbidden one."""
    for _ in range(50):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        try:
            check_fixture_port(port, instance_port)
        except CaptureError:
            continue
        return port
    raise CaptureError("could not find a free loopback port")


def probe_sandbox_backend(data_dir: Path, cwd: Path) -> str:
    """The sandbox backend the instance will give stdio servers: a one-line probe in the
    instance's own environment (same namespace, scratch data dir)."""
    env = dict(os.environ)
    for key in [k for k in env if k.startswith("THE_ONE_") and k != NETNS_SENTINEL]:
        del env[key]
    env["THE_ONE_DATA_DIR"] = str(data_dir)
    env["PYTHONPATH"] = str(REPO_ROOT)
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "from the_one.platform.sandbox.factory import get_sandbox_backend;"
            " print(type(get_sandbox_backend()).__name__)",
        ],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if out.returncode != 0:
        raise CaptureError(f"sandbox backend probe failed: {out.stderr[-300:]}")
    return out.stdout.strip().splitlines()[-1]


# ── Instance ─────────────────────────────────────────────────────────────────


def pick_port() -> int:
    for _ in range(200):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port >= MIN_PORT and port not in FORBIDDEN_PORTS:
            return port
    raise CaptureError("could not find a free port of 8490 or higher")


def write_credential(data_dir: Path) -> str:
    """The long-lived local-API credential, written before the server starts
    (same sequence as tests/browser/_app_spawn.py::_write_credential)."""
    token = f"loc_{secrets.token_hex(8)}.{secrets.token_hex(32)}"
    path = data_dir / "api-credential"
    tmp = path.with_name(f"{path.name}.tmp.{secrets.token_hex(4)}")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, token.encode("ascii"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(str(tmp), str(path))
    return token


def _routine_schedule(time: str, repeat: dict) -> dict:
    """A repeating routine schedule in the canonical {start, repeat, ends} shape."""
    return {
        "start": {"date": "2026-10-30", "time": time},
        "repeat": repeat,
        "ends": {"kind": "never"},
    }


def _api(base: str, token: str, method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - loopback
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        raise CaptureError(f"{method} {path} -> {exc.code}: {exc.read()[:300]!r}") from exc


def start_instance(
    port: int,
    data_dir: Path,
    cwd: Path,
    log: Path,
    detach: bool = False,
    extra_env: dict[str, str] | None = None,
):
    data_dir.mkdir(parents=True)
    cwd.mkdir(parents=True, exist_ok=True)
    token = write_credential(data_dir)
    env = os.environ.copy()
    for key in [k for k in env if k.startswith("THE_ONE_") and k != NETNS_SENTINEL]:
        del env[key]
    env["THE_ONE_DATA_DIR"] = str(data_dir)
    env["THE_ONE_DEV_MODE"] = "true"
    # The stub connector type (Library surfaces, M31 F3): this scratch instance only.
    env["THE_ONE_STUB_TEST_ENDPOINT"] = "1"
    env["TZ"] = SERVER_TZ  # pins the server's system zone (tzlocal) for system mode
    env["THE_ONE_OLLAMA_LIBRARY_TEST_JSON"] = json.dumps(OLLAMA_CATALOG)
    env.update(extra_env or {})
    logf = open(log, "wb")  # noqa: SIM115 - closed by the caller via proc lifetime
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "the_one.interfaces.web.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        env=env,
        cwd=cwd,
        stdout=logf,
        stderr=subprocess.STDOUT,
        start_new_session=detach,  # --keep-running: survives this script and its tty
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise CaptureError(f"the scratch instance exited early; see {log}")
        try:
            with urllib.request.urlopen(base + "/api/live", timeout=2):  # noqa: S310
                return base, proc, token
        except (urllib.error.URLError, OSError):
            time.sleep(0.3)
    stop_instance(proc)
    raise CaptureError(f"the scratch instance did not become ready; see {log}")


def stop_instance(proc: subprocess.Popen) -> None:
    """Stop by the recorded PID only."""
    if proc.poll() is not None:
        return
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def seed(
    base: str, token: str, files_root: Path | None = None, data_dir: Path | None = None
) -> dict[str, str]:
    ids: dict[str, str] = {}
    for ptype, (name, fields) in PROVIDERS.items():
        row = _api(base, token, "POST", "/api/providers", {"name": name, "type": ptype, **fields})
        ids[ptype] = row["id"]
    name, fields = FLASH_PROVIDER
    ids["flash"] = _api(
        base, token, "POST", "/api/providers", {"name": name, "type": "mock", **fields}
    )["id"]
    _api(
        base,
        token,
        "POST",
        "/api/agents",
        {
            "name": "Capture agent",
            "provider_config_id": ids["mock"],
            "llm_model": "mock-default",
            "system_prompt": "You are a capture-seed agent.",
        },
    )
    seed_tabs_agent(base, token, ids)
    if data_dir is not None:
        seed_routines_item(base, token, data_dir)
    if files_root is not None:
        seed_library(base, token, ids, files_root)
    seed_settings(base, token)
    return ids


TABS_AGENT = "capture-tabs"
CAPTURE_MCP_TOOLS = [
    ("search_docs", "Search the documentation index."),
    ("get_page", "Fetch one page by its path."),
    ("list_spaces", "List the available spaces."),
    ("create_ticket", "Open a ticket in the tracker."),
]


def seed_tabs_agent(base: str, token: str, ids: dict[str, str]) -> None:
    """One agent that exercises every tab of the agent editor (Flight 2 DD10)."""
    ids["agent"] = TABS_AGENT
    ids["kb"] = _api(
        base,
        token,
        "POST",
        "/api/knowledge-bases",
        {"name": "Capture knowledge", "description": "A knowledge base for the capture."},
    )["id"]
    ids["mcpsrc"] = _api(
        base,
        token,
        "POST",
        "/api/mcp-sources",
        {
            "name": "Capture docs server",
            "type": "streamable-http",
            "config": {
                "url": "http://127.0.0.1:9/mcp",
                "_cache": {"tools": [{"name": n, "description": d} for n, d in CAPTURE_MCP_TOOLS]},
            },
            "secrets": {},
        },
    )["id"]
    _api(
        base,
        token,
        "POST",
        "/api/agents",
        {
            "name": TABS_AGENT,
            "description": "An agent that fills every tab, for the UI capture.",
            "provider_config_id": ids["mock"],
            "llm_model": "mock-default",
            "system_prompt": "You answer questions about the capture fixtures, briefly.",
            "kb_ids": [ids["kb"]],
            "mcp_source_ids": [ids["mcpsrc"]],
            # Filesystem is mixed (3 of 9 on), Web is mixed, Execution is all off.
            "enabled_tools": ["read_file", "glob", "list_dir", "fetch_url", "http_request"],
            "disabled_tools": ["delete_file"],
            "tool_overrides": {
                "read_file": {"path_denylist": ["~/.ssh", "~/.aws", "/etc/shadow"]},
            },
        },
    )
    _api(base, token, "POST", f"/api/agents/{TABS_AGENT}/rules", {"text": "Answer in plain words."})
    _api(
        base,
        token,
        "POST",
        f"/api/agents/{TABS_AGENT}/rules",
        {"text": "Never guess a file path.", "enabled": False},
    )
    _api(base, token, "PUT", f"/api/agents/{TABS_AGENT}/notes/settings", {"enabled": True})
    # Routines (M33 F1 L9): three kinds, through REST; the next-run text is masked (MASK_JS),
    # the schedule sentences are stable.
    for routine in (
        {
            "name": "Morning summary",
            "schedule": _routine_schedule("09:00", {"every": 1, "unit": "day"}),
        },
        {
            "name": "Weekly review",
            "schedule": _routine_schedule("16:30", {"every": 1, "unit": "week", "days": [0, 4]}),
        },
        {
            "name": "Health check",
            "schedule": _routine_schedule("09:00", {"every": 6, "unit": "hour"}),
            "enabled": False,
        },
    ):
        _api(
            base,
            token,
            "POST",
            f"/api/agents/{TABS_AGENT}/routines",
            {"prompt": "Summarize what changed since the last run."} | routine,
        )
    _api(base, token, "POST", f"/api/agents/{TABS_AGENT}/self-configuration")
    return ids


def seed_routines_item(base: str, token: str, data_dir: Path) -> None:
    """The Self-configuration Routines item (M33 F2 L5): Routines on with approval, one pending
    create, and one flagged agent-made routine with its applied proposal. No REST route
    creates a proposal or sets the flag, so these are direct inserts (the browser tests'
    seeders do the same) against the scratch instance's own database."""
    import sqlite3
    import uuid

    _api(
        base,
        token,
        "PUT",
        f"/api/agents/{TABS_AGENT}/self-configuration/routines",
        {"enabled": True, "requires_approval": True},
    )
    created = "2026-01-01T10:00:00+00:00"
    routine_id = uuid.uuid4().hex
    conn = sqlite3.connect(str(data_dir / "the-one.db"))
    try:
        conn.execute(
            "INSERT INTO agent_routines (id, agent_name, name, prompt, schedule, enabled,"
            " next_run_at, anchor_at, created_by, created_at, updated_at,"
            " untrusted, untrusted_sources) VALUES (?, ?, ?, ?, ?, 1, ?, ?, 'agent', ?,"
            " ?, 1, ?)",
            (
                routine_id,
                TABS_AGENT,
                "Inbox sweep",
                "Look through the inbox and list anything urgent.",
                json.dumps(
                    {
                        "start": {"date": "2099-01-01", "time": "08:30"},
                        "repeat": {"every": 1, "unit": "week", "days": [0, 1, 2, 3, 4]},
                        "ends": {"kind": "never"},
                    }
                ),
                "2099-01-01T08:30:00+00:00",
                created,
                created,
                created,
                json.dumps(["web_fetch"]),
            ),
        )
        rows = [
            (
                "create",
                "Evening digest",
                {
                    "name": "Evening digest",
                    "prompt": "Summarize today's changes in three lines.",
                    "schedule": {
                        "start": {"date": "2026-01-03", "time": "18:00"},
                        "repeat": {"every": 1, "unit": "day"},
                        "ends": {"kind": "never"},
                    },
                    "anchor_at": None,
                    "enabled": True,
                },
                "pending",
                0,
                "2026-01-02T09:00:00+00:00",
                None,
                None,
            ),
            (
                "create",
                "Inbox sweep",
                {
                    "name": "Inbox sweep",
                    "prompt": "Look through the inbox and list anything urgent.",
                    "schedule": {
                        "start": {"date": "2026-01-01", "time": "08:30"},
                        "repeat": {"every": 1, "unit": "week", "days": [0, 1, 2, 3, 4]},
                        "ends": {"kind": "never"},
                    },
                    "anchor_at": None,
                    "enabled": True,
                },
                "applied",
                1,
                "2026-01-01T10:00:00+00:00",
                "2026-01-01T10:00:00+00:00",
                routine_id,
            ),
        ]
        for action, name, payload, status, flagged, created_at, resolved_at, rid in rows:
            conn.execute(
                "INSERT INTO agent_routine_proposals (id, agent_name, routine_id, routine_name,"
                " action, payload, base, status, untrusted, untrusted_sources, session_id,"
                " created_at, resolved_at) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, NULL, ?, ?)",
                (
                    uuid.uuid4().hex,
                    TABS_AGENT,
                    rid,
                    name,
                    action,
                    json.dumps(payload, sort_keys=True),
                    status,
                    flagged,
                    json.dumps(["web_fetch"]) if flagged else None,
                    created_at,
                    resolved_at,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def seed_library(base: str, token: str, ids: dict[str, str], files_root: Path) -> None:
    """A knowledge base with a registered scratch folder (indexed) and a stub connector
    (Flight 3 DD2). ``files_root`` sits beside the scratch data dir, never inside it (a
    folder inside the data dir is refused with 422)."""
    folder = files_root / "library-docs"
    for rel, text in LIBRARY_FILES.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    kbl = _api(
        base,
        token,
        "POST",
        "/api/knowledge-bases",
        {"name": "Capture library", "description": "Four small text files, indexed."},
    )["id"]
    ids["kbl"] = kbl
    _api(
        base,
        token,
        "POST",
        f"/api/knowledge-bases/{kbl}/items",
        {"type": "folder", "path_or_url": str(folder)},
    )
    deadline = time.monotonic() + 90
    status: dict = {}
    while time.monotonic() < deadline:
        status = _api(base, token, "GET", f"/api/knowledge-bases/{kbl}/status")
        if status["items"].get("indexed") == len(LIBRARY_FILES) and status["indexer"] == "idle":
            break
        time.sleep(1)
    else:
        raise CaptureError(f"the capture knowledge base did not finish indexing: {status}")
    ids["conn"] = _api(
        base,
        token,
        "POST",
        "/api/connectors",
        {
            "name": "Capture stub connector",
            "type": "stub",
            "config": {"enabled": False},
            "secrets": {},
        },
    )["id"]
    # Sortie 23: routing is per-entry rows; two channels, each switched on for an agent.
    for channel_id, agent in (("general", "Capture agent"), ("support", TABS_AGENT)):
        _api(
            base,
            token,
            "POST",
            f"/api/connectors/{ids['conn']}/channels",
            {"channel_id": channel_id, "agent": agent},
        )


MCP_AGENT = "research-assistant"
MCP_LONG_ARG_PREFIX = "--config=/home/capture/config/hello-server-production-settings"


def _padded(prefix: str, suffix: str, length: int) -> str:
    """``prefix + filler + suffix`` of exactly ``length`` characters (no filler when the
    prefix and suffix already reach it, as with an unusually long home directory)."""
    fill = length - len(prefix) - len(suffix)
    if fill <= 0:
        return prefix + suffix
    return prefix + ("-v2" * fill)[:fill] + suffix


def seed_mcp(
    base: str, token: str, ids: dict[str, str], fixtures: FixtureServers, files_root: Path
) -> dict[str, dict]:
    """Seven MCP servers and one agent with all of them attached (Flight 5 DD2). Each server's
    Test is run ONCE here: a connected one stores its tools cache; a failing one is reported.
    Returns each Test's outcome for the manifest and the log."""
    ok_port = fixtures.ports["ok"]
    legacy_port = fixtures.ports["legacy"]
    rej_port = fixtures.ports["401"]
    dead_port = free_dead_port(int(base.rsplit(":", 1)[1]))
    ids["mcp_dead_port"] = str(dead_port)
    out_dir = files_root / "mcp-out"
    out_dir.mkdir(parents=True, exist_ok=True)
    long_dir = Path(_padded(str(files_root / "mcp-cache" / "run-"), "", 87))
    long_dir.mkdir(parents=True, exist_ok=True)
    long_arg = _padded(MCP_LONG_ARG_PREFIX, ".json", 90)
    py = sys.executable
    sources = {
        "mcp_stdio": {
            "name": "Hello tools (local)",
            "type": "stdio",
            "config": {
                "command": py,
                "args": ["-m", "tests.fixtures.mcp.hello_server", "--stdio", long_arg],
                "cwd": str(REPO_ROOT),
                "env": {
                    "PYTHONPATH": str(REPO_ROOT),
                    "LOG_LEVEL": "info",
                    "HELLO_REGION": "eu-west-1",
                },
                "sandbox": {
                    "network_allowed": False,
                    "writable_paths": [str(out_dir), str(long_dir)],
                },
            },
            "secrets": {"HELLO_API_TOKEN": "hk_live_7f3a9c2e5b1d4f60a8e2"},
        },
        "mcp_fail": {
            "name": "Always fails (local)",
            "type": "stdio",
            "config": {
                "command": py,
                "args": ["-c", "import sys; sys.exit(1)"],
                "env": {},
                "sandbox": {"network_allowed": False, "writable_paths": []},
            },
            "secrets": {},
        },
        "mcp_http": {
            "name": "Docs search",
            "type": "streamable-http",
            "config": {"url": f"http://127.0.0.1:{ok_port}/mcp", "headers": {"X-Team": "platform"}},
            "secrets": {"Authorization": "Bearer sk-live-docs-0123456789abcdef"},
        },
        "mcp_legacy": {
            "name": "Legacy wiki",
            "type": "streamable-http",
            "config": {"url": f"http://127.0.0.1:{legacy_port}/mcp", "headers": {}},
            "secrets": {},
        },
        "mcp_rej": {
            "name": "Billing API",
            "type": "streamable-http",
            "config": {"url": f"http://127.0.0.1:{rej_port}/mcp", "headers": {}},
            "secrets": {"Authorization": "Bearer expired-billing-token"},
        },
        "mcp_oauth": {
            "name": "Team calendar",
            "type": "streamable-http",
            "config": {"url": f"http://127.0.0.1:{dead_port}/mcp", "headers": {}},
            "secrets": {},
        },
    }
    for key, body in sources.items():
        ids[key] = _api(base, token, "POST", "/api/mcp-sources", body)["id"]
    results: dict[str, dict] = {}
    # Check once: connected servers store their tools cache, so the editor opens connected;
    # the failing ones are run to prove (and log) their error text.
    for key in ("mcp_stdio", "mcp_fail", "mcp_http", "mcp_legacy", "mcp_rej"):
        r = _api(base, token, "POST", f"/api/mcp-sources/{ids[key]}/test/connect", {})
        results[key] = {
            "name": sources[key]["name"],
            "status": r.get("status"),
            "error": r.get("error"),
        }
        print(
            f"ui_capture: seed check {sources[key]['name']!r}: {r.get('status')}"
            + (f" - {str(r.get('error'))[:160]}" if r.get("error") else ""),
            file=sys.stderr,
        )
    for key, want in (("mcp_stdio", "ok"), ("mcp_http", "ok"), ("mcp_legacy", "ok")):
        if results[key]["status"] != want:
            raise CaptureError(f"seed Test of {results[key]['name']!r}: {results[key]}")
    for key in ("mcp_fail", "mcp_rej"):
        if results[key]["status"] != "error":
            raise CaptureError(f"seed Test of {results[key]['name']!r} should fail: {results[key]}")
    _api(
        base,
        token,
        "POST",
        "/api/agents",
        {
            "name": MCP_AGENT,
            "description": "Looks things up in the docs and the wiki.",
            "provider_config_id": ids["mock"],
            "llm_model": "mock-default",
            "system_prompt": "You help the platform team find answers.",
            "mcp_source_ids": [ids[k] for k in MCP_NAV_KEYS],
        },
    )
    ids["mcp_agent"] = MCP_AGENT
    return results


def seed_settings(base: str, token: str) -> None:
    """Operator settings a real install would have (Flight 4 DD2): the time zone in zone
    mode, tools configured and two disabled globally, non-default Knowledge indexing."""
    _put_time_settings(base, token, "zone")
    _api(
        base,
        token,
        "PUT",
        "/api/tools/configs/read_file",
        {
            "enabled": True,
            "config": {
                "path_allowlist": ["~", READ_FILE_ALLOWLIST],
                "read_size_cap_bytes": READ_FILE_SIZE_CAP,
            },
        },
    )
    for name in GLOBALLY_DISABLED_TOOLS:
        _api(base, token, "PUT", f"/api/tools/configs/{name}", {"enabled": False})
    _api(base, token, "PUT", "/api/knowledge-settings", SEED_KNOWLEDGE_SETTINGS)


# ── Capture ──────────────────────────────────────────────────────────────────


def _patch_token_rows(route) -> None:
    resp = route.fetch()
    try:
        data = resp.json()
    except ValueError:
        route.fulfill(response=resp)
        return
    rows = data if isinstance(data, list) else [data]
    for row in rows:
        if isinstance(row, dict) and row.get("type") == "anthropic-plan-token":
            if row.get("token_set_at"):
                row["token_set_at"] = TOKEN_SET_AT
                row["token_expires_around"] = TOKEN_EXPIRES_AROUND
    route.fulfill(response=resp, json=data)


def capture_one(
    browser,
    base: str,
    token: str,
    ids: dict[str, str],
    s: Surface,
    theme: str,
    out: Path,
    width: int = 1280,
):
    viewport = SIZES[width]
    context = browser.new_context(
        viewport=viewport,
        reduced_motion="reduce",
        timezone_id=s.tz,
        locale="en-US",
        color_scheme=theme,
        device_scale_factor=1,
        permissions=["clipboard-read", "clipboard-write"],
    )
    state: dict = {}
    try:
        context.add_init_script(
            "try { localStorage.setItem('theme-preference', %s); } catch (e) {}" % json.dumps(theme)
        )
        context.add_init_script(DETERMINISM_JS)
        context.route("https://claude.ai/**", lambda r: r.abort())
        # A handoff per context (single-use), through the context's request API.
        r = context.request.post(
            base + "/api/session/handoff", headers={"Authorization": f"Bearer {token}"}
        )
        if not r.ok:
            raise CaptureError(f"{s.name}: handoff mint failed ({r.status})")
        landing = context.request.get(r.json()["url"])
        if not landing.ok:
            raise CaptureError(f"{s.name}: handoff redemption failed ({landing.status})")
        page = context.new_page()
        page.clock.set_fixed_time(FIXED_NOW)
        page.route("**/api/providers", _patch_token_rows)
        page.route("**/api/providers/*", lambda r: _patch_or_continue(r))
        if "ollama" in s.stubs:
            _ollama_stubs(page)
        else:
            page.route(
                "**/api/providers/*/models",
                lambda r: (
                    r.fulfill(json=GENERIC_MODELS) if r.request.method == "GET" else r.continue_()
                ),
            )
        if s.setup is not None:
            s.setup(page, state)
        route_hash = s.hash
        for key, value in ids.items():
            route_hash = route_hash.replace("{" + key + "}", value)
        page.goto(base + "/" + route_hash)
        page.locator(s.ready).first.wait_for(state="visible", timeout=20000)
        text = page.locator("body").inner_text()
        if "Unauthorized" in text or '"detail"' in text[:200]:
            raise CaptureError(f"{s.name}: the page is the unauthenticated state")
        if s.prepare:
            s.prepare(Ctx(page, base, ids, theme, token, state))
        _mask(page)  # every surface: run-to-run values pinned in their own shape
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)  # transitions settle; the flash is visible for 5 s
        target = out / f"{s.name}--{theme}--{width}.png"
        if s.shot:
            page.locator(s.shot).first.screenshot(path=str(target), animations="disabled")
        else:
            # The shell scrolls inside panes, so a full-page shot needs a taller viewport:
            # grow it by the largest hidden overflow, then shoot the whole page.
            excess = page.evaluate(
                "() => Math.max(0, ...Array.from(document.querySelectorAll('*')).filter("
                "e => !e.closest('[role=listbox]') && e.scrollHeight > e.clientHeight + 1"
                " && /(auto|scroll)/.test("
                "getComputedStyle(e).overflowY)).map(e => e.scrollHeight - e.clientHeight))"
            )
            if excess:
                page.set_viewport_size(
                    {"width": viewport["width"], "height": viewport["height"] + excess}
                )
                page.wait_for_timeout(300)
            page.screenshot(path=str(target), animations="disabled", full_page=True)
        return target
    finally:
        context.close()
        if s.restore is not None:
            s.restore(base, token, ids)
        if s.name == "flash-after-save":  # undo the rename so the next theme starts clean
            name, fields = FLASH_PROVIDER
            _api(
                base,
                token,
                "PUT",
                f"/api/providers/{ids['flash']}",
                {"name": name, "type": "mock", **fields},
            )


def _patch_or_continue(route) -> None:
    if (
        route.request.method == "GET"
        and route.request.url.rstrip("/").count("/api/providers/") == 1
    ):
        tail = route.request.url.split("/api/providers/", 1)[1]
        if "/" not in tail.split("?")[0]:
            _patch_token_rows(route)
            return
    route.fallback()


# ── CLI ──────────────────────────────────────────────────────────────────────


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", help="output directory (outside the repo; empty unless --force)")
    p.add_argument("--surfaces", help="comma-separated surface names to capture")
    p.add_argument("--list", action="store_true", help="print the surface table and exit")
    p.add_argument("--keep", action="store_true", help="keep the scratch data tree")
    p.add_argument("--force", action="store_true", help="allow a non-empty --out")
    p.add_argument(
        "--widths",
        default=",".join(str(w) for w in DEFAULT_WIDTHS),
        help="comma-separated viewport widths to capture (default: %(default)s)",
    )
    p.add_argument(
        "--keep-running",
        action="store_true",
        help="start and seed the scratch instance, print its URL/port/data dir/PID, and exit "
        "leaving it running (no --out needed; the HAT reuses the seed)",
    )
    return p.parse_args(argv)


def maybe_reexec_in_netns(argv: list[str]) -> None:
    if os.environ.get("THE_ONE_TEST_NETNS") != "1" or os.environ.get(NETNS_SENTINEL):
        return
    probe = subprocess.run(
        ["unshare", "-rn", "sh", "-c", "ip link set lo up"], capture_output=True, text=True
    )
    if probe.returncode != 0:
        raise CaptureError(
            "THE_ONE_TEST_NETNS=1 but 'unshare -rn' + 'ip link set lo up' is unavailable here "
            "(need util-linux unshare, iproute2 ip, unprivileged user namespaces). "
            "Unset THE_ONE_TEST_NETNS to run without isolation."
        )
    print("ui_capture: re-running in an isolated loopback-only network namespace", file=sys.stderr)
    env = dict(os.environ, **{NETNS_SENTINEL: "1"})
    os.execvpe(
        "unshare",
        ["unshare", "-rn", "sh", "-c", 'ip link set lo up && exec "$@"', "sh", sys.executable]
        + [str(Path(__file__).resolve())]
        + argv,
        env,
    )


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=30
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def keep_running(port: int, scratch: Path) -> int:
    """Start and seed the scratch instance, print how to reach it, leave it running.

    The server is detached into its own session so it outlives this script. It is not
    run in a network namespace (a browser outside it could not reach the server), and
    the scratch tree is kept. Stop it by the printed PID only."""
    data_dir = scratch / "data"
    base, proc, token = start_instance(
        port, data_dir, scratch / "cwd", scratch / "serve.log", detach=True
    )
    try:
        seed(base, token, scratch / "home", data_dir)
    except BaseException:
        stop_instance(proc)
        raise
    print(f"URL:        {base}/")
    print(f"port:       {port}")
    print(f"data dir:   {data_dir}")
    print(f"PID:        {proc.pid}")
    print(f"credential: {data_dir / 'api-credential'}")
    print(f"log:        {scratch / 'serve.log'}")
    print(f"stop with:  kill {proc.pid}")
    return 0


def run(argv: list[str]) -> int:
    args = parse_args(argv)
    if args.list:
        print_table()
        return 0
    if args.keep_running and args.out:
        raise CaptureError("--keep-running takes no --out (it captures nothing)")
    if not args.keep_running and not args.out:
        raise CaptureError("--out DIR is required")
    widths = [int(w) for w in args.widths.split(",") if w.strip()]
    if unknown_w := [w for w in widths if w not in SIZES]:
        raise CaptureError(f"unknown width(s) {unknown_w}; known: {sorted(SIZES)}")
    out = Path(args.out).expanduser().resolve() if args.out else None
    # Refusals that need nothing started come before the namespace re-run.
    port = pick_port()
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    scratch = Path.home() / ".cache" / "the-one-ui-capture" / run_id
    data_dir = scratch / "data"
    check_capture_safety(
        port,
        data_dir,
        out if out is not None else scratch,
        default_data_dir(),
        collect_env_data_dirs(dict(os.environ), REPO_ROOT),
        REPO_ROOT,
    )
    if args.keep_running:
        return keep_running(port, scratch)
    if out.exists() and any(out.iterdir()) and not args.force:
        raise CaptureError(f"--out {out} is not empty; pass --force to write into it")
    maybe_reexec_in_netns(argv)

    wanted = [n.strip() for n in args.surfaces.split(",")] if args.surfaces else None
    known = {s.name for s in SURFACES}
    if wanted and (unknown := [n for n in wanted if n not in known]):
        raise CaptureError(f"unknown surface(s): {', '.join(unknown)} (see --list)")
    todo = [s for s in SURFACES if wanted is None or s.name in wanted]
    needs_mcp = any(s.needs_mcp and not s.skipped for s in todo)
    needs_chat = any(s.needs_chat and not s.skipped for s in todo)

    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=True)
    proc = None
    captured: list[str] = []
    failed: list[dict] = []
    fixtures = FixtureServers(scratch / "fixtures")
    sandbox_backend: str | None = None
    mcp_seed: dict[str, dict] = {}
    try:
        # Chat sessions are dated against FIXED_NOW (months before the real clock), so the
        # retention purge would take them: a 30-day check interval means no sweep after the
        # startup one, which runs on an empty database before seed_chat.
        base, proc, token = start_instance(
            port,
            data_dir,
            scratch / "cwd",
            scratch / "serve.log",
            extra_env={"THE_ONE_PURGE_CHECK_INTERVAL_SECONDS": "2592000"} if needs_chat else None,
        )
        ids = seed(base, token, scratch / "home", data_dir)
        if needs_chat:
            seed_chat(base, token, ids)
        if needs_mcp:
            for mode in ("ok", "legacy", "401"):
                fixtures.start(mode, port)
            sandbox_backend = probe_sandbox_backend(data_dir, scratch / "cwd")
            print(f"ui_capture: stdio sandbox backend: {sandbox_backend}", file=sys.stderr)
            mcp_seed = seed_mcp(base, token, ids, fixtures, scratch / "home")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=CHROMIUM_DETERMINISM_ARGS)
            try:
                for s in todo:
                    if s.skipped:
                        continue
                    for theme in THEMES:
                        for width in widths_for(s, widths):
                            try:
                                path = capture_one(browser, base, token, ids, s, theme, out, width)
                                captured.append(path.name)
                                print(f"captured {path.name}")
                            except Exception as exc:  # keep going; report at the end
                                failed.append(
                                    {
                                        "surface": s.name,
                                        "theme": theme,
                                        "width": width,
                                        "error": str(exc)[:300],
                                    }
                                )
                                print(
                                    f"FAILED {s.name}--{theme}--{width}: {str(exc)[:200]}",
                                    file=sys.stderr,
                                )
            finally:
                browser.close()
    finally:
        fixtures.stop()
        if proc is not None:
            stop_instance(proc)
        if not args.keep:
            shutil.rmtree(scratch, ignore_errors=True)
    skipped = [{"surface": s.name, "reason": s.skipped} for s in todo if s.skipped]
    manifest = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "git_sha": _git("rev-parse", "HEAD"),
        "git_status": _git("status", "--short").splitlines(),
        "git_status_the_one": _git("status", "--short", "--", "the_one").splitlines(),
        "stdio_sandbox_backend": sandbox_backend,
        "mcp_seed_tests": mcp_seed,
        "viewports": {str(w): SIZES[w] for w in widths},
        "server_time_zone": SERVER_TZ,
        "seed_operator_zone": SEED_ZONE,
        "full_page": True,
        "themes": list(THEMES),
        "browser_time_zone": {x.name: x.tz for x in todo if x.tz != "UTC"} | {"default": "UTC"},
        "locale": "en-US",
        "fixed_clock": FIXED_NOW.isoformat(),
        "captured": captured,
        "failed": failed,
        "skipped": skipped,
    }
    if CHAT_MANIFEST:
        manifest["chat_seed"] = CHAT_MANIFEST
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for item in skipped:
        print(f"SKIPPED {item['surface']}: {item['reason']}")
    print(f"{len(captured)} PNGs, {len(failed)} failed, {len(skipped)} skipped -> {out}")
    return 1 if failed else 0


def main() -> int:
    try:
        return run(sys.argv[1:])
    except CaptureError as exc:
        print(f"ui_capture: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
