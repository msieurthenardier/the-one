// App.studio.providerDelete -- the provider editor's Delete flow (M36 F1 HAT).
//
//   var del = App.studio.providerDelete.create({ provider, danger, callbacks });
//   // danger: the App.ui.dangerZone handle; callbacks: { onDeleteSuccess }
//   // dangerZone action: { beforeArm: del.beforeArm, onConfirm: del.doDelete }
//   // del.refresh() re-reads the users.
//
// The editor opens with the plain, enabled Delete button; nothing is read until it is
// clicked. The click reads who uses the provider. If it is in use (agents or
// GleepGlorp), the Danger zone shows ONE neutral box instead of arming: who uses it
// (links), what deleting does, the "Delete anyway and clear their model" checkbox
// (which takes focus), then the Delete button itself (moved into the box), disabled
// until the box is ticked. Once ticked, the app's two-step confirm applies and the
// commit sends ?force=true. A provider used by nobody gets the plain two-step confirm,
// as does a failed read. A read that returns after the editor was left does nothing.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  function userLink(n) {
    return App.ui.util.el('a', {
      href: n === 'GleepGlorp'
        ? App.router.href({ destination: 'settings', section: 'gleepglorp' })
        : App.router.href({ destination: 'agents', id: n }),
      'data-testid': 'delete-user-link', text: n
    });
  }

  // "This provider is used by {a}." / "... by GleepGlorp and 2 agents: a, b."
  function explanation(names) {
    var util = App.ui.util;
    var kids = [document.createTextNode('This provider is used by ')];
    var agents = names.filter(function (n) { return n !== 'GleepGlorp'; });
    var hasGg = agents.length !== names.length;
    if (hasGg) kids.push(userLink('GleepGlorp'));
    if (hasGg && agents.length) kids.push(document.createTextNode(' and '));
    if (agents.length === 1 && !hasGg) {
      kids.push(userLink(agents[0]));
    } else if (agents.length) {
      kids.push(document.createTextNode(agents.length + (agents.length === 1 ? ' agent: ' : ' agents: ')));
      agents.forEach(function (n, i) {
        if (i > 0) kids.push(document.createTextNode(', '));
        kids.push(userLink(n));
      });
    }
    kids.push(document.createTextNode('. '));
    var one = names.length === 1;
    return util.el('p', { className: 'provider-delete-text', 'data-testid': 'delete-blocked-message' }, kids.concat([
      document.createTextNode('If you delete it, ' + (one ? 'it' : 'they') +
        ' will need a new model before ' + (one ? 'it' : 'they') + ' can answer.')
    ]));
  }

  function create(opts) {
    var provider = opts.provider;
    var danger = opts.danger;
    var callbacks = opts.callbacks || {};
    var forceDelete = false;
    var box = null;
    var forceBox = null;
    var gen = 0;
    var reading = false;

    function clearBox() {
      if (!box) return;
      // Put the button back as the zone's own child before dropping the box.
      danger.el.appendChild(danger.button);
      danger.button.removeAttribute('aria-describedby');
      box.remove();
      box = null;
      forceBox = null;
      forceDelete = false;
      danger.setDisabled(false);
    }

    function show(users) {
      clearBox();
      if (!users.length) return;
      var text = explanation(users);
      text.id = App.ui.util.uid('provider-delete-text');
      forceBox = App.ui.checkbox({
        label: 'Delete anyway and clear their model', testid: 'delete-force-checkbox',
        describedBy: text.id,
        onChange: function (checked) {
          // Unticking while Delete is armed takes the arm back (it needs the tick).
          if (!checked) App.ui.confirm.disarm(danger.button);
          danger.setDisabled(!checked);
        }
      });
      box = App.ui.util.el('div', { className: 'provider-delete-box' }, [
        text, forceBox.el, danger.button
      ]);
      // The disabled Delete says why: the explanation names it (and the tick it needs).
      danger.button.setAttribute('aria-describedby', text.id);
      danger.el.appendChild(box);
      danger.setDisabled(true);
    }

    function readUsers() {
      return fetch('/api/providers/' + encodeURIComponent(provider.id) + '/agents')
        .then(function (r) { return r.json(); })
        .then(function (data) { return (data && data.agents) || []; });
    }

    // Resolves true when this read drew the zone (a later click or read supersedes it).
    function refresh() {
      var mine = ++gen;
      return readUsers()
        .then(function (users) {
          if (mine !== gen) return false;
          show(users);
          return true;
        })
        .catch(function () { return false; }); // fail open: the server still refuses with a 409
    }

    function beforeArm(proceed) {
      // A click supersedes a re-read still pending after a failed delete, so that read
      // cannot redraw the zone under a button the click has armed.
      gen += 1;
      // With the box showing, the button is enabled only once it is ticked.
      if (forceBox) {
        forceDelete = true;
        proceed();
        return;
      }
      if (reading) return; // one read per click; further clicks wait for it
      reading = true;
      var button = danger.button;
      function settle(users) {
        reading = false;
        // Leaving the editor voids the click: switching destination hides it (it stays
        // mounted), and any return mounts a new one, detaching this button.
        if (!button.getClientRects().length) return;
        if (!users.length) {
          proceed();
          return;
        }
        // Drawing the box moves and disables the focused button: hand focus to the
        // checkbox, unless it has gone elsewhere. Not every engine focuses a clicked
        // button (WebKit may focus a focusable ancestor), so an element holding the
        // button counts as not moved.
        var active = document.activeElement;
        var takeFocus = !active || active === document.body || active.contains(button);
        show(users);
        if (takeFocus) forceBox.control.focus();
      }
      // A failed read fails open to the plain confirm; the server still refuses with a 409.
      readUsers().then(settle, function () { settle([]); });
    }

    function doDelete(revertFn) {
      var url = '/api/providers/' + encodeURIComponent(provider.id) +
        (forceDelete ? '?force=true' : '');
      fetch(url, { method: 'DELETE' })
        .then(function (r) {
          if (!r.ok) {
            return r.json().then(function (e) { throw new Error(e.detail || 'Delete failed'); });
          }
          return r.json();
        })
        .then(function (body) {
          App.store.invalidate('providers');
          App.store.invalidate('agents');
          App.store.invalidate('sessions');
          var cleared = (body && body.cleared) || [];
          App.ui.flash(cleared.length
            ? 'Provider deleted. Cleared the model for ' + cleared.join(', ') + '.'
            : 'Provider deleted');
          if (callbacks.onDeleteSuccess) callbacks.onDeleteSuccess();
        })
        .catch(function (err) {
          var hadFocus = !!(box && box.contains(document.activeElement));
          revertFn();
          if (forceBox) { forceDelete = false; forceBox.setChecked(false); danger.setDisabled(true); }
          App.ui.flash(err.message, { error: true });
          // refresh() rebuilds the box; focus that was inside it goes to the new checkbox.
          refresh().then(function (drawn) {
            if (drawn && hadFocus && forceBox) forceBox.control.focus();
          });
        });
    }

    return { beforeArm: beforeArm, doDelete: doDelete, refresh: refresh };
  }

  window.App.studio.providerDelete = { create: create };
})();
