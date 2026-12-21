(function () {
  'use strict';
  window.App = window.App || {};
  App.ui = App.ui || {};

  var LIVE = { waiting: true, running: true };

  // The words of an ended run (Mission 41 F2, DD6, board 3 · States).
  var ENDED_WORDS = {
    done: 'Done',
    stopped_by_operator: 'Stopped by you',
    stopped_by_agent: 'Stopped by the agent',
    stopped_with_turn: 'Stopped with the turn',
    error: 'Ended with an error',
    needs_sign_in: 'Needs a sign-in',
    step_limit: 'Reached its step limit',
    out_of_room: 'Ran out of room',
    interrupted: 'Stopped when the app closed'
  };

  // m:ss, or h:mm:ss from an hour on.
  function clock(ms) {
    var total = Math.max(0, Math.floor(ms / 1000));
    var s = total % 60;
    var m = Math.floor(total / 60) % 60;
    var h = Math.floor(total / 3600);
    var ss = (s < 10 ? '0' : '') + s;
    if (h > 0) return h + ':' + (m < 10 ? '0' : '') + m + ':' + ss;
    return m + ':' + ss;
  }

  function stamp(text) {
    if (!text) return NaN;
    return Date.parse(text);
  }

  function plural(n, one, many) {
    return n + ' ' + (n === 1 ? one : many);
  }

  // The state words of one run: {state, text}. `meta.now` (ms) and `meta.limit` come from the
  // caller; a run's own times drive the elapsed part.
  function words(run, runningCount, meta) {
    var now = typeof meta.now === 'number' ? meta.now : Date.now();
    var started = stamp(run.started_at);
    var parts;
    if (run.state === 'waiting') {
      var lim = meta.limit;
      return lim ? 'Waiting · ' + runningCount + ' of ' + lim + ' running' : 'Waiting';
    }
    if (run.state === 'running') {
      var act = run.activity || {};
      var elapsed = isNaN(started) ? '' : ' · ' + clock(now - started);
      if (act.kind === 'tool' && act.name) {
        var more = act.count > 1 ? ' +' + (act.count - 1) + ' more' : '';
        return 'Running · ' + act.name + more + elapsed;
      }
      if (act.kind === 'waiting_for_model') return 'Waiting for the model' + elapsed;
      return 'Running · thinking' + elapsed;
    }
    var label = ENDED_WORDS[run.state] || run.state;
    var ended = stamp(run.ended_at);
    var span = isNaN(started) || isNaN(ended) ? '' : clock(ended - started);
    if (run.state === 'done') {
      parts = [label, plural(run.tool_calls || 0, 'tool call', 'tool calls')];
      if (span) parts.push(span);
      return parts.join(' · ');
    }
    if (run.state === 'step_limit') {
      parts = [label];
      if (run.step_count) parts.push(plural(run.step_count, 'step', 'steps'));
      if (span) parts.push(span);
      return parts.join(' · ');
    }
    return label;
  }

  // The cap line (DD8, DD10): the agent stopped starting its own turns; returns wait for the
  // operator's next message.
  function capText(agentName) {
    return (agentName || 'The agent') + ' stopped continuing on its own. ' +
      'Sub-agents that return are handed over with your next message.';
  }

  // App.ui.subagentDock(opts) -> {el, update(runs, meta), tick(), destroy()}
  // (Mission 41 F2 L2, DD6, DD7)
  //
  // The sub-agents dock above the chat composer: a `<section>` landmark named "Sub-agents"
  // holding a header ("Sub-agents · N running · N waiting · N done", with Stop all while any
  // run is waiting or running) and a scrolling list with one line per run. It fetches nothing
  // and owns no timer: the caller calls update() with plain run views and tick() once a
  // second to move the elapsed times.
  //
  // opts:
  //   onOpen(run)      the name button was activated
  //   onStop(run)      a line's Stop (Waiting and Running lines only)
  //   onStopAll()      Stop all (shown only while any run is waiting or running)
  //
  // update(runs, meta): runs are the server's views (id, name, model, provider_name, state,
  //   started_at, ended_at, step_count, tool_calls, activity {kind, name, count}, background);
  //   meta is {limit, now, wakesPaused, agentName}. A line whose run persists is changed in
  //   place (focus survives); lines are added and removed to match. A live line with
  //   `background: true` shows a "Background" badge (`subagent-dock-badge`) beside its name; when
  //   every live line is one, the header reads "· N running in the background". With
  //   `meta.wakesPaused` a muted cap line (`subagent-dock-cap`, "{agentName} stopped continuing
  //   on its own...") sits under the header. The root is `hidden` while no run is waiting or
  //   running and wakes are not paused (the caller may also hide it); every line carries
  //   data-run-id and data-state.
  // tick(): re-words the lines from the last update (elapsed times only).
  // After destroy() every method is a no-op.
  App.ui.subagentDock = function (opts) {
    opts = opts || {};
    var util = App.ui.util;
    var destroyed = false;
    var lines = Object.create(null); // run id -> {li, name, model, state, stop, run}
    var lastRuns = [];
    var lastMeta = {};

    var titleId = util.uid('subagent-dock-title');
    var title = util.el('span', { className: 'ui-subagent-dock-title', id: titleId, text: 'Sub-agents' });
    title.setAttribute('data-testid', 'subagent-dock-title');
    var counts = util.el('span', { className: 'ui-subagent-dock-counts' });
    var heading = util.el('div', { className: 'ui-subagent-dock-heading' }, [title, counts]);
    heading.setAttribute('data-testid', 'subagent-dock-header');
    var stopAll = App.ui.button({
      variant: 'ghost',
      size: 'sm',
      label: 'Stop all',
      ariaLabel: 'Stop all sub-agents',
      className: 'ui-subagent-dock-stop-all',
      onClick: function () { if (!destroyed && opts.onStopAll) opts.onStopAll(); }
    });
    stopAll.setAttribute('data-testid', 'subagent-dock-stop-all');
    stopAll.hidden = true;
    var header = util.el('div', { className: 'ui-subagent-dock-header' }, [heading, stopAll]);

    // M41 F3 L4 (DD10): shown while wakes are paused (the cap was reached and something waits).
    var cap = util.el('p', { className: 'ui-subagent-dock-cap' });
    cap.setAttribute('data-testid', 'subagent-dock-cap');
    cap.hidden = true;

    var list = util.el('ul', { className: 'ui-subagent-dock-list' });
    list.setAttribute('data-testid', 'subagent-dock-list');
    var root = util.el('section', { className: 'ui-subagent-dock', 'aria-labelledby': titleId }, [header, cap, list]);
    root.setAttribute('data-testid', 'subagent-dock');
    root.hidden = true;

    function buildLine(run) {
      var name = App.ui.button({
        variant: 'ghost',
        size: 'sm',
        className: 'ui-subagent-dock-name'
      });
      name.setAttribute('data-testid', 'subagent-dock-name');
      var model = util.el('span', { className: 'ui-subagent-dock-model' });
      var state = util.el('span', { className: 'ui-subagent-dock-state' });
      state.setAttribute('data-testid', 'subagent-dock-state');
      var who = util.el('span', { className: 'ui-subagent-dock-who' }, [name]);
      var li = util.el('li', { className: 'ui-subagent-dock-line' }, [who, model, state]);
      li.setAttribute('data-testid', 'subagent-dock-line');
      li.setAttribute('data-run-id', run.id);
      var entry = { li: li, who: who, badge: null, name: name, model: model, state: state, stop: null, run: run };
      name.addEventListener('click', function () {
        if (!destroyed && opts.onOpen) opts.onOpen(entry.run);
      });
      return entry;
    }

    function setText(node, text) {
      if (node.textContent !== text) node.textContent = text;
    }

    function paintLine(entry, run, runningCount, meta) {
      entry.run = run;
      var label = run.name || run.handle || 'sub-agent';
      setText(entry.name, label);
      var model = run.model || '';
      if (run.provider_name) model = model ? model + ' · ' + run.provider_name : run.provider_name;
      setText(entry.model, model);
      entry.li.setAttribute('data-state', run.state);
      setText(entry.state, words(run, runningCount, meta));
      var live = !!LIVE[run.state];
      // The Background badge is text beside the name button (never inside it, so the button's
      // accessible name is unchanged); a run that ended shows none.
      var bg = live && run.background === true;
      if (bg && !entry.badge) {
        entry.badge = util.el('span', { className: 'ui-subagent-dock-badge', text: 'Background' });
        entry.badge.setAttribute('data-testid', 'subagent-dock-badge');
        entry.who.appendChild(entry.badge);
      } else if (!bg && entry.badge) {
        entry.who.removeChild(entry.badge);
        entry.badge = null;
      }
      if (live && !entry.stop) {
        entry.stop = App.ui.button({
          variant: 'ghost',
          size: 'sm',
          label: 'Stop',
          className: 'ui-subagent-dock-stop',
          onClick: function () { if (!destroyed && opts.onStop) opts.onStop(entry.run); }
        });
        entry.stop.setAttribute('data-testid', 'subagent-dock-stop');
        entry.li.appendChild(entry.stop);
      } else if (!live && entry.stop) {
        entry.li.removeChild(entry.stop);
        entry.stop = null;
      }
      if (entry.stop) entry.stop.setAttribute('aria-label', 'Stop ' + label);
    }

    function paint(runs, meta) {
      var running = 0;
      var waiting = 0;
      var done = 0;
      var background = 0;
      var i;
      for (i = 0; i < runs.length; i++) {
        if (runs[i].state === 'running') running += 1;
        else if (runs[i].state === 'waiting') waiting += 1;
        else done += 1;
        if (LIVE[runs[i].state] && runs[i].background === true) background += 1;
      }
      // "in the background" only when every live line is one (a mixed set reads plain).
      var allBackground = running + waiting > 0 && background === running + waiting;
      var seen = Object.create(null);
      var prev = null;
      for (i = 0; i < runs.length; i++) {
        var run = runs[i];
        var entry = lines[run.id];
        if (!entry) {
          entry = buildLine(run);
          lines[run.id] = entry;
        }
        seen[run.id] = true;
        paintLine(entry, run, running, meta);
        // Keep the DOM order the runs' order without moving a line that is already in place.
        var wantAfter = prev;
        var inPlace = wantAfter ? entry.li.previousSibling === wantAfter : list.firstChild === entry.li;
        if (!inPlace) list.insertBefore(entry.li, wantAfter ? wantAfter.nextSibling : list.firstChild);
        prev = entry.li;
      }
      var id;
      for (id in lines) {
        if (!seen[id]) {
          if (lines[id].li.parentNode) lines[id].li.parentNode.removeChild(lines[id].li);
          delete lines[id];
        }
      }
      var text = '';
      if (running) text += ' · ' + running + ' running' + (allBackground ? ' in the background' : '');
      if (waiting) text += ' · ' + waiting + ' waiting';
      if (done) text += ' · ' + done + ' done';
      setText(counts, text);
      var any = running + waiting > 0;
      var paused = meta.wakesPaused === true;
      setText(cap, paused ? capText(meta.agentName) : '');
      cap.hidden = !paused;
      stopAll.hidden = !any;
      // Shown while a run waits or runs, and while the cap line has something to say.
      root.hidden = !(any || paused);
    }

    return {
      el: root,
      update: function (runs, meta) {
        if (destroyed) return;
        lastRuns = runs || [];
        lastMeta = meta || {};
        paint(lastRuns, lastMeta);
      },
      tick: function () {
        if (destroyed) return;
        paint(lastRuns, lastMeta);
      },
      destroy: function () {
        destroyed = true;
        lines = Object.create(null);
      }
    };
  };

  // App.ui.subagentDock.endWords(state) -> the words of an ended state ("Done", "Stopped by
  // you", ...), for the announcement of an ending; an unknown state is returned as it is.
  // App.ui.subagentDock.capText(agentName) -> the cap line's words (announced once by the caller).
  App.ui.subagentDock.capText = capText;

  App.ui.subagentDock.endWords = function (state) {
    return ENDED_WORDS[state] || state;
  };

  // App.ui.subagentDock.words(run, runningCount, meta) -> the line's state words (the one
  // wording the sub-agent view shares, M41 F2 L3), and .clock(ms) -> "m:ss" (or "h:mm:ss").
  App.ui.subagentDock.words = function (run, runningCount, meta) {
    return words(run, runningCount || 0, meta || {});
  };
  App.ui.subagentDock.clock = clock;
})();
