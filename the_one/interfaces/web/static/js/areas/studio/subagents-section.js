// App.studio.renderSubagentsSection -- the Sub-agents section of the agent editor's Tools tab
// (M41 F1 L3, DD15; mockup 4B). A switch ("Let this agent start sub-agents") and a limit field
// ("Running at once"), staged in the section and sent by the editor's Save through
// PUT /api/agents/{name}/subagents (agent-editor-extra-save.js). Neither control carries a
// data-field attribute, so the agent form's value walk never reads them; the editor's dirty
// state reads isDirty().
//
//   renderSubagentsSection(host, agent, callbacks) -> handle
//     host       the section's body div (the module appends to it; never the panel)
//     agent      the stored agent, or null in create mode (base values: off and 5)
//     callbacks  { onChange, stagedSubagents }
//                `stagedSubagents` is a PUT payload to re-apply once (a rename remounts the
//                editor under the new name while its sub-agent change failed to save); the
//                module clears it after applying, as the Connectors section does.
//
//   handle = { setAgent(agent, {revert}), isDirty(), payload(), validate(), reconcile({enabled,
//              limit}), revert(), setError(loc, msg), focusError(), destroy() }
//     payload()    only the keys that differ from the stored values (a bad limit is left out),
//                  or null when clean.
//     validate()   false, with the field's error showing, when the switch is on and the limit is
//                  not a whole number from 1 to 20; true otherwise. It never focuses (the caller
//                  calls focusError()).
//     setAgent     a clean section, or revert: true (Cancel), takes the agent's values; a staged
//                  change survives a plain patch (the stored values it is measured against
//                  still follow the patch).
//     reconcile    after a successful PUT: the response becomes the stored values.
//     setError     true when `loc` ends in `limit` (the message is on the field); false for any
//                  other loc, for the caller to show as the editor's error.
//
// With the switch off the limit field is disabled but keeps its value. Turning the switch off
// while the field holds text that is not a valid limit puts back the last valid value.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  var DEFAULT_LIMIT = 5;
  var MIN_LIMIT = 1;
  var MAX_LIMIT = 20;
  var LIMIT_MESSAGE = 'Enter a whole number from 1 to 20.';

  function storedOf(agent) {
    var limit = agent && Number.isInteger(agent.subagents_limit) ? agent.subagents_limit : DEFAULT_LIMIT;
    return { enabled: !!(agent && agent.subagents_enabled), limit: limit };
  }

  function renderSubagentsSection(host, agent, callbacks) {
    callbacks = callbacks || {};
    var ui = window.App.ui;
    var base = storedOf(agent);
    var lastValid = base.limit;
    var destroyed = false;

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
        changed();
      }
    });

    var field = ui.field({
      label: 'Running at once',
      control: limitInput,
      hint: 'More than this wait their turn. 1 to 20.'
    });

    host.appendChild(toggle.el);
    host.appendChild(field.el);

    function showValues(values) {
      toggle.setChecked(values.enabled);
      limitInput.value = String(values.limit);
      limitInput.disabled = !values.enabled;
      lastValid = values.limit;
      field.setError(null);
    }

    function payload() {
      var out = {};
      var n = parsedLimit();
      if (toggle.control.checked !== base.enabled) out.enabled = toggle.control.checked;
      if (n !== null && n !== base.limit) out.limit = n;
      return Object.keys(out).length ? out : null;
    }

    // A bad limit is staged text too: it is not the stored value, so it keeps Save on.
    function isDirty() {
      return toggle.control.checked !== base.enabled || parsedLimit() !== base.limit;
    }

    if (callbacks.stagedSubagents) {
      var staged = callbacks.stagedSubagents;
      if (staged.enabled !== undefined) {
        toggle.setChecked(staged.enabled);
        limitInput.disabled = !staged.enabled;
      }
      if (staged.limit !== undefined) {
        limitInput.value = String(staged.limit);
        lastValid = staged.limit;
      }
      callbacks.stagedSubagents = null;
    }

    return {
      setAgent: function (a, opts) {
        opts = opts || {};
        var stored = storedOf(a);
        if (opts.revert || !isDirty()) {
          base = stored;
          showValues(base);
        } else {
          base = stored;
        }
      },
      isDirty: isDirty,
      payload: payload,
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
        showValues(base);
      },
      revert: function () { showValues(base); },
      setError: function (loc, message) {
        var parts = (loc || []).map(String);
        if (parts[parts.length - 1] !== 'limit') return false;
        field.setError(message);
        return true;
      },
      focusError: function () { limitInput.focus(); },
      destroy: function () {
        destroyed = true;
        host.textContent = '';
      }
    };
  }

  window.App.studio.renderSubagentsSection = renderSubagentsSection;
})();
