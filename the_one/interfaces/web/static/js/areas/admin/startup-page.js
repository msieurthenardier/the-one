(function () {
  'use strict';
  window.App = window.App || {};
  window.App.admin = window.App.admin || {};

  // Settings > General > Startup (sortie 27, flight DD8). One switch, "Start GleepGlorp when
  // I sign in", read from GET /api/window/autostart when the page opens and saved on choice
  // through PUT /api/window/autostart {enabled}. Built with DOM APIs only; server text is
  // placed with textContent.
  //
  // States: pending (the switch is disabled until the GET answers), supported (the switch,
  // the help line for the platform and the foot line), unsupported (the sentence for the
  // reason, no switch) and failed (the GET did not answer; no switch). A failed save puts the
  // switch back and shows an error with the server's detail under a collapsed "Technical
  // details". Every load and every save takes a token from `gen` (one module-level latest()
  // shared across mounts): only the latest answer is applied, and an answer for a page that
  // has left the document paints nothing.

  var gen = window.App.ui.util.latest();

  var ENDPOINT = '/api/window/autostart';
  var INTRO = 'Choose whether GleepGlorp starts on its own when you sign in to this computer.';
  var LABEL = 'Start GleepGlorp when I sign in';
  var UNAVAILABLE = 'Start at sign-in settings are unavailable.';

  var HELP_TRAY = 'It starts in the background, in the system tray, so routines run and chats ' +
    'are ready. Open it from the tray icon.';
  var HELP_MAC = 'It starts in the background with its icon in the Dock, so routines run and ' +
    'chats are ready.';
  var HELP_NO_TRAY = 'It opens its window when you sign in, because this desktop has no ' +
    'system tray.';
  var FOOT_WINDOWS = 'Saves as soon as you choose. You can also turn it off in Windows ' +
    'Settings, Apps, Startup.';
  var FOOT = 'Saves as soon as you choose.';

  function el(tag, attrs, children) {
    return window.App.ui.util.el(tag, attrs, children);
  }

  function helpText(state) {
    if (state.platform === 'macos') return HELP_MAC;
    if (state.platform === 'linux' && state.tray === false) return HELP_NO_TRAY;
    return HELP_TRAY;
  }

  function footText(state) {
    return state.platform === 'windows' ? FOOT_WINDOWS : FOOT;
  }

  function unsupportedText(state) {
    if (state.reason === 'source') {
      return 'Start at sign-in is available in the installed app, not when GleepGlorp runs ' +
        'from source.';
    }
    if (state.reason === 'not_installed') {
      return state.platform === 'macos' ?
        'Move GleepGlorp to Applications to start it at sign-in.' :
        'Start at sign-in needs GleepGlorp installed from its .deb package or AppImage.';
    }
    if (state.reason === 'no_desktop') {
      return 'Start at sign-in is set in the GleepGlorp desktop app.';
    }
    return UNAVAILABLE;
  }

  function renderStartupPage(container) {
    var App = window.App;
    var state = null;
    var toggle = null;
    var help = null;
    var foot = null;

    // The failure is announced (WCAG 4.1.3): a role=alert region that exists from the start
    // and is empty until a save fails.
    var errorRegion = el('div', {});
    errorRegion.setAttribute('role', 'alert');
    errorRegion.setAttribute('data-testid', 'startup-error');

    var body = el('div', { className: 'startup-page' });
    body.setAttribute('data-testid', 'startup-page');
    body.setAttribute('aria-busy', 'true');

    App.admin.renderPage(container, 'Startup', 'admin-startup-heading', [errorRegion, body], {
      intro: INTRO
    });

    function clearError() {
      errorRegion.textContent = '';
    }

    function showError(wanted, detail) {
      clearError();
      var sentence = 'Couldn’t turn ' + (wanted ? 'on' : 'off') + ' start at sign-in. ' +
        'The switch is back to ' + (wanted ? 'off' : 'on') + '.';
      var status = App.ui.status({ state: 'danger', text: sentence, live: 'off' });
      errorRegion.appendChild(status.el);
      if (detail) {
        var disclosure = App.ui.disclosure({
          variant: 'plain',
          summary: 'Technical details',
          testid: 'startup-error-details'
        });
        disclosure.body.appendChild(el('p', {
          className: 'admin-system-text', text: String(detail)
        }));
        errorRegion.appendChild(disclosure.el);
      }
    }

    function unavailable(copy) {
      toggle = help = foot = null;
      body.textContent = '';
      body.appendChild(el('p', {
        className: 'admin-system-text', text: copy, 'data-testid': 'startup-unavailable'
      }));
    }

    // Pending: the switch is there, off and disabled, until the GET answers.
    function buildPending() {
      toggle = App.ui.toggle({ label: LABEL, testid: 'startup-toggle', disabled: true,
        onChange: onChange });
      body.appendChild(toggle.el);
    }

    function paintSupported() {
      if (!toggle || !toggle.el.isConnected) {
        body.textContent = '';
        toggle = App.ui.toggle({ label: LABEL, testid: 'startup-toggle', onChange: onChange });
        body.appendChild(toggle.el);
      }
      if (!help || !help.isConnected) {
        help = el('p', { className: 'admin-system-text', 'data-testid': 'startup-help' });
        foot = el('p', { className: 'admin-system-text', 'data-testid': 'startup-foot' });
        help.id = App.ui.util.uid('startup-help');
        foot.id = App.ui.util.uid('startup-foot');
        body.appendChild(help);
        body.appendChild(foot);
      }
      // The help and foot lines describe the switch (WCAG 1.3.1, 3.3.2).
      toggle.control.setAttribute('aria-describedby', help.id + ' ' + foot.id);
      toggle.setChecked(!!state.enabled);
      toggle.setDisabled(false);
      help.textContent = helpText(state);
      foot.textContent = footText(state);
    }

    function paint() {
      body.removeAttribute('aria-busy');
      if (state.supported) paintSupported();
      else unavailable(unsupportedText(state));
    }

    function onChange(checked) {
      var previous = !!state.enabled;
      var token = gen.next();
      // Disabling the focused switch would drop focus to the body: put it back after the
      // answer repaints (WCAG 2.4.3), on the success and the failure path.
      var hadFocus = document.activeElement === toggle.control;
      toggle.setDisabled(true);
      clearError();
      App.api.fetchJson(ENDPOINT, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: checked })
      }).then(function (r) {
        if (!gen.isCurrent(token) || !body.isConnected) return;
        state = r;
        paint();
        if (hadFocus && toggle) toggle.control.focus();
      }, function (err) {
        if (!gen.isCurrent(token) || !body.isConnected) return;
        state.enabled = previous;
        paint();
        if (hadFocus && toggle) toggle.control.focus();
        showError(checked, err && err.message);
      });
    }

    buildPending();
    var token = gen.next();
    App.api.fetchJson(ENDPOINT).then(function (d) {
      if (!gen.isCurrent(token) || !body.isConnected) return;
      state = d;
      paint();
    }, function () {
      if (!gen.isCurrent(token) || !body.isConnected) return;
      body.removeAttribute('aria-busy');
      unavailable(UNAVAILABLE);
    });

    return { destroy: function () { gen.next(); } };
  }

  window.App.admin.renderStartupPage = renderStartupPage;
})();
