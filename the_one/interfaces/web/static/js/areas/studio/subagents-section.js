// App.studio.renderSubagentsSection -- the Sub-agents section of the agent editor's Tools tab
// (M41 F1 L3, DD15; mockup 4B; sortie 37). A switch ("Let this agent start sub-agents") and a
// limit field ("Running at once"), staged in the section and sent by the editor's Save through
// PUT /api/agents/{name}/subagents, or in the create's POST body (agent-editor-extra-save.js).
// Neither control carries a data-field attribute, so the agent form's value walk never reads
// them; the editor's dirty state reads isDirty(). GleepGlorp's form fill and the follow of an
// approved change (agent-editor-fill.js, agent-editor-follow.js) work on the section's per-key
// methods below; the keys are the stored names `subagents_enabled` and `subagents_limit`.
//
//   renderSubagentsSection(host, agent, callbacks) -> handle
//     host       the section's body div (the module appends to it; never the panel)
//     agent      the stored agent, or null in create mode (base values: on and 5; a stored
//                agent that lacks the key reads off)
//     callbacks  { onChange, stagedSubagents }
//                `stagedSubagents` is a PUT payload to re-apply once (a rename remounts the
//                editor under the new name while its sub-agent change failed to save); the
//                module clears it after applying, as the Connectors section does.
//
//   handle = { setAgent(agent, {revert}), isDirty(), payload(), createValues(), validate(),
//              reconcile({enabled, limit}), revert(), setError(loc, msg), focusError(),
//              current(key), stored(key), setValue(key, value), rebase(key, value),
//              isKeyDirty(key), showChanged(key), placeNote(key, note), clearNotes(testid),
//              destroy() }
//     payload()    only the keys that differ from the stored values (a bad limit is left out),
//                  or null when clean.
//     createValues() both values for the create's body; an invalid limit text (only possible
//                  with the switch off) sends the last valid number.
//     validate()   false, with the field's error showing, when the switch is on and the limit is
//                  not a whole number from 1 to 20; true otherwise. It never focuses (the caller
//                  calls focusError()).
//     setAgent     per key: a clean control, or revert: true (Cancel), takes the agent's value;
//                  a staged change survives a plain patch (the stored value it is measured
//                  against still follows the patch).
//     reconcile    after a successful PUT or create: the response becomes the stored values.
//     setError     true when `loc` ends in `limit` (the message is on the field); false for any
//                  other loc, for the caller to show as the editor's error.
//     current      the control's value (the limit: null when not a whole number from 1 to 20).
//     setValue     writes a value without firing onChange; the switch disables or enables the
//                  limit and leaves invalid limit text and its error alone.
//     rebase       moves the stored value a control is measured against; never touches it.
//     showChanged  the line "The stored ... changed." for a control that is still dirty; it
//                  goes when the control is clean again.
//     placeNote    a fill or approved-change note under the key's control, linked on its
//                  aria-describedby; it replaces the key's earlier note of the same test id.
//     clearNotes   removes and unlinks the notes of one test id (all with none).
//
// With the switch off the limit field is disabled but keeps its value. The operator turning the
// switch off while the field holds text that is not a valid limit puts back the last valid value.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  var DEFAULT_LIMIT = 5;
  var MIN_LIMIT = 1;
  var MAX_LIMIT = 20;
  var LIMIT_MESSAGE = 'Enter a whole number from 1 to 20.';
  var ENABLED = 'subagents_enabled';
  var LIMIT = 'subagents_limit';
  var KEYS = [ENABLED, LIMIT];
  var CHANGED_LINES = {
    subagents_enabled: 'The stored sub-agents switch changed. Save will replace it with your choice.',
    subagents_limit: 'The stored sub-agents limit changed. Save will replace it with your number.'
  };

  // Create mode (no agent) takes the new agent's default, on.
  function storedOf(agent) {
    var limit = agent && Number.isInteger(agent.subagents_limit) ? agent.subagents_limit : DEFAULT_LIMIT;
    return { enabled: agent ? !!agent.subagents_enabled : true, limit: limit };
  }

  function renderSubagentsSection(host, agent, callbacks) {
    callbacks = callbacks || {};
    var ui = window.App.ui;
    var base = storedOf(agent);
    var lastValid = base.limit;
    var destroyed = false;
    var notes = []; // {key, kind, el, entry}
    var changedKeys = {}; // the keys whose "stored ... changed" line shows
    var shownLine = '';
    var lineTimer = null;
    var lineLinks = {}; // key -> the line's aria-describedby link on that key's control

    function changed() { if (!destroyed && callbacks.onChange) callbacks.onChange(); }

    // The limit field's text as a number, or null when it is not a whole number from 1 to 20.
    // A number input reports "" for unparseable text and lets "1e1" and "5.5" through as text.
    function parsedLimit() {
      if (limitInput.validity && limitInput.validity.badInput) return null;
      var text = limitInput.value;
      if (!/^[0-9]+$/.test(text)) return null;
      var n = Number(text);
      return n >= MIN_LIMIT && n <= MAX_LIMIT ? n : null;
    }

    var toggle = ui.toggle({
      label: 'Let this agent start sub-agents',
      checked: base.enabled,
      testid: 'agent-subagents-toggle',
      hint: 'A sub-agent is a short-lived worker the agent starts for one task, with a prompt it ' +
        'writes. It gets this agent’s tools and nothing more, and it can run on any provider ' +
        'and model you have set up, which can cost more than this agent’s own model.',
      onChange: function (checked) {
        limitInput.disabled = !checked;
        if (!checked && parsedLimit() === null) {
          limitInput.value = String(lastValid);
          field.setError(null);
        }
        renderLine();
        changed();
      }
    });

    var limitInput = ui.textInput({
      type: 'number',
      min: MIN_LIMIT,
      max: MAX_LIMIT,
      step: 1,
      value: base.limit,
      disabled: !base.enabled,
      width: 'short',
      testid: 'agent-subagents-limit',
      onInput: function () {
        var n = parsedLimit();
        if (n !== null) {
          lastValid = n;
          field.setError(null);
        }
        renderLine();
        changed();
      }
    });

    var field = ui.field({
      label: 'Running at once',
      control: limitInput,
      hint: 'More than this wait their turn. 1 to 20.'
    });

    var line = ui.status({ testid: 'agent-subagents-stored-changed' });
    line.el.hidden = true;

    host.appendChild(line.el);
    host.appendChild(toggle.el);
    host.appendChild(field.el);

    function current(key) { return key === ENABLED ? toggle.control.checked : parsedLimit(); }
    function stored(key) { return key === ENABLED ? base.enabled : base.limit; }
    // A bad limit is staged text too: it is not the stored value, so it keeps Save on.
    function isKeyDirty(key) { return current(key) !== stored(key); }
    function isDirty() { return KEYS.some(isKeyDirty); }

    // The line(s) for the keys still dirty. A live region announces a change of its text, not
    // its appearance: the empty node is shown first and filled one tick later (SC 4.1.3).
    function renderLine() {
      var text = KEYS.filter(function (key) {
        if (changedKeys[key] && !isKeyDirty(key)) delete changedKeys[key];
        return changedKeys[key];
      }).map(function (key) { return CHANGED_LINES[key]; }).join(' ');
      linkLine();
      if (text === shownLine) return;
      shownLine = text;
      if (!text) {
        lineTimer = clearTimeout(lineTimer);
        line.el.hidden = true;
        line.set('idle', '');
      } else if (line.el.hidden) {
        line.set('warning', '');
        line.el.hidden = false;
        lineTimer = setTimeout(function () {
          lineTimer = null;
          line.set('warning', shownLine);
        }, 0);
      } else if (!lineTimer) {
        // A pending fill is left alone: it reads the current text when it fires.
        line.set('warning', text);
      }
    }

    // The line describes each control it is about (SC 1.3.1).
    function linkLine() {
      KEYS.forEach(function (key) {
        if (changedKeys[key] && !lineLinks[key]) {
          lineLinks[key] = App.gleepglorpFill.link(line.el, [controlOf(key)]);
        } else if (!changedKeys[key] && lineLinks[key]) {
          App.gleepglorpFill.unlink(lineLinks[key]);
          delete lineLinks[key];
        }
      });
    }

    function controlOf(key) { return key === ENABLED ? toggle.control : limitInput; }

    function dropNotes(match) {
      notes = notes.filter(function (n) {
        if (!match(n)) return true;
        App.gleepglorpFill.unlink(n.entry);
        if (n.el.parentNode) n.el.parentNode.removeChild(n.el);
        return false;
      });
    }

    function clearNotes(testid) {
      dropNotes(function (n) { return !testid || n.kind === testid; });
    }

    // The switch's notes sit between it and the limit field, the limit's inside its field.
    function placeNote(key, note) {
      var kind = note.getAttribute('data-testid'); // the fill's or the approved change's
      dropNotes(function (n) { return n.key === key && n.kind === kind; });
      if (key === ENABLED) host.insertBefore(note, field.el);
      else field.el.appendChild(note);
      var entry = App.gleepglorpFill.link(note, [controlOf(key)]);
      notes.push({ key: key, kind: kind, el: note, entry: entry });
    }

    function setValue(key, value) {
      if (key === ENABLED) {
        toggle.setChecked(!!value);
        // Disabling a focused field drops focus to the page: it moves to the switch (SC 2.4.3).
        if (!value && document.activeElement === limitInput) toggle.control.focus();
        limitInput.disabled = !value;
      } else {
        limitInput.value = String(value);
        lastValid = value;
        field.setError(null);
      }
      renderLine();
    }

    function rebase(key, value) {
      if (key === ENABLED) base.enabled = !!value;
      else base.limit = Number.isInteger(value) ? value : DEFAULT_LIMIT;
      renderLine();
    }

    // Both controls take the values they are measured against; notes and lines go.
    function showValues() {
      KEYS.forEach(function (key) { setValue(key, stored(key)); });
      changedKeys = {};
      renderLine();
      clearNotes();
    }

    function payload() {
      var out = {};
      var n = parsedLimit();
      if (toggle.control.checked !== base.enabled) out.enabled = toggle.control.checked;
      if (n !== null && n !== base.limit) out.limit = n;
      return Object.keys(out).length ? out : null;
    }

    if (callbacks.stagedSubagents) {
      var staged = callbacks.stagedSubagents;
      if (staged.enabled !== undefined) setValue(ENABLED, staged.enabled);
      if (staged.limit !== undefined) setValue(LIMIT, staged.limit);
      callbacks.stagedSubagents = null;
    }

    return {
      setAgent: function (a, opts) {
        var next = storedOf(a);
        if (opts && opts.revert) {
          base = next;
          showValues();
          return;
        }
        var clean = KEYS.filter(function (key) { return !isKeyDirty(key); });
        base = next;
        clean.forEach(function (key) { setValue(key, stored(key)); });
        renderLine();
      },
      isDirty: isDirty,
      payload: payload,
      createValues: function () {
        var n = parsedLimit();
        return { subagents_enabled: toggle.control.checked, subagents_limit: n !== null ? n : lastValid };
      },
      validate: function () {
        if (toggle.control.checked && parsedLimit() === null) {
          field.setError(LIMIT_MESSAGE);
          return false;
        }
        field.setError(null);
        return true;
      },
      reconcile: function (values) {
        base = { enabled: !!values.enabled, limit: values.limit };
        showValues();
      },
      revert: showValues,
      setError: function (loc, message) {
        var parts = (loc || []).map(String);
        if (parts[parts.length - 1] !== 'limit') return false;
        field.setError(message);
        return true;
      },
      focusError: function () { limitInput.focus(); },
      current: current,
      stored: stored,
      setValue: setValue,
      rebase: rebase,
      isKeyDirty: isKeyDirty,
      showChanged: function (key) {
        changedKeys[key] = true;
        renderLine();
      },
      placeNote: placeNote,
      clearNotes: clearNotes,
      destroy: function () {
        destroyed = true;
        lineTimer = clearTimeout(lineTimer);
        host.textContent = '';
      }
    };
  }

  window.App.studio.renderSubagentsSection = renderSubagentsSection;
})();
