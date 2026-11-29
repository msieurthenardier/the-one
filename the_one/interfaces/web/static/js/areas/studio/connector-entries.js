// App.studio.connectorEntries -- the Library connector page's Paired people and Channels
// sections (sortie 23 leg 3, DD14). Built beside the connector editor's frame, so
// connector-editor.js stays small.
//
//   var entries = App.studio.connectorEntries.create({connector, onChanged})
//   entries = {peersSection, channelsSection, setConnector(record), destroy()}
//
// peersSection / channelsSection are App.ui.section controllers (`.el` goes into the page).
// Each row shows a name, the `@username` or the id in mono, an App.ui.chip (the owning
// agent's name, or the warning "No agent, DMs dropped" / "No agent, messages dropped") and an
// icon-only trash behind a two-step App.ui.confirm ("Unpair Priya S.", "Delete #receipts").
// Every action here applies at once: the request, then ONE GET of the record, then only the
// two list hosts are re-rendered (the editor, its Identity form and the focus are left
// alone) and the `connectors` store is invalidated. Nothing here touches the page's dirty
// state. The Channels section carries the add box (connector-add-box.js); choosing or
// pasting adds with no agent.
//
// The record is read back with GET /api/connectors/{id} (peers, channels). `onChanged` is
// called with the fresh record after each action so the host can keep its copy.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  function create(opts) {
    var ui = window.App.ui;
    var util = ui.util;
    var connector = opts.connector;
    var destroyed = false;
    var seq = 0;
    var busy = false;

    function peers() { return (connector && connector.peers) || []; }
    function channels() { return (connector && connector.channels) || []; }

    function channelName(row) {
      if (!row.name) return null;
      var n = String(row.name);
      if (connector.type === 'discord' && n.charAt(0) !== '#') return '#' + n;
      return n;
    }

    function peerName(row) {
      return row.name || (row.username ? '@' + row.username : String(row.peer_id));
    }

    // ── A row ───────────────────────────────────────────────────────────
    function ownerChip(row, warning) {
      if (row.agent) return ui.chip({ label: row.agent, testid: 'connector-entry-owner' });
      return ui.chip({ label: warning, tone: 'warning', testid: 'connector-entry-warning' });
    }

    function buildRow(kind, row) {
      var id = kind === 'peer' ? row.peer_id : row.channel_id;
      var shown;
      var secondary;
      var secondaryText = null;
      var unknownNote = null;
      var removeName;
      var confirmLabel;
      var isBot = kind === 'peer' && !!row.is_bot;
      if (kind === 'peer') {
        shown = peerName(row);
        secondaryText = row.name ? (row.username ? '@' + row.username : String(id)) : null;
        removeName = (isBot ? 'Remove ' : 'Unpair ') + shown;
        confirmLabel = isBot ? 'Confirm remove?' : 'Confirm unpair?';
      } else {
        var cname = channelName(row);
        shown = cname || String(id);
        secondaryText = cname ? String(id) : null;
        if (!cname) unknownNote = 'name not known yet';
        removeName = 'Delete ' + shown;
        confirmLabel = 'Confirm delete?';
      }
      var nameEl = util.el('span', {
        className: 'connector-entry-name' + (kind === 'channel' && !channelName(row)
          ? ' connector-entry-mono' : ''),
        text: shown
      });
      var text = util.el('div', { className: 'connector-entry-text' }, [nameEl]);
      if (secondaryText) {
        secondary = util.el('span', { className: 'connector-entry-id', text: secondaryText });
        text.appendChild(secondary);
      }
      if (unknownNote) {
        text.appendChild(util.el('span', { className: 'connector-entry-note', text: unknownNote }));
      }
      var trash = ui.button({
        variant: 'ghost', size: 'sm', iconOnly: true, icon: 'trash', tone: 'danger',
        ariaLabel: removeName, testid: 'connector-entry-remove-btn'
      });
      trash.title = removeName;
      trash.addEventListener('click', function () {
        ui.confirm(trash, function (el, revert) {
          remove(kind, id, trash, revert);
        }, { confirmLabel: confirmLabel, announceName: removeName });
      });
      var warning = kind === 'channel' ? 'No agent, messages dropped'
        : (isBot ? 'No agent, ignored' : 'No agent, DMs dropped');
      var parts = [text];
      if (isBot) parts.push(ui.chip({ label: 'Bot', testid: 'connector-entry-bot-chip' }));
      parts.push(ownerChip(row, warning), trash);
      var li = util.el('div', {
        className: 'connector-entry-row', role: 'listitem', 'data-testid': 'connector-entry-row'
      }, parts);
      li.setAttribute('data-entry-kind', kind);
      li.setAttribute('data-entry-id', String(id));
      return li;
    }

    // ── The two list hosts ──────────────────────────────────────────────
    var peersFeedback = ui.status({ led: false, role: 'alert', testid: 'connector-peers-error' });
    var channelsFeedback = ui.status({
      led: false, role: 'alert', testid: 'connector-channels-error'
    });
    peersFeedback.el.hidden = true;
    channelsFeedback.el.hidden = true;
    // The empty-state lines sit beside the lists, never inside a role=list.
    var peersEmpty = util.el('div', {});
    var channelsEmpty = util.el('div', {});

    var peersHost = util.el('div', {
      className: 'connector-entry-list', role: 'list', 'aria-label': 'Paired people',
      'data-testid': 'connector-peers-list'
    });
    var channelsHost = util.el('div', {
      className: 'connector-entry-list', role: 'list', 'aria-label': 'Channels',
      'data-testid': 'connector-channels-list'
    });

    var peersSection = ui.section({
      title: 'Paired people', titleTag: 'h2', testid: 'connector-peers-section',
      layout: 'stack', children: [peersFeedback.el, peersEmpty, peersHost]
    });
    var channelsSection = ui.section({
      title: 'Channels', titleTag: 'h2', testid: 'connector-channels-section',
      layout: 'stack', children: [channelsFeedback.el, channelsEmpty, channelsHost]
    });
    var peersHeading = peersSection.el.querySelector('h2');
    var channelsHeading = channelsSection.el.querySelector('h2');
    [peersHeading, channelsHeading].forEach(function (h) { if (h) h.tabIndex = -1; });

    // The add box (Channels), built once: its fetched options survive every list render.
    var box = window.App.studio.connectorAddBox.create({
      connectorId: connector.id,
      describe: function (option) {
        var has = channels().some(function (c) { return c.channel_id === option.channel_id; });
        return has ? { meta: 'Already added', pickable: false } : { meta: null, pickable: true };
      },
      displayName: function (option) {
        var n = option.name ? String(option.name) : String(option.channel_id);
        return connector.type === 'discord' && option.name && n.charAt(0) !== '#' ? '#' + n : n;
      },
      onPick: function (option) {
        var n = option.name ? String(option.name) : String(option.channel_id);
        add(option.channel_id,
          connector.type === 'discord' && option.name && n.charAt(0) !== '#' ? '#' + n : n);
      },
      onPaste: function (id) {
        return addRequest(id).then(function () { return 'Added ' + id; });
      }
    });
    channelsSection.el.appendChild(box.el);

    // ── Add a bot (sortie 24 leg 3) ─────────────────────────────────────
    // A pure request box: its input and select carry no data-field, so nothing here marks the
    // editor dirty. POST /peers, then reload(); the API's own message shows on a refusal.
    var botHints = {
      discord: 'For a bot that should talk to an agent. People pair with a code instead. ' +
        'In Discord, turn on Developer Mode, right-click the bot and choose Copy User ID.',
      telegram: 'For a bot that should talk to an agent. People pair with a code instead. ' +
        'For your own bot, its id is the number before the colon in its token. For someone ' +
        "else's bot, ask its owner."
    };
    var botOptions = [{ value: '', label: 'No agent yet' }];
    (opts.agents || []).forEach(function (a) {
      if (a && a.name && a.name !== 'default' && a.name !== 'GleepGlorp') {
        botOptions.push({ value: a.name, label: a.name });
      }
    });
    var botInput = ui.textInput({
      autocomplete: 'off', inputMode: 'numeric', testid: 'connector-add-bot-input'
    });
    var botInputField = ui.field({ label: 'Bot id', control: botInput });
    var botSelect = ui.select({
      id: 'conn-add-bot-agent', options: botOptions, value: '', testid: 'connector-add-bot-agent'
    });
    var botSelectField = ui.field({ label: 'Switch on for', control: botSelect });
    var botBtn = ui.button({
      variant: 'secondary', size: 'sm', label: 'Add bot', testid: 'connector-add-bot-btn'
    });
    var botStatus = ui.status({ led: false, testid: 'connector-add-bot-status' });
    var botStatusTimer = null;
    var botBusy = false;

    // The same words twice in a row would not change the live region: clear, then set again
    // after a 150 ms gap (squawk 0457).
    function botSay(state, text) {
      if (botStatusTimer) { clearTimeout(botStatusTimer); botStatusTimer = null; }
      var label = botStatus.el.querySelector('.ui-status-text');
      if (text && label && label.textContent === String(text)) {
        botStatus.set(state, '');
        botStatusTimer = setTimeout(function () {
          botStatusTimer = null;
          if (!destroyed) botStatus.set(state, text);
        }, 150);
        return;
      }
      botStatus.set(state, text);
    }

    // The operator-facing text of a refusal: a 422 detail array's `msg`s (not "loc: msg"),
    // a string detail verbatim.
    function botErrorText(err) {
      var d = err && err.detail;
      if (Array.isArray(d)) {
        var msgs = d.map(function (x) { return x && x.msg; }).filter(Boolean);
        if (msgs.length) return msgs.join(' ');
      }
      if (typeof d === 'string' && d) return d;
      return (err && err.message) || String(err);
    }

    function botAdded(row, agent) {
      var id = String(row.peer_id);
      var uname = row.username ? '@' + row.username : '';
      var who = row.name ? (uname ? row.name + ' (' + uname + ')' : String(row.name))
        : (uname || id);
      return 'Added ' + who + (agent ? ', on for ' + agent : '') + '.';
    }

    function submitBot() {
      if (botBusy) return;
      var id = botInput.value.trim();
      if (!id) {
        botSay('danger', "Enter the bot's numeric id.");
        botInput.focus();
        return;
      }
      var agent = botSelect.value || null;
      botBusy = true;
      botBtn.disabled = true;
      botSay('idle', '');
      window.App.api.fetchJson(
        '/api/connectors/' + encodeURIComponent(connector.id) + '/peers',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ peer_id: id, agent: agent })
        }
      ).then(function (row) {
        return reload().then(function () { return row; });
      }).then(function (row) {
        botBusy = false;
        botBtn.disabled = false;
        if (destroyed) return;
        botInput.value = '';
        botSay('idle', botAdded(row || { peer_id: id }, agent));
        botInput.focus();
      }, function (err) {
        botBusy = false;
        botBtn.disabled = false;
        if (destroyed) return;
        botSay('danger', botErrorText(err));
        botInput.focus();
      });
    }
    botBtn.addEventListener('click', submitBot);
    botInput.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        submitBot();
      }
    });
    var botBox = ui.section({
      title: 'Add a bot', titleTag: 'h3', testid: 'connector-add-bot-section', layout: 'stack',
      description: botHints[connector.type] || botHints.discord,
      children: [botInputField.el, botSelectField.el, botBtn, botStatus.el]
    });
    botBox.el.classList.add('connector-add-bot');
    peersSection.el.appendChild(botBox.el);

    function renderEmpty(host, title) {
      host.replaceChildren();
      if (!title) return;
      host.appendChild(ui.emptyState({
        title: title, titleTag: 'p', variant: 'flush', testid: 'connector-entries-empty'
      }));
    }

    function renderLists() {
      var prs = peers();
      var chs = channels();
      peersHost.replaceChildren();
      channelsHost.replaceChildren();
      renderEmpty(peersEmpty, prs.length ? '' : 'No paired people yet. Generate a pairing code above, or add a bot below.');
      peersHost.hidden = !prs.length;
      prs.forEach(function (r) { peersHost.appendChild(buildRow('peer', r)); });
      renderEmpty(channelsEmpty, chs.length ? '' : 'No channels yet.');
      channelsHost.hidden = !chs.length;
      chs.forEach(function (r) { channelsHost.appendChild(buildRow('channel', r)); });
      box.refresh();
    }

    function showError(kind, text) {
      var f = kind === 'peer' ? peersFeedback : channelsFeedback;
      f.el.hidden = !text;
      f.set(text ? 'danger' : 'idle', text || '');
    }

    // After an action: read the record back, then patch only the two list hosts.
    function reload() {
      var mine = ++seq;
      return window.App.api.fetchJson(
        '/api/connectors/' + encodeURIComponent(connector.id)
      ).then(function (fresh) {
        // The Library list's "N agents" and every other reader follow: the store is
        // invalidated and refetched (its subscribers repaint; this editor stays mounted).
        window.App.store.invalidate('connectors');
        window.App.store.get('connectors', { force: true }).catch(function () {});
        if (destroyed || mine !== seq) return;
        connector = fresh;
        renderLists();
        if (opts.onChanged) opts.onChanged(fresh);
      });
    }

    function remove(kind, id, trash, revert) {
      if (busy) return;
      busy = true;
      showError(kind, '');
      var section = kind === 'peer' ? 'peers' : 'channels';
      var host = kind === 'peer' ? peersHost : channelsHost;
      var heading = kind === 'peer' ? peersHeading : channelsHeading;
      var rowsBefore = Array.prototype.slice.call(host.querySelectorAll('.connector-entry-row'));
      var at = rowsBefore.indexOf(trash.closest('.connector-entry-row'));
      var tok = window.App.focusAfter.begin(trash);
      window.App.api.fetchJson(
        '/api/connectors/' + encodeURIComponent(connector.id) + '/' + section + '/' +
          encodeURIComponent(id),
        { method: 'DELETE' }
      ).then(function () { return reload(); }).then(function () {
        busy = false;
        if (destroyed) return;
        window.App.focusAfter.restore(tok, function () {
          var rows = host.querySelectorAll('.connector-entry-row');
          var next = rows[Math.min(at, rows.length - 1)];
          var btn = next
            ? next.querySelector('[data-testid="connector-entry-remove-btn"]') : null;
          return btn || heading;
        });
      }, function (err) {
        busy = false;
        if (destroyed) return;
        revert();
        showError(kind, (err && err.message) || String(err));
        window.App.focusAfter.restore(tok, trash);
      });
    }

    // A list add: the request alone (a rejection goes to the caller).
    function addRequest(channelId) {
      return window.App.api.fetchJson(
        '/api/connectors/' + encodeURIComponent(connector.id) + '/channels',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ channel_id: channelId })
        }
      ).then(function () { return reload(); });
    }

    function add(channelId, shown) {
      showError('channel', '');
      addRequest(channelId).then(function () {
        if (!destroyed) box.setStatus('idle', 'Added ' + (shown || channelId));
      }, function (err) {
        if (!destroyed) box.setStatus('danger', (err && err.message) || String(err));
      });
    }

    renderLists();
    box.load();

    return {
      peersSection: peersSection,
      channelsSection: channelsSection,
      // A record from elsewhere (a Save of the Identity form): both lists follow it.
      setConnector: function (record) {
        connector = record;
        renderLists();
      },
      destroy: function () {
        destroyed = true;
        if (botStatusTimer) clearTimeout(botStatusTimer);
        box.destroy();
      }
    };
  }

  window.App.studio.connectorEntries = { create: create };
})();
