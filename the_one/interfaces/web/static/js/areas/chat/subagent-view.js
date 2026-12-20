// App.chat.subagentView -- the read-only view of one sub-agent (Mission 41 Flight 2 leg 3,
// DD8). Opening a sub-agent from a dock line takes over the chat pane (one class on the chrome
// hides the transcript, the health banner, the dock and the composer, so their own `hidden`
// rewrites never matter) and shows: the name (an h2, focused), "Sub-agent of {agent}",
// `model · Provider`, the state line (the dock's words, with Stop while it can be stopped), the
// task as an operator-style bubble, the work, the report or the ending, and in the composer's
// place the words that a sub-agent cannot be messaged. Back to chat restores the chat.
//
// THE MAIN RISK (Architect cycle 2): the chat's own transcript and turn-work instances must
// never render the view (a live turn-work render would take over the parent's open group, and
// the parent is mid-turn while its sub-agent runs). The view builds a SECOND pair on open, over
// a view-only context: its own log element, its own `state`, a chatState stub that answers for
// the chat's id (image URLs), the parent's copy-status node, and stubs for the composer, send
// and hold queue. No proposal cards, no fill receipts. Continue never shows (replay option
// `noContinue`), and a report is promoted only from a `done` run (replay option `reply`).
//
// Live: each `subagents_changed` frame for the chat (through subagents.js's hook) re-reads
// `?after=<last_seq>` (one request in flight plus one trailing), appends the new events to the
// accumulated list and re-renders the work by replay when anything new arrived or the state
// changed; the state line is patched in place. Reads stop when the run has ended or is gone.
//
// Closes (no Back focus step) through leave(): switching chats, New chat, session_deleted,
// join_failed, the idle reset (subagents.js clear), leaving Chats (the router), and /reset.
// A same-id re-join and the parent's turn ending do not close it.
//
// Exposes: el (the view's root, a `.chat-chrome` child), open(run), back(), leave(), isOpen(),
// destroy().
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.chat = window.App.chat || {};

  var CHROME_CLASS = 'chat-chrome--subagent';
  var LIVE = { waiting: true, running: true };
  var TICK_MS = 1000;
  var NO_LONGER = 'This sub-agent is no longer available.';
  var HEADING_SEQ = 0;

  function noop() {}

  function create(ctx) {
    var util = App.ui.util;
    var chromeEl = ctx.chromeEl;
    var chatState = ctx.chatState;
    var parentLog = ctx.messagesEl;

    var root = util.el('div', { className: 'subagent-view', hidden: true });
    root.setAttribute('data-testid', 'subagent-view');

    var isOpen = false;
    var destroyed = false;
    var generation = 0; // bumped by every open and close: an older answer is dropped
    var session = null; // the chat's id
    var detail = null; // the run row (whole)
    var events = [];
    var lastSeq = 0;
    var gone = false; // a later read answered 404
    var inFlight = false;
    var trailing = false;
    var timer = null;
    var unsubTime = null;
    var saved = null; // the parent transcript's scroll, saved on open
    var openedFrom = 'dock'; // 'dock' or 'tool': which control opened the view
    var agentLabel = '';
    var parts = null; // the DOM nodes of the open view
    var vctx = null;
    var vt = null; // the view's own transcript
    var vw = null; // the view's own turn work

    // ── helpers ──────────────────────────────────────────────────────────

    function url(id, suffix) {
      return '/api/chat/sessions/' + encodeURIComponent(session) + '/subagents/' +
        encodeURIComponent(id) + (suffix || '');
    }

    function isLive() { return !!(detail && LIVE[detail.state]); }

    function countCalls() {
      var n = 0;
      for (var i = 0; i < events.length; i++) if (events[i].type === 'tool_call') n += 1;
      return n;
    }

    // The state line's words: the dock's own wording (ui/subagent-dock.js), with the tool count
    // from the events and, while running, what the dock last read it doing.
    function stateText() {
      var run = Object.assign({}, detail, { tool_calls: countCalls() });
      var seen = ctx.subagents && detail.handle ? ctx.subagents.runForHandle(detail.handle) : null;
      if (seen && seen.activity && detail.state === 'running') run.activity = seen.activity;
      return App.ui.subagentDock.words(run, 0, { now: Date.now(), limit: 0 });
    }

    function durationText() {
      var a = Date.parse(detail.started_at || '');
      var b = Date.parse(detail.ended_at || '');
      if (isNaN(a) || isNaN(b)) return '';
      return App.ui.subagentDock.clock(b - a);
    }

    // " · {duration} · N in · N out" after the report's time (the token chunk only when there
    // are tokens).
    function reportSuffix() {
      var bits = [];
      var d = durationText();
      if (d) bits.push(d);
      var tin = Number(detail.input_tokens) || 0;
      var tout = Number(detail.output_tokens) || 0;
      if (tin || tout) bits.push(tin + ' in', tout + ' out');
      return bits.join(' · ');
    }

    function modelText() {
      var model = detail.model || '';
      if (detail.provider_name) model = model ? model + ' · ' + detail.provider_name : detail.provider_name;
      return model;
    }

    // Pinned as the transcript means it (its own threshold).
    function nearBottom(el) {
      var threshold = (ctx.transcript && ctx.transcript.SCROLL_PIN_THRESHOLD) || 80;
      return el.scrollHeight - el.scrollTop - el.clientHeight <= threshold;
    }

    // ── the view-only context ────────────────────────────────────────────

    function buildContext(logEl) {
      var boundId = function () { return session; };
      var c = {
        state: {
          currentSessionPlatform: null,
          currentAgentName: detail ? detail.name : null,
          inFlightSessions: Object.create(null),
          bannerActive: false
        },
        chatState: { boundId: boundId, activeId: boundId },
        messagesEl: logEl,
        copyLiveEl: ctx.copyLiveEl,
        composer: { input: { disabled: true }, focus: noop },
        send: { sendText: function () { return false; } },
        holdQueue: { count: function () { return 0; } },
        proposalCards: null,
        fillReceipts: null
      };
      c.transcript = App.chat.transcript.create(c);
      c.turnWork = App.chat.turnWork.create(c);
      return c;
    }

    // ── the DOM of an open view ──────────────────────────────────────────

    function build() {
      var headingId = 'subagent-view-heading-' + (++HEADING_SEQ);
      var back = App.ui.button({
        variant: 'ghost',
        size: 'sm',
        icon: 'arrow-left',
        label: 'Back to chat',
        testid: 'subagent-view-back',
        onClick: function () { back_(); }
      });
      var bar = util.el('div', { className: 'subagent-view-bar' }, [back]);
      var title = util.el('h2', { className: 'subagent-view-title', id: headingId, tabindex: '-1' });
      title.setAttribute('data-testid', 'subagent-view-heading');
      var sub = util.el('p', { className: 'subagent-view-sub' });
      sub.setAttribute('data-testid', 'subagent-view-subtitle');
      var model = util.el('p', { className: 'subagent-view-model' });
      model.setAttribute('data-testid', 'subagent-view-model');
      var state = util.el('span', { className: 'subagent-view-state' });
      state.setAttribute('data-testid', 'subagent-view-state');
      var stateRow = util.el('div', { className: 'subagent-view-state-row' }, [state]);
      var reason = util.el('p', { className: 'subagent-view-reason', hidden: true });
      reason.setAttribute('data-testid', 'subagent-view-reason');
      var unavailable = util.el('p', { className: 'subagent-view-unavailable', hidden: true });
      unavailable.setAttribute('data-testid', 'subagent-view-unavailable');
      var head = util.el('div', { className: 'subagent-view-head' },
        [title, sub, model, stateRow, reason, unavailable]);
      var log = util.el('div', { className: 'subagent-view-log' });
      log.setAttribute('data-testid', 'subagent-view-log');
      var section = util.el('section', { className: 'subagent-view-body', 'aria-labelledby': headingId },
        [head, log]);
      var footer = util.el('p', { className: 'subagent-view-footer' });
      footer.setAttribute('data-testid', 'subagent-view-footer');
      root.replaceChildren(bar, section, footer);
      parts = {
        back: back, title: title, sub: sub, model: model, state: state, stateRow: stateRow, stop: null,
        reason: reason, unavailable: unavailable, log: log, footer: footer
      };
      vctx = buildContext(log);
      vt = vctx.transcript;
      vw = vctx.turnWork;
    }

    // ── patching what is already drawn ───────────────────────────────────

    function setText(node, text) {
      if (node.textContent !== text) node.textContent = text;
    }

    function patchState() {
      if (!parts || !detail) return;
      setText(parts.title, detail.name || detail.handle || 'Sub-agent');
      setText(parts.sub, 'Sub-agent of ' + agentLabel);
      setText(parts.model, modelText());
      parts.model.hidden = !modelText();
      parts.stateRow.hidden = false;
      setText(parts.state, stateText());
      var stoppable = isLive() && !gone;
      if (stoppable && !parts.stop) {
        parts.stop = App.ui.button({
          variant: 'secondary',
          size: 'sm',
          label: 'Stop',
          ariaLabel: 'Stop ' + (detail.name || detail.handle),
          testid: 'subagent-view-stop',
          onClick: function () { stopRun(); }
        });
        parts.stateRow.appendChild(parts.stop);
      } else if (!stoppable && parts.stop) {
        var hadFocus = document.activeElement === parts.stop;
        parts.stop.remove();
        parts.stop = null;
        if (hadFocus) parts.title.focus();
      } else if (parts.stop) {
        parts.stop.setAttribute('aria-label', 'Stop ' + (detail.name || detail.handle));
      }
      var why = !isLive() && detail.reason ? String(detail.reason) : '';
      setText(parts.reason, why);
      parts.reason.hidden = !why;
      syncTick();
    }

    function syncTick() {
      if (isOpen && isLive() && !gone) {
        if (timer === null) {
          timer = setInterval(function () {
            if (parts && detail) setText(parts.state, stateText());
          }, TICK_MS);
        }
      } else if (timer !== null) {
        clearInterval(timer);
        timer = null;
      }
    }

    // ── the work, by replay ──────────────────────────────────────────────

    function focusables() {
      return parts.log.querySelectorAll('button, a[href], summary, [tabindex]');
    }

    function renderWork() {
      var log = parts.log;
      var wasPinned = nearBottom(log);
      var top = log.scrollTop;
      var opens = [];
      var details = log.querySelectorAll('details');
      var i;
      for (i = 0; i < details.length; i++) opens.push(details[i].open);
      var focusIndex = -1;
      if (log.contains(document.activeElement)) {
        focusIndex = Array.prototype.indexOf.call(focusables(), document.activeElement);
      }
      vt.clearLog();
      vt.addMsg('user', detail.task || '', 'Task from ' + agentLabel, { ts: detail.created_at });
      if (events.length) {
        var live = isLive();
        vw.replay(events, 'Report to ' + agentLabel, {
          trailing: live ? 'working' : 'closed',
          agentName: detail.name,
          reply: detail.state === 'done',
          noContinue: true,
          replyTs: detail.ended_at,
          replySuffix: reportSuffix()
        });
      }
      var fresh = log.querySelectorAll('details');
      for (i = 0; i < fresh.length && i < opens.length; i++) fresh[i].open = opens[i];
      if (wasPinned) log.scrollTop = log.scrollHeight;
      else log.scrollTop = top;
      if (focusIndex >= 0) {
        var list = focusables();
        if (list[focusIndex]) list[focusIndex].focus();
      }
    }

    // ── reads ────────────────────────────────────────────────────────────

    function apply(res) {
      var before = detail ? detail.state : null;
      var incoming = res.events || [];
      var row = Object.assign({}, res);
      delete row.events;
      detail = row;
      if (incoming.length) events = events.concat(incoming);
      if (typeof res.last_seq === 'number') lastSeq = res.last_seq;
      patchState();
      if (incoming.length || before !== detail.state) renderWork();
    }

    function markGone() {
      gone = true;
      setText(parts.unavailable, NO_LONGER);
      parts.unavailable.hidden = false;
      patchState();
    }

    function reread() {
      if (!isOpen || destroyed || gone || !isLive()) return;
      if (inFlight) {
        trailing = true;
        return;
      }
      inFlight = true;
      var gen = generation;
      App.api.fetchJson(url(detail.id, lastSeq > 0 ? '?after=' + lastSeq : '')).then(function (res) {
        if (gen !== generation) return;
        inFlight = false;
        if (chatState.boundId() !== session) { teardown(); return; }
        apply(res);
        if (trailing) { trailing = false; reread(); }
      }, function (err) {
        if (gen !== generation) return;
        inFlight = false;
        trailing = false;
        if (err && err.status === 404) markGone();
      });
    }

    function stopRun() {
      if (!isOpen || !detail || !ctx.subagents) return;
      var gen = generation;
      ctx.subagents.stop(detail).then(function () {
        if (gen === generation) reread();
      });
    }

    // ── open and close ───────────────────────────────────────────────────

    function takeOver() {
      chromeEl.classList.add(CHROME_CLASS);
      root.hidden = false;
    }

    function restoreParentScroll() {
      if (!saved) return;
      if (saved.pinned) parentLog.scrollTop = parentLog.scrollHeight;
      else parentLog.scrollTop = saved.top;
      saved = null;
    }

    // `from` is 'tool' when the run's tool-line button opened it (Back returns focus there);
    // a run with `missing` (a tool line whose run is gone) opens the "no longer available" state.
    function open(run, from) {
      if (destroyed || !run || (!run.id && !run.missing)) return;
      var sid = chatState.boundId();
      if (!sid) return;
      if (isOpen && detail && detail.id === run.id && !run.missing) return;
      if (isOpen) teardown(); // another run: the parent's saved scroll is lost with it (not reachable from the UI)
      generation += 1;
      var gen = generation;
      session = sid;
      detail = null;
      events = [];
      lastSeq = 0;
      gone = false;
      inFlight = false;
      trailing = false;
      openedFrom = from === 'tool' ? 'tool' : 'dock';
      var wasPinned = nearBottom(parentLog);
      var top = parentLog.scrollTop;
      if (run.missing) {
        show(null, run, { top: top, pinned: wasPinned });
        return;
      }
      // The detail is fetched before anything is rendered (the dock's row has previews only).
      App.api.fetchJson(url(run.id, '')).then(function (res) {
        if (gen !== generation || destroyed) return;
        if (chatState.boundId() !== sid) return;
        show(res, run, { top: top, pinned: wasPinned });
      }, function (err) {
        if (gen !== generation || destroyed) return;
        if (err && err.status === 404) {
          show(null, run, { top: top, pinned: wasPinned });
        } else {
          App.ui.flash((err && err.message) || "Couldn't open the sub-agent.", { error: true });
        }
      });
    }

    function show(res, run, scroll) {
      agentLabel = ctx.state.currentAgentName || 'the agent';
      isOpen = true;
      saved = scroll;
      if (res) {
        var row = Object.assign({}, res);
        delete row.events;
        detail = row;
        events = res.events || [];
        lastSeq = typeof res.last_seq === 'number' ? res.last_seq : 0;
      } else {
        detail = { id: run.id, name: run.name, handle: run.handle, state: 'gone' };
      }
      takeOver();
      build();
      setText(parts.footer, 'A sub-agent takes its task from ' + agentLabel + ' and cannot be messaged.');
      if (res) {
        patchState();
        renderWork();
        parts.log.scrollTop = parts.log.scrollHeight;
      } else {
        gone = true;
        setText(parts.title, run.name || run.handle || 'Sub-agent');
        setText(parts.sub, 'Sub-agent of ' + agentLabel);
        parts.model.hidden = true;
        parts.stateRow.hidden = true;
        setText(parts.unavailable, NO_LONGER);
        parts.unavailable.hidden = false;
      }
      unsubTime = App.time.onChange(function () {
        if (!isOpen || !parts) return;
        App.ui.message.relabel(parts.log, function (ts) {
          var d = new Date(ts);
          return isNaN(d.getTime()) ? null : App.time.formatClock(d);
        });
      });
      parts.title.focus();
    }

    // The quiet teardown every close shares: no focus step.
    function teardown() {
      generation += 1;
      var was = isOpen;
      isOpen = false;
      inFlight = false;
      trailing = false;
      if (timer !== null) { clearInterval(timer); timer = null; }
      if (unsubTime) { try { unsubTime(); } catch (e) { /* released */ } unsubTime = null; }
      if (vt) {
        vt.clearLog();
        vt.destroy();
      }
      if (vw) vw.reset();
      vt = null;
      vw = null;
      vctx = null;
      parts = null;
      detail = null;
      events = [];
      root.replaceChildren();
      root.hidden = true;
      chromeEl.classList.remove(CHROME_CLASS);
      if (was) restoreParentScroll();
      return was;
    }

    // A button focus can land on: not hidden, and not inside a closed work group.
    function usable(btn) {
      if (!btn || btn.closest('[hidden]')) return false;
      var d = btn.closest('details');
      return !d || d.open;
    }

    // Focus returns to the opener (looked up now): the dock line's name or the run's tool-line
    // button, whichever opened it, then the other, then the composer's input, then the log.
    function focusAfterBack(runId, handle) {
      var dockBtn = runId ? chromeEl.querySelector(
        '[data-run-id="' + runId + '"] [data-testid="subagent-dock-name"]') : null;
      var toolBtn = handle ? parentLog.querySelector(
        '[data-testid="subagent-tool-open"][data-handle="' + handle + '"]') : null;
      var order = openedFrom === 'tool' ? [toolBtn, dockBtn] : [dockBtn, toolBtn];
      for (var i = 0; i < order.length; i++) {
        if (usable(order[i])) { order[i].focus(); return; }
      }
      var input = ctx.composer && ctx.composer.input;
      if (input && !input.disabled && !input.closest('[hidden]')) { input.focus(); return; }
      if (!parentLog.hasAttribute('tabindex')) parentLog.setAttribute('tabindex', '-1');
      parentLog.focus();
    }

    function back_() {
      var runId = detail && detail.id;
      var handle = detail && detail.handle;
      if (!teardown()) return;
      focusAfterBack(runId, handle);
    }

    // The close with no focus step (a chat switch, a deletion, leaving Chats, /reset).
    function leave() {
      teardown(); // also drops a detail read still in flight (its generation is stale)
    }

    // ── wiring ───────────────────────────────────────────────────────────

    if (ctx.subagents) {
      ctx.subagents.setOpen(open);
      ctx.subagents.setOnChanged(function () { reread(); });
      ctx.subagents.setOnLeave(leave);
    }
    var unsubRoute = null;
    if (window.App.router && typeof window.App.router.onRouteChange === 'function') {
      unsubRoute = window.App.router.onRouteChange(function (info) {
        if (info && info.destination !== 'chats') leave();
      });
    }

    return {
      el: root,
      open: open,
      back: back_,
      leave: leave,
      isOpen: function () { return isOpen; },
      destroy: function () {
        destroyed = true;
        leave();
        if (unsubRoute) { try { unsubRoute(); } catch (e) { /* released */ } unsubRoute = null; }
      }
    };
  }

  window.App.chat.subagentView = { create: create };
})();
