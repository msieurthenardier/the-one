// App.studio.renderConnectorsSection -- the agent editor's Tools-tab "Connectors" section
// (sortie 23 leg 3, DD15 and DD16): which paired people and which channels of each Library
// connector this agent answers.
//
//   var h = App.studio.renderConnectorsSection(host, agent, allConnectors, callbacks)
//     host           a div the section fills
//     agent          AgentConfig (null in create mode)
//     allConnectors  GET /api/connectors rows, with `peers` and `channels`
//     callbacks      { onChange, connectorsLoaded, stagedConnectors }
//                    `stagedConnectors` is a PUT payload to re-apply once (a rename remounts
//                    the section; the controller hands the unsaved choices back through it,
//                    and this module clears it).
//   h = { setAgent(agent, {connectors, connectorsLoaded, revert}), isDirty(), payload(),
//         reconcile(connectorsResponse), revert(), setError(loc, msg), destroy() }
//
// The section is STAGED: every switch, Always listen and Take over only changes this module's
// own state (a diff against the server rows); nothing is sent until the page's Save, which
// sends payload() as PUT /api/agents/{name}/connectors. No control carries `data-field`, so
// the agent form's value walk never reads it; the page's dirty state reads isDirty().
// One App.ui.groupTile per connector (keyed by connector id, kept across every reconcile so
// its expanded state and the add box's fetched options survive); rows are keyed by id and
// patched in place, never re-appended, so focus stays on the control being used.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

  function renderConnectorsSection(host, agent, allConnectors, callbacks) {
    callbacks = callbacks || {};
    var ui = window.App.ui;
    var util = ui.util;
    var onChange = callbacks.onChange || function () {};
    var agentName = agent ? agent.name : null;
    var server = allConnectors || [];
    var loaded = callbacks.connectorsLoaded !== false;
    var stage = {};   // connector id -> staged choices (see stageOf)
    // True while the add box stages a take over: the add box's status line announces it, so the
    // row's take note updates silently for that one change (squawk 0456).
    var quietTake = false;
    var tiles = {};   // connector id -> tile record
    var destroyed = false;

    // ── The model: server rows plus staged choices ──────────────────────
    function stageOf(cid) {
      if (!stage[cid]) {
        stage[cid] = { peers: {}, channels: {}, take: { peers: {}, channels: {} }, added: {} };
      }
      return stage[cid];
    }

    function mine(row) { return !!agentName && !!row && row.agent === agentName; }
    function otherOwned(row) { return !!row && !!row.agent && row.agent !== agentName; }

    function findRow(cid, kind, id) {
      var rec = null;
      server.forEach(function (c) { if (c.id === cid) rec = c; });
      var rows = rec ? (kind === 'peer' ? rec.peers : rec.channels) || [] : [];
      for (var i = 0; i < rows.length; i++) {
        if ((kind === 'peer' ? rows[i].peer_id : rows[i].channel_id) === id) return rows[i];
      }
      return null;
    }

    // What a row reads as now: {on, always, take (the owner it moves from, or null)}.
    function effective(cid, kind, row) {
      var s = stage[cid];
      var id = kind === 'peer' ? row.peer_id : row.channel_id;
      var baseOn = mine(row);
      if (kind === 'peer') {
        var takeP = s && s.take.peers[id] ? s.take.peers[id] : null;
        if (takeP) return { on: true, always: false, take: takeP };
        if (s && Object.prototype.hasOwnProperty.call(s.peers, id)) {
          return { on: s.peers[id], always: false, take: null };
        }
        return { on: baseOn, always: false, take: null };
      }
      var takeC = s && s.take.channels[id] ? s.take.channels[id] : null;
      var st = s && s.channels[id];
      if (st) return { on: st.on, always: st.always, take: takeC };
      // An unowned row shows the default (checked); an owned row, mine or another agent's,
      // shows the stored value (squawk 0449).
      var owned = baseOn || otherOwned(row);
      return { on: baseOn, always: owned ? row.always_listen !== false : true, take: null };
    }

    // The channel rows shown: the server's, then the ones added in the box and not yet saved.
    function channelRows(c) {
      var rows = (c.channels || []).slice();
      var s = stage[c.id];
      if (s) {
        Object.keys(s.added).forEach(function (chid) {
          if (!findRow(c.id, 'channel', chid)) {
            rows.push({
              channel_id: chid, name: s.added[chid].name, group: s.added[chid].group,
              agent: null, always_listen: true, added: true
            });
          }
        });
      }
      return rows;
    }

    // The PUT body: only what differs from the server rows.
    function payload() {
      var out = {};
      Object.keys(stage).forEach(function (cid) {
        var s = stage[cid];
        var spec = {};
        function put(axis, id, value) {
          spec[axis] = spec[axis] || {};
          spec[axis][id] = value;
        }
        function takeOver(axis, id, owner) {
          spec.take_over = spec.take_over || {};
          spec.take_over[axis] = spec.take_over[axis] || {};
          spec.take_over[axis][id] = owner;
        }
        Object.keys(s.peers).forEach(function (pid) {
          var row = findRow(cid, 'peer', pid);
          if (s.take.peers[pid]) {
            put('peers', pid, true);
            takeOver('peers', pid, s.take.peers[pid]);
          } else if (s.peers[pid] !== mine(row)) {
            put('peers', pid, s.peers[pid]);
          }
        });
        Object.keys(s.channels).forEach(function (chid) {
          var v = s.channels[chid];
          var row = findRow(cid, 'channel', chid);
          if (s.take.channels[chid]) {
            put('channels', chid, { on: true, always_listen: v.always });
            takeOver('channels', chid, s.take.channels[chid]);
          } else if (!row) {
            if (v.on) put('channels', chid, { on: true, always_listen: v.always });
          } else if (mine(row)) {
            if (!v.on) put('channels', chid, { on: false });
            else if (v.always !== (row.always_listen !== false)) {
              put('channels', chid, { on: true, always_listen: v.always });
            }
          } else if (v.on) {
            put('channels', chid, { on: true, always_listen: v.always });
          }
        });
        if (Object.keys(spec).length) out[cid] = spec;
      });
      return out;
    }

    function isDirty() { return Object.keys(payload()).length > 0; }

    // Re-apply a payload (the rename remount): the inverse of payload().
    function applyStaged(body) {
      Object.keys(body || {}).forEach(function (cid) {
        var spec = body[cid] || {};
        var s = stageOf(cid);
        Object.keys(spec.peers || {}).forEach(function (pid) { s.peers[pid] = !!spec.peers[pid]; });
        Object.keys(spec.channels || {}).forEach(function (chid) {
          var v = spec.channels[chid] || {};
          s.channels[chid] = { on: !!v.on, always: v.always_listen !== false };
          if (v.on && !findRow(cid, 'channel', chid)) s.added[chid] = { name: null, group: null };
        });
        var take = spec.take_over || {};
        Object.keys(take.peers || {}).forEach(function (pid) {
          s.take.peers[pid] = take.peers[pid];
          s.peers[pid] = true;
        });
        Object.keys(take.channels || {}).forEach(function (chid) {
          s.take.channels[chid] = take.channels[chid];
        });
      });
    }

    // ── Staging ─────────────────────────────────────────────────────────
    // The add box's "save to apply" line describes staged work; it goes when the stage does.
    function clearBoxStatus() {
      Object.keys(tiles).forEach(function (cid) { tiles[cid].box.setStatus('idle', ''); });
    }

    function clearErrors() {
      Object.keys(tiles).forEach(function (cid) {
        var t = tiles[cid];
        t.errorEl.textContent = '';
        Object.keys(t.rows).forEach(function (k) { t.rows[k].setError(null); });
      });
    }

    function setPeerOn(cid, row, on) {
      var s = stageOf(cid);
      delete s.take.peers[row.peer_id];
      s.peers[row.peer_id] = on;
    }
    function setChannel(cid, row, on, always) {
      var s = stageOf(cid);
      delete s.take.channels[row.channel_id];
      s.channels[row.channel_id] = { on: on, always: always };
    }
    function stageTake(cid, kind, row) {
      var s = stageOf(cid);
      if (kind === 'peer') {
        s.take.peers[row.peer_id] = row.agent;
        s.peers[row.peer_id] = true;
      } else {
        s.take.channels[row.channel_id] = row.agent;
        s.channels[row.channel_id] = { on: true, always: true };
      }
    }
    function undoTake(cid, kind, row) {
      var s = stageOf(cid);
      if (kind === 'peer') {
        delete s.take.peers[row.peer_id];
        delete s.peers[row.peer_id];
      } else {
        delete s.take.channels[row.channel_id];
        delete s.channels[row.channel_id];
      }
    }

    function changed(cid) {
      clearErrors();
      syncTile(tiles[cid]);
      onChange();
    }

    // ── A row ───────────────────────────────────────────────────────────
    function discord(t) { return t.rec.type === 'discord'; }

    // What a bot row says it does here (`eff` is the row's effective state): answered in this
    // agent's channels when on for it, "no agent yet" while on for none; a row on another
    // agent keeps just its owner chip.
    function botDescription(t, row, eff) {
      if (eff && eff.on) {
        return 'answered in ' + agentName + "'s channels" +
          (t.rec.type === 'telegram' ? ' and direct messages' : '');
      }
      return row.agent ? null : 'no agent yet';
    }

    function rowTexts(t, kind, row, eff) {
      if (kind === 'peer') {
        var uname = row.username ? '@' + row.username : null;
        var shown = row.name || uname || String(row.peer_id);
        var sub = row.name ? (uname || String(row.peer_id)) : null;
        if (row.is_bot) {
          var desc = botDescription(t, row, eff);
          if (desc) sub = sub ? sub + ' · ' + desc : desc;
        }
        return { name: shown, sub: sub, note: null, mono: !row.name && !uname };
      }
      var n = row.name ? String(row.name) : null;
      if (n && discord(t) && n.charAt(0) !== '#') n = '#' + n;
      return { name: n || String(row.channel_id), sub: n ? String(row.channel_id) : null,
               note: n ? null : 'name not known yet', mono: !n };
    }

    function buildRow(t, kind, row) {
      var cid = t.id;
      var r = { kind: kind, row: row, id: kind === 'peer' ? row.peer_id : row.channel_id };
      var texts = rowTexts(t, kind, row);
      var label = texts.name + ' on ' + t.rec.name;
      r.toggle = ui.toggle({
        label: label, labelHidden: true, testid: 'agent-connector-switch',
        onChange: function (checked) {
          // A staged take over is on and enabled; switching it off is Undo (squawk 0451).
          // The switch is disabled again after the undo, so a focused switch hands focus to
          // the row's Take over button rather than losing it (WCAG 2.4.3).
          var undone = false;
          var hadFocus = r.toggle.el.contains(document.activeElement);
          if (effective(cid, kind, r.row).take) { undoTake(cid, kind, r.row); undone = true; }
          else if (kind === 'peer') setPeerOn(cid, r.row, checked);
          else setChannel(cid, r.row, checked, true);
          changed(cid);
          if (undone && hadFocus && !r.takeBtn.hidden) r.takeBtn.focus();
        }
      });
      r.nameEl = util.el('span', { className: 'agent-connector-name' });
      r.subEl = util.el('span', { className: 'agent-connector-sub' });
      r.noteEl = util.el('span', { className: 'agent-connector-note' });
      var text = util.el('div', { className: 'agent-connector-text' }, [
        r.nameEl, r.subEl, r.noteEl
      ]);
      r.ownerSlot = util.el('span', { className: 'agent-connector-owner' });
      r.takeBtn = ui.button({
        variant: 'secondary', size: 'sm', label: 'Take over', testid: 'agent-connector-take-over'
      });
      r.takeNote = util.el('p', {
        className: 'agent-connector-take-note', role: 'status',
        'data-testid': 'agent-connector-take-note'
      });
      r.takeNote.id = util.uid('connector-take');
      r.takeBtn.setAttribute('aria-describedby', r.takeNote.id);
      r.takeBtn.addEventListener('click', function () {
        var eff = effective(cid, kind, r.row);
        if (eff.take) undoTake(cid, kind, r.row); else stageTake(cid, kind, r.row);
        changed(cid);
      });
      var main = util.el('div', { className: 'agent-connector-row-main' }, [
        r.toggle.el, text
      ]);
      if (kind === 'peer' && row.is_bot) {
        main.appendChild(ui.chip({ label: 'Bot', testid: 'agent-connector-bot-chip' }));
      }
      main.appendChild(r.ownerSlot);
      main.appendChild(r.takeBtn);
      if (kind === 'channel') {
        r.always = ui.checkbox({
          label: 'Always listen', testid: 'agent-connector-always-listen',
          onChange: function (checked) {
            var eff = effective(cid, kind, r.row);
            setChannel(cid, r.row, eff.on, checked);
            if (eff.take) stageOf(cid).take.channels[r.id] = eff.take;
            changed(cid);
          }
        });
        main.appendChild(r.always.el);
      }
      // Both lines are always rendered (empty when unused) so a screen reader announces the
      // text set into them: the staged take over (status) and a refused Save (alert).
      r.errorEl = util.el('p', {
        className: 'agent-connector-row-error', role: 'alert',
        'data-testid': 'agent-connector-row-error'
      });
      r.errorEl.id = util.uid('connector-row-error');
      r.el = util.el('div', {
        className: 'agent-connector-row', role: 'listitem', 'data-testid': 'agent-connector-row'
      }, [main, r.takeNote, r.errorEl]);
      r.el.setAttribute('data-kind', kind);
      r.el.setAttribute('data-entry-id', String(r.id));
      r.setError = function (msg) {
        r.errorEl.textContent = msg || '';
        var input = r.toggle.control;
        if (msg) {
          input.setAttribute('aria-invalid', 'true');
          input.setAttribute('aria-describedby', r.errorEl.id);
        } else {
          input.removeAttribute('aria-invalid');
          input.removeAttribute('aria-describedby');
        }
      };
      r.update = function (nextRow) { r.row = nextRow; };
      r.sync = function () {
        var cur = r.row;
        var eff = effective(cid, kind, cur);
        var tx = rowTexts(t, kind, cur, eff);
        var other = otherOwned(cur);
        r.nameEl.textContent = tx.name;
        r.nameEl.classList.toggle('agent-connector-mono', tx.mono);
        r.subEl.textContent = tx.sub || '';
        r.subEl.hidden = !tx.sub;
        r.noteEl.textContent = tx.note || '';
        r.noteEl.hidden = !tx.note;
        var name = tx.name + ' on ' + t.rec.name;
        // The switch's hidden label text is its accessible name: the row and the connector.
        r.toggle.el.querySelector('label').lastElementChild.textContent = name;
        r.toggle.setChecked(eff.on);
        r.toggle.setDisabled(other && !eff.take);
        r.el.classList.toggle('agent-connector-row--other', other);
        r.ownerSlot.replaceChildren();
        r.ownerSlot.hidden = !other;
        r.takeBtn.hidden = !other;
        if (other) {
          r.ownerSlot.appendChild(ui.chip({ label: cur.agent, testid: 'agent-connector-owner' }));
          r.takeBtn.textContent = eff.take ? 'Undo' : 'Take over';
          r.takeBtn.setAttribute('aria-label', eff.take
            ? 'Undo take over of ' + name
            : 'Take over ' + name + ' from ' + cur.agent);
        }
        r.takeNote.setAttribute('aria-live', quietTake ? 'off' : 'polite');
        r.takeNote.textContent = eff.take
          ? 'Moves from ' + eff.take + ' when you save. ' + eff.take + ' stops answering here.'
          : '';
        if (r.always) {
          r.always.control.setAttribute('aria-label', 'Always listen in ' + name);
          r.always.setChecked(eff.always);
          r.always.setDisabled(!eff.on);
        }
      };
      return r;
    }

    // ── A tile ──────────────────────────────────────────────────────────
    function libraryLink(text, id) {
      var a = util.el('a', { text: text });
      a.href = window.App.router.href(id
        ? { destination: 'library', section: 'connectors', id: id }
        : { destination: 'library' });
      return a;
    }

    function axis(title) {
      var head = util.el('h3', { className: 'agent-connector-axis-title', text: title });
      var mineList = util.el('div', {
        className: 'agent-connector-list', role: 'list', 'aria-label': title
      });
      var hint = util.el('p', {
        className: 'agent-connector-hint', 'data-testid': 'agent-connector-other-hint',
        text: 'On for other agents. Switch them off on that agent first, or take them over here.'
      });
      var otherList = util.el('div', {
        className: 'agent-connector-list agent-connector-list--other', role: 'list',
        'aria-label': title + ' on other agents'
      });
      var empty = util.el('p', { className: 'agent-connector-empty' });
      var el = util.el('div', { className: 'agent-connector-axis' }, [
        head, empty, mineList, hint, otherList
      ]);
      return { el: el, mine: mineList, hint: hint, other: otherList, empty: empty };
    }

    function buildTile(c) {
      var t = { id: c.id, rec: c, rows: {}, peersAxis: axis('Peers'), channelsAxis: axis('Channels') };
      t.peersAxis.mine.setAttribute('data-testid', 'agent-connector-peers');
      t.channelsAxis.mine.setAttribute('data-testid', 'agent-connector-channels');
      t.channelsAxis.empty.textContent = 'No channels yet.';
      t.peersAxis.empty.append('No paired people yet. Pair someone in ', libraryLink('Library', c.id), '.');
      t.errorEl = util.el('p', {
        className: 'agent-connector-row-error', role: 'alert',
        'data-testid': 'agent-connector-tile-error'
      });
      t.box = window.App.studio.connectorAddBox.create({
        connectorId: c.id,
        describe: function (option) { return describeOption(t, option); },
        displayName: function (option) {
          var n = option.name ? String(option.name) : String(option.channel_id);
          return discord(t) && option.name && n.charAt(0) !== '#' ? '#' + n : n;
        },
        onPick: function (option) { return pickOption(t, option); },
        onPaste: function (id) { return pasteId(t, id); }
      });
      t.tile = ui.groupTile({
        name: c.name,
        master: {
          label: 'Switch every unassigned person and channel on, or this agent’s off, for ' + c.name,
          state: 'off', tristate: true, testid: 'agent-connector-master',
          onChange: function (next) { masterChange(t, next); }
        },
        toolLabel: 'Peers and channels',
        expandLabel: function (text) { return text + ' for ' + t.rec.name; },
        testid: 'agent-connector-tile', expandTestid: 'agent-connector-expand',
        bodyTestid: 'agent-connector-body', dataset: { connectorId: c.id },
        onFirstExpand: function () { t.box.load(); }
      });
      t.tile.body.appendChild(t.errorEl);
      t.tile.body.appendChild(t.peersAxis.el);
      t.tile.body.appendChild(t.channelsAxis.el);
      t.channelsAxis.el.appendChild(t.box.el);
      return t;
    }

    function describeOption(t, option) {
      var row = findRow(t.id, 'channel', option.channel_id);
      var s = stage[t.id];
      if (!row) {
        var added = !!(s && s.added[option.channel_id]);
        return { meta: added ? 'Already added' : null, pickable: !added };
      }
      var eff = effective(t.id, 'channel', row);
      if (otherOwned(row)) {
        return { meta: row.agent, pickable: !eff.take };
      }
      return { meta: eff.on ? 'Already added' : null, pickable: !eff.on };
    }

    // Stage the pick; returns the line the add box announces (nothing is saved yet).
    function pickOption(t, option) {
      var row = findRow(t.id, 'channel', option.channel_id);
      var shown = option.name ? String(option.name) : String(option.channel_id);
      if (discord(t) && option.name && shown.charAt(0) !== '#') shown = '#' + shown;
      var message = 'Switched on ' + shown + ' for this agent; save to apply';
      if (!row) {
        var s = stageOf(t.id);
        s.added[option.channel_id] = { name: option.name || null, group: option.group || null };
        s.channels[option.channel_id] = { on: true, always: true };
      }
      try {
        if (row && otherOwned(row)) {
          quietTake = true;
          stageTake(t.id, 'channel', row);
          message = 'Take over of ' + shown + ' staged; save to apply';
        } else if (row) {
          setChannel(t.id, row, true, true);
        }
        changed(t.id);
      } finally { quietTake = false; }
      t.box.refresh();
      return message;
    }

    function pasteId(t, id) {
      var row = findRow(t.id, 'channel', id);
      var s = stage[t.id];
      if ((s && s.added[id]) || (row && effective(t.id, 'channel', row).on)) {
        return Promise.reject(new Error('Already added'));
      }
      return Promise.resolve(pickOption(t, { channel_id: id, name: null, group: null }));
    }

    // The master: on switches on every row with no owner (never a take over); off switches
    // off every row that is on for this agent (a staged take over is undone).
    function masterChange(t, next) {
      var cid = t.id;
      var rows = allRows(t);
      rows.forEach(function (r) {
        var eff = effective(cid, r.kind, r.row);
        if (next) {
          if (otherOwned(r.row) || eff.on) return;
          if (r.kind === 'peer') setPeerOn(cid, r.row, true);
          else setChannel(cid, r.row, true, true);
        } else if (eff.take) {
          undoTake(cid, r.kind, r.row);
        } else if (eff.on && !otherOwned(r.row)) {
          if (r.kind === 'peer') setPeerOn(cid, r.row, false);
          else setChannel(cid, r.row, false, eff.always);
        }
      });
      changed(cid);
    }

    function allRows(t) {
      return Object.keys(t.rows).map(function (k) { return t.rows[k]; });
    }

    // Rows follow the record: kept by (kind, id), built when new, dropped when gone, then
    // laid out as this agent's and unowned first, the hint, the other agents' last.
    function syncTile(t) {
      if (!t) return;
      var c = t.rec;
      var wanted = {};
      var peerRows = (c.peers || []).map(function (p) { return { kind: 'peer', row: p }; });
      var chanRows = channelRows(c).map(function (p) { return { kind: 'channel', row: p }; });
      peerRows.concat(chanRows).forEach(function (w) {
        var id = w.kind === 'peer' ? w.row.peer_id : w.row.channel_id;
        var key = w.kind + ':' + id;
        wanted[key] = true;
        if (!t.rows[key]) t.rows[key] = buildRow(t, w.kind, w.row);
        else t.rows[key].update(w.row);
      });
      Object.keys(t.rows).forEach(function (key) {
        if (!wanted[key]) delete t.rows[key];
      });
      var counts = { peer: 0, channel: 0 };
      var onCounts = { peer: 0, channel: 0 };
      var candidates = 0;
      var candidatesOn = 0;
      allRows(t).forEach(function (r) {
        r.sync();
        counts[r.kind] += 1;
        var eff = effective(c.id, r.kind, r.row);
        if (eff.on) onCounts[r.kind] += 1;
        if (!otherOwned(r.row)) {
          candidates += 1;
          if (eff.on) candidatesOn += 1;
        }
      });
      [['peer', t.peersAxis, peerRows], ['channel', t.channelsAxis, chanRows]].forEach(
        function (spec) {
          var ax = spec[1];
          var mineNodes = [];
          var otherNodes = [];
          spec[2].forEach(function (w) {
            var id = w.kind === 'peer' ? w.row.peer_id : w.row.channel_id;
            var r = t.rows[w.kind + ':' + id];
            (otherOwned(r.row) ? otherNodes : mineNodes).push(r.el);
          });
          util.syncChildren(ax.mine, mineNodes);
          util.syncChildren(ax.other, otherNodes);
          ax.mine.hidden = !mineNodes.length;
          ax.hint.hidden = !otherNodes.length;
          ax.other.hidden = !otherNodes.length;
        });
      t.peersAxis.empty.hidden = counts.peer > 0;
      t.channelsAxis.empty.hidden = counts.channel > 0;
      var tl = t.tile;
      tl.setCount(plural(onCounts.peer, 'peer', 'peers') + ' · ' +
        plural(onCounts.channel, 'channel', 'channels'));
      tl.setToolCount(counts.peer || counts.channel
        ? plural(counts.peer, 'peer', 'peers') + ', ' + plural(counts.channel, 'channel', 'channels')
        : 'Peers and channels');
      tl.setMaster(!candidates || !candidatesOn ? 'off'
        : candidatesOn === candidates ? 'on' : 'mixed');
      tl.toggle.setDisabled(!candidates);
      var typeLabel = c.type ? c.type.charAt(0).toUpperCase() + c.type.slice(1) : '';
      tl.setSubtitle(c.config && c.config.enabled === false ? typeLabel + ' · Disabled' : typeLabel);
      tl.nameEl.textContent = c.name;
    }

    // ── The section ─────────────────────────────────────────────────────
    var root = util.el('div', {
      className: 'agent-connectors-section', 'data-testid': 'agent-connectors-root'
    });
    host.appendChild(root);
    var listHost = util.el('div', {
      className: 'agent-connectors-list', role: 'group', 'aria-label': 'Connectors',
      'data-testid': 'agent-connectors-list'
    });
    var noticeHost = util.el('div', {});
    root.appendChild(noticeHost);
    root.appendChild(listHost);

    function render() {
      var present = {};
      server.forEach(function (c) {
        present[c.id] = true;
        if (!tiles[c.id]) tiles[c.id] = buildTile(c);
        else tiles[c.id].rec = c;
      });
      Object.keys(tiles).forEach(function (cid) {
        if (present[cid]) return;
        tiles[cid].box.destroy();
        tiles[cid].tile.destroy();
        delete tiles[cid];
        delete stage[cid];
      });
      server.forEach(function (c) { syncTile(tiles[c.id]); });
      noticeHost.replaceChildren();
      if (!loaded) {
        var err = ui.status({ testid: 'agent-connectors-load-error' });
        err.set('danger',
          'Couldn’t load connectors. Saving will leave this agent’s connectors unchanged.');
        noticeHost.appendChild(err.el);
        util.syncChildren(listHost, []);
        return;
      }
      if (!server.length) {
        var line = util.el('p', {
          className: 'agent-connector-empty', 'data-testid': 'agent-connectors-empty-state'
        });
        line.append('No connectors yet. Set one up in ', libraryLink('Library', null), '.');
        noticeHost.appendChild(line);
      }
      util.syncChildren(listHost, server.map(function (c) { return tiles[c.id].tile.el; }));
    }

    if (callbacks.stagedConnectors) {
      applyStaged(callbacks.stagedConnectors);
      callbacks.stagedConnectors = null;
    }
    render();

    // A clean section follows the store (another page changed a connector).
    var unsubscribe = window.App.store.subscribe('connectors', function (list) {
      if (destroyed || isDirty()) return;
      server = list || [];
      stage = {};
      render();
    });

    function locate(loc) {
      var parts = (loc || []).map(String);
      if (parts[0] === 'body') parts.shift();
      return parts;
    }

    return {
      setAgent: function (a, opts) {
        opts = opts || {};
        agentName = a ? a.name : null;
        if (opts.revert || !isDirty()) {
          if (opts.connectors) server = opts.connectors;
          if (opts.connectorsLoaded !== undefined) loaded = opts.connectorsLoaded !== false;
          stage = {};
          clearErrors();
          clearBoxStatus();
          render();
        }
      },
      isDirty: isDirty,
      payload: payload,
      // After a successful PUT: adopt the server's rows and drop every staged choice.
      reconcile: function (connectors) {
        server = connectors || [];
        loaded = true;
        stage = {};
        clearErrors();
        clearBoxStatus();
        render();
      },
      revert: function () {
        stage = {};
        clearErrors();
        clearBoxStatus();
        render();
      },
      // A refused Save names the row by its `loc` ([connector, 'peers'|'channels', id]).
      setError: function (loc, msg) {
        var p = locate(loc);
        var t = tiles[p[0]];
        if (!t) return;
        t.tile.setExpanded(true);
        var kind = p[1] === 'peers' ? 'peer' : p[1] === 'channels' ? 'channel' : null;
        var r = kind ? t.rows[kind + ':' + p[2]] : null;
        if (r) {
          r.setError(msg);
        } else {
          t.errorEl.textContent = msg;
        }
      },
      destroy: function () {
        destroyed = true;
        unsubscribe();
        Object.keys(tiles).forEach(function (cid) {
          tiles[cid].box.destroy();
          tiles[cid].tile.destroy();
        });
        tiles = {};
        host.textContent = '';
      }
    };
  }

  window.App.studio.renderConnectorsSection = renderConnectorsSection;
})();
