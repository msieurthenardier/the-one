// App.chat.viewing -- tells the server when this chat instance is showing a chat (Mission 38
// F1 DD4, DD4a, DD6). The server marks a chat read when its socket is viewing and the chat is
// the one the socket shows; this controller sends `{"action":"viewing","on":bool}` on its
// instance's socket whenever the computed value changes.
//
// `viewing` is true only while ALL hold:
//   * the instance's state is `joined` (never `joining`: the server's "shows" for the socket
//     moves to the new chat only after it sends `session_joined`, so an `on` sent while
//     joining would mark the PREVIOUS chat read, a stuck read);
//   * the document is visible (`visibilityState`; focus is not required);
//   * chats profile: the route's destination is Chats AND the pane is on screen (wide, or
//     below 768px with the detail pane showing); drawer profile: the drawer is open.
//
// THE RULE (safety-critical, DD4): a mark cannot be undone, an early `off` is always safe.
//   * Leaving is sent AT ONCE: a true -> false edge is sent synchronously inside the handler
//     that detects it (notably the session state's `joining` transition, which runs before
//     the `join` frame is sent), so `off` precedes `join` on the wire and the server never
//     marks a chat that is not displayed (X -> Y -> Z reads only Z).
//   * Entering WAITS: a false -> true edge is coalesced into one microtask, so a transient
//     `true` while a commit settles (the pane intent is set provisionally, then again) is
//     never sent.
//
// A value is sent only when it differs from the last one sent; "last sent" is not updated
// while the socket is closed. socket.js calls `onSocketOpen()` at the top of `onopen`: the
// server forgot the old socket's state, so "last sent" resets and a true value is re-sent (a
// fresh socket shows nothing yet, so this marks nothing; the post-join mark covers it).
//
// API: var v = App.chat.viewing.create(ctx);   // ctx: profile, chatState, socket, renderChatsList
//   v.isViewing()      the cosmetic layer reads it (the joined chat shows no dot while viewed)
//   v.onSocketOpen()   reset "last sent" and re-send `on: true` when viewing
//   v.destroy()        release every listener
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.chat = window.App.chat || {};

  var NARROW_QUERY = '(max-width: 767.98px)';

  function create(ctx) {
    var drawer = ctx.profile === 'drawer';
    var current = false; // what this instance counts as viewing now
    var lastSent = false; // what the server was last told (reset on every socket open)
    var queued = false; // a false -> true edge waiting for its microtask
    var destroyed = false;
    var unsubs = [];

    function compute() {
      if (ctx.chatState.state().name !== 'joined') return false;
      if (document.visibilityState !== 'visible') return false;
      if (drawer) {
        var d = window.App.gleepglorpDrawer;
        return !!(d && typeof d.isOpen === 'function' && d.isOpen());
      }
      var route = window.App.router && window.App.router.current && window.App.router.current();
      if (!route || route.destination !== 'chats') return false;
      var vp = window.App.shellPane ? window.App.shellPane.visiblePane() : null;
      return vp === null || vp === document.getElementById('main-content');
    }

    function send(on) {
      var sock = ctx.socket;
      if (!sock || !sock.socketOpen()) return;
      sock.ws().send(JSON.stringify({ action: 'viewing', on: on }));
      lastSent = on;
    }

    function flush() {
      if (current !== lastSent) send(current);
    }

    function changed() {
      flush();
      if (typeof ctx.renderChatsList === 'function') ctx.renderChatsList();
    }

    function evaluate() {
      if (destroyed) return;
      if (!compute()) {
        // Leaving (or staying out): sent synchronously, never coalesced.
        if (current) {
          current = false;
          changed();
        }
        return;
      }
      if (current || queued) return;
      queued = true;
      Promise.resolve().then(function () {
        queued = false;
        if (destroyed || current || !compute()) return;
        current = true;
        changed();
      });
    }

    function onSocketOpen() {
      lastSent = false;
      if (current) send(true);
    }

    function listen(subscribe, fn) {
      if (typeof subscribe !== 'function') return;
      var un = subscribe(fn);
      if (typeof un === 'function') unsubs.push(un);
    }

    listen(ctx.chatState.onEnter, evaluate);
    var vis = function () { evaluate(); };
    document.addEventListener('visibilitychange', vis);
    unsubs.push(function () { document.removeEventListener('visibilitychange', vis); });
    if (drawer) {
      var dr = window.App.gleepglorpDrawer;
      if (dr) listen(dr.onOpenChange, evaluate);
    } else {
      var rt = window.App.router;
      if (rt) {
        listen(rt.onRouteChange, evaluate);
        listen(rt.onPaneIntentChange, evaluate);
      }
      // Own media listener: the shell's emits no event (crossing 768px re-evaluates).
      var mql = typeof window.matchMedia === 'function' ? window.matchMedia(NARROW_QUERY) : null;
      if (mql && typeof mql.addEventListener === 'function') {
        mql.addEventListener('change', vis);
        unsubs.push(function () { mql.removeEventListener('change', vis); });
      }
    }

    evaluate(); // the Chats instance is created lazily, after the first commit

    return {
      isViewing: function () { return current; },
      onSocketOpen: onSocketOpen,
      destroy: function () {
        destroyed = true;
        for (var i = 0; i < unsubs.length; i++) {
          try { unsubs[i](); } catch (e) { /* already released */ }
        }
        unsubs = [];
      }
    };
  }

  window.App.chat.viewing = { create: create };
})();
