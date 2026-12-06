(function () {
  'use strict';
  window.App = window.App || {};
  App.ui = App.ui || {};

  var VARIANT_CLASS = {
    primary: 'btn-filled-primary',
    secondary: 'btn-outlined-primary',
    ghost: 'btn-ghost',
    danger: 'btn-muted-destructive'
  };
  var SIZE_CLASS = { sm: 'btn-sm', lg: 'btn-lg', xl: 'btn-xl' };

  // App.ui.button(opts) -> HTMLButtonElement.
  //   variant: primary | secondary (default) | ghost | danger
  //   size: sm | lg | xl (omit for the default 32px)
  //   label: button text (set with textContent, never as HTML)
  //   icon: an App.icons name, prepended as a parsed SVG node
  //   iconOnly: true adds btn-icon and requires ariaLabel (throws otherwise)
  //   compactIcon: true draws a labelled button's icon at 14px (a .btn-sm button otherwise
  //   keeps the standard 16px icon, so the small "+ New" is unchanged)
  //   tone: 'danger' (ghost only) draws the resting label or icon in --status-danger; the
  //   armed fill of App.ui.confirm still wins
  //   pressed: true | false (boolean only) makes a toggle: aria-pressed plus the marker
  //   class btn-toggle (the pressed style is scoped to it; without pressed there is no
  //   attribute and no class). App.ui.button.setPressed(btn, on) flips it (throws on a
  //   button without btn-toggle).
  //   ariaLabel, disabled, onClick, className
  // App.ui.button.setLabel(btn, text, ariaLabel): set the visible text (the one text node,
  //   created when absent; empty text removes it). A button with an aria-label needs
  //   `ariaLabel`, which must contain `text` (case-insensitive, WCAG 2.5.3) or it throws,
  //   and replaces the aria-label.
  //   the test id option: placed on the button itself (supplied by the caller)
  // App.ui.button.setIcon(btn, name): swap the button's icon in place (its first svg child,
  //   or a new one prepended when it has none) for the App.icons icon `name`. The label,
  //   classes, accessible name and focus are untouched.
  App.ui.button = function (opts) {
    opts = opts || {};
    var variant = opts.variant || 'secondary';
    if (!VARIANT_CLASS[variant]) throw new Error('App.ui.button: unknown variant "' + variant + '"');
    if (opts.size && !SIZE_CLASS[opts.size]) {
      throw new Error('App.ui.button: unknown size "' + opts.size + '"');
    }
    if (opts.iconOnly && !opts.ariaLabel) {
      throw new Error('App.ui.button: iconOnly requires ariaLabel');
    }
    var classes = [VARIANT_CLASS[variant]];
    if (opts.size) classes.push(SIZE_CLASS[opts.size]);
    if (opts.iconOnly) classes.push('btn-icon');
    if (opts.compactIcon) classes.push('btn-icon-compact');
    if (opts.tone) {
      if (opts.tone !== 'danger') throw new Error('App.ui.button: unknown tone "' + opts.tone + '"');
      if (variant !== 'ghost') throw new Error('App.ui.button: tone applies to ghost buttons');
      classes.push('btn-tone-danger');
    }
    if (opts.pressed !== undefined && typeof opts.pressed !== 'boolean') {
      throw new Error('App.ui.button: pressed must be a boolean');
    }
    if (opts.pressed !== undefined) classes.push('btn-toggle');
    if (opts.className) classes.push(opts.className);
    var btn = App.ui.util.el('button', { type: 'button', className: classes.join(' ') });
    if (opts.icon) btn.appendChild(App.ui.util.icon(opts.icon));
    if (opts.label !== undefined && opts.label !== null) {
      btn.appendChild(document.createTextNode(String(opts.label)));
    }
    if (opts.ariaLabel) btn.setAttribute('aria-label', opts.ariaLabel);
    if (opts.pressed !== undefined) btn.setAttribute('aria-pressed', opts.pressed ? 'true' : 'false');
    if (opts.disabled) btn.disabled = true;
    if (opts.testid) btn.setAttribute('data-testid', opts.testid);
    if (typeof opts.onClick === 'function') btn.addEventListener('click', opts.onClick);
    return btn;
  };
  App.ui.button.setIcon = function (btn, name) {
    var next = App.ui.util.icon(name);
    var old = btn.querySelector('svg');
    if (old && old.parentNode === btn) btn.replaceChild(next, old);
    else btn.insertBefore(next, btn.firstChild);
  };
  App.ui.button.setPressed = function (btn, on) {
    if (!btn.classList.contains('btn-toggle')) {
      throw new Error('App.ui.button.setPressed: the button was not built with pressed');
    }
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  };
  App.ui.button.setLabel = function (btn, text, ariaLabel) {
    var value = text === undefined || text === null ? '' : String(text);
    var hasAria = btn.hasAttribute('aria-label');
    if (hasAria) {
      // WCAG 2.5.3 (label in name): the accessible name must contain the visible text.
      if (typeof ariaLabel !== 'string' ||
          ariaLabel.toLowerCase().indexOf(value.toLowerCase()) === -1) {
        throw new Error('App.ui.button.setLabel: ariaLabel must contain the visible text');
      }
    }
    var node = null;
    var k;
    for (k = 0; k < btn.childNodes.length; k++) {
      if (btn.childNodes[k].nodeType === 3) {
        node = btn.childNodes[k];
        break;
      }
    }
    if (!value) {
      if (node) btn.removeChild(node);
    } else if (node) {
      node.nodeValue = value;
    } else {
      btn.appendChild(document.createTextNode(value));
    }
    if (hasAria) btn.setAttribute('aria-label', ariaLabel);
  };
})();
