// App.studio.mcpEditor.lifecycle — the MCP source editor's per-mount lifecycle
// (M31 F5 L03, DD4).
//
// createMount() returns the mount context one renderMcpSourceEditor call owns:
//   alive()        false once the mount was destroyed
//   ifAlive(fn)    fn wrapped so a continuation that lands after destroy is a no-op
//   destroy()      idempotent; marks the mount dead and cancels its consent session.
//                  It does NOT call App.focusAfter.cancel() (global: it would wipe
//                  the create -> edit restore the glue flushes); it aborts no request
//   setSession(s)  one consent session per mount: cancels the previous one and stores the
//                  new one
//   cancelSession() cancels the session, if there is one (a new check, a sign-out)
//   onDestroy(fn)  registers a disposer run once by destroy (the field modules' destroy)
//   handles        the per-mount object the controller keeps its module handles on
// A session is {cancel()}: idempotent, never closes the popup, and also stops a session that
// ended on the page but still looks for a late token.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};
  window.App.studio.mcpEditor = window.App.studio.mcpEditor || {};

  function createMount() {
    var dead = false;
    var session = null;
    var disposers = [];
    var mount = { handles: {} };

    mount.alive = function () { return !dead; };
    mount.ifAlive = function (fn) {
      return function () {
        if (dead) return undefined;
        return fn.apply(this, arguments);
      };
    };
    mount.cancelSession = function () { if (session) session.cancel(); };
    mount.setSession = function (s) {
      mount.cancelSession();
      session = s;
    };
    mount.onDestroy = function (fn) { disposers.push(fn); };
    mount.destroy = function () {
      if (dead) return;
      dead = true;
      mount.cancelSession();
      var list = disposers;
      disposers = [];
      for (var i = 0; i < list.length; i++) list[i]();
    };
    return mount;
  }

  window.App.studio.mcpEditor.lifecycle = { createMount: createMount };
})();
