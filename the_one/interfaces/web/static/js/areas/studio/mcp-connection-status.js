// App.studio.mcpEditor.connectionStatus — the MCP source editor's connection line: the
// status, Reconnect and Sign out, and the result area below them (M31 F5 L08b; one
// Reconnect button since sortie 36).
//
// create({mount, callbacks, getSource, getHold, serverInfo, setError}) builds, once
// per mount, the tail of the Connection section:
//   div.mcp-connection-state
//     div.mcp-connection-status-row   the App.ui.status line, Reconnect, the "Save to
//                                      reconnect" note, Sign out
//     div[data-testid=mcp-connection-result]  the reason of a failure, the sign-in block or
//                                      how the sign-in ended; empty and hidden otherwise
// and returns {el, render, reconnect, sync, syncControls}.
//
// The line reads App.usage.mcpState(getSource()), the Library list's own derivation, so
// the two name one state; "Connecting…" replaces it while a check runs. It announces every
// outcome, and is written only when its words change, so each is announced once. When the
// check request itself failed (a 500, no network) nothing was recorded: the line then says
// "Couldn't connect", not the state of an earlier check, until the next start, and the
// reason, which is about the app and not the server, is announced too.
//
// reconnect({noAutoPopup, focusTok}) is the one action behind the button, a save, a create
// and a change approved in GleepGlorp. It always starts over: it cancels a sign-in window's
// wait and outdates a running check. RUN NUMBER: every start takes the next number, and the
// answer, `settle`, `settleSignIn` and `rerun` of a run act only while theirs is the latest.
// An older run can therefore show nothing, release nothing and move no focus. The server refuses to record an
// outdated answer and says `superseded`, which the page never shows.
//
// After every outcome and after Sign out, a guarded refetch copies _cache, oauth_active and
// has_access_token into the controller's CURRENT source (read through getSource(), so a
// Save that replaced it meanwhile is not overwritten) and repaints. A failed refetch leaves
// what the answer itself said.
//
// Reconnect is the only control that starts a sign-in, always with a fresh address: when the
// answer asks for one, it opens the popup at once (mcp-oauth-consent.js). With noAutoPopup
// there is no click behind the check, and browsers block such a popup: the line says
// "Sign-in needed" and waits for Reconnect.
//
// getHold() -> {dirty, saving}. Reconnect is held while either is true and while a check runs;
// the controller calls syncControls() when they change. It is not held while the page waits for
// the user to sign in: the page may never learn that the user gave up (the desktop app opens
// the system browser), and a click starts over. Held is aria-disabled, never `disabled`: the
// button keeps its focus and its place in the tab order, so its note is read.
// Every control is built once and then only toggled: a refetch never rebuilds a button that
// is armed or focused (squawk 0088).
// Exposes: create.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};
  window.App.studio.mcpEditor = window.App.studio.mcpEditor || {};

  var isSignedIn = window.App.studio.mcpEditor.shared.isSignedIn;

  // The status line's LED state for each connection state.
  var LED_FOR_STATE = { connected: 'success', none: 'idle', error: 'danger', signin: 'warning' };
  var NOTE_ID = 'mcp-reconnect-note';

  // "3:42 PM", with the date first when it is not today, in the operator's zone.
  function whenText(seconds) {
    var then = new Date(seconds * 1000);
    var text = App.time.formatClock(then);
    if (App.time.dayNumber(new Date()) !== App.time.dayNumber(then)) {
      text = App.time.formatDate(then) + ', ' + text;
    }
    return text;
  }

  function cacheOf(source) {
    return (source && source.config && source.config._cache) || null;
  }

  function detailOf(resp) {
    return resp.text().then(function (body) {
      var detail = '';
      try { detail = (JSON.parse(body) || {}).detail || ''; } catch (e) { /* not JSON */ }
      return typeof detail === 'string' ? detail : '';
    });
  }

  function create(opts) {
    var mount = opts.mount;
    var callbacks = opts.callbacks || {};
    var getSource = opts.getSource;
    var getHold = opts.getHold || function () { return { dirty: false, saving: false }; };
    var serverInfo = opts.serverInfo;
    var setError = opts.setError || function () {};
    var runSeq = 0; // the latest run's number
    var connecting = false;
    var requestFailed = false; // the last check got no answer from the app
    var latest = App.ui.util.latest();
    var shown = '';

    var statusCtl = App.ui.status({
      testid: 'mcp-connection-status', ledTestid: 'mcp-connection-led'
    });
    var reconnectBtn = App.ui.button({
      label: 'Reconnect', testid: 'mcp-reconnect-btn',
      onClick: function () {
        if (reconnectBtn.getAttribute('aria-disabled') === 'true') return;
        reconnect({ focusTok: App.focusAfter.begin(reconnectBtn) });
      }
    });
    var noteEl = document.createElement('span');
    noteEl.className = 'mcp-reconnect-note';
    noteEl.id = NOTE_ID;
    noteEl.setAttribute('data-testid', 'mcp-reconnect-note');
    noteEl.textContent = 'Save to reconnect';
    noteEl.hidden = true;
    var signOutBtn = buildSignOut();
    var rowEl = document.createElement('div');
    rowEl.className = 'mcp-connection-status-row';
    [statusCtl.el, reconnectBtn, noteEl, signOutBtn].forEach(function (node) {
      rowEl.appendChild(node);
    });
    var areaEl = document.createElement('div');
    areaEl.className = 'mcp-connection-result';
    areaEl.setAttribute('data-testid', 'mcp-connection-result');
    areaEl.hidden = true;
    var el = document.createElement('div');
    el.className = 'mcp-connection-state';
    el.appendChild(rowEl);
    el.appendChild(areaEl);

    // ── The line ──────────────────────────────────────────────────────

    function lineText(ms, source) {
      var text = App.usage.mcpStateLabel(ms.state);
      if (ms.state === 'connected' && ms.checkedAt) {
        text += ' · checked ' + whenText(ms.checkedAt);
      } else if (ms.state === 'error') {
        var cache = cacheOf(source);
        if (cache && Array.isArray(cache.tools) && typeof cache.last_updated === 'number') {
          text += ' · last connected ' + whenText(cache.last_updated);
        }
      }
      return text;
    }

    function render() {
      var source = getSource();
      var ms = requestFailed ? { state: 'error' } : App.usage.mcpState(source);
      var state = connecting ? 'connecting' : ms.state;
      var led = connecting ? 'pending' : LED_FOR_STATE[ms.state] || 'idle';
      var text = connecting ? 'Connecting…' : lineText(ms, source);
      if (shown !== led + text) {
        shown = led + text;
        statusCtl.set(led, text);
      }
      statusCtl.el.setAttribute('data-mcp-state', state);
      syncControls();
    }

    function syncControls() {
      var hold = getHold();
      var held = connecting || hold.dirty || hold.saving;
      if (held) reconnectBtn.setAttribute('aria-disabled', 'true');
      else reconnectBtn.removeAttribute('aria-disabled');
      noteEl.hidden = !hold.dirty;
      if (hold.dirty) reconnectBtn.setAttribute('aria-describedby', NOTE_ID);
      else reconnectBtn.removeAttribute('aria-describedby');
      signOutBtn.hidden = !isSignedIn(getSource());
      signOutBtn.disabled = hold.saving;
    }

    App.time.onChange(render, el);

    // ── The result area ───────────────────────────────────────────────

    function clearArea() {
      areaEl.replaceChildren();
      areaEl.hidden = true;
    }

    // live: 'none' where the line announces the same failure (buildMcpError's option).
    // headline: the words of a sign-in failure; a connection's are derived from `raw`.
    function showError(raw, transport, live, headline) {
      var errEl = window.App.buildMcpError(raw,
        { transport: transport, live: live, headline: headline });
      errEl.setAttribute('data-testid', 'mcp-connection-error');
      areaEl.replaceChildren(errEl);
      areaEl.hidden = false;
    }

    // ── The server record ─────────────────────────────────────────────

    function applyServerState(source, fresh) {
      source.oauth_active = !!fresh.oauth_active;
      source.has_access_token = !!fresh.has_access_token;
      source.config = source.config || {};
      var cache = fresh.config && fresh.config._cache;
      if (cache) source.config._cache = cache; else delete source.config._cache;
    }

    // Refetch the saved record and repaint, behind an identity and latest-wins guard.
    // keepTools: the answer just brought the tools, so its list stands.
    function sync(keepTools) {
      var id = (getSource() || {}).id;
      var token = latest.next();
      return fetch('/api/mcp-sources/' + encodeURIComponent(id))
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (fresh) {
          if (!fresh || !mount.alive() || !latest.isCurrent(token)) return;
          var source = getSource();
          if (!source || source.id !== id) return;
          applyServerState(source, fresh);
          render();
          serverInfo.update(cacheOf(source));
          if (!keepTools) serverInfo.setTools((cacheOf(source) || {}).tools || null);
        })
        .catch(function () { /* best-effort: what the answer said stands */ });
    }

    // The server recorded this result; mirror it until the refetch confirms.
    function recordLocally(status, tools) {
      var source = getSource();
      if (!source) return;
      source.config = source.config || {};
      var cache = source.config._cache = source.config._cache || {};
      var now = Date.now() / 1000;
      cache.last_check = { status: status, at: now };
      if (tools) { cache.tools = tools; cache.last_updated = now; }
      // A check that connected needs no sign-in. The page may not know the new token yet, and
      // would show "Sign-in needed" until the refetch brings it.
      if (status === 'ok' && !source.has_access_token) source.oauth_active = false;
      render();
    }

    // ── Sign out ──────────────────────────────────────────────────────

    function buildSignOut() {
      var btn = App.ui.button({ variant: 'ghost', testid: 'mcp-sign-out-btn' });
      var label = document.createElement('span');
      label.setAttribute('data-confirm-title', '');
      label.textContent = 'Sign out';
      btn.appendChild(label);
      btn.hidden = true;
      btn.addEventListener('click', function () {
        App.ui.confirm(btn, function (b, revert) { signOut(b, revert); }, {
          confirmLabel: 'Sign out?',
          announceName: (getSource() || {}).name || 'this server'
        });
      });
      return btn;
    }

    function signOut(btn, revert) {
      var id = (getSource() || {}).id;
      if (!id) return;
      var tok = App.focusAfter.begin(btn);
      fetch('/api/mcp-sources/' + encodeURIComponent(id) + '/connection', { method: 'DELETE' })
        .then(function (r) {
          if (r.ok) return null;
          return detailOf(r).then(function (d) { throw new Error(d || 'Sign out failed'); });
        })
        .then(function () {
          // The route dropped config._cache and the sign-in: the Library list is stale
          // even when this editor is gone.
          App.store.invalidate('mcp-sources');
          App.store.invalidate('agents');
          var alive = mount.alive();
          if (callbacks.onListStale) callbacks.onListStale({ id: id, live: alive });
          if (!alive || !getSource() || getSource().id !== id) return;
          // The button is about to be hidden: put it back at rest so it is never shown
          // again armed (squawk 0371).
          revert();
          // A check or a sign-in still running ended with the sign-out.
          runSeq += 1;
          connecting = false;
          requestFailed = false;
          mount.cancelSession();
          var s = getSource();
          s.oauth_active = false;
          s.has_access_token = false;
          if (s.config) delete s.config._cache;
          setError('');
          clearArea();
          serverInfo.setTools(null);
          serverInfo.update(null);
          render();
          App.ui.flash('Signed out');
          App.focusAfter.restore(tok, reconnectBtn);
          sync();
        })
        .catch(function (err) {
          if (!mount.alive()) return;
          revert();
          setError(err.message || String(err));
          App.focusAfter.restore(tok, btn);
        });
    }

    // ── Reconnect ─────────────────────────────────────────────────────
    // Promise-chain style only (.then/.catch), like the rest of the editor.

    function reconnect(ro) {
      ro = ro || {};
      var source = getSource();
      var sourceId = source.id;
      var transport = source.type;
      var run = ++runSeq;
      function isCurrent() { return run === runSeq && mount.alive(); }
      // Focus in the area this start clears (the sign-in link) is handed to Reconnect once
      // the run is over.
      var focusWasHere = areaEl.contains(document.activeElement);
      connecting = true;
      requestFailed = false;
      latest.next(); // a refetch from before this start says nothing new
      mount.cancelSession();
      clearArea();
      render();

      function settle() {
        if (!isCurrent()) return;
        connecting = false;
        render();
        App.focusAfter.restore(ro.focusTok, reconnectBtn);
        var active = document.activeElement;
        if (focusWasHere && (!active || active === document.body)) reconnectBtn.focus();
      }
      // A sign-in that ended without a token: the record may still have changed.
      // hadFocus: the focus was in the sign-in block, which is gone.
      function settleSignIn(hadFocus) {
        if (!isCurrent()) return;
        settle();
        if (hadFocus) reconnectBtn.focus();
        sync();
      }
      // late: the token came after the page had said how the sign-in ended. The click is long
      // past by then, so the focus stays where it is.
      function rerun(late) {
        if (isCurrent()) reconnect({ noAutoPopup: true, focusTok: late ? null : ro.focusTok });
      }

      fetch('/api/mcp-sources/' + encodeURIComponent(sourceId) + '/test/connect',
        { method: 'POST' })
        .then(function (resp) {
          // Defense in depth against a non-JSON 500: read the body as text so the catch
          // renders something actionable rather than "Unexpected token <".
          if (resp.ok) return resp.json();
          return resp.text().then(function (body) {
            var snippet = (body || '').trim().slice(0, 500);
            throw new Error('Server error ' + resp.status + ' ' + resp.statusText +
              (snippet ? ': ' + snippet : ''));
          });
        })
        .then(function (data) {
          var alive = mount.alive();
          if (alive && run !== runSeq) return; // a newer run answers for this page
          // Every outcome changes the stored record, so the Library list is stale, also
          // when this editor is gone.
          App.store.invalidate('mcp-sources');
          if (callbacks.onListStale) {
            try { callbacks.onListStale({ id: sourceId, live: alive }); } catch (e) { /* swallow */ }
          }
          if (!alive) return;
          connecting = false;
          if (data.status === 'ok') {
            serverInfo.setTools(data.tools);
            recordLocally('ok', data.tools);
            settle();
          } else if (data.status === 'auth_required') {
            recordLocally('auth_required');
            if (ro.noAutoPopup) {
              settle(); // the line says it; Reconnect opens the window
            } else {
              // The Reconnect click is the gesture: open the popup now. Its focus moves on to
              // the link, the way in when no window opened.
              areaEl.hidden = false;
              window.App.studio.mcpEditor.oauthConsent.launchConsentPopup({
                consentUrl: data.consent_url, signInId: data.sign_in_id,
                statusEl: areaEl, sourceId: sourceId,
                mount: mount, takeFocus: document.activeElement === reconnectBtn,
                settle: settleSignIn, rerun: rerun,
                showError: function (headline, raw) {
                  showError(raw, transport, 'alert', headline);
                }
              });
            }
          } else if (data.status === 'superseded') {
            settle(); // something else changed the server: show what is stored now
          } else {
            showError(data.error || '', transport, 'none');
            recordLocally('error');
            settle();
          }
          sync(data.status === 'ok');
        })
        .catch(function (err) {
          if (!isCurrent()) return;
          requestFailed = true;
          showError(err && err.message ? err.message : '', transport, 'alert');
          settle();
        });
    }

    render();
    return {
      el: el,
      render: render,
      reconnect: reconnect,
      sync: sync,
      syncControls: syncControls
    };
  }

  window.App.studio.mcpEditor.connectionStatus = { create: create };
})();
