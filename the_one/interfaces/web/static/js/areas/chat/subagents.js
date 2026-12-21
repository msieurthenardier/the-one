// App.chat.subagents -- the sub-agents dock of the Chats profile (Mission 41 Flight 2 leg 2,
// DD1, DD2, DD4, DD5, DD6, DD7). It reads the current turn's runs of the bound chat
// (`GET /api/chat/sessions/{id}/subagents?current=1`) when a `subagents_changed` frame names
// that chat and on joining a chat that may have some, keeps the dock (`App.ui.subagentDock`)
// current, ticks the elapsed times once a second while it shows, stops one run or all of them,
// moves focus after a Stop, and announces each ending it saw live.
//
// Created by the Chats profile only (the GleepGlorp drawer has no sub-agents).
//
// Exposes: el (the dock, a `.chat-chrome` child between the health banner and the composer),
// statusEl (the persistent polite status node), onJoined(data), onChanged(data), clear(),
// runForHandle(handle) (the per-chat handle -> run map, leg 4 reuses it), setOpen(fn) (the
// name button's callback, `fn(run)`), setOnChanged(fn) (a frame for the bound chat, `fn(data)`),
// setOnLeave(fn) (clear() was called: the chat was left), stop(run) (one Stop, quiet on 404 and
// 409), destroy(). Leg 3's sub-agent view (subagent-view.js) uses the four hooks.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.chat = window.App.chat || {};

  var LIVE = { waiting: true, running: true };
  var TICK_MS = 1000;

  function create(ctx) {
    var chatState = ctx.chatState;
    var generation = 0; // bumped by clear(): an older answer is dropped
    var inFlight = false;
    var trailing = false;
    var runs = [];
    var limit = 0;
    var wakesPaused = false; // the read's `wakes_paused`: the dock's cap line
    var byHandle = Object.create(null);
    // M41 F2 L4 (DD8): every run seen for this chat, by handle: the current reads merge into it,
    // a full list read (loadAll) replaces it; a current read never forgets an earlier turn's run.
    var all = Object.create(null);
    var allFlight = null; // {sid, promise}: the one full read in flight
    var mapHooks = [];
    var known = Object.create(null); // run id -> last state seen (for the endings)
    var announced = Object.create(null);
    var primed = false; // the join's own read is silent
    var timer = null;
    var openRun = function () { /* the sub-agent view wires itself (subagent-view.js) */ };
    var changedHook = null;
    var leaveHook = null;
    var destroyed = false;

    var dock = App.ui.subagentDock({
      onOpen: function (run) { openRun(run); },
      onStop: function (run) { stopRun(run); },
      onStopAll: function () { stopAll(); }
    });

    // The one persistent polite status node: outside the dock, so an ending is announced even
    // when the dock goes with it.
    var statusEl = document.createElement('div');
    statusEl.className = 'visually-hidden';
    statusEl.setAttribute('role', 'status');
    statusEl.setAttribute('data-testid', 'subagent-dock-status');

    function url(suffix) {
      return '/api/chat/sessions/' + encodeURIComponent(chatState.boundId()) + '/subagents' + suffix;
    }

    function anyLive() {
      for (var i = 0; i < runs.length; i++) if (LIVE[runs[i].state]) return true;
      return false;
    }

    function syncTick() {
      if (anyLive() && !destroyed) {
        if (timer === null) timer = setInterval(function () { dock.tick(); }, TICK_MS);
      } else if (timer !== null) {
        clearInterval(timer);
        timer = null;
      }
    }

    function composerFocus() { ctx.composer.focus(); }

    function focusLost(a) {
      return !a || a === document.body || a === document.documentElement || !a.isConnected ||
        !!a.closest('[hidden]');
    }

    // Focus after an in-place action (DD7): after a line's Stop the next live line's Stop, else
    // the previous one's, else Stop all, else the composer's input; when the dock goes while
    // focus was inside it, the composer's input.
    function focusTarget(focusedRunId, order) {
      if (focusedRunId) {
        var at = order.indexOf(focusedRunId);
        var i;
        var stopOf = function (id) {
          var b = dock.el.querySelector('[data-run-id="' + id + '"] [data-testid="subagent-dock-stop"]');
          return b && !b.closest('[hidden]') ? b : null;
        };
        for (i = at + 1; i < order.length; i++) { var n = stopOf(order[i]); if (n) return n; }
        for (i = at - 1; i >= 0; i--) { var p = stopOf(order[i]); if (p) return p; }
        var all = dock.el.querySelector('[data-testid="subagent-dock-stop-all"]');
        if (all && !all.hidden && !dock.el.hidden) return all;
      }
      return null;
    }

    function render() {
      var active = document.activeElement;
      var inside = !!(active && dock.el.contains(active));
      var focusedRun = null;
      if (inside) {
        var line = active.closest('[data-run-id]');
        if (line && active.getAttribute('data-testid') === 'subagent-dock-stop') {
          focusedRun = line.getAttribute('data-run-id');
        }
      }
      var order = Array.prototype.map.call(dock.el.querySelectorAll('[data-run-id]'), function (n) {
        return n.getAttribute('data-run-id');
      });
      dock.update(runs, {
        limit: limit,
        wakesPaused: wakesPaused,
        agentName: ctx.state.currentAgentName || ''
      });
      syncTick();
      if (inside && focusLost(document.activeElement)) {
        var target = focusTarget(focusedRun, order);
        if (target) target.focus();
        else composerFocus();
      }
    }

    function announce(next, silent) {
      var said = [];
      for (var i = 0; i < next.length; i++) {
        var r = next[i];
        var before = known[r.id];
        var ended = !LIVE[r.state];
        // An ending is announced once, when a read after the join sees a run that was live (or
        // not yet seen) now ended; the join's own read, ticks and steps say nothing.
        if (ended && !silent && !announced[r.id] && (before === undefined || LIVE[before])) {
          announced[r.id] = true;
          said.push((r.name || r.handle) + ': ' + App.ui.subagentDock.endWords(r.state));
        }
        known[r.id] = r.state;
        if (silent && ended) announced[r.id] = true;
      }
      if (said.length) statusEl.textContent = said.join('. ');
    }

    function apply(list, newLimit, silent, paused) {
      var next = list || [];
      announce(next, silent);
      // The cap line is announced once, when it first appears after the join (M41 F3 L4).
      var nowPaused = paused === true;
      if (nowPaused && !wakesPaused && !silent) {
        statusEl.textContent = App.ui.subagentDock.capText(ctx.state.currentAgentName);
      }
      wakesPaused = nowPaused;
      runs = next;
      limit = newLimit || 0;
      byHandle = Object.create(null);
      for (var i = 0; i < runs.length; i++) {
        if (!runs[i].handle) continue;
        byHandle[runs[i].handle] = runs[i];
        all[runs[i].handle] = runs[i];
      }
      render();
      mapChanged();
    }

    function mapChanged() {
      for (var i = 0; i < mapHooks.length; i++) {
        try { mapHooks[i](); } catch (e) { /* one subscriber never blocks the others */ }
      }
    }

    // One full list read of the chat (no `current`): builds the history map the tool-line
    // buttons and the work headers read. Coalesced; an answer for a chat that is no longer the
    // bound one is dropped. A clear() does not cancel it (a join clears right after its replay,
    // which is what asks for this read).
    function loadAll() {
      var sid = chatState.boundId();
      if (destroyed || !sid) return Promise.resolve();
      if (allFlight && allFlight.sid === sid) return allFlight.promise;
      var flight = { sid: sid, promise: null };
      flight.promise = App.api.fetchJson(url('')).then(function (res) {
        if (allFlight === flight) allFlight = null;
        if (destroyed || chatState.boundId() !== sid) return;
        var next = Object.create(null);
        var rows = (res && res.subagents) || [];
        for (var i = 0; i < rows.length; i++) if (rows[i].handle) next[rows[i].handle] = rows[i];
        for (var h in byHandle) next[h] = byHandle[h]; // the current read is the fresher
        all = next;
        mapChanged();
      }, function () {
        if (allFlight === flight) allFlight = null;
      });
      allFlight = flight;
      return flight.promise;
    }

    // A tool-line button was pressed (DD8): the run from the map, else after one full list
    // read; a handle with no run opens the view's "no longer available" state.
    function openHandle(handle, name) {
      var run = all[handle] || byHandle[handle];
      if (run) { openRun(run, 'tool'); return; }
      loadAll().then(function () {
        var found = all[handle] || byHandle[handle];
        openRun(found || { missing: true, handle: handle, name: name }, 'tool');
      });
    }

    // The coalesced read: one request in flight per chat, plus one trailing request when a frame
    // arrived meanwhile. A 404 (the chat is gone) or any other failure is quiet.
    function read(silent) {
      if (destroyed || !chatState.boundId()) return;
      if (inFlight) {
        trailing = true;
        return;
      }
      inFlight = true;
      var gen = generation;
      var sid = chatState.boundId();
      App.api.fetchJson(url('?current=1')).then(function (res) {
        if (gen !== generation) return;
        inFlight = false;
        if (chatState.boundId() === sid) apply(res && res.subagents, res && res.limit, silent === true && !primed,
          res && res.wakes_paused);
        primed = true;
        again();
      }, function (err) {
        if (gen !== generation) return;
        inFlight = false;
        if (err && err.status === 404 && chatState.boundId() === sid) apply([], 0, true);
        again();
      });
    }

    function again() {
      if (trailing) {
        trailing = false;
        read(false);
      }
    }

    function clear() {
      generation += 1;
      inFlight = false;
      trailing = false;
      primed = false;
      runs = [];
      limit = 0;
      wakesPaused = false;
      byHandle = Object.create(null);
      all = Object.create(null);
      known = Object.create(null);
      announced = Object.create(null);
      var active = document.activeElement;
      var inside = !!(active && dock.el.contains(active));
      dock.update([], {});
      syncTick();
      if (inside && focusLost(document.activeElement)) composerFocus();
    }

    function post(suffix) {
      return App.api.fetchJson(url(suffix), { method: 'POST' });
    }

    function failed(err) {
      // A run that had already ended (409) or a chat that is gone (404) is not an error to show.
      if (err && (err.status === 409 || err.status === 404)) return;
      App.ui.flash((err && err.message) || "Couldn't stop the sub-agent.", { error: true });
    }

    // Stops one run (the dock's Stop and the sub-agent view's); the promise settles after the
    // dock's own re-read has been asked for. 404 and 409 are quiet.
    function stopRun(run) {
      return post('/' + encodeURIComponent(run.id) + '/stop').then(null, failed).then(function () { read(false); });
    }

    function stopAll() {
      post('/stop').then(null, failed).then(function () { read(false); });
    }

    // A chat was joined (an accepted session_joined): a join of another chat clears the dock at
    // once; the read follows when the chat's agent has the setting on or the chat is processing.
    var joinedId = null;
    function onJoined(data) {
      if (destroyed) return;
      if (joinedId !== data.session_id) {
        joinedId = data.session_id;
        clear();
      }
      var agent = data.agent_name;
      var gen = generation;
      if (data.is_processing) {
        read(true);
        return;
      }
      App.store.get('agents').then(function (list) {
        if (gen !== generation || chatState.boundId() !== data.session_id) return;
        for (var i = 0; i < (list || []).length; i++) {
          if (list[i].name === agent && list[i].subagents_enabled) { read(true); return; }
        }
      }, function () { /* the next frame reads */ });
    }

    function onChanged(data) {
      if (destroyed || !data || data.session_id !== chatState.boundId()) return;
      read(false);
      if (changedHook) changedHook(data); // the open sub-agent view re-reads its own run
    }

    // Leaving a chat (a pick, a new chat, a deletion, an idle reset): drop the lines at once,
    // and close the sub-agent view (it belongs to the chat that was left).
    function leave() {
      joinedId = null;
      clear();
      if (leaveHook) leaveHook();
    }

    return {
      el: dock.el,
      statusEl: statusEl,
      onJoined: onJoined,
      onChanged: onChanged,
      clear: leave,
      runForHandle: function (handle) { return byHandle[handle] || all[handle] || null; },
      // M41 F2 L4: the tool line's button and the work header's counts.
      openHandle: openHandle,
      loadAll: loadAll,
      onMap: function (fn) {
        mapHooks.push(fn);
        return function () {
          var at = mapHooks.indexOf(fn);
          if (at !== -1) mapHooks.splice(at, 1);
        };
      },
      setOpen: function (fn) { openRun = typeof fn === 'function' ? fn : openRun; },
      // M41 F2 L3: the view's hooks: a frame for this chat, and a leave of the chat.
      setOnChanged: function (fn) { changedHook = typeof fn === 'function' ? fn : null; },
      setOnLeave: function (fn) { leaveHook = typeof fn === 'function' ? fn : null; },
      stop: stopRun,
      destroy: function () {
        destroyed = true;
        if (timer !== null) clearInterval(timer);
        timer = null;
        mapHooks = [];
        dock.destroy();
      }
    };
  }

  // The leading words of a sub-agent start's result (the_one/subagents/tools.py, pinned by
  // tests/test_subagents_start_tool.py): `Started s{seq} "{name}" on ...` -> {handle, name,
  // before, after}, or null (a refusal, or any other tool's text). The name is the shortest
  // match up to a quote followed by " on " (or the end of a clipped result).
  var START = /^Started (s\d+) "(.*?)"(?: on |$)/;
  function parseStart(text) {
    var m = typeof text === 'string' ? START.exec(text) : null;
    if (!m) return null;
    var head = 'Started ' + m[1] + ' "';
    return { handle: m[1], name: m[2], before: head, after: text.slice(head.length + m[2].length) };
  }

  window.App.chat.subagents = { create: create, parseStart: parseStart };
})();
