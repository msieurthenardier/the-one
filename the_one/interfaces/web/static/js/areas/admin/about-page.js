(function () {
  'use strict';
  window.App = window.App || {};
  window.App.admin = window.App.admin || {};

  // Settings > General > About (sortie 26). Which build of the app is running and where it
  // keeps its data, read once from GET /api/about when the page opens, with Copy details
  // (the facts as `Label: value` lines, never the links) in the page header. Built with DOM
  // APIs only; server text is placed with textContent.
  //
  // States: pending (every value "…", Copy disabled), loaded, and failed (the version from
  // App.config.version, the other sections and Copy hidden, an inline danger status). Every
  // load takes a token from `gen`; a response for a page that has left the document, or an
  // older one, is dropped. The start time re-renders on a time-zone change through
  // App.time.onChange with an owner element inside the page.

  var gen = window.App.ui.util.latest();

  var INTRO = 'Which version of GleepGlorp AI is running, and where it keeps its data.';
  var PENDING = '…';

  function el(tag, attrs, children) {
    return window.App.ui.util.el(tag, attrs, children);
  }

  // A link (target _blank, noopener noreferrer) with a visually hidden "(opens in your
  // browser)" suffix; an unsafe URL renders as inert text.
  function linkNode(url, text, testid) {
    var App = window.App;
    var safe = App.safeUrl(url);
    if (!safe) return document.createTextNode(text);
    var a = el('a', { text: text });
    a.setAttribute('href', safe);
    a.setAttribute('target', '_blank');
    a.setAttribute('rel', 'noopener noreferrer');
    a.setAttribute('data-testid', testid);
    a.appendChild(el('span', { className: 'visually-hidden', text: ' (opens in your browser)' }));
    return a;
  }

  function zoneName() {
    var App = window.App;
    // null means the browser's own zone: the time is shown without a zone name.
    return App.time.zone() || '';
  }

  function startedText(iso) {
    var App = window.App;
    var when = App.time.formatDateTime(iso);
    var zone = zoneName();
    return zone ? when + ' (' + zone + ')' : when;
  }

  function renderAboutPage(container) {
    var App = window.App;
    var data = null;
    var failed = false;

    var copy = App.ui.copyButton({
      label: 'Copy details',
      testid: 'about-copy',
      text: function () { return copyLines().join('\n'); }
    });
    copy.button.disabled = true;

    // The sections, in page order. A row is {label, id, mono, link}; a link row's value is
    // built by `link(data)` and is left out of the copied text.
    function release(d, testid) {
      return linkNode(d.links.release_notes.url, d.links.release_notes.name, testid);
    }
    function repo(d, testid) {
      return linkNode(d.links.repository, d.links.repository.replace(/^https?:\/\//, ''), testid);
    }
    function license(d, testid) {
      return linkNode(d.links.license.url, d.links.license.name, testid);
    }
    var SECTIONS = [
      { title: 'Version', testid: 'about-section-version', rows: [
        { label: 'Version', valueTestid: 'about-version', mono: true,
          text: function (d) { return d.version; } },
        { label: 'Build', valueTestid: 'about-build',
          text: function (d) { return d.build === 'packaged' ? 'Packaged' : 'From source'; } },
        { label: 'Release notes', link: release, testid: 'about-link-release-notes' }
      ] },
      { title: 'Runtime', testid: 'about-section-runtime', rows: [
        { label: 'Started', valueTestid: 'about-started',
          text: function (d) { return startedText(d.started_at); } },
        { label: 'Address', valueTestid: 'about-address', mono: true,
          text: function (d) {
            var host = d.host.indexOf(':') !== -1 && d.host.charAt(0) !== '[' ?
              '[' + d.host + ']' : d.host;
            return host + ':' + d.port;
          } },
        { label: 'Dev mode', valueTestid: 'about-dev-mode',
          text: function (d) { return d.dev_mode ? 'On' : 'Off'; } },
        { label: 'Python', valueTestid: 'about-python', mono: true,
          text: function (d) { return d.python; } },
        { label: 'Operating system', valueTestid: 'about-os', text: function (d) { return d.os; } },
        { label: 'SQLite', valueTestid: 'about-sqlite', mono: true,
          text: function (d) { return d.sqlite; } }
      ] },
      { title: 'Data', testid: 'about-section-data', rows: [
        { label: 'Data folder', valueTestid: 'about-data-dir', mono: true,
          text: function (d) { return d.data_dir; } },
        { label: 'Database schema', valueTestid: 'about-schema-version', mono: true,
          text: function (d) {
            return d.schema_version === null || d.schema_version === undefined ?
              'Unavailable' : String(d.schema_version);
          } }
      ] },
      { title: 'Project', testid: 'about-section-project', rows: [
        { label: 'Repository', link: repo, testid: 'about-link-repository' },
        { label: 'License', link: license, testid: 'about-link-license' }
      ] }
    ];

    function rowValue(row) {
      if (!data) return PENDING;
      return row.link ? row.link(data, row.testid) : row.text(data);
    }

    function copyLines() {
      var lines = [];
      if (!data) return lines;
      SECTIONS.forEach(function (s) {
        s.rows.forEach(function (row) {
          if (!row.link) lines.push(row.label + ': ' + row.text(data));
        });
      });
      return lines;
    }

    var built = SECTIONS.map(function (s) {
      var facts = App.ui.facts({ rows: [] });
      var section = App.ui.section({
        title: s.title, titleTag: 'h2', children: [facts.el]
      });
      section.el.setAttribute('data-testid', s.testid);
      return { spec: s, facts: facts, section: section };
    });

    function rowFor(row) {
      var out = { label: row.label, value: rowValue(row), mono: !!row.mono };
      if (row.valueTestid) out.valueTestid = row.valueTestid;
      return out;
    }

    function paint() {
      built.forEach(function (b, i) {
        if (failed) {
          b.section.el.hidden = i !== 0;
          if (i === 0) {
            b.facts.set([{ label: 'Version', value: App.config && App.config.version || 'unknown',
              mono: true, valueTestid: 'about-version' }]);
          }
          return;
        }
        b.section.el.hidden = false;
        b.facts.set(b.spec.rows.map(rowFor));
      });
      copy.el.hidden = failed;
      copy.button.disabled = !data;
      if (failed && !errorStatus.el.isConnected) alertRegion.appendChild(errorStatus.el);
    }

    // The failure is announced (WCAG 4.1.3): a role=alert region that exists from the start
    // and is empty until the request fails, when the status is put into it.
    var errorStatus = App.ui.status({ state: 'danger', text: 'The app details are unavailable.',
      live: 'off' });
    errorStatus.el.setAttribute('data-testid', 'about-error');
    var alertRegion = el('div', {});
    alertRegion.setAttribute('role', 'alert');

    var children = [];
    built.forEach(function (b) { children.push(b.section.el); });

    var page = el('div', { className: 'about-page' }, children);
    page.setAttribute('data-testid', 'about-page');
    // Loading is exposed (WCAG 4.1.3) until the request settles.
    page.setAttribute('aria-busy', 'true');

    App.admin.renderPage(container, 'About', 'admin-about-heading', [alertRegion, page], {
      intro: INTRO,
      actions: copy.el
    });

    paint();
    // Only the start time changes with the zone, so only its value is rewritten (a focused
    // link elsewhere on the page keeps focus). Owned by an element in the page: the
    // listener drops when the page leaves.
    App.time.onChange(function () {
      var started = page.querySelector('[data-testid="about-started"]');
      if (data && !failed && started) started.textContent = startedText(data.started_at);
    }, page);

    var token = gen.next();
    App.api.fetchJson('/api/about').then(function (d) {
      if (!gen.isCurrent(token) || !page.isConnected) return;
      data = d;
      failed = false;
      page.removeAttribute('aria-busy');
      paint();
    }).catch(function () {
      if (!gen.isCurrent(token) || !page.isConnected) return;
      data = null;
      failed = true;
      page.removeAttribute('aria-busy');
      paint();
    });
  }

  window.App.admin.renderAboutPage = renderAboutPage;
})();
