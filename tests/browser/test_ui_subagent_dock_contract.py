# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Engine-parametrized contract tests for ``App.ui.subagentDock`` (Mission 41 F2 L2, flight DD6
and DD7): the dock above the chat composer that shows each sub-agent of the chat's latest turn.
The structure and names, the words of every line state, Stop only on live lines, an update that
keeps focus, the height bound, the contrast of its text in both themes and the three-row wrap
at the smallest window.

Chromium and WebKit through ``engine_page`` + ``load_harness`` (no app spawn); falls in the
``contracts-chat`` lane. The dock only shows mid-run, so the sweep lanes never see it: the
contrast check lives here.
"""

from __future__ import annotations

import re

import pytest
from browser._ui_engines import load_harness
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

THEMES = ["dark", "light"]
NOW = "2026-12-20T10:00:30+00:00"  # ms are computed in the page from this
T0 = "2026-12-20T10:00:00+00:00"

MOUNT_JS = """(opts) => {
  window.__calls = [];
  window.__fetches = 0;
  const realFetch = window.fetch;
  window.fetch = function () { window.__fetches += 1; return realFetch.apply(this, arguments); };
  const root = document.getElementById('harness-root');
  root.style.padding = '16px';
  root.style.width = opts.width + 'px';
  window.__d = App.ui.subagentDock({
    onOpen: (r) => window.__calls.push(['open', r.id]),
    onStop: (r) => window.__calls.push(['stop', r.id]),
    onStopAll: () => window.__calls.push(['stopAll'])
  });
  root.appendChild(window.__d.el);
  return true;
}"""

UPDATE_JS = (
    """([runs, meta]) => {
  meta.now = Date.parse(meta.now || '%s');
  window.__d.update(runs, meta);
  return true;
}"""
    % NOW
)


def _run(rid: str, name: str, state: str, **extra: object) -> dict:
    base = {
        "id": rid,
        "handle": "s" + rid[-1],
        "name": name,
        "model": "mock-default",
        "provider_name": "Mock",
        "state": state,
        "started_at": T0,
        "ended_at": None,
        "step_count": 0,
        "tool_calls": 0,
    }
    base.update(extra)
    return base


def _mount(page: Page, theme: str = "dark", width: int = 900) -> None:
    load_harness(page, theme)
    page.add_style_tag(content="* { transition: none !important; }")
    page.evaluate(MOUNT_JS, {"width": width})


def _update(page: Page, runs: list[dict], limit: int = 5) -> None:
    page.evaluate(UPDATE_JS, [runs, {"limit": limit}])


def _line(page: Page, rid: str):
    return page.locator(f'[data-testid="subagent-dock-line"][data-run-id="{rid}"]')


def _state_text(page: Page, rid: str) -> str:
    return _line(page, rid).locator('[data-testid="subagent-dock-state"]').inner_text().strip()


# (state, extra fields, the words)
STATE_CASES = [
    ("waiting", {"started_at": None}, "Waiting · 1 of 5 running"),
    (
        "running",
        {"activity": {"kind": "tool", "name": "read_file", "count": 1}},
        "Running · read_file · 0:30",
    ),
    (
        "running",
        {"activity": {"kind": "tool", "name": "read_file", "count": 3}},
        "Running · read_file +2 more · 0:30",
    ),
    ("running", {"activity": {"kind": "thinking"}}, "Running · thinking · 0:30"),
    ("running", {"activity": {"kind": "waiting_for_model"}}, "Waiting for the model · 0:30"),
    (
        "done",
        {"ended_at": "2026-12-20T10:01:05+00:00", "tool_calls": 4},
        "Done · 4 tool calls · 1:05",
    ),
    (
        "done",
        {"ended_at": "2026-12-20T10:00:09+00:00", "tool_calls": 1},
        "Done · 1 tool call · 0:09",
    ),
    ("stopped_by_operator", {"ended_at": T0}, "Stopped by you"),
    ("stopped_by_agent", {"ended_at": T0}, "Stopped by the agent"),
    ("stopped_with_turn", {"ended_at": T0}, "Stopped with the turn"),
    ("error", {"ended_at": T0, "reason": "boom"}, "Ended with an error"),
    ("needs_sign_in", {"ended_at": T0}, "Needs a sign-in"),
    (
        "step_limit",
        {"ended_at": "2026-12-20T10:03:07+00:00", "step_count": 12},
        "Reached its step limit · 12 steps · 3:07",
    ),
    ("out_of_room", {"ended_at": T0}, "Ran out of room"),
    ("interrupted", {"ended_at": T0}, "Stopped when the app closed"),
    (
        "done",
        {"started_at": "2026-12-20T08:00:00+00:00", "ended_at": "2026-12-20T09:02:03+00:00"},
        "Done · 0 tool calls · 1:02:03",
    ),
]


@pytest.mark.floor("area", "ui-contracts")
def test_structure_landmark_header_and_names(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _update(
        p,
        [
            _run("sub_1", "alpha", "running", activity={"kind": "thinking"}),
            _run("sub_2", "beta", "waiting", started_at=None),
            _run("sub_3", "gamma", "done", ended_at=T0),
        ],
        limit=1,
    )
    region = p.get_by_role("region", name="Sub-agents")
    expect(region).to_have_count(1)
    assert p.evaluate("() => __d.el.tagName") == "SECTION"
    header = p.get_by_test_id("subagent-dock-header")
    expect(header).to_have_text("Sub-agents · 1 running · 1 waiting · 1 done")
    expect(p.get_by_role("button", name="Stop all sub-agents")).to_have_count(1)
    # One line per run, the name a real button, "model · Provider" under it.
    expect(p.get_by_test_id("subagent-dock-line")).to_have_count(3)
    expect(p.get_by_role("button", name="alpha", exact=True)).to_have_count(1)
    expect(_line(p, "sub_1").locator(".ui-subagent-dock-model")).to_have_text("mock-default · Mock")
    # Stop is named for its line and only live lines have it.
    expect(p.get_by_role("button", name="Stop alpha")).to_have_count(1)
    expect(p.get_by_role("button", name="Stop beta")).to_have_count(1)
    expect(p.get_by_role("button", name="Stop gamma")).to_have_count(0)
    assert p.evaluate("() => __fetches") == 0


def test_header_counts_follow_the_runs(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _update(p, [_run("sub_1", "alpha", "running", activity={"kind": "thinking"})])
    expect(p.get_by_test_id("subagent-dock-header")).to_have_text("Sub-agents · 1 running")
    _update(p, [_run("sub_1", "alpha", "waiting", started_at=None)])
    expect(p.get_by_test_id("subagent-dock-header")).to_have_text("Sub-agents · 1 waiting")
    _update(p, [_run("sub_1", "alpha", "done", ended_at=T0)])
    expect(p.get_by_test_id("subagent-dock-header")).to_have_text("Sub-agents · 1 done")


@pytest.mark.parametrize(("state", "extra", "words"), STATE_CASES)
def test_every_line_state_reads_its_words(
    engine_page: Page, state: str, extra: dict, words: str
) -> None:
    p = engine_page
    _mount(p)
    runs = [_run("sub_1", "alpha", "running", activity={"kind": "thinking"})]
    runs.append(_run("sub_2", "beta", state, **extra))
    _update(p, runs, limit=5)
    assert _state_text(p, "sub_2") == words
    assert p.evaluate("() => __d.el.querySelector('[data-run-id=sub_2]').dataset.state") == state


def test_stop_only_on_waiting_and_running_lines_and_the_callbacks(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    runs = [
        _run("sub_1", "alpha", "running", activity={"kind": "thinking"}),
        _run("sub_2", "beta", "waiting", started_at=None),
        _run("sub_3", "gamma", "done", ended_at=T0),
        _run("sub_4", "delta", "stopped_by_operator", ended_at=T0),
    ]
    _update(p, runs)
    stops = p.get_by_test_id("subagent-dock-stop")
    expect(stops).to_have_count(2)
    p.get_by_role("button", name="alpha", exact=True).click()
    p.get_by_role("button", name="Stop beta").click()
    p.get_by_role("button", name="Stop all sub-agents").click()
    assert p.evaluate("() => __calls") == [["open", "sub_1"], ["stop", "sub_2"], ["stopAll"]]


def test_the_dock_hides_with_no_live_run_and_drops_stop_all(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _update(p, [_run("sub_1", "alpha", "running", activity={"kind": "thinking"})])
    expect(p.get_by_test_id("subagent-dock")).to_be_visible()
    _update(p, [_run("sub_1", "alpha", "done", ended_at=T0)])
    expect(p.get_by_test_id("subagent-dock")).to_be_hidden()
    assert p.evaluate("() => __d.el.hidden") is True
    _update(p, [])
    expect(p.get_by_test_id("subagent-dock-line")).to_have_count(0)
    _update(p, [_run("sub_1", "alpha", "running", activity={"kind": "thinking"})])
    expect(p.get_by_test_id("subagent-dock")).to_be_visible()
    expect(p.get_by_test_id("subagent-dock-stop-all")).to_be_visible()


def test_update_changes_lines_in_place_and_keeps_focus(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _update(
        p,
        [
            _run("sub_1", "alpha", "running", activity={"kind": "thinking"}),
            _run("sub_2", "beta", "running", activity={"kind": "thinking"}),
        ],
    )
    p.evaluate(
        "() => { window.__li = __d.el.querySelector('[data-run-id=sub_1]'); window.__name = __li.querySelector('[data-testid=subagent-dock-name]'); window.__name.focus(); }"
    )
    # A tick-like update (new activity, same lines) leaves the very same nodes and the focus.
    _update(
        p,
        [
            _run("sub_1", "alpha", "running", activity={"kind": "tool", "name": "ls", "count": 1}),
            _run("sub_2", "beta", "running", activity={"kind": "thinking"}),
        ],
    )
    assert p.evaluate(
        "() => ({sameLi: __d.el.querySelector('[data-run-id=sub_1]') === __li, sameName: __li.querySelector('[data-testid=subagent-dock-name]') === __name, focus: document.activeElement === __name})"
    ) == {"sameLi": True, "sameName": True, "focus": True}
    assert _state_text(p, "sub_1") == "Running · ls · 0:30"
    # tick() moves the elapsed time from the last update's own clock; here a later `now`.
    p.evaluate(
        "() => { __d.update([{id:'sub_1', name:'alpha', model:'m', provider_name:'P', state:'running', started_at:'%s', activity:{kind:'thinking'}}], {limit:5, now: Date.parse('2026-12-20T10:01:00+00:00')}); }"
        % T0
    )
    assert _state_text(p, "sub_1") == "Running · thinking · 1:00"
    # A Stop removed by an ending leaves the name (and the line) where they were.
    p.evaluate("() => { document.querySelector('[data-testid=subagent-dock-stop]').focus(); }")
    _update(
        p,
        [
            _run("sub_1", "alpha", "done", ended_at=T0),
            _run("sub_2", "beta", "running", activity={"kind": "thinking"}),
        ],
    )
    expect(p.get_by_role("button", name="Stop alpha")).to_have_count(0)
    assert p.evaluate("() => __d.el.querySelector('[data-run-id=sub_1]') === __li") is True
    assert (
        p.evaluate("() => document.activeElement === document.body") is True
    )  # the area module moves it


def test_lines_follow_the_order_of_the_runs(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    a = _run("sub_1", "alpha", "running", activity={"kind": "thinking"})
    b = _run("sub_2", "beta", "running", activity={"kind": "thinking"})
    c = _run("sub_3", "gamma", "running", activity={"kind": "thinking"})
    _update(p, [a, b])
    _update(p, [a, b, c])
    ids = p.evaluate(
        "() => Array.from(__d.el.querySelectorAll('[data-run-id]')).map((n) => n.dataset.runId)"
    )
    assert ids == ["sub_1", "sub_2", "sub_3"]
    _update(p, [c, a])
    ids = p.evaluate(
        "() => Array.from(__d.el.querySelectorAll('[data-run-id]')).map((n) => n.dataset.runId)"
    )
    assert ids == ["sub_3", "sub_1"]


def test_the_list_has_a_height_bound_and_scrolls_inside_itself(engine_page: Page) -> None:
    p = engine_page
    p.set_viewport_size({"width": 1000, "height": 900})
    _mount(p)
    _update(
        p,
        [
            _run(f"sub_{i}", f"agent-{i}", "running", activity={"kind": "thinking"})
            for i in range(1, 21)
        ],
        limit=20,
    )
    out = p.evaluate(
        """() => {
          const list = __d.el.querySelector('[data-testid=subagent-dock-list]');
          const all = __d.el.querySelector('[data-testid=subagent-dock-stop-all]');
          const head = __d.el.querySelector('[data-testid=subagent-dock-header]');
          list.scrollTop = list.scrollHeight;
          const lr = list.getBoundingClientRect(), ar = all.getBoundingClientRect();
          return {client: list.clientHeight, scroll: list.scrollHeight, overflowY: getComputedStyle(list).overflowY,
                  allVisible: ar.top >= 0 && ar.bottom <= window.innerHeight && ar.bottom <= lr.top + 1,
                  headTop: head.getBoundingClientRect().top};
        }"""
    )
    assert out["scroll"] > out["client"], out
    assert out["client"] <= 900 * 0.35, out  # about a third of the pane
    assert out["overflowY"] in ("auto", "scroll"), out
    assert out["allVisible"], out  # Stop all stays above the scrolling list


@pytest.mark.parametrize("theme", THEMES)
def test_text_contrast_in_both_themes(engine_page: Page, theme: str) -> None:
    p = engine_page
    _mount(p, theme)
    _update(
        p,
        [
            _run("sub_1", "alpha", "running", activity={"kind": "tool", "name": "ls", "count": 1}),
            _run("sub_2", "beta", "waiting", started_at=None),
            _run("sub_3", "gamma", "done", ended_at=T0, tool_calls=2),
            _run("sub_4", "delta", "error", ended_at=T0),
            _run("sub_5", "eps", "needs_sign_in", ended_at=T0),
        ],
    )
    nodes = p.evaluate(
        """() => {
          const cs = (n) => getComputedStyle(n);
          const bg = cs(__d.el).backgroundColor;
          const pick = (sel) => Array.from(__d.el.querySelectorAll(sel)).map((n) => ({sel, color: cs(n).color, text: n.textContent.trim()}));
          return {bg, items: [].concat(pick('.ui-subagent-dock-title'), pick('.ui-subagent-dock-counts'),
            pick('.ui-subagent-dock-name'), pick('.ui-subagent-dock-model'), pick('.ui-subagent-dock-state'),
            pick('.ui-subagent-dock-stop'), pick('.ui-subagent-dock-stop-all'))};
        }"""
    )
    ground = _rgb(nodes["bg"])
    assert nodes["items"], nodes
    for item in nodes["items"]:
        ratio = _contrast(_rgb(item["color"]), ground)
        assert ratio >= 4.5, (theme, item, ratio)


@pytest.mark.parametrize("theme", THEMES)
def test_at_the_smallest_window_a_line_wraps_to_three_rows(engine_page: Page, theme: str) -> None:
    p = engine_page
    p.set_viewport_size({"width": 320, "height": 480})
    _mount(p, theme, width=288)
    _update(
        p,
        [
            _run(
                "sub_1",
                "a-rather-long-sub-agent-name",
                "running",
                model="a-very-long-model-name:latest-quant",
                activity={"kind": "tool", "name": "read_file", "count": 2},
            ),
            _run("sub_2", "short", "waiting", started_at=None),
        ],
    )
    out = p.evaluate(
        """() => {
          const line = __d.el.querySelector('[data-run-id=sub_1]');
          const r = (sel) => line.querySelector(sel).getBoundingClientRect();
          const name = r('.ui-subagent-dock-name'), stop = r('.ui-subagent-dock-stop');
          const model = r('.ui-subagent-dock-model'), state = r('.ui-subagent-dock-state');
          const list = __d.el.querySelector('[data-testid=subagent-dock-list]');
          const doc = document.documentElement;
          return {name: [name.top, name.bottom], stop: [stop.top, stop.bottom], model: model.top, state: state.top,
                  nameLeft: name.left, stopRight: stop.right, dockRight: __d.el.getBoundingClientRect().right,
                  listScrollsSideways: list.scrollWidth > list.clientWidth, dockSideways: __d.el.scrollWidth > __d.el.clientWidth,
                  pageSideways: doc.scrollWidth > doc.clientWidth};
        }"""
    )
    # Row 1: name and Stop side by side; row 2: the model; row 3: the state.
    assert out["stop"][0] < out["name"][1] and out["name"][0] < out["stop"][1], out
    assert out["model"] >= out["name"][1] - 1, out
    assert out["state"] >= out["model"], out
    assert out["stopRight"] <= out["dockRight"] + 0.5, out
    assert not out["listScrollsSideways"] and not out["dockSideways"] and not out["pageSideways"], (
        out
    )
    # The wide layout keeps one row.
    p.set_viewport_size({"width": 1200, "height": 800})
    p.evaluate("() => { document.getElementById('harness-root').style.width = '900px'; }")
    wide = p.evaluate(
        """() => {
          const line = __d.el.querySelector('[data-run-id=sub_1]');
          const t = (sel) => line.querySelector(sel).getBoundingClientRect().top;
          return [t('.ui-subagent-dock-name'), t('.ui-subagent-dock-model'), t('.ui-subagent-dock-state'), t('.ui-subagent-dock-stop')];
        }"""
    )
    assert max(wide) - min(wide) < 24, wide


def test_destroy_makes_every_method_a_no_op(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _update(p, [_run("sub_1", "alpha", "running", activity={"kind": "thinking"})])
    p.evaluate("() => { __d.destroy(); __d.update([], {}); __d.tick(); }")
    expect(p.get_by_test_id("subagent-dock-line")).to_have_count(1)
    assert p.evaluate("() => __fetches") == 0


# ── M41 F3 L4: left-running runs (the badge, the header, the cap line) ──────────────────


def _update_meta(page: Page, runs: list[dict], **meta: object) -> None:
    page.evaluate(UPDATE_JS, [runs, {"limit": 5, **meta}])


def test_a_background_line_shows_the_badge_as_text_outside_the_name_button(
    engine_page: Page,
) -> None:
    p = engine_page
    _mount(p)
    _update(
        p,
        [
            _run("sub_1", "alpha", "running", background=True, activity={"kind": "thinking"}),
            _run("sub_2", "beta", "running", background=False, activity={"kind": "thinking"}),
            _run("sub_3", "gamma", "done", background=True, ended_at=T0),
        ],
    )
    badge = _line(p, "sub_1").get_by_test_id("subagent-dock-badge")
    expect(badge).to_have_text("Background")
    assert badge.evaluate("n => n.className") == "ui-subagent-dock-badge"
    # Outside the name button, so the accessible names do not change.
    assert (
        p.evaluate("() => !!__d.el.querySelector('button [data-testid=subagent-dock-badge]')")
        is False
    )
    expect(p.get_by_role("button", name="alpha", exact=True)).to_have_count(1)
    expect(p.get_by_role("button", name="Stop alpha")).to_have_count(1)
    expect(_line(p, "sub_2").get_by_test_id("subagent-dock-badge")).to_have_count(0)
    expect(_line(p, "sub_3").get_by_test_id("subagent-dock-badge")).to_have_count(0)  # ended
    # The badge goes when the run is no longer background (an in-place update).
    _update(p, [_run("sub_1", "alpha", "running", activity={"kind": "thinking"})])
    expect(p.get_by_test_id("subagent-dock-badge")).to_have_count(0)


def test_the_header_says_in_the_background_only_when_every_live_line_is(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    header = p.get_by_test_id("subagent-dock-header")
    bg = _run("sub_1", "alpha", "running", background=True, activity={"kind": "thinking"})
    _update(p, [bg])
    expect(header).to_have_text("Sub-agents · 1 running in the background")
    _update(p, [bg, _run("sub_3", "gamma", "done", ended_at=T0)])
    expect(header).to_have_text("Sub-agents · 1 running in the background · 1 done")
    # A mixed set (one background line, one live line that is not) reads plain.
    plain = _run("sub_2", "beta", "running", activity={"kind": "thinking"})
    _update(p, [bg, plain])
    expect(header).to_have_text("Sub-agents · 2 running")
    # A background line plus a waiting background line: every live line is one.
    waiting = _run("sub_4", "delta", "waiting", background=True, started_at=None)
    _update(p, [bg, waiting])
    expect(header).to_have_text("Sub-agents · 1 running in the background · 1 waiting")


def test_the_cap_line_shows_with_wakes_paused_and_keeps_the_dock_shown(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    cap = p.get_by_test_id("subagent-dock-cap")
    done = _run("sub_1", "alpha", "done", ended_at=T0)
    # Not paused: no cap line, and the dock hides with no live run (as before).
    _update_meta(p, [done], agentName="Scout")
    expect(cap).to_be_hidden()
    expect(p.get_by_test_id("subagent-dock")).to_be_hidden()
    # Paused with every run ended: the dock stays, with its ended line and the cap line.
    _update_meta(p, [done], wakesPaused=True, agentName="Scout")
    expect(p.get_by_test_id("subagent-dock")).to_be_visible()
    expect(cap).to_have_text(
        "Scout stopped continuing on its own. Sub-agents that return are handed over with your next message."
    )
    expect(p.get_by_test_id("subagent-dock-line")).to_have_count(1)
    expect(p.get_by_test_id("subagent-dock-stop-all")).to_be_hidden()
    # Paused with no run at all: the cap line alone keeps the dock shown.
    _update_meta(p, [], wakesPaused=True, agentName="Scout")
    expect(p.get_by_test_id("subagent-dock")).to_be_visible()
    # Cleared again: the dock and the line go.
    _update_meta(p, [], agentName="Scout")
    expect(p.get_by_test_id("subagent-dock")).to_be_hidden()
    expect(cap).to_be_hidden()


def _rgb(css: str) -> tuple[float, float, float]:
    m = re.search(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)", css)
    assert m, css
    return float(m.group(1)), float(m.group(2)), float(m.group(3))


def _lum(rgb: tuple[float, float, float]) -> float:
    def ch(v: float) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)
