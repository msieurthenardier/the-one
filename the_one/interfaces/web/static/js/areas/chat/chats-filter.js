// App.chat.chatsFilter -- the "Search and filter" panel of the Chats list (Mission 38 F2 L4,
// flight DD1, DD7, DD10, DD11).
//
// A controller that holds the panel's state (the query, the message-text toggle, Unread, the
// chosen agents, A-Z, the message-hit set), builds the panel node (an App.ui.disclosure, plain
// variant, collapsed on arrival) and answers the Chats list's questions: `predicate(item)` (the
// list pane's view filter), `snippetFor(id)`, `sortAZ()`, `isNarrowing()`, `emptyText(q)`.
// Built with DOM APIs only; no Leg 3 class is named here (the library owns them).
//
// Search (DD7, DD10): the query is trimmed with inner whitespace collapsed. Title and agent name
// match at once (case- and accent-insensitive substring: NFD, combining marks stripped,
// lower-cased; letters NFD does not decompose are not transliterated). With "Include message
// text" on and 3+ code points, `fetchSearch(q)` runs 150 ms after the last keystroke; a response
// for an older query, or arriving after the toggle went off or the query changed, is dropped
// (a sequence number). The hit set clears when the query changes, drops under 3 code points or
// the toggle goes off; it survives `'sessions'` pushes.
//
// Mark read (DD11): never `disabled`. At zero shown unread chats, and while its request runs, it
// is aria-disabled="true" and its click handler returns, so focus never drops to <body>.
// Activation sends the shown unread rows' {id, reply_seq} pairs through `markRead(pairs)` (one
// authenticated POST per chunk of 5,000), then asks `refresh()` for a fresh `'sessions'` list.
//
// Reset per visit (DD10): subscribes to App.router.onCommit; a commit to `chats` after one to
// another destination collapses the panel and clears every control (Unread, Agent, A-Z, the
// query, the toggle back on).
//
// API:
//   App.chat.chatsFilter.create({onChange(kind), fetchSearch(q) -> Promise<{available, indexing,
//     results:[{id, snippet}]}>, markRead(pairs) -> Promise, refresh() })
//     -> {el, predicate(item), snippetFor(id), sortAZ(), isNarrowing(), isSearchPending(),
//         emptyText(), clearAll(), update(rows, viewedId), reset(), destroy()}
//   onChange(kind): 'view' (re-apply the view filter only) | 'items' (rebuild the list items).
//   App.chat.chatsFilter.fold(text), normalizeQuery(text)
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.chat = window.App.chat || {};

  var PENDING_ID = '__pending__';
  var DEBOUNCE_MS = 150;
  var MIN_CODE_POINTS = 3;
  var MAX_CODE_POINTS = 200;
  var CHUNK = 5000;
  var ALL = 'all';
  var AGENT_PREFIX = 'agent:';
  var MARK_FAILED = "Couldn't mark those chats read. Try again.";
  var NOTE_UNAVAILABLE = "Message text search isn't available right now.";
  var NOTE_INDEXING = 'Still indexing older chats. Some results may be missing.';

  function fold(text) {
    var s = String(text === undefined || text === null ? '' : text);
    return s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  function normalizeQuery(text) {
    return String(text === undefined || text === null ? '' : text).replace(/\s+/g, ' ').trim();
  }

  function codePoints(s) {
    return Array.from(s).length;
  }

  function create(opts) {
    opts = opts || {};
    var ui = App.ui;
    var util = ui.util;
    var destroyed = false;

    // ── State ────────────────────────────────────────────────────────────────
    var q = '';              // the normalized query
    var qFold = '';
    var messageText = true;  // "Include message text"
    var unreadOnly = false;
    var agents = [];         // chosen agent names (an empty list: all agents)
    var az = false;
    var hits = Object.create(null); // chat id -> snippet, for the current query only
    var hitCount = 0;
    var pending = false;     // a message search is waiting or in flight
    var noteState = '';      // '' | 'unavailable' | 'indexing' (from the last response)
    var seq = 0;             // bumped on every change that makes an in-flight response stale
    var timer = null;
    var markBusy = false;
    var infos = Object.create(null); // chat id -> {titleF, agent, agentF, unread, replySeq}
    var order = [];          // chat ids in list order
    var prevDest = 'chats';

    function emit(kind) {
      if (typeof opts.onChange === 'function') opts.onChange(kind);
    }

    function searchActive() {
      return !!q && messageText && codePoints(q) >= MIN_CODE_POINTS && codePoints(q) <= MAX_CODE_POINTS;
    }

    function textMatches(info) {
      return info.titleF.indexOf(qFold) !== -1 || info.agentF.indexOf(qFold) !== -1;
    }

    function matches(info) {
      if (q) {
        var ok = textMatches(info);
        if (!ok && searchActive()) ok = Object.prototype.hasOwnProperty.call(hits, info.id);
        if (!ok) return false;
      }
      if (unreadOnly && !info.unread) return false;
      if (agents.length && agents.indexOf(info.agent) === -1) return false;
      return true;
    }

    function isNarrowing() {
      return !!q || unreadOnly || agents.length > 0;
    }

    // ── The panel ────────────────────────────────────────────────────────────
    var disclosure = ui.disclosure({
      variant: 'plain',
      summary: 'Search and filter',
      note: '',
      testid: 'chats-filter',
      summaryTestid: 'chats-filter-summary'
    });

    var search = ui.clearableInput({
      label: 'Search chats',
      placeholder: 'Search chats',
      autocomplete: 'off',
      testid: 'chats-search',
      onInput: onQueryInput
    });
    search.input.setAttribute('maxlength', String(MAX_CODE_POINTS));

    var messageToggle = ui.toggle({
      label: 'Include message text',
      checked: true,
      testid: 'chats-search-message-text',
      onChange: function (on) {
        messageText = !!on;
        queryStateChanged();
      }
    });

    var unreadBtn = ui.button({
      variant: 'ghost',
      size: 'sm',
      icon: 'dot',
      label: '0',
      ariaLabel: 'Unread only, 0',
      pressed: false,
      testid: 'chats-filter-unread',
      onClick: function () {
        unreadOnly = !unreadOnly;
        ui.button.setPressed(unreadBtn, unreadOnly);
        refreshUi();
        emit('view');
      }
    });

    var azBtn = ui.button({
      variant: 'ghost',
      size: 'sm',
      iconOnly: true,
      icon: 'sort-az',
      ariaLabel: 'Sort by title',
      pressed: false,
      testid: 'chats-filter-az',
      onClick: function () {
        az = !az;
        ui.button.setPressed(azBtn, az);
        refreshUi();
        emit('items');
      }
    });

    var agentMenu = ui.menu({
      multi: true,
      popupLabel: 'Agents',
      align: 'start',
      testid: 'chats-filter-agent-menu',
      trigger: {
        variant: 'ghost',
        size: 'sm',
        iconOnly: true,
        icon: 'bot',
        ariaLabel: 'Filter by agent: all agents',
        testid: 'chats-filter-agent'
      },
      items: agentItems([])
    });

    var markBtn = ui.button({
      variant: 'ghost',
      size: 'sm',
      icon: 'check-check',
      label: 'Mark all read',
      testid: 'chats-mark-read',
      onClick: onMarkRead
    });
    markBtn.classList.add('chats-filter-mark');

    var bar = util.el('div', {
      className: 'chats-filter-bar',
      role: 'group',
      'aria-label': 'Filter and sort',
      'data-testid': 'chats-filter-bar'
    }, [unreadBtn, azBtn, agentMenu.el, markBtn]);

    var noteEl = util.el('p', {
      className: 'chats-filter-note',
      role: 'status',
      'aria-live': 'polite',
      'data-testid': 'chats-search-note'
    });

    disclosure.body.appendChild(util.el('div', { className: 'chats-filter-body' }, [
      search.el, messageToggle.el, bar, noteEl
    ]));

    // ── Agent menu ───────────────────────────────────────────────────────────
    function agentItems(counts) {
      var items = [{
        label: 'All agents',
        value: ALL,
        checked: agents.length === 0,
        testid: 'chats-filter-agent-item',
        onSelect: function () { chooseAgent(ALL); }
      }];
      for (var i = 0; i < counts.length; i++) {
        (function (entry) {
          items.push({
            label: entry.name,
            value: AGENT_PREFIX + entry.name,
            checked: agents.indexOf(entry.name) !== -1,
            count: entry.count,
            testid: 'chats-filter-agent-item',
            onSelect: function () { chooseAgent(AGENT_PREFIX + entry.name); }
          });
        })(counts[i]);
      }
      return items;
    }

    var lastCounts = [];

    function syncAgentMenu() {
      agentMenu.setItems(agentItems(lastCounts));
      agentMenu.setTriggerCount(agents.length);
      var label = agents.length ? agents.slice().sort().join(', ') : 'all agents';
      agentMenu.setTriggerAriaLabel('Filter by agent: ' + label);
    }

    function chooseAgent(value) {
      if (value === ALL) {
        agents = [];
      } else {
        var name = value.slice(AGENT_PREFIX.length);
        var at = agents.indexOf(name);
        if (at === -1) agents.push(name);
        else agents.splice(at, 1);
      }
      syncAgentMenu();
      refreshUi();
      emit('view');
    }

    // ── Derived UI: counts, header note, Mark read, message notes ────────────
    function shownUnread() {
      var out = [];
      for (var i = 0; i < order.length; i++) {
        var info = infos[order[i]];
        if (info.unread && matches(info)) out.push(info);
      }
      return out;
    }

    function unreadTotal() {
      var n = 0;
      for (var i = 0; i < order.length; i++) if (infos[order[i]].unread) n++;
      return n;
    }

    function setMarkDisabled(on) {
      if (on) markBtn.setAttribute('aria-disabled', 'true');
      else markBtn.removeAttribute('aria-disabled');
    }

    function refreshUi() {
      if (destroyed) return;
      var total = unreadTotal();
      ui.button.setLabel(unreadBtn, String(total), 'Unread only, ' + total);

      var narrowing = isNarrowing();
      var shown = 0;
      for (var i = 0; i < order.length; i++) if (matches(infos[order[i]])) shown++;
      var note = '';
      if (narrowing) note = shown + ' of ' + order.length + ' shown' + (az ? ' · A–Z' : '');
      else if (az) note = 'All chats · A–Z';
      disclosure.setNote(note);

      var n = shownUnread().length;
      ui.button.setLabel(markBtn, narrowing ? 'Mark ' + n + ' read' : 'Mark all read');
      setMarkDisabled(n === 0 || markBusy);

      var text = '';
      if (searchActive()) {
        if (noteState === 'unavailable') text = NOTE_UNAVAILABLE;
        else if (noteState === 'indexing') text = NOTE_INDEXING;
      }
      if (noteEl.textContent !== text) noteEl.textContent = text;
    }

    // ── Message search ───────────────────────────────────────────────────────
    function cancelSearch() {
      seq++;
      if (timer !== null) { clearTimeout(timer); timer = null; }
      pending = false;
    }

    function startSearch() {
      cancelSearch();
      if (!searchActive()) {
        noteState = '';
        return;
      }
      pending = true;
      var mine = seq;
      var asked = q;
      timer = setTimeout(function () {
        timer = null;
        if (destroyed || mine !== seq) return;
        var p;
        try { p = Promise.resolve(opts.fetchSearch(asked)); } catch (e) { p = Promise.reject(e); }
        p.then(function (body) {
          if (destroyed || mine !== seq) return;
          applyResponse(body);
        }, function () {
          if (destroyed || mine !== seq) return;
          pending = false;
          noteState = 'unavailable';
          refreshUi();
          emit('view');
        });
      }, DEBOUNCE_MS);
    }

    function applyResponse(body) {
      pending = false;
      var next = Object.create(null);
      var count = 0;
      var results = body && Array.isArray(body.results) ? body.results : [];
      for (var i = 0; i < results.length; i++) {
        var r = results[i];
        if (!r || typeof r.id !== 'string') continue;
        if (!(r.id in next)) count++;
        next[r.id] = typeof r.snippet === 'string' ? r.snippet : '';
      }
      var changed = count !== hitCount;
      if (!changed) {
        for (var id in next) {
          if (!Object.prototype.hasOwnProperty.call(hits, id) || hits[id] !== next[id]) {
            changed = true;
            break;
          }
        }
      }
      hits = next;
      hitCount = count;
      if (!body || body.available === false) noteState = 'unavailable';
      else if (body.indexing) noteState = 'indexing';
      else noteState = '';
      refreshUi();
      emit(changed ? 'items' : 'view');
    }

    // The query or the toggle changed: the hit set clears at once (a row matching only the old
    // query must never show), then a new search is scheduled.
    function queryStateChanged() {
      var hadHits = hitCount > 0;
      hits = Object.create(null);
      hitCount = 0;
      startSearch();
      refreshUi();
      emit(hadHits ? 'items' : 'view');
    }

    function onQueryInput() {
      var next = normalizeQuery(search.input.value);
      if (next === q) return;
      q = next;
      qFold = fold(q);
      queryStateChanged();
    }

    // ── Mark read ────────────────────────────────────────────────────────────
    function onMarkRead() {
      if (destroyed || markBusy || markBtn.getAttribute('aria-disabled') === 'true') return;
      var rows = shownUnread();
      if (!rows.length) return;
      var pairs = [];
      for (var i = 0; i < rows.length; i++) pairs.push({ id: rows[i].id, reply_seq: rows[i].replySeq });
      markBusy = true;
      refreshUi();
      var chain = Promise.resolve();
      function chunkAt(start) {
        chain = chain.then(function () { return opts.markRead(pairs.slice(start, start + CHUNK)); });
      }
      for (var s = 0; s < pairs.length; s += CHUNK) chunkAt(s);
      chain.then(function () {
        markBusy = false;
        refreshUi();
        if (typeof opts.refresh === 'function') opts.refresh();
        ui.flash(pairs.length === 1 ? '1 chat marked read' : pairs.length + ' chats marked read');
      }, function () {
        markBusy = false;
        refreshUi();
        ui.flash(MARK_FAILED, { error: true });
      });
    }

    // ── Public ───────────────────────────────────────────────────────────────
    function predicate(item) {
      if (!item || item.id === PENDING_ID) return true;
      var info = infos[item.id];
      return info ? matches(info) : false;
    }

    function snippetFor(id) {
      var info = infos[id];
      if (!info || !searchActive() || !Object.prototype.hasOwnProperty.call(hits, id)) return '';
      return textMatches(info) ? '' : hits[id];
    }

    function emptyText() {
      if (order.length && isNarrowing()) {
        return pending ? 'Searching message text…' : 'No chats match.';
      }
      return 'No conversations yet.';
    }

    // The folded title (ties newest first is the list's own stable order).
    function titleKey(id) {
      return infos[id] ? infos[id].titleF : '';
    }

    // rows: the store's `sessions`; viewedId: the chat this instance has joined while viewing
    // (its dot is already hidden, so it does not count as unread here either).
    function update(rows, viewedId) {
      infos = Object.create(null);
      order = [];
      var counts = Object.create(null);
      var list = Array.isArray(rows) ? rows : [];
      for (var i = 0; i < list.length; i++) {
        var row = list[i];
        if (!row || row.id === undefined || row.id === null || row.id === '') continue;
        var agent = row.agent_name || 'Unknown agent';
        infos[row.id] = {
          id: row.id,
          titleF: fold(row.title || 'Untitled chat'),
          agent: agent,
          agentF: fold(agent),
          unread: !!row.unread && row.id !== viewedId,
          replySeq: row.reply_seq || 0
        };
        order.push(row.id);
        counts[agent] = (counts[agent] || 0) + 1;
      }
      var names = Object.keys(counts).sort(function (a, b) {
        var fa = fold(a);
        var fb = fold(b);
        if (fa !== fb) return fa < fb ? -1 : 1;
        return a < b ? -1 : a > b ? 1 : 0;
      });
      lastCounts = names.map(function (name) { return { name: name, count: counts[name] }; });
      // An agent whose chats are all gone leaves the choice.
      agents = agents.filter(function (name) { return Object.prototype.hasOwnProperty.call(counts, name); });
      syncAgentMenu();
      refreshUi();
    }

    function resetControls() {
      cancelSearch();
      q = '';
      qFold = '';
      hits = Object.create(null);
      hitCount = 0;
      noteState = '';
      messageText = true;
      unreadOnly = false;
      agents = [];
      az = false;
      search.setValue('');
      messageToggle.setChecked(true);
      ui.button.setPressed(unreadBtn, false);
      ui.button.setPressed(azBtn, false);
      syncAgentMenu();
    }

    function reset() {
      resetControls();
      disclosure.setOpen(false);
      refreshUi();
      emit('items');
    }

    // The empty state's action: clears search, Unread and Agent; keeps A-Z and the toggle.
    function clearAll() {
      cancelSearch();
      q = '';
      qFold = '';
      hits = Object.create(null);
      hitCount = 0;
      noteState = '';
      unreadOnly = false;
      agents = [];
      search.setValue('');
      ui.button.setPressed(unreadBtn, false);
      syncAgentMenu();
      refreshUi();
      emit('items');
      if (disclosure.isOpen()) search.input.focus();
      else disclosure.summary.focus();
    }

    var unsubscribe = null;
    if (window.App.router && typeof window.App.router.onCommit === 'function') {
      unsubscribe = window.App.router.onCommit(function (dest) {
        if (destroyed) return;
        if (dest === 'chats' && prevDest !== 'chats') reset();
        prevDest = dest;
      });
    }

    function destroy() {
      if (destroyed) return;
      cancelSearch();
      destroyed = true;
      if (unsubscribe) unsubscribe();
      search.destroy();
      if (typeof disclosure.destroy === 'function') disclosure.destroy();
      if (typeof agentMenu.destroy === 'function') agentMenu.destroy();
    }

    refreshUi();

    return {
      el: disclosure.el,
      predicate: predicate,
      snippetFor: snippetFor,
      sortAZ: function () { return az; },
      titleKey: titleKey,
      isNarrowing: isNarrowing,
      isSearchPending: function () { return pending; },
      emptyText: emptyText,
      clearAll: clearAll,
      update: update,
      reset: reset,
      destroy: destroy
    };
  }

  window.App.chat.chatsFilter = {
    create: create,
    fold: fold,
    normalizeQuery: normalizeQuery
  };
})();
