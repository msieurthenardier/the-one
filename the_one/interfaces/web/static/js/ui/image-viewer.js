(function () {
  'use strict';
  window.App = window.App || {};
  App.ui = App.ui || {};

  // App.ui.imageViewer(opts) -> {open(opener), close(), isOpen(), state()} (sortie 29 L3,
  // flight DD11; docs/image-format.md): the in-app viewer for a stored tool image, built on
  // App.ui.modal (layout 'chooser': its focus trap, Escape and focus return to the opener).
  // Options: sessionId, imageId, width and height (the stored pixels). The testids are fixed
  // literals (image-viewer, -zoom-in, -zoom-out, -level, -fit, -actual, -viewport, -close). A
  // fresh viewer per click, so zoom starts at Fit.
  //
  // Zoom is the scale in CSS pixels per stored pixel. Fit shows the whole image and never
  // upscales (an image smaller than the viewport fits at 100%); the steps are 1.25x between Fit
  // and 400%. The pan is clamped so an image edge never moves inside the viewport's edge, and
  // zooming keeps the viewport's centre fixed. Drag pans (pointer capture) when the image is
  // larger than the viewport; the viewport (a focusable group) takes + = - _ 0 (Fit) 1 (100%)
  // and the arrows (40px). Fit is recomputed when the viewport resizes; a view at Fit stays at
  // Fit. If the image cannot load the viewport shows the not-available note and the zoom
  // controls are disabled.

  var STEP = 1.25;
  var MAX_ZOOM = 4;
  var ARROW_PX = 40;
  var NEAR = 0.005;
  var TITLE = 'Image from a tool';
  var HINT = 'Drag to pan when zoomed in. Keys: + and − zoom, 0 fits, 1 shows 100%, ' +
    'arrows pan, Esc closes.';
  var VIEWPORT_LABEL = 'Image viewer: plus and minus zoom, arrow keys pan';

  App.ui.imageViewer = function (opts) {
    opts = opts || {};
    var util = App.ui.util;
    var sessionId = String(opts.sessionId == null ? '' : opts.sessionId);
    var imageId = String(opts.imageId == null ? '' : opts.imageId);
    var iw = opts.width > 0 ? opts.width : 1;
    var ih = opts.height > 0 ? opts.height : 1;
    var vw = 0;
    var vh = 0;
    var fit = 1;
    var zoom = 1;
    var panX = 0;
    var panY = 0;
    var atFit = true;
    var failed = false;
    var drag = null;
    var observer = null;

    var img = util.el('img', { className: 'ui-image-viewer-img' });
    img.setAttribute('alt', TITLE);
    img.draggable = false;
    img.style.width = iw + 'px';
    img.style.height = ih + 'px';
    img.style.marginLeft = (-iw / 2) + 'px';
    img.style.marginTop = (-ih / 2) + 'px';
    var viewport = util.el('div', {
      className: 'ui-image-viewer-viewport', role: 'group', tabindex: '0',
      'aria-label': VIEWPORT_LABEL, 'data-testid': 'image-viewer-viewport'
    }, [img]);

    // The testids are fixed literals set as data-testid attributes (the ui/ guard allows only
    // forwarded `testid` option values inside js/ui).
    function btn(o) {
      o.size = 'sm';
      return App.ui.button(o);
    }
    var zoomOutBtn = btn({
      variant: 'secondary', icon: 'zoom-out', iconOnly: true, ariaLabel: 'Zoom out',
      onClick: function () { zoomTo(zoom / STEP); }
    });
    zoomOutBtn.setAttribute('data-testid', 'image-viewer-zoom-out');
    var level = util.el('output', {
      className: 'ui-image-viewer-level', 'aria-label': 'Zoom level', 'aria-live': 'off',
      'data-testid': 'image-viewer-level'
    });
    // <output> is an implicit status region. It stays silent (aria-live off) while the dialog
    // opens and fits, and speaks only once the user has acted.
    function arm() { level.removeAttribute('aria-live'); }
    var zoomInBtn = btn({
      variant: 'secondary', icon: 'zoom-in', iconOnly: true, ariaLabel: 'Zoom in',
      onClick: function () { zoomTo(zoom * STEP); }
    });
    zoomInBtn.setAttribute('data-testid', 'image-viewer-zoom-in');
    var fitBtn = btn({
      variant: 'secondary', label: 'Fit', pressed: true, onClick: function () { toFit(); }
    });
    fitBtn.setAttribute('data-testid', 'image-viewer-fit');
    var actualBtn = btn({
      variant: 'secondary', label: '100%', pressed: false, onClick: function () { zoomTo(1); }
    });
    actualBtn.setAttribute('data-testid', 'image-viewer-actual');
    var controls = [zoomOutBtn, level, zoomInBtn, fitBtn, actualBtn];
    var toolbar = util.el('div', { className: 'ui-image-viewer-toolbar' }, [
      util.el('span', { className: 'ui-image-viewer-size', text: iw + ' × ' + ih }),
      util.el('div', {
        className: 'ui-image-viewer-controls', role: 'toolbar', 'aria-label': 'Zoom'
      }, controls)
    ]);
    var body = util.el('div', { className: 'ui-image-viewer' }, [toolbar, viewport]);
    ['click', 'keydown', 'pointerdown'].forEach(function (type) {
      body.addEventListener(type, arm, { capture: true, once: true });
    });

    function clampPan() {
      var mx = Math.max(0, (iw * zoom - vw) / 2);
      var my = Math.max(0, (ih * zoom - vh) / 2);
      panX = Math.min(mx, Math.max(-mx, panX));
      panY = Math.min(my, Math.max(-my, panY));
    }
    function near(a, b) { return Math.abs(a - b) <= NEAR * b; }
    function render() {
      img.style.transform = 'translate(' + panX + 'px, ' + panY + 'px) scale(' + zoom + ')';
      // Write only on change: replacing identical text still mutates the live region.
      var levelText = Math.round(zoom * 100) + '%';
      if (level.textContent !== levelText) level.textContent = levelText;
      var isFit = near(zoom, fit);
      // A button that holds focus hands it on before it disables itself (WCAG 2.4.3).
      var outOff = failed || isFit || zoom <= fit;
      var inOff = failed || zoom >= MAX_ZOOM - 1e-9;
      var active = document.activeElement;
      if (outOff && active === zoomOutBtn) (inOff ? viewport : zoomInBtn).focus();
      if (inOff && active === zoomInBtn) (outOff ? viewport : zoomOutBtn).focus();
      if (failed && (active === fitBtn || active === actualBtn)) viewport.focus();
      zoomOutBtn.disabled = outOff;
      zoomInBtn.disabled = inOff;
      fitBtn.disabled = failed;
      actualBtn.disabled = failed;
      App.ui.button.setPressed(fitBtn, !failed && isFit);
      App.ui.button.setPressed(actualBtn, !failed && near(zoom, 1));
      var pannable = !failed && (iw * zoom > vw + 0.5 || ih * zoom > vh + 0.5);
      viewport.classList.toggle('is-pannable', pannable);
      viewport.classList.toggle('is-dragging', pannable && !!drag);
    }
    function measure() {
      var w = viewport.clientWidth;
      var h = viewport.clientHeight;
      if (!w || !h) return;
      vw = w;
      vh = h;
      fit = Math.min(1, vw / iw, vh / ih);
      if (atFit || zoom < fit) { zoom = fit; panX = 0; panY = 0; atFit = true; }
      clampPan();
      render();
    }
    function toFit() {
      if (failed) return;
      atFit = true;
      zoom = fit;
      panX = 0;
      panY = 0;
      render();
    }
    function zoomTo(z) {
      if (failed) return;
      var next = Math.min(MAX_ZOOM, Math.max(fit, z));
      var k = next / zoom;
      zoom = next;
      panX *= k;
      panY *= k;
      atFit = near(zoom, fit);
      if (atFit) { zoom = fit; panX = 0; panY = 0; }
      clampPan();
      render();
    }
    function panBy(dx, dy) {
      panX += dx;
      panY += dy;
      clampPan();
      render();
    }

    viewport.addEventListener('keydown', function (e) {
      if (failed || e.ctrlKey || e.metaKey || e.altKey) return;
      var k = e.key;
      if (k === '+' || k === '=') zoomTo(zoom * STEP);
      else if (k === '-' || k === '_') zoomTo(zoom / STEP);
      else if (k === '0') toFit();
      else if (k === '1') zoomTo(1);
      else if (k === 'ArrowLeft') panBy(ARROW_PX, 0);
      else if (k === 'ArrowRight') panBy(-ARROW_PX, 0);
      else if (k === 'ArrowUp') panBy(0, ARROW_PX);
      else if (k === 'ArrowDown') panBy(0, -ARROW_PX);
      else return;
      e.preventDefault();
    });
    viewport.addEventListener('pointerdown', function (e) {
      if (failed || e.button > 0 || !viewport.classList.contains('is-pannable')) return;
      if (viewport.setPointerCapture) viewport.setPointerCapture(e.pointerId);
      drag = { id: e.pointerId, px: e.clientX, py: e.clientY, x: panX, y: panY };
      render();
    });
    viewport.addEventListener('pointermove', function (e) {
      if (!drag || e.pointerId !== drag.id) return;
      panX = drag.x + (e.clientX - drag.px);
      panY = drag.y + (e.clientY - drag.py);
      clampPan();
      render();
    });
    function endDrag(e) {
      if (!drag || e.pointerId !== drag.id) return;
      drag = null;
      render();
    }
    viewport.addEventListener('pointerup', endDrag);
    viewport.addEventListener('pointercancel', endDrag);

    img.addEventListener('error', function () {
      failed = true;
      drag = null;
      if (img.parentNode) img.parentNode.removeChild(img);
      viewport.appendChild(App.ui.toolImage.missing({ imageId: imageId }));
      render();
    });
    img.addEventListener('load', function () {
      // The stored size is authoritative for layout; a mismatch with the file is not expected.
      measure();
    });

    var footer = util.el('span', { text: HINT });
    var modal = App.ui.modal({
      title: TITLE, body: body, layout: 'chooser', footer: footer,
      closeButton: { label: 'Close' },
      initialFocus: viewport,
      onClose: function () {
        if (observer) { observer.disconnect(); observer = null; }
        drag = null;
      },
      width: Math.max(320, Math.min(1000, window.innerWidth - 32))
    });
    render();

    return {
      open: function (opener) {
        img.src = App.ui.toolImage.url(sessionId, imageId);
        modal.open(opener);
        var dlg = modal.el;
        dlg.setAttribute('data-testid', 'image-viewer');
        dlg.querySelector('.modal-dialog-header .btn-ghost')
          .setAttribute('data-testid', 'image-viewer-close');
        if (typeof ResizeObserver === 'function' && !observer) {
          observer = new ResizeObserver(measure);
          observer.observe(viewport);
        }
        measure();
      },
      close: function () { modal.close(); },
      isOpen: modal.isOpen,
      state: function () { return { zoom: zoom, fit: fit, panX: panX, panY: panY, failed: failed }; }
    };
  };
})();
