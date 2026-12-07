(function () {
  'use strict';
  window.App = window.App || {};
  App.ui = App.ui || {};

  // The one menu that is open right now (module scope), so opening a second
  // closes the first. Cleared by close() and by a detached-host cleanup.
  var openMenu = null;
  var ITEM_SELECTOR =
    '[role="menuitem"]:not([aria-disabled="true"]), [role="menuitemradio"]:not([aria-disabled="true"]), ' +
    '[role="menuitemcheckbox"]:not([aria-disabled="true"])';
  var ALL_ITEMS_SELECTOR = '[role="menuitem"], [role="menuitemradio"], [role="menuitemcheckbox"]';

  // Validate an items array (the constructor and a multi menu's setItems share it).
  function validateItems(items, multi) {
    if (!items || !items.length) throw new Error('App.ui.menu: items must not be empty');
    var seen = {};
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      if (!it || !it.label) throw new Error('App.ui.menu: every item needs a label');
      if (typeof it.onSelect !== 'function') {
        throw new Error('App.ui.menu: every item needs an onSelect function');
      }
      if (multi) {
        if (typeof it.value !== 'string' || !it.value) {
          throw new Error('App.ui.menu: a multi menu item needs a string value');
        }
        if (Object.prototype.hasOwnProperty.call(seen, it.value)) {
          throw new Error('App.ui.menu: duplicate item value "' + it.value + '"');
        }
        seen[it.value] = true;
        if (typeof it.checked !== 'boolean') {
          throw new Error('App.ui.menu: a multi menu item needs a boolean checked');
        }
      }
    }
  }

  // App.ui.menu(opts) -> controller {el, trigger, popup, open(focus),
  //   close(restoreFocus), isOpen(), setItemDisabled(index, bool),
  //   setItemChecked(index, bool), setTriggerLabel(text), destroy()}.
  //   WAI-ARIA menu button.
  //   trigger: options for App.ui.button (iconOnly + ariaLabel allowed); its
  //     test id option lands on the trigger button.
  //   popupLabel: a stable accessible name for the popup (aria-label) used
  //     instead of aria-labelledby=trigger, for a trigger whose own label
  //     changes (the narrow tabs menu: its trigger names the current tab).
  //   items: [{label, onSelect, icon, danger, disabled, checked, ...}] (required, not
  //     empty); an item's test id option lands on its menuitem. A boolean `checked`
  //     makes the item a role="menuitemradio" with aria-checked (a visible check mark
  //     too, so colour is never the only cue); without it the item is a plain menuitem.
  //     setItemChecked(index, bool) moves the mark (no rebuild; throws for a plain item);
  //     setTriggerLabel(text) rewrites the trigger's label text in place (the
  //     .ui-menu-trigger-label span when the trigger has one, else its text node).
  //   multi: true (M38 F2 L3; requires popupLabel so the popup's name stays fixed while the
  //     trigger's changes): every item needs a unique string `value` and a boolean `checked`
  //     and is a role="menuitemcheckbox" (an empty box, or the check when checked). An
  //     optional item `count` is trailing muted text, preceded by a visually hidden ", " so
  //     the name reads "Writer, 3". Activation (click, Enter, Space) toggles aria-checked,
  //     calls onSelect(item, checked), keeps the menu open and focus on the item. A multi
  //     menu opens on its first item. ctl.setItems(items) updates by value in place (same
  //     nodes; the focused node is never moved; focus stays on its value or goes to the first
  //     item; handlers read the CURRENT item). ctl.setTriggerCount(n) shows an aria-hidden
  //     pill (.ui-menu-trigger-count) after the trigger's label and before a trailing
  //     chevron (0 or empty hides it). ctl.setTriggerAriaLabel(text) replaces the trigger's
  //     aria-label and throws unless it contains the trigger's visible label text.
  //   Opening focuses the checked item when there is one (else the first item; ArrowUp
  //   opens on the last).
  //   align: 'start' (default) | 'end'. The popup root takes the test id option.
  //   The popup is a DOM descendant of el (no portal), opens downward, and
  //   does no edge flipping. Document listeners exist only while it is open.
  App.ui.menu = function (opts) {
    opts = opts || {};
    var util = App.ui.util;
    var items = opts.items;
    if (!items || !items.length) throw new Error('App.ui.menu: items must not be empty');
    var align = opts.align === undefined ? 'start' : opts.align;
    if (align !== 'start' && align !== 'end') {
      throw new Error('App.ui.menu: unknown align "' + align + '"');
    }
    var multi = opts.multi === true;
    if (multi && !opts.popupLabel) {
      throw new Error('App.ui.menu: a multi menu requires popupLabel');
    }
    validateItems(items, multi);

    var triggerOpts = opts.trigger || {};
    var trigger = App.ui.button(triggerOpts);
    if (!trigger.id) trigger.id = util.uid('menu-trigger');
    var popupId = util.uid('menu');
    trigger.setAttribute('aria-haspopup', 'menu');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-controls', popupId);

    var popup = util.el('div', {
      role: 'menu',
      id: popupId,
      className: 'ui-menu ui-menu-align-' + align,
      tabindex: '-1',
      hidden: true
    });
    if (opts.popupLabel) {
      popup.setAttribute('aria-label', String(opts.popupLabel));
    } else if (triggerOpts.iconOnly) {
      popup.setAttribute('aria-label', triggerOpts.ariaLabel);
    } else {
      popup.setAttribute('aria-labelledby', trigger.id);
    }
    if (opts.testid) popup.setAttribute('data-testid', opts.testid);

    var el = util.el('div', { className: 'ui-menu-wrap' }, [trigger, popup]);
    var isOpen = false;
    var countPill = null;
    var ctl;

    function enabledItems() {
      return Array.prototype.slice.call(popup.querySelectorAll(ITEM_SELECTOR));
    }

    function onDocPointerdown(e) {
      if (!el.isConnected) {
        // Host was wiped without destroy(): drop the listener, touch nothing.
        document.removeEventListener('pointerdown', onDocPointerdown, true);
        isOpen = false;
        if (openMenu === ctl) openMenu = null;
        return;
      }
      if (!el.contains(e.target)) close(false);
    }

    function close(restoreFocus) {
      if (!isOpen) return;
      isOpen = false;
      document.removeEventListener('pointerdown', onDocPointerdown, true);
      if (openMenu === ctl) openMenu = null;
      if (!el.isConnected) return;
      popup.hidden = true;
      trigger.setAttribute('aria-expanded', 'false');
      if (restoreFocus) trigger.focus();
    }

    function open(focus) {
      if (isOpen || trigger.disabled) return;
      if (openMenu && openMenu !== ctl) openMenu.close(false);
      isOpen = true;
      openMenu = ctl;
      popup.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      document.addEventListener('pointerdown', onDocPointerdown, true);
      var enabled = enabledItems();
      if (!enabled.length) {
        popup.focus();
      } else {
        // A menu with a checked item opens on it (the narrow tabs menu opens on the
        // current tab); a plain menu opens on its first item.
        var checked = popup.querySelector(
          '[role="menuitemradio"][aria-checked="true"]:not([aria-disabled="true"])');
        (focus === 'last' ? enabled[enabled.length - 1] : (checked || enabled[0])).focus();
      }
    }

    function activate(item, node) {
      if (node.getAttribute('aria-disabled') === 'true') return;
      close(true);
      item.onSelect(item);
    }

    // One record per item: {item, node, icon, label, count}. Handlers read rec.item (the
    // CURRENT item), so a multi menu's setItems can swap the item without rebuilding the node.
    function countFor(item) {
      if (!multi || item.count === undefined || item.count === null || item.count === '') return '';
      return String(item.count);
    }
    function paintCount(rec) {
      var text = countFor(rec.item);
      if (!text) {
        if (rec.count && rec.count.parentNode) rec.count.parentNode.removeChild(rec.count);
        rec.count = null;
        return;
      }
      if (!rec.count) {
        // A visually hidden ", " first, so the item's name reads "Writer, 3".
        rec.count = util.el('span', { className: 'ui-menu-item-count' }, [
          util.el('span', { className: 'visually-hidden', text: ', ' }),
          document.createTextNode(text)
        ]);
        rec.node.appendChild(rec.count);
      } else if (rec.count.lastChild.nodeValue !== text) {
        rec.count.lastChild.nodeValue = text;
      }
    }
    function toggleChecked(rec) {
      var node = rec.node;
      if (node.getAttribute('aria-disabled') === 'true') return;
      var next = node.getAttribute('aria-checked') !== 'true';
      node.setAttribute('aria-checked', next ? 'true' : 'false');
      // Stays open; focus stays on (or returns to) the item. onSelect(item, checked).
      if (document.activeElement !== node) node.focus();
      rec.item.onSelect(rec.item, next);
    }
    function buildRecord(item) {
      var children = [];
      var radio = typeof item.checked === 'boolean';
      var rec = { item: item, node: null, icon: null, label: null, count: null };
      if (radio) children.push(util.el('span', { className: 'ui-menu-item-check' }, [util.icon('check')]));
      if (item.icon) {
        rec.icon = util.el('span', { className: 'ui-menu-item-icon' }, [util.icon(item.icon)]);
        children.push(rec.icon);
      }
      rec.label = util.el('span', { className: 'ui-menu-item-label', text: String(item.label) });
      children.push(rec.label);
      rec.node = util.el(
        'button',
        {
          type: 'button',
          role: multi ? 'menuitemcheckbox' : radio ? 'menuitemradio' : 'menuitem',
          tabindex: '-1',
          className: item.danger ? 'ui-menu-item ui-menu-item-danger' : 'ui-menu-item',
          'aria-disabled': item.disabled ? 'true' : null,
          'aria-checked': radio ? (item.checked ? 'true' : 'false') : null
        },
        children
      );
      if (item.testid) rec.node.setAttribute('data-testid', item.testid);
      paintCount(rec);
      rec.node.addEventListener('click', function () {
        if (multi) toggleChecked(rec);
        else activate(rec.item, rec.node);
      });
      return rec;
    }
    var records = [];
    var itemNodes = [];
    items.forEach(function (item) {
      var rec = buildRecord(item);
      records.push(rec);
      itemNodes.push(rec.node);
      popup.appendChild(rec.node);
    });

    trigger.addEventListener('click', function () {
      if (isOpen) close(true);
      else open('first');
    });
    trigger.addEventListener('keydown', function (e) {
      if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (isOpen) close(false);
        open(e.key === 'ArrowUp' ? 'last' : 'first');
      }
    });

    // Arrow/Home/End on the popup. rovingFocus writes tabindex="0" on the item it
    // focuses, always BEFORE calling .focus(); resetting on the popup's focusin
    // (fired synchronously by that focus move) keeps every item out of the tab
    // order without depending on keydown listener registration order.
    var unbindRoving = util.rovingFocus(popup, ITEM_SELECTOR, { wrap: true });
    function resetTabindex() {
      var all = popup.querySelectorAll(ALL_ITEMS_SELECTOR);
      for (var k = 0; k < all.length; k++) all[k].setAttribute('tabindex', '-1');
    }
    popup.addEventListener('focusin', resetTabindex);
    // Keep focus where it is on a mouse press inside the popup (WebKit does not
    // focus a pressed button, which would otherwise blur the menu mid-click).
    popup.addEventListener('mousedown', function (e) {
      e.preventDefault();
    });

    function onWrapKeydown(e) {
      if (!isOpen) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        close(true);
      } else if (e.key === 'Tab') {
        // No preventDefault: default Tab navigation continues from the trigger.
        close(false);
        trigger.focus();
      }
    }
    function onWrapFocusout(e) {
      if (!isOpen) return;
      var next = e.relatedTarget;
      // A null relatedTarget (window blur, pressed non-focusable area) is left to
      // the document pointerdown handler; a real move outside el closes.
      if (next && !el.contains(next)) close(false);
    }
    el.addEventListener('keydown', onWrapKeydown);
    el.addEventListener('focusout', onWrapFocusout);

    ctl = {
      el: el,
      trigger: trigger,
      popup: popup,
      open: open,
      close: close,
      isOpen: function () {
        return isOpen;
      },
      // Set the disabled state of the item at `index` after construction (no rebuild, so an
      // open menu stays open). A disabled item is skipped by arrow keys and ignores activation; if it
      // held focus, focus moves to the first enabled item.
      setItemDisabled: function (index, disabled) {
        var node = itemNodes[index];
        if (!node) throw new Error('App.ui.menu: no item at index ' + index);
        if (disabled) node.setAttribute('aria-disabled', 'true');
        else node.removeAttribute('aria-disabled');
        // The item holding focus just became unreachable: move focus to the first enabled
        // item (or the popup) so arrow keys keep working.
        if (disabled && document.activeElement === node) {
          var enabled = enabledItems();
          (enabled[0] || popup).focus();
        }
      },
      setItemChecked: function (index, checked) {
        var node = itemNodes[index];
        if (!node) throw new Error('App.ui.menu: no item at index ' + index);
        var role = node.getAttribute('role');
        if (role !== 'menuitemradio' && role !== 'menuitemcheckbox') {
          throw new Error('App.ui.menu: item ' + index + ' is not a checkable item');
        }
        node.setAttribute('aria-checked', checked ? 'true' : 'false');
      },
      // Multi menus only. Updates by item value in place (labels, counts, checked and disabled
      // states on the existing nodes), inserts new items, removes gone ones and rebuilds the
      // index order. The focused node is never moved (the others are reordered around it), so
      // an open menu keeps focus on the same value, or on the first item when that one is gone.
      setItems: function (next) {
        validateItems(next, true);
        var active = document.activeElement;
        var focusedRec = null;
        var byValue = {};
        var k;
        for (k = 0; k < records.length; k++) {
          byValue[records[k].item.value] = records[k];
          if (records[k].node === active) focusedRec = records[k];
        }
        var keep = {};
        var order = [];
        for (k = 0; k < next.length; k++) {
          var item = next[k];
          var rec = Object.prototype.hasOwnProperty.call(byValue, item.value) ? byValue[item.value] : null;
          if (!rec) {
            rec = buildRecord(item);
          } else {
            rec.item = item;
            if (rec.label.textContent !== String(item.label)) rec.label.textContent = String(item.label);
            paintCount(rec);
            rec.node.setAttribute('aria-checked', item.checked ? 'true' : 'false');
            if (item.disabled) rec.node.setAttribute('aria-disabled', 'true');
            else rec.node.removeAttribute('aria-disabled');
            if (item.testid) rec.node.setAttribute('data-testid', item.testid);
            else rec.node.removeAttribute('data-testid');
          }
          keep[item.value] = true;
          order.push(rec);
        }
        var focusGone = false;
        for (k = 0; k < records.length; k++) {
          if (!keep[records[k].item.value] && records[k].node.parentNode) {
            if (records[k] === focusedRec) focusGone = true;
            records[k].node.parentNode.removeChild(records[k].node);
          }
        }
        // Reorder around the focused node: nodes before it go in front of it, the rest are
        // appended after it, so it is never removed and reinserted.
        var anchor = focusedRec && keep[focusedRec.item.value] ? focusedRec : null;
        var anchorIndex = anchor ? order.indexOf(anchor) : -1;
        for (k = 0; k < order.length; k++) {
          if (anchor && k === anchorIndex) continue;
          if (anchor && k < anchorIndex) popup.insertBefore(order[k].node, anchor.node);
          else popup.appendChild(order[k].node);
        }
        records = order;
        itemNodes = order.map(function (r) {
          return r.node;
        });
        if (anchor) {
          if (document.activeElement !== anchor.node) anchor.node.focus();
        } else if (focusGone) {
          var enabled = enabledItems();
          (enabled[0] || popup).focus();
        }
      },
      // A count pill after the trigger's label and before a trailing chevron; 0 or empty
      // hides it. aria-hidden: the count is announced through the trigger's name instead.
      setTriggerCount: function (n) {
        var text = n === undefined || n === null || n === '' || n === 0 ? '' : String(n);
        if (!countPill) {
          if (!text) return;
          countPill = util.el('span', { className: 'ui-menu-trigger-count', 'aria-hidden': 'true' });
        }
        countPill.textContent = text;
        countPill.hidden = !text;
        // An icon-only small trigger grows to hold its icon and the pill (CSS keys on this).
        trigger.classList.toggle('ui-menu-trigger--counted', !!text);
        var last = trigger.lastChild;
        var hasPrior = trigger.childNodes.length > 1;
        var trailingSvg = last && last !== countPill && hasPrior && (
          (last.nodeName && last.nodeName.toLowerCase() === 'svg') ||
          (last.querySelector && last.querySelector('svg'))
        );
        if (trailingSvg) trigger.insertBefore(countPill, last);
        else trigger.appendChild(countPill);
      },
      // Replaces the trigger's aria-label; it must contain the trigger's visible label text
      // (WCAG 2.5.3; an icon-only trigger has none, so any text passes).
      setTriggerAriaLabel: function (text) {
        var value = String(text === undefined || text === null ? '' : text);
        var visible = '';
        for (var c = 0; c < trigger.childNodes.length; c++) {
          var child = trigger.childNodes[c];
          if (child.nodeType === 3) visible += child.nodeValue;
          else if (child.classList && child.classList.contains('ui-menu-trigger-label')) visible += child.textContent;
        }
        visible = visible.trim();
        if (value.toLowerCase().indexOf(visible.toLowerCase()) === -1) {
          throw new Error('App.ui.menu: the trigger aria-label must contain its visible label');
        }
        trigger.setAttribute('aria-label', value);
      },
      setTriggerLabel: function (text) {
        var value = String(text === undefined || text === null ? '' : text);
        var span = trigger.querySelector('.ui-menu-trigger-label');
        if (span) {
          span.textContent = value;
          return;
        }
        var k;
        for (k = 0; k < trigger.childNodes.length; k++) {
          if (trigger.childNodes[k].nodeType === 3) {
            trigger.childNodes[k].nodeValue = value;
            return;
          }
        }
        trigger.appendChild(document.createTextNode(value));
      },
      destroy: function () {
        close(false);
        unbindRoving();
        el.removeEventListener('keydown', onWrapKeydown);
        el.removeEventListener('focusout', onWrapFocusout);
      }
    };
    // setItems, setTriggerCount and setTriggerAriaLabel belong to multi menus only: a
    // single-select menu keeps exactly its earlier controller shape.
    if (!multi) {
      delete ctl.setItems;
      delete ctl.setTriggerCount;
      delete ctl.setTriggerAriaLabel;
    }
    return ctl;
  };
})();
