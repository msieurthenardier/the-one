// App.studio.connectorAddBox -- the channel add box shared by the Library connector page and
// the agent's Connectors section (sortie 23 leg 3, DD17). Composed from existing controls
// (App.ui.searchList inline combobox, App.ui.button, App.ui.field, App.ui.status): no new
// factory.
//
//   var box = App.studio.connectorAddBox.create({
//     connectorId, label,
//     describe(option) -> {meta, pickable}   how an option reads: its meta text (an owner's
//                                            name, "Already added") and whether a pick acts,
//     onPick(option) -> string|undefined     a pickable option was chosen; a returned string
//                                            is announced on the status line,
//     onPaste(id) -> Promise|undefined       an id was pasted; a rejection shows its message
//                                            on the box's status line, a resolved string is
//                                            announced there
//   })
//   box = {el, load(), refresh(), setStatus(state, text), destroy()}
//
// `channel-options` is fetched once, on load() (the first open), cached for the box's life and
// filtered client-side by the searchList's synchronous source; refresh() re-reads `describe`
// after the owner's rows changed (the fetched options survive). A failed fetch is an empty
// list, never an error page: the box then offers Paste an id alone. An option that is not
// pickable stays in the list with its meta; picking it only announces "Already added" through
// the status line. A group caption is the option's group (a Discord server), else "Groups the
// bot has seen".
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  var OBSERVED_GROUP = 'Groups the bot has seen';

  function create(opts) {
    var ui = window.App.ui;
    var util = ui.util;
    var options = [];
    var phase = 'idle'; // idle | loading | done
    var loadSeq = 0;
    var destroyed = false;

    var status = ui.status({ led: false, testid: 'connector-add-status' });
    status.el.classList.add('connector-add-status');

    // Set the status line. The same words twice in a row would not change the live region, so
    // assistive technology may stay silent: clear it first and set the words again after a
    // 150 ms gap (squawk 0457; VoiceOver can coalesce changes closer than about 100 ms). Local to this box; App.ui.status is unchanged.
    var sayTimer = null;
    function say(state, text) {
      if (sayTimer) { clearTimeout(sayTimer); sayTimer = null; }
      var label = status.el.querySelector('.ui-status-text');
      if (text && label && label.textContent === String(text)) {
        status.set(state, '');
        sayTimer = setTimeout(function () {
          sayTimer = null;
          if (!destroyed) status.set(state, text);
        }, 150);
        return;
      }
      status.set(state, text);
    }

    function optionLabel(o) {
      if (o.name) return o.name;
      return String(o.channel_id);
    }

    var list = ui.searchList({
      label: opts.label || 'Add a channel by name',
      placeholder: 'Search channels by name',
      inline: true,
      keepScroll: true,
      testid: 'connector-add-box',
      inputTestid: 'connector-add-input',
      rowTestid: 'connector-add-option',
      emptyText: function (query) {
        if (phase === 'loading') return 'Loading channels…';
        if (query && query.trim() && options.length) return 'No channel matches that name';
        return 'No channels to offer yet';
      },
      source: function (query) {
        var q = String(query || '').trim().toLowerCase();
        var groups = [];
        var byLabel = {};
        options.forEach(function (o) {
          var name = optionLabel(o);
          if (q && name.toLowerCase().indexOf(q) === -1 &&
              String(o.channel_id).toLowerCase().indexOf(q) === -1) return;
          var info = opts.describe(o) || {};
          var label = o.group || OBSERVED_GROUP;
          if (!byLabel[label]) {
            byLabel[label] = { id: label, label: label, items: [] };
            groups.push(byLabel[label]);
          }
          byLabel[label].items.push({
            id: o.channel_id,
            label: opts.displayName ? opts.displayName(o) : name,
            description: o.name ? null : 'name not known yet',
            meta: info.meta || null,
            dataset: { channelId: o.channel_id, pickable: info.pickable ? 'true' : 'false' },
            option: o
          });
        });
        return groups;
      },
      onPick: function (item) {
        var o = item.option;
        var info = opts.describe(o) || {};
        if (!info.pickable) {
          say('idle', 'Already added');
          return;
        }
        var said = opts.onPick(o);
        say('idle', typeof said === 'string' ? said : '');
      }
    });

    // ── Paste an id ─────────────────────────────────────────────────────
    var pasteBtn = ui.button({
      variant: 'ghost', size: 'sm', label: 'Paste an id', testid: 'connector-add-paste-btn'
    });
    pasteBtn.setAttribute('aria-expanded', 'false');
    var pasteInput = ui.textInput({
      placeholder: 'Channel id', autocomplete: 'off', testid: 'connector-add-paste-input'
    });
    var pasteField = ui.field({ label: 'Channel id', labelHidden: true, control: pasteInput });
    var pasteGo = ui.button({
      variant: 'secondary', size: 'sm', label: 'Add', testid: 'connector-add-paste-go'
    });
    var pasteRow = util.el('div', { className: 'connector-add-paste' }, [pasteField.el, pasteGo]);
    pasteRow.hidden = true;
    pasteRow.id = util.uid('connector-paste');
    pasteBtn.setAttribute('aria-controls', pasteRow.id);

    function setPasteOpen(open) {
      pasteRow.hidden = !open;
      pasteBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open) pasteInput.focus();
    }
    pasteBtn.addEventListener('click', function () { setPasteOpen(pasteRow.hidden); });

    function submitPaste() {
      var id = pasteInput.value.trim();
      if (!id) {
        say('danger', 'Enter a channel id.');
        return;
      }
      say('idle', '');
      var result;
      try { result = opts.onPaste(id); } catch (e) { result = Promise.reject(e); }
      Promise.resolve(result).then(function (said) {
        if (destroyed) return;
        pasteInput.value = '';
        setPasteOpen(false);
        say('idle', typeof said === 'string' ? said : '');
        pasteBtn.focus();
      }, function (err) {
        if (destroyed) return;
        say('danger', (err && err.message) || String(err));
      });
    }
    pasteGo.addEventListener('click', submitPaste);
    pasteInput.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        submitPaste();
      }
    });

    var root = util.el('div', { className: 'connector-add' }, [
      list.el, status.el, pasteBtn, pasteRow
    ]);

    // The options are fetched once; a second load() joins or ignores.
    function load() {
      if (phase !== 'idle') return;
      phase = 'loading';
      var mine = ++loadSeq;
      list.refresh();
      window.App.api.fetchJson(
        '/api/connectors/' + encodeURIComponent(opts.connectorId) + '/channel-options'
      ).then(function (body) {
        if (destroyed || mine !== loadSeq) return;
        options = (body && Array.isArray(body.options)) ? body.options : [];
      }, function () {
        if (destroyed || mine !== loadSeq) return;
        options = [];
      }).then(function () {
        if (destroyed || mine !== loadSeq) return;
        phase = 'done';
        list.refresh();
      });
    }

    return {
      el: root,
      load: load,
      refresh: function () { list.refresh(); },
      setStatus: say,
      destroy: function () {
        destroyed = true;
        if (sayTimer) { clearTimeout(sayTimer); sayTimer = null; }
        list.destroy();
      }
    };
  }

  window.App.studio.connectorAddBox = { create: create };
})();
