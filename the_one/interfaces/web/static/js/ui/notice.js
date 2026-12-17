(function () {
  'use strict';
  window.App = window.App || {};
  App.ui = App.ui || {};

  var TONE_CLASS = { muted: 'ui-notice--muted', danger: 'ui-notice--danger' };

  // App.ui.notice(opts) -> {el, set(body), destroy()}  (M31 F6 L04, DD4)
  //
  // A line of text in the transcript: a quiet note or a danger note. It is NOT a
  // live region (no role, no aria-live): the message log that holds it announces it.
  //
  // opts:
  //   tone     'muted' (default) or 'danger'; anything else throws
  //   body     a Node or text (set with textContent, never as HTML); none is allowed
  //   testid   placed on the root (supplied by the caller)
  //   framed   true draws the hairline row (sortie 30): an aria-hidden info icon span
  //            (`ui-notice-icon`), the body span (`ui-notice-body`) and, with `action`,
  //            an action span (`ui-notice-action`), with no text nodes between them
  //   action   a Node (a button) placed at the right of a framed notice; ignored unframed
  // set(body) replaces the contents (the body span when framed) with a Node or text; set() or
  // set(null) empties it.
  App.ui.notice = function (opts) {
    opts = opts || {};
    var tone = opts.tone || 'muted';
    if (!TONE_CLASS[tone]) throw new Error('App.ui.notice: unknown tone "' + tone + '"');
    var framed = opts.framed === true;
    var cls = 'ui-notice ' + TONE_CLASS[tone] + (framed ? ' ui-notice--framed' : '');
    var root = App.ui.util.el('div', { className: cls });
    if (opts.testid) root.setAttribute('data-testid', opts.testid);

    var target = root;
    if (framed) {
      var icon = App.ui.util.el('span', { className: 'ui-notice-icon' });
      icon.setAttribute('aria-hidden', 'true');
      icon.appendChild(App.ui.icon('info', { size: 'sm' }));
      target = App.ui.util.el('span', { className: 'ui-notice-body' });
      root.appendChild(icon);
      root.appendChild(target);
      if (opts.action && opts.action.nodeType) {
        var act = App.ui.util.el('span', { className: 'ui-notice-action' });
        act.appendChild(opts.action);
        root.appendChild(act);
      }
    }

    function fill(body) {
      target.textContent = '';
      if (body === undefined || body === null) return;
      if (body.nodeType) target.appendChild(body);
      else target.appendChild(document.createTextNode(String(body)));
    }
    fill(opts.body);

    return {
      el: root,
      set: function (body) { fill(body); },
      destroy: function () {}
    };
  };
})();
