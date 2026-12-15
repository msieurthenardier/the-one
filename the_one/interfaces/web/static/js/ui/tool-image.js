(function () {
  'use strict';
  window.App = window.App || {};
  App.ui = App.ui || {};

  // App.ui.toolImage(opts) -> {el} (sortie 29 L3, flight DD11; docs/image-format.md): the compact
  // preview card for an image a tool returned, drawn from an `image` fenced block in an
  // assistant reply. Options:
  //   sessionId  the chat the image belongs to (the route is scoped by it)
  //   imageId    the stored image id (`img_` + 16 hex)
  //   testid     the testid prefix {t} (chat uses 'chat-image'); {t}-view, {t}-missing derive
  //   onLayout   called after the image loads and after it fails (the card's box changed), so a
  //              transcript pinned to the bottom stays pinned when an image arrives late
  // The card is a `figure` 320px wide (never wider than its container): the image above a
  // caption row ("Image from a tool", then "· W × H" once loaded; it wraps rather than clips) and
  // a View button, aria-disabled (still focusable, click ignored) until the image has loaded.
  // The <img> has alt="" (the caption names it). The <img> is lazy (`loading="lazy"`, `decoding="async"`, both
  // set before src) and its box is reserved at 16:10 until it loads, then takes the image's own
  // ratio (height capped), so nothing is fetched before the card nears the viewport and the
  // layout does not jump. When the image cannot load (a wrong id, a deleted chat, a decode
  // error: the browser does not say which) the card becomes the not-available note, with the id
  // and no View button. View opens a fresh App.ui.imageViewer (zoom and pan) per click.
  // Every string is set with textContent; no HTML sinks.
  //
  // App.ui.toolImage.url(sessionId, imageId) -> the stored-image route.
  // App.ui.toolImage.missing({imageId, testid}) -> the not-available note element (shared with
  //   the viewer): role="note", the image-off icon, "Image not available" and the id.

  var CAPTION = 'Image from a tool';
  var MISSING_TEXT = 'Image not available';

  function url(sessionId, imageId) {
    return '/api/chat/sessions/' + encodeURIComponent(sessionId) + '/images/' +
      encodeURIComponent(imageId);
  }

  function missing(opts) {
    var util = App.ui.util;
    var note = util.el('div', { className: 'ui-tool-image-missing', role: 'note' }, [
      util.icon('image-off'),
      util.el('div', { className: 'ui-tool-image-missing-text' }, [
        util.el('span', { text: MISSING_TEXT }),
        util.el('span', { className: 'ui-tool-image-missing-id', text: String(opts.imageId) })
      ])
    ]);
    if (opts.testid) note.setAttribute('data-testid', opts.testid);
    return note;
  }

  App.ui.toolImage = function (opts) {
    opts = opts || {};
    var util = App.ui.util;
    var t = opts.testid || null;
    var sessionId = String(opts.sessionId == null ? '' : opts.sessionId);
    var imageId = String(opts.imageId == null ? '' : opts.imageId);
    var natural = null;
    var viewer = null;

    var img = util.el('img', { className: 'ui-tool-image-img' });
    img.setAttribute('alt', ''); // the figcaption names the image; the viewer's <img> keeps its alt
    img.setAttribute('loading', 'lazy');
    img.setAttribute('decoding', 'async');
    img.draggable = false;
    var frame = util.el('div', { className: 'ui-tool-image-frame' }, [img]);
    var sizeEl = util.el('span', { className: 'ui-tool-image-size' });
    var label = util.el('span', { className: 'ui-tool-image-label' }, [
      document.createTextNode(CAPTION), sizeEl
    ]);
    var viewBtn = App.ui.button({
      variant: 'secondary', icon: 'maximize', label: 'View', ariaLabel: 'View image',
      className: 'ui-tool-image-view',
      testid: opts.testid ? opts.testid + '-view' : null,
      onClick: function () {
        if (!natural || viewBtn.getAttribute('aria-disabled') === 'true') return;
        viewer = App.ui.imageViewer({
          sessionId: sessionId, imageId: imageId, width: natural.w, height: natural.h
        });
        viewer.open(viewBtn);
      }
    });
    // Not natively disabled before the load: aria-disabled keeps it in the tab order (4.1.2).
    viewBtn.setAttribute('aria-disabled', 'true');
    var caption = util.el('figcaption', { className: 'ui-tool-image-caption' }, [label, viewBtn]);
    var fig = util.el('figure', { className: 'ui-tool-image' }, [frame, caption]);
    if (t) fig.setAttribute('data-testid', t);
    fig.setAttribute('data-image-id', imageId);

    function layout() {
      if (typeof opts.onLayout === 'function') opts.onLayout();
    }
    img.addEventListener('load', function () {
      natural = { w: img.naturalWidth, h: img.naturalHeight };
      if (!natural.w || !natural.h) { img.dispatchEvent(new Event('error')); return; }
      frame.style.aspectRatio = natural.w + ' / ' + natural.h;
      sizeEl.textContent = ' · ' + natural.w + ' × ' + natural.h;
      viewBtn.removeAttribute('aria-disabled');
      layout();
    });
    img.addEventListener('error', function () {
      if (fig.classList.contains('ui-tool-image--missing')) return;
      natural = null;
      fig.classList.add('ui-tool-image--missing');
      while (fig.firstChild) fig.removeChild(fig.firstChild);
      fig.appendChild(missing({
        imageId: imageId, testid: opts.testid ? opts.testid + '-missing' : null
      }));
      layout();
    });
    img.src = App.ui.toolImage.url(sessionId, imageId); // via the export, so a test can stub it
    return { el: fig };
  };
  App.ui.toolImage.url = url;
  App.ui.toolImage.missing = missing;
})();
