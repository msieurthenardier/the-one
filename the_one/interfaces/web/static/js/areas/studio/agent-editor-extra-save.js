// App.studio.agentEditorExtraSave -- the two staged halves of the agent editor's Save that are
// sent beside the agent's own PUT (M41 F1 L3, DD15): the Connectors section (the existing
// agentEditorConnectorsSave, left as it is) and the Sub-agents section (a PUT to
// /api/agents/{name}/subagents). One adapter behind the calls the controller makes, so the
// controller stays small. A factory the controller calls once:
//
//   var extra = App.studio.agentEditorExtraSave.create({self, connectors, subagents})
//
// ctx (controller -> module): self, and connectors() / subagents(), CALL-TIME getters for the
// current mount's section handles (null with no editor open).
// handle:
//   validate()                 false when the Sub-agents section holds a limit that cannot be
//                              saved: its field shows the message and takes focus. Called first,
//                              before any request.
//   capture(isCreate)          {conn, sub, any}: each half's PUT payload when it holds a staged
//                              change, else null. Called before any request. A create never holds
//                              the sub-agents half: its values go in the POST (createBody).
//   createBody(data)           the form data plus the section's two values, a new object (never
//                              merged into the form data: it feeds the baseline and the PUT).
//   adoptCreated(agent)        the created agent's values become the section's stored values.
//   send(name, captured)       sends connectors, then sub-agents (each only when captured).
//                              Resolves (never rejects) with {conn, sub, failed}; each half is
//                              null when not sent, else {ok: true, ...} or {ok: false, message, ...}.
//                              The halves are independent: one failing does not stop the other.
//   adopt(result, mounted)     after a send: each half that succeeded reconciles its section
//                              (BEFORE renderEditor: its patch path ends in checkDirty(), and a
//                              section still holding its staged values would leave Save enabled).
//                              mounted false (the Save's editor is gone): no section is written,
//                              only the connectors cache.
//   settle(result)             a create's outcome: adopt a half that succeeded, revert the rest.
//   revert()                   drop both sections' staged changes (a delete).
//   connectorsAdopted(result)  true when the connectors half succeeded (its cache is current).
//   staged(captured, result)   the failed halves' payloads {conn, sub} for a rename's remount.
//   failureText(result, prefix)  the editor's message for the failed halves: `prefix` is ''
//                              (the message starts a sentence), 'Saved the agent; ' or
//                              'Agent created; '.
//   showFailures(result, prefix)  shows each failed half's error on its own section, then
//                              returns failureText.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  function create(ctx) {
    var conn = App.studio.agentEditorConnectorsSave.create({
      self: ctx.self,
      section: ctx.connectors
    });

    function subSection() { return ctx.subagents ? ctx.subagents() : null; }

    function validate() {
      var section = subSection();
      if (!section || section.validate()) return true;
      section.focusError();
      return false;
    }

    function capture(isCreate) {
      var sub = subSection();
      var subPayload = !isCreate && sub && sub.isDirty() ? sub.payload() : null;
      var connPayload = conn.capture();
      return { conn: connPayload, sub: subPayload, any: !!connPayload || !!subPayload };
    }

    function createBody(data) {
      var sub = subSection();
      return Object.assign({}, data, sub ? sub.createValues() : null);
    }

    function adoptCreated(agent) {
      var sub = subSection();
      if (sub) sub.reconcile({ enabled: agent.subagents_enabled, limit: agent.subagents_limit });
    }

    function sendSub(name, payload) {
      return App.api.fetchJson('/api/agents/' + encodeURIComponent(name) + '/subagents', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      }).then(function (resp) {
        return { ok: true, values: { enabled: !!(resp && resp.enabled), limit: resp && resp.limit } };
      }, function (err) {
        var mapped = App.api.fieldErrors(err, ['enabled', 'limit']);
        var parts = Object.keys(mapped.fields).map(function (k) { return mapped.fields[k]; });
        if (mapped.text) parts.push(mapped.text);
        return { ok: false, message: parts.join(' '), limit: mapped.fields.limit || null };
      });
    }

    function send(name, captured) {
      var result = { conn: null, sub: null, failed: false };
      var first = captured.conn ? conn.send(name, captured.conn) : Promise.resolve(null);
      return first.then(function (connResult) {
        result.conn = connResult;
        return captured.sub ? sendSub(name, captured.sub) : null;
      }).then(function (subResult) {
        result.sub = subResult;
        result.failed = !!(result.conn && !result.conn.ok) || !!(subResult && !subResult.ok);
        return result;
      });
    }

    function adopt(result, mounted) {
      var own = mounted !== false;
      if (result.conn && result.conn.ok) conn.adopt(result.conn.connectors, own);
      if (own && result.sub && result.sub.ok) {
        var section = subSection();
        if (section) section.reconcile(result.sub.values);
      }
    }

    function revertSub() {
      var section = subSection();
      if (section) section.revert();
    }

    function settle(result) {
      if (!result) return;
      adopt(result);
      if (result.conn && !result.conn.ok) conn.revert();
      if (result.sub && !result.sub.ok) revertSub();
    }

    function revert() {
      conn.revert();
      revertSub();
    }

    function staged(captured, result) {
      return {
        conn: result.conn && !result.conn.ok ? captured.conn : null,
        sub: result.sub && !result.sub.ok ? captured.sub : null
      };
    }

    function sentence(text) {
      text = String(text || '').trim();
      return /[.!?]$/.test(text) ? text : text + '.';
    }

    // Each failed half's error on its own section (the staged change is still there).
    function markFailures(result) {
      var section = ctx.connectors();
      if (result.conn && !result.conn.ok && section) section.setError(result.conn.loc, result.conn.message);
      var sub = subSection();
      if (result.sub && !result.sub.ok && sub && result.sub.limit) {
        sub.setError(['limit'], result.sub.limit);
        // The server refused the limit: focus goes to the field, as for the browser's own
        // check. The focus-after restore (a setTimeout 0) then finds focus not lost and stands down.
        sub.focusError();
      }
    }

    function failureText(result, prefix) {
      var parts = [];
      if (result.conn && !result.conn.ok) {
        parts.push({
          lead: 'connector changes were not saved: ', text: String(result.conn.message || '').trim()
        });
      }
      if (result.sub && !result.sub.ok) {
        parts.push({ lead: 'sub-agent settings were not saved: ', text: result.sub.message });
      }
      var first = parts[0];
      var lead = prefix ? prefix + first.lead : first.lead.charAt(0).toUpperCase() + first.lead.slice(1);
      var out = lead + first.text;
      if (parts.length > 1) {
        var second = parts[1];
        out = lead + sentence(first.text) + ' ' +
          second.lead.charAt(0).toUpperCase() + second.lead.slice(1) + second.text;
      }
      return out;
    }

    return {
      validate: validate,
      capture: capture,
      createBody: createBody,
      adoptCreated: adoptCreated,
      send: send,
      adopt: adopt,
      settle: settle,
      revert: revert,
      connectorsAdopted: function (result) { return !!(result && result.conn && result.conn.ok); },
      staged: staged,
      failureText: failureText,
      showFailures: function (result, prefix) {
        markFailures(result);
        return failureText(result, prefix);
      }
    };
  }

  window.App.studio.agentEditorExtraSave = { create: create };
})();
