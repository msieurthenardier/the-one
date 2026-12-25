// App.studio.agentEditorConnectorsSave -- the connector half of the agent editor's Save
// (sortie 23 leg 3, DD16), split out of agent-editor-controller.js. A factory the controller
// calls once:
//
//   var conn = App.studio.agentEditorConnectorsSave.create({self, section})
//
// ctx (controller -> module): self, and section(), a CALL-TIME getter for the current mount's
// Connectors section handle (null with no editor open).
// handle:
//   capture()            the section's PUT payload when it holds a staged change, else null.
//                        Called at the start of a Save, before any request.
//   send(name, payload)  PUT /api/agents/{name}/connectors. Resolves (never rejects) with
//                        {ok: true, connectors} or {ok: false, message, loc}: a 409/422 is
//                        caught here, not by the editor's onSaveError_, so the agent half's
//                        post-save path (loadAll, renderEditor, the URL) always runs.
//   adopt(connectors, mounted)  after a successful PUT: the store and the controller's cache take
//                        the response, and the section reconciles to it (not with mounted false:
//                        the mounted section is another agent's). It is called BEFORE
//                        renderEditor: the patch path ends in checkDirty(), and a section
//                        still holding its staged choices would leave Save enabled.
//   settle(result)       a create's outcome: adopt on success, else revert the section.
//   revert()             drop the section's staged choices (a delete, a create's failure).
//   failureText(result, agentSaved)  the editor's message for a refused connector change.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  function create(ctx) {
    var self = ctx.self;

    function capture() {
      var section = ctx.section();
      return section && section.isDirty() ? section.payload() : null;
    }

    function send(name, payload) {
      return App.api.fetchJson('/api/agents/' + encodeURIComponent(name) + '/connectors', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      }).then(function (resp) {
        return { ok: true, connectors: (resp && resp.connectors) || [] };
      }, function (err) {
        var items = err && Array.isArray(err.detail) ? err.detail : [];
        var first = items.length ? items[0] : null;
        return {
          ok: false,
          message: items.length
            ? items.map(function (d) { return d.msg; }).join(' ')
            : ((err && err.message) || 'Request failed'),
          loc: first && Array.isArray(first.loc) ? first.loc : []
        };
      });
    }

    function adopt(connectors, mounted) {
      self._allConnectors = connectors;
      self._connectorsLoaded = true;
      // The Library list and every other reader follow the response (a prime also notifies).
      App.store.prime('connectors', connectors);
      var section = mounted === false ? null : ctx.section();
      if (section) section.reconcile(connectors);
    }

    function revert() {
      var section = ctx.section();
      if (section) section.revert();
    }

    function settle(result) {
      if (result && result.ok) adopt(result.connectors);
      else revert();
    }

    function failureText(result, agentSaved) {
      var msg = String(result.message || '').trim();
      return (agentSaved ? 'Saved the agent; connector changes were not saved: '
        : 'Connector changes were not saved: ') + msg;
    }

    return {
      capture: capture,
      send: send,
      adopt: adopt,
      settle: settle,
      revert: revert,
      failureText: failureText
    };
  }

  window.App.studio.agentEditorConnectorsSave = { create: create };
})();
