// App.studio.mcpEditor.oauthConsent — the MCP server page's sign-in: the popup, the sign-in
// link block and the wait for the token (M31 F5 L02; the end of a sign-in rebuilt in sortie 36).
//
// launchConsentPopup({consentUrl, signInId, statusEl, sourceId, mount, takeFocus, settle, rerun,
// showError}) opens the popup and fills statusEl with a status text and the link block.
//   signInId             the server's name for this sign-in (see "cancelled")
//   takeFocus            Reconnect had the focus: hand it to the link block
//   rerun(late)          the token is stored: check the connection again
//   settle(hadFocus)     the sign-in ended without a token; hadFocus: the focus was in the block
//   showError(headline, raw)  replaces statusEl's content with an error
// It registers a session with the mount, which cancels it on a new check, a sign-out and destroy.
//
// How a sign-in ends:
//   signed in   The poll of GET /api/mcp-sources/{id} sees has_access_token. The poll is the only
//               source of truth: some sign-in pages (Cloudflare's) cut window.opener, so the
//               callback page's message may never arrive, and a user can finish through the link.
//   cancelled   The callback page reports access_denied, or the popup was closed: neutral text.
//               Without a window handle (the desktop app opens the system browser) there is no
//               message: the poll's cancelled_sign_in_id then names this sign-in.
//   failed      Any other error the callback page reports, or no token within WAIT_MS.
// Those cut-off pages also make popup.closed true while the user is still signing in. So a
// closed popup counts only while this page has the focus (a real close gives it back), for
// CLOSED_MS. And after a closed popup or a timeout the poll goes on quietly for as long as the
// server accepts the sign-in: a late token still connects.
// Exposes: launchConsentPopup.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};
  window.App.studio.mcpEditor = window.App.studio.mcpEditor || {};

  var WAITING_TEXT = 'Waiting for sign-in\u2026';
  var CANCELLED_TEXT = 'Sign-in was cancelled.';
  var FAILED_TEXT = "The sign-in didn't work. Choose Reconnect to try again.";
  var LATE_TEXT = "The sign-in wasn't finished in time. Choose Reconnect to try again.";

  // Long enough for a real sign-in (login, second factor, consent page).
  var WAIT_MS = 120000;
  var POLL_MS = 500;
  // The callback page closes itself after a success, perhaps just before the token is stored.
  var CLOSED_MS = 2000;
  // The server drops a pending sign-in after 10 minutes (oauth/_state.py, _TTL_SECONDS).
  var LATE_MS = 600000;
  var LATE_POLL_MS = 2000;
  // The sign-in service's own words, shown under Technical details.
  var DETAIL_MAX = 500;

  function clip(text) {
    var s = String(text || '').trim();
    return s.length > DETAIL_MAX ? s.slice(0, DETAIL_MAX) + '\u2026' : s;
  }

  function openPopup(url) {
    if (!App.ui.consentLink.isSafeUrl(url)) return null;
    var w = 600;
    var h = 700;
    var parentX = window.screenX !== undefined ? window.screenX : window.screenLeft;
    var parentY = window.screenY !== undefined ? window.screenY : window.screenTop;
    var parentW = window.outerWidth || window.innerWidth || screen.width;
    var parentH = window.outerHeight || window.innerHeight || screen.height;
    var popup = window.open(url, 'mcp-oauth-consent',
      'width=' + w + ',height=' + h +
      ',left=' + Math.round(parentX + Math.max(0, (parentW - w) / 2)) +
      ',top=' + Math.round(parentY + Math.max(0, (parentH - h) / 2)));
    // No window is NOT a failure: the desktop webview hands the URL to the system browser and
    // returns null, and a popup blocker returns null or a window that is closed already. The
    // link block is then the way in.
    return popup && !popup.closed ? popup : null;
  }

  function launchConsentPopup(args) {
    var statusEl = args.statusEl;
    var mount = args.mount;
    // WAITING: the block shows. LATE: the page said how it ended, and only the quiet poll runs.
    // DONE: nothing runs.
    var state = 'WAITING';
    if (!mount.alive()) return;
    // Launching cancels the previous session (mcp-editor-lifecycle.js).
    mount.setSession({ cancel: cancel });

    var textEl = document.createElement('span');
    textEl.setAttribute('role', 'status');
    var blockEl = App.ui.consentLink.build(args.consentUrl, {
      surface: 'mcp',
      sourceName: (document.getElementById('mf-name') || {}).value || ''
    });
    statusEl.replaceChildren(textEl, blockEl);
    if (args.takeFocus) App.ui.consentLink.focusTarget(blockEl).focus();
    // The live region is in the page empty; its first text goes in on the next tick, so
    // assistive tech sees a change rather than a new node.
    var textTimer = setTimeout(function () { textEl.textContent = WAITING_TEXT; }, 0);

    var popup = openPopup(args.consentUrl);
    var startedAt = Date.now();
    var closedAt = null; // since when the popup is closed and this page has the focus
    var approved = false; // the callback page reported a success: the token is on its way
    var refusedBefore = false; // the previous poll already said cancelled
    var pollTimer = null;

    function stop() {
      clearInterval(pollTimer);
      clearTimeout(textTimer);
      window.removeEventListener('message', onMessage);
    }

    // Idempotent. It does not close the popup: a sign-in the user is finishing there still
    // lands on the server.
    function cancel() {
      state = 'DONE';
      stop();
    }

    function closePopup() {
      if (popup && !popup.closed) popup.close();
    }

    // The sign-in ended without a token. watch: one may still come.
    function end(show, watch) {
      stop();
      state = watch ? 'LATE' : 'DONE';
      var hadFocus = statusEl.contains(document.activeElement);
      blockEl.remove();
      show();
      args.settle(hadFocus);
      if (watch) poll(LATE_POLL_MS);
    }

    function showCancelled() { textEl.textContent = CANCELLED_TEXT; }

    function onMessage(evt) {
      var d = evt.data;
      if (evt.origin !== window.location.origin || !d || d.type !== 'mcp-oauth-result') return;
      if (d.status === 'success') {
        approved = true;
      } else if (d.status === 'failed' && d.error === 'access_denied') {
        closePopup();
        end(function () {
          showCancelled();
          // Some services also answer access_denied for a refusal of their own, and say why.
          var why = clip(d.description);
          if (why) statusEl.appendChild(window.App.buildMcpDetails(why));
        });
      } else if (d.status === 'failed') {
        closePopup();
        end(function () {
          args.showError(FAILED_TEXT, clip([d.error, d.description].filter(Boolean).join(': ')));
        });
      } else if (d.status === 'expired') {
        closePopup();
        end(function () { args.showError(LATE_TEXT, ''); });
      }
    }

    function noToken(refused) {
      var now = Date.now();
      // The second poll in a row: a callback page that can send its message, which also says
      // why, has done so by then.
      if (refused && refusedBefore) {
        closePopup();
        if (state === 'LATE') cancel(); // no token can come any more
        else end(showCancelled);
        return;
      }
      refusedBefore = refused;
      if (state === 'LATE') {
        if (now - startedAt >= LATE_MS) cancel();
      } else if (closedAt !== null && now - closedAt >= CLOSED_MS) {
        end(showCancelled, true);
      } else if (now - startedAt >= WAIT_MS) {
        end(function () { args.showError(LATE_TEXT, ''); }, true);
      }
    }

    function poll(everyMs) {
      pollTimer = setInterval(function () {
        var gone = popup && popup.closed && !approved && document.hasFocus();
        closedAt = gone ? closedAt || Date.now() : null;
        fetch('/api/mcp-sources/' + encodeURIComponent(args.sourceId))
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (src) {
            if (state === 'DONE') return;
            if (!src || src.has_access_token !== true) {
              noToken(!!(src && args.signInId && src.cancelled_sign_in_id === args.signInId));
              return;
            }
            var late = state === 'LATE';
            cancel();
            closePopup();
            args.rerun(late);
          })
          .catch(function () { /* transient fetch error; the next tick retries */ });
      }, everyMs);
    }

    window.addEventListener('message', onMessage);
    poll(POLL_MS);
  }

  window.App.studio.mcpEditor.oauthConsent = {
    launchConsentPopup: launchConsentPopup
  };
})();
