// App.studio.agentEditorController -- the agent editor's controller (M31 F2 L03,
// DD1): renderEditor (the callback bag handed to App.studio.renderAgentEditor),
// setActiveTab, Cancel, Delete, Purge, Test provider, Save/Create and the
// FastAPI error extraction. Moved verbatim out of studio.js; a factory studio
// calls once in init:
//
//   var controller = App.studio.agentEditorController.create(ctx);
//
// ctx (studio -> module): self, state, editorEl, agentData (the agent-data
// handle), formData and picker (the agent-form-data / agent-model-picker
// handles), discardOpen, writeUrl, and list() -- a CALL-TIME getter for the
// agents-list handle, because the list is created after the controller (its
// selection calls renderEditor). The controller reaches the list only for
// replaceWithAgentsRoot / replaceWithAgent / focusNear / indexOf, through the
// local wrappers below.
//
// handle (module -> studio): renderEditor(agent), setActiveTab(tab, options),
// onSelfConfigChanged(updated) (M31 F2 L10a, DD9-3), deactivateSelfConfig() (M31 F2 L10c).
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.studio = window.App.studio || {};

  function create(ctx) {
    var self = ctx.self;
    var state = ctx.state;
    var editorEl = ctx.editorEl;
    var agentData = ctx.agentData;
    var collectFormData = ctx.formData.collectFormData;
    var getFormSnapshot = ctx.formData.getFormSnapshot;
    var checkDirty = ctx.formData.checkDirty;
    var wireEditorEvents = ctx.picker.wireEditorEvents;
    var discardOpen_ = ctx.discardOpen;
    var writeUrl_ = ctx.writeUrl;
    // The agents-list calls, resolved at call time (see the ctx header).
    function replaceWithAgentsRoot_() { ctx.list().replaceWithAgentsRoot(); }
    function replaceWithAgent_(agent) { ctx.list().replaceWithAgent(agent); }
    function focusAgentRowNear(index) { ctx.list().focusNear(index); }
    function visibleIndexOf(name) { return ctx.list().indexOf(name); }

    // F5 leg 03: renderEditor delegates to the agent-editor module which
    // builds the header + action cluster + tablist + three tab panels.
    // Per-tab render helpers populate the panels; the General tab is mounted
    // synchronously so existing form-field tests find their selectors
    // immediately.
    //
    // M31 F2 L06a: the editor mounts through a mount slot. The identity is (the
    // saved agent's name, create-or-edit): a new identity (another agent, create ->
    // edit, a rename, a delete) remounts the frame; the same identity (a Save
    // without a rename, a same-agent doSelect, Cancel) calls the handle's patch.
    // The slot's data is { key, token, handle, wireGen }.
    var slot = App.ui.util.mountSlot();

    function currentData_() {
      var cur = slot.current();
      return cur ? cur.data : null;
    }

    // The shell handle of the current mount (checkDirty reads it through ctx).
    function shell() {
      var d = currentData_();
      return d && d.handle ? d.handle.shell : null;
    }

    // Focus targets, re-resolved from the CURRENT mount each time they are read
    // (a rename remount and a Cancel both replace nodes).
    function editorTitleEl_() { var s = shell(); return s ? s.titleEl : null; }
    function saveBtnEl_() { var s = shell(); return s ? s.saveButton : null; }
    function cancelBtnEl_() { var s = shell(); return s ? s.cancelButton : null; }

    function setEditorError_(text) {
      var s = shell();
      if (s) s.setError(text);
    }

    // The Built-in tools tab handle of the current mount (null with no editor open).
    function toolsTab_() {
      var d = currentData_();
      return d && d.handle ? d.handle.tools || null : null;
    }

    // The MCP servers section handle of the current mount (null with no editor open).
    function mcpsTab_() {
      var d = currentData_();
      return d && d.handle ? d.handle.mcps || null : null;
    }

    // The Connectors section handle of the current mount (null with no editor open).
    function connectorsSection_() {
      var d = currentData_();
      return d && d.handle ? d.handle.connectors || null : null;
    }

    // The Sub-agents section handle of the current mount (null with no editor open).
    function subagentsSection_() {
      var d = currentData_();
      return d && d.handle ? d.handle.subagents || null : null;
    }

    // The two staged halves of Save (sortie 23 DD16, M41 DD15): the connectors and the
    // sub-agents PUTs, behind one adapter (agent-editor-extra-save.js).
    var extra_ = App.studio.agentEditorExtraSave.create({
      self: self,
      connectors: connectorsSection_,
      subagents: subagentsSection_
    });
    // Payloads the next MOUNT re-applies (a rename remounts the editor under the new name
    // while a half failed to save), {conn, sub}; renderEditor hands them to the new sections
    // through the bag's `stagedConnectors` and `stagedSubagents`, which they clear once applied.
    var pendingStaged_ = null;

    function setNameError_(text) {
      var d = currentData_();
      if (d && d.handle && d.handle.general) d.handle.general.setNameError(text);
    }

    // A failed save (the name refusal on the Name field, the rest in the header) is
    // handled by agent-editor-save-errors.js (M36 F2 L7 split).
    var saveErrors_ = App.studio.agentEditorSaveErrors.create({
      editorEl: editorEl,
      slot: slot,
      currentData: currentData_,
      setActiveTab: function (tab) { setActiveTab(tab); },
      setNameError: setNameError_,
      setEditorError: setEditorError_,
      toolsTab: toolsTab_,
      subagentsSection: subagentsSection_
    });
    var onSaveError_ = saveErrors_.onSaveError;

    // A liveness guard for an async callback: true while the mount it was taken
    // under is still the slot's current one AND no panel rebuild (patch, Cancel)
    // has replaced the DOM it reads.
    function liveGuard() {
      var d = currentData_();
      if (!d) return function () { return false; };
      var token = d.token;
      var gen = d.wireGen;
      return function () {
        var c = slot.current();
        return !!c && c.token === token && c.data.wireGen === gen;
      };
    }

    function destroyEditor() {
      slot.destroy();
    }

    // True from the start of a Save's request until its response has been handled
    // (a self-configuration refresh landing in between is left to the Save).
    var saveInFlight = false;

    var selfConfig_ = App.studio.agentEditorSelfConfig.create({
      self: self,
      state: state,
      getFormSnapshot: getFormSnapshot,
      checkDirty: checkDirty,
      currentData: currentData_,
      saveInFlight: function () { return saveInFlight; },
      list: function () { return ctx.list(); }
    });
    var recheckStoredNote_ = selfConfig_.recheckStoredNote;
    var onSelfConfigChanged = selfConfig_.onSelfConfigChanged;

    // An approved GleepGlorp change reaches the open editor (M36 F2 L7): the module owns its
    // listener, the notes and the clean/dirty apply; the controller only calls afterMount() and
    // clear() below.
    var follow_ = App.studio.agentEditorFollow.create({
      self: self,
      state: state,
      editorEl: editorEl,
      getFormSnapshot: getFormSnapshot,
      checkDirty: checkDirty,
      currentData: currentData_,
      saveInFlight: function () { return saveInFlight; },
      list: function () { return ctx.list(); },
      picker: ctx.picker,
      fetchAgent: agentData.fetchAgentFresh,
      refreshMcpSources: agentData.refreshMcpSourcesCache
    });

    // GleepGlorp's form fill (M36 F3 L6): writes unsaved edits into this editor and draws its notes.
    // The controller registers it (the drawer's applier reaches it through the module) and calls
    // afterMount() beside follow's, and clear() wherever the editor's values are reset.
    var fill_ = App.studio.agentEditorFill.create({
      self: self,
      state: state,
      editorEl: editorEl,
      getFormSnapshot: getFormSnapshot,
      checkDirty: checkDirty,
      currentData: currentData_,
      picker: ctx.picker,
      refreshMcpSources: agentData.refreshMcpSourcesCache,
      setActiveTab: function (tab) { setActiveTab(tab); }
    });

    function wire_(data, isCreate, agent) {
      data.wireGen += 1;
      var token = data.token;
      var gen = data.wireGen;
      var guard = function () {
        return slot.isCurrent(token) && data.wireGen === gen;
      };
      wireEditorEvents(isCreate, agent || {
        provider_config_id: self._allProviders.length > 0 ? self._allProviders[0].id : null,
        llm_model: ''
      }, guard);
    }

    // `opts.revert` marks a Cancel (the Tools tab drops its loaded override bodies).
    function renderEditor(agent, opts) {
      var isCreate = !agent;
      var key = isCreate ? 'create' : 'edit:' + agent.name;
      var cur = currentData_();
      var bag = buildCallbacks_(isCreate);
      if (cur && cur.key === key && cur.handle && cur.handle.shell.el.parentNode === editorEl) {
        pendingStaged_ = null; // a patch keeps its own staged state
        patchEditor_(cur, agent, bag, opts);
        return;
      }
      bag.stagedConnectors = pendingStaged_ && pendingStaged_.conn;
      bag.stagedSubagents = pendingStaged_ && pendingStaged_.sub;
      pendingStaged_ = null;
      state.tabHandle = null;
      var data = { key: key, token: null, handle: null, wireGen: 0, noteFields: null };
      data.token = slot.mount(function () {
        fill_.clear();
        if (data.handle) data.handle.destroy();
        data.handle = null;
        if (state.tabHandle) state.tabHandle = null;
      }, data);
      try {
        data.handle = App.studio.renderAgentEditor(editorEl, agent, self._allProviders, bag);
      } catch (err) {
        slot.release(data.token);
        throw err;
      }
      state.tabHandle = data.handle.tabs;
      // Wire field-level dirty tracking + provider-change side-effects. These run
      // AFTER the editor DOM is in place.
      wire_(data, isCreate, agent);
      // Dirty snapshot baseline; checkDirty re-derives Save, Cancel and the
      // unsaved caption from it (clean).
      state.snapshot = getFormSnapshot();
      checkDirty();
      follow_.afterMount();
      fill_.afterMount();
    }

    // The same-identity update (the leg's patch policy): the handle patches the
    // header, the load-error node and panels (General, Knowledge, MCPs and Tools patched, the other two rebuilt: the interim list), then the
    // picker is re-wired for the rebuilt General, the requested tab is selected if
    // it differs (a hydrate's pending tab) and the snapshot is reset.
    function patchEditor_(data, agent, bag, opts) {
      data.noteFields = null; // General's setAgent (inside patch) hides the note
      fill_.clear(); // a patch resets every value, so the fill's record and notes go
      data.handle.patch(agent, self._allProviders, bag, opts);
      wire_(data, !agent, agent);
      if (self._activeTab && data.handle.tabs.selected() !== self._activeTab) {
        data.handle.tabs.select(self._activeTab);
      }
      state.snapshot = getFormSnapshot();
      checkDirty();
      follow_.afterMount();
      fill_.afterMount();
    }

    // The callback bag is built by agent-editor-callbacks.js (M36 F2 L7 split). Every
    // handler is resolved at call time, so the bag keeps today's behaviour.
    var callbacks_ = App.studio.agentEditorCallbacks.create({
      self: self,
      agentData: agentData,
      writeUrl: function () { writeUrl_(); },
      onDelete: function (openerEl) { handleDeleteEditor(openerEl); },
      onPurge: function (revertFn) { handlePurgeHistory(revertFn); },
      save: function (isCreate) { save(isCreate); },
      cancel: function () { cancelEdit(); },
      setActiveTab: function (tab) { setActiveTab(tab); },
      testProvider: function () { return testProvider(); },
      onChange: function () { checkDirty(); recheckStoredNote_(); }
    });
    function buildCallbacks_(isCreate) { return callbacks_.build(isCreate); }

    // Named hook (M31 F2 L10c): the Self-configuration tab drops its copy-once token
    // when the tab stops being the shown one (a tab switch, or the Studio area
    // deactivating). No-op without a mounted self-configuration tab.
    function deactivateSelfConfig() {
      var d = currentData_();
      if (d && d.handle && d.handle.selfConfig && d.handle.selfConfig.deactivate) {
        d.handle.selfConfig.deactivate();
      }
    }

    // Named hooks (M33 F1 L8): the Routines tab polls only while it is the shown tab. Both
    // are null-safe and idempotent (the tab guards its own state).
    function activateSelfConfig() {
      var d = currentData_();
      if (d && d.handle && d.handle.selfConfig && d.handle.selfConfig.activate) d.handle.selfConfig.activate();
    }
    function activateRoutines() {
      var d = currentData_();
      if (d && d.handle && d.handle.routines && d.handle.routines.activate) d.handle.routines.activate();
    }
    function deactivateRoutines() {
      var d = currentData_();
      if (d && d.handle && d.handle.routines && d.handle.routines.deactivate) d.handle.routines.deactivate();
    }

    // setActiveTab — analogous to setActiveSection. Updates _activeTab,
    // calls the tab handle's activate (which swaps panel visibility +
    // aria-selected + roving tabindex), writes URL via _writeUrl unless
    // the caller opts out (hydrate path).
    function setActiveTab(tab, options) {
      options = options || {};
      var writeUrl = options.writeUrl !== false;
      // F8 L3: clear per-source selection when leaving the Tools tab so the
      // URL doesn't carry a stale /{source-id} when switching to another tab.
      if (tab !== 'tools') {
        self._selectedMcpAgentSourceId = null;
        self._pendingMcpAgentSourceId = null;
      }
      var prevTab = self._activeTab;
      var leftRoutines = self._activeTab === 'routines' && tab !== 'routines';
      var leftSelfConfig = self._activeTab === 'self-configuration' && tab !== 'self-configuration';
      self._activeTab = tab;
      // Leaving the Self-configuration tab clears a copy-once token still showing.
      if (leftSelfConfig) deactivateSelfConfig();
      if (leftRoutines) deactivateRoutines();
      if (tab === 'routines') activateRoutines();
      if (tab === 'self-configuration' && self._activeTab !== prevTab) activateSelfConfig();
      if (state.tabHandle && state.tabHandle.selected() !== tab) {
        state.tabHandle.select(tab);
      }
      if (writeUrl) writeUrl_();
    }

    // ── Action-cluster handlers ──────────────────────────────────────

    // Cancel discards in-progress edits and restores the editor to the
    // current agent's saved state. On an open agent the button only fires
    // when dirty (disabled by checkDirty otherwise), so no extra guard.
    function cancelEdit() {
      if (self._createMode) {
        // Create-form Cancel (M25 F3 L3, DD8): there is no saved state to
        // revert to. The button is enabled from first render, so this runs on
        // a pristine form as well as a dirty one, and assumes neither: the
        // studio discard teardown runs first, then a bypass go() (the user
        // already chose to discard) REPLACES the create entry with the Agents
        // root, so Back never lands on a stale create form. Focus: there is
        // no row of its own, so the list's tab stop (the nearest row), else
        // "New".
        discardOpen_();
        replaceWithAgentsRoot_();
        focusAgentRowNear(0);
        return;
      }
      if (self._selectedAgent) {
        var cancelTok = App.focusAfter.begin(cancelBtnEl_());
        follow_.clear(self._selectedAgent.name);
        fill_.clear();
        renderEditor(self._selectedAgent, { revert: true });
        state.dirty = false;
        checkDirty();
        App.focusAfter.restore(cancelTok, editorTitleEl_);
      }
    }

    // Editor's Delete (General's danger zone): one click opens the confirmation dialog
    // (agent-delete-dialog.js, sortie 20); nothing is armed. The dialog sends the DELETE and
    // calls onDeleted with the response, so the navigation and flash below also run when
    // Escape closed the dialog while the request was in flight.
    function handleDeleteEditor(openerEl) {
      var name = self._selectedAgent ? self._selectedAgent.name : null;
      if (!name) return;
      // DD8 focus: the deleted row's visible index, read BEFORE the request
      // (the row is about to leave the list).
      var rowIndex = visibleIndexOf(name);
      App.studio.agentDeleteDialog.open({
        name: name,
        opener: openerEl,
        onDeleted: function (resp) { afterDelete(name, rowIndex, resp); }
      });
    }

    function afterDelete(name, rowIndex, resp) {
      App.store.invalidate('sessions');
      App.store.invalidate('agents');
      self._selectedAgent = null;
      extra_.revert(); // the sections' staged changes go with the agent
      state.dirty = false;
      Promise.resolve(agentData.loadAll())
        .then(function () {
          // Post-delete navigation (M25 F3 L3, DD8): replace the deleted
          // agent's entry with the Agents root -- the empty detail state,
          // announced as "Agents" -- never another agent. The deleted
          // agent's editor is torn down first (vanish path). Focus goes to
          // the nearest surviving row (the next, else the previous), else
          // "New".
          discardOpen_();
          replaceWithAgentsRoot_();
          focusAgentRowNear(rowIndex);
          App.ui.flash(App.studio.agentDeleteDialog.flashText(name, (resp && resp.chats_deleted) || 0));
        })
        .catch(function (err) {
          // The agent is already gone; only the list refresh failed.
          App.ui.flash((err && err.message) || 'Delete failed', { error: true });
        });
    }

    // Purge chat history (M13 F2 leg 02). Mirrors handleDeleteEditor's
    // arm-then-fire (the danger zone's first row since M33 F4), but DELETEs the agent's chat
    // SESSIONS (not the agent) and KEEPS the agent selected — no
    // loadAll()/selectAgent/renderEmptyEditor. On success the deleted count is
    // flashed in place; on transport failure the armed button reverts and an
    // error flash shows. Reads self._selectedAgent.name (like
    // handleDeleteEditor).
    function handlePurgeHistory(revertFn) {
      var name = self._selectedAgent ? self._selectedAgent.name : null;
      if (!name) return;
      fetch('/api/agents/' + encodeURIComponent(name) + '/chat/sessions', { method: 'DELETE' })
        .then(function (r) {
          if (!r.ok) return r.json().then(function (e) { throw new Error(e.detail || 'Purge failed'); });
          return r.json();
        })
        .then(function (body) {
          var n = body && typeof body.deleted === 'number' ? body.deleted : 0;
          // The agent's sessions are gone (M25 F4 L1, DD4).
          App.store.invalidate('sessions');
          // The confirm helper leaves the button armed after a commit: return it to "Purge now"
          // (the agent stays selected, so the same button is used again).
          revertFn();
          App.ui.flash('Deleted ' + n + ' chat' + (n === 1 ? ' and its history.' : 's and their history.'));
        })
        .catch(function (err) {
          revertFn();
          App.ui.flash((err && err.message) || 'Purge failed', { error: true });
        });
    }

    // Test provider — POST /api/providers/{id}/test with empty body.
    // Reads the LIVE #studio-provider value (NOT cfg.provider_config_id)
    // so unsaved provider changes are testable.
    function testProvider() {
      var providerSelect = editorEl.querySelector('#studio-provider');
      var d = currentData_();
      var general = d && d.handle ? d.handle.general : null;
      function show(state, text) { if (general) general.setTestResult(state, text); }
      if (!providerSelect || !providerSelect.value) {
        show('danger', 'No provider selected');
        return;
      }
      var providerId = providerSelect.value;
      // M31 F2 L06a: a response for a mount (or a panel build) that has since gone
      // writes nothing. General is patched, not rebuilt, so a patch/Cancel (a new
      // wireGen) also drops a result still in flight.
      var live = liveGuard();
      show('pending', 'Testing\u2026');
      fetch('/api/providers/' + encodeURIComponent(providerId) + '/test', { method: 'POST' })
        .then(function (r) {
          return r.json().then(function (body) { return { ok: r.ok, body: body }; });
        })
        .then(function (res) {
          if (!live()) return;
          var detail = (res.body && res.body.detail) || '';
          var isOk = res.ok && res.body && res.body.status === 'ok';
          show(isOk ? 'success' : 'danger', detail || (isOk ? 'Provider test ok' : 'Provider test failed'));
          if (isOk) {
            App.ui.flash(detail || 'Provider test ok');
          } else {
            App.ui.flash(detail || 'Provider test failed', { error: true });
          }
        })
        .catch(function (err) {
          if (!live()) return;
          var msg = (err && err.message) || 'Network error';
          show('danger', msg);
          App.ui.flash(msg, { error: true });
        });
    }

    // ── Save ─────────────────────────────────────────────────────────

    // Focus after an in-place action (M25 F6 L1b, DD2): the title and the Save
    // button are re-resolved from the current mount when the focus timer fires
    // (editorTitleEl_ / saveBtnEl_, above).

    // M31 F4 L05c: a Save is refused, before any request, while an override field
    // holds a value that cannot be saved (a number that is not whole). The editor
    // error names the tool and the field; the tool's Overrides panel is opened and
    // the field focused. The field's own error is already live (App.toolConfigFields).
    function refuseBlockingOverride_(blocking) {
      setEditorError_(
        'Can’t save: ' + blocking.tool + ', ' + blocking.label + '. ' + blocking.message
      );
      var panel = blocking.control.closest('details');
      if (panel) panel.open = true;
      blocking.control.focus();
    }

    function save(isCreate) {
      // Squawk 0090 -- belt-and-braces behind the disabled Save button (a
      // keyboard/script-driven click, or a save that races the in-flight
      // fresh-agent fetch, still reaches here). Refuse rather than PUT a body
      // whose `disabled_tools` was unioned from a possibly-pre-rename cached
      // agent. The header already says why; a new error would replace that line.
      if (!isCreate && self._selectedAgentLoaded === false) return;
      setNameError_(null);
      setEditorError_('');
      var data = collectFormData();
      var blocking = ctx.formData.blockingError();
      if (blocking) {
        refuseBlockingOverride_(blocking);
        return;
      }
      if (!extra_.validate()) return; // a bad sub-agents limit: its field says so, no request
      var focusTok = App.focusAfter.begin(saveBtnEl_());
      // The mount this Save was started from: a response that lands after it was
      // torn down (a discard, another agent) must not render into the new one.
      var saveSlotTok = currentData_() ? currentData_().token : null;

      if (isCreate) {
        if (!data.name || !data.name.trim()) {
          setNameError_('Name is required.');
          return;
        }
        // Create turns into the saved agent's editor asynchronously (doSelect's
        // fetches): park the restore; doSelect's final mount flushes it.
        App.focusAfter.defer(focusTok, editorTitleEl_);
        // Save-create staleness (the knowledge-base create form's
        // stillOnCreate() pattern): the user may move on while the POST or
        // the list reload that follows it is in flight. This form is still
        // the open item while no teardown has run since Save (closeOpenItem
        // bumps editorGen) and the router still shows the create route.
        saveInFlight = true;
        var createGen = state.editorGen;
        var onThisForm = function () {
          var cur = App.router.current();
          return createGen === state.editorGen && !!cur && cur.route === 'agents/~new';
        };
        // DD16: the connectors' staged choices go out after the create (the agent has to exist
        // first), a refusal a flash on it; the sub-agents values go in the POST (sortie 37).
        var createExtras = extra_.capture(true);
        App.api.fetchJson('/api/agents', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(extra_.createBody(data))
        })
          .then(function (created) {
            App.store.invalidate('agents');
            if (slot.isCurrent(saveSlotTok)) extra_.adoptCreated(created); // never another agent's
            var sending = createExtras.any
              ? extra_.send(created.name, createExtras) : Promise.resolve(null);
            return sending.then(function (extraResult) { return [created, extraResult]; });
          })
          .then(function (pair) {
            var created = pair[0];
            var extraResult = pair[1];
            var extraFailed = !!extraResult && extraResult.failed;
            extra_.settle(extraResult);
            // Still on the form: it is now a saved agent awaiting its route,
            // so clear its flags -- only then, since `dirty` is one flag
            // shared by every studio editor and a re-entered create form owns
            // `_createMode`.
            var stayed = onThisForm() && self._createMode;
            if (stayed) {
              state.dirty = false;
              self._createMode = false;
            }
            var createdFlash = function () {
              if (extraFailed) {
                App.ui.flash(extra_.failureText(extraResult, 'Agent created; '), { error: true });
              } else {
                showFlash('Agent created');
              }
            };
            return agentData.loadAll().then(function () {
              // The list has the new row either way (loadAll re-rendered it).
              // Open the agent only for a user still on this form with no
              // leave decision pending: a bypass replace would otherwise pull
              // someone who moved on (another agent, the Agents root, another
              // destination) onto the new agent.
              if (!stayed || !onThisForm() || App.router.isDeciding()) {
                App.focusAfter.defer(null);
                if (extraFailed) createdFlash(); // shown whether or not the operator stayed
                return;
              }
              var found = null;
              for (var i = 0; i < self._agents.length; i++) {
                if (self._agents[i].name === created.name) { found = self._agents[i]; break; }
              }
              // Save-create: replace the create route's history entry with
              // the new agent's route (no new entry).
              if (found) replaceWithAgent_(found);
              createdFlash();
            });
          })
          .catch(function (err) {
            onSaveError_(err, slot.isCurrent(saveSlotTok));
            App.focusAfter.defer(null);
            App.focusAfter.restore(focusTok, saveBtnEl_);
          })
          .then(function () { saveInFlight = false; });
      } else {
        // The operator may open another agent while this Save is in flight: its editor, its
        // selection and the dirty flag are then not this Save's to write.
        var savedAgent = self._selectedAgent;
        var sameAgent = function () {
          return !!self._selectedAgent && self._selectedAgent.name === savedAgent.name;
        };
        var oldName = self._selectedAgent.name;
        var requestedName = (data.name || '').trim();
        if (!requestedName) {
          setNameError_('Name is required.');
          return;
        }
        // F4 L02 functional batch — rename support. If the user changed
        // the Name field on an existing agent, POST to the rename
        // endpoint FIRST so the PUT save can target the new PK. On
        // rename failure, abort and surface the error; do NOT proceed
        // with the PUT (the operator can re-try or revert the name
        // input).
        saveInFlight = true;
        // DD16: the Connectors and Sub-agents sections' staged changes, captured before any
        // request. An extras-only change (the form is exactly as loaded, so no rename either)
        // skips the agent PUT, so an unrelated refusal of the agent's own fields cannot block it.
        var extras = extra_.capture();
        var formChanged = JSON.stringify(data) !== state.snapshot;
        var extrasOnly = extras.any && !formChanged;
        var extraResult = null;
        var renamed_ = false;
        var renamePromise;
        var effectiveName;
        if (requestedName !== oldName) {
          renamed_ = true;
          effectiveName = requestedName;
          renamePromise = App.api.fetchJson('/api/agents/' + encodeURIComponent(oldName) + '/rename', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ new_name: requestedName })
          })
            .then(function (renamed) {
              App.store.invalidate('agents');
              // A rename re-points chat_sessions.agent_name (M25 F4 L1, DD4).
              App.store.invalidate('sessions');
              // ...and the connector bindings that named the agent.
              App.store.invalidate('connectors');
              // Re-bind the in-closure "currently-editing" name so the
              // subsequent PUT targets the new PK and so the area's
              // URL state serialization reflects the rename.
              if (sameAgent()) self._selectedAgent = renamed;
              savedAgent = renamed;
              return renamed;
            });
        } else {
          effectiveName = oldName;
          renamePromise = Promise.resolve(null);
        }

        renamePromise
          .then(function () {
            data.name = effectiveName;
            if (extrasOnly) return savedAgent;
            return App.api.fetchJson('/api/agents/' + encodeURIComponent(effectiveName), {
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(data)
            });
          })
          .then(function (updated) {
            // The connector and sub-agent halves (the new name after a rename), each caught
            // in the adapter: the post-save path below runs for the agent fields that did save.
            if (!extras.any) return updated;
            return extra_.send(effectiveName, extras).then(function (res) {
              extraResult = res;
              return updated;
            });
          })
          .then(function (updated) {
            App.store.invalidate('agents');
            var extraFailed = !!extraResult && extraResult.failed;
            // Reconcile BEFORE renderEditor: its patch path ends in checkDirty(), and a
            // section still holding its staged choices would leave Save enabled.
            var refreshed = Promise.resolve();
            var mounted = slot.isCurrent(saveSlotTok) && sameAgent();
            if (extraResult) extra_.adopt(extraResult, mounted);
            // A rename remounts the editor: a failed half is re-applied to the new mount through
            // the bag, and the rows this agent owns changed name, so take the fresh list.
            if (mounted && extraFailed && renamed_) {
              pendingStaged_ = extra_.staged(extras, extraResult);
            }
            if (renamed_ && !extra_.connectorsAdopted(extraResult)) {
              refreshed = agentData.refreshConnectorsCache();
            }
            if (mounted) state.dirty = extraFailed;
            if (sameAgent()) self._selectedAgent = updated;
            return refreshed.then(function () { return agentData.loadAll(); }).then(function () {
              var found = null;
              for (var i = 0; i < self._agents.length; i++) {
                if (self._agents[i].name === updated.name) { found = self._agents[i]; break; }
              }
              if (found && !(slot.isCurrent(saveSlotTok) && sameAgent())) {
                // The editor this Save came from is gone: nothing to re-render.
                showFlash('Agent saved');
              } else if (found) {
                // kb-studio-round-trip remediation FIX 2 (FINDING 7,
                // 2026-09-18): `loadAll()` repopulates `self._agents` from
                // the LIST route, which deliberately omits `kb_tool_names`
                // (L2-D5, to avoid an N+1 read on every page load) — so
                // `found` structurally cannot carry it. `updated` is the
                // PUT response, which DOES carry it (same single-agent
                // shape `GET /api/agents/{name}` returns). Merge it forward
                // rather than discarding it in favour of the list object,
                // or an attached row would regress to the unattached
                // placeholder immediately after every save.
                found.kb_tool_names = updated.kb_tool_names;
                // Likewise the per-agent MCP tool lists (the list route has none).
                found.mcp_tool_cache = updated.mcp_tool_cache;
                self._selectedAgent = found;
                follow_.clear(found.name);
                fill_.clear();
                renderEditor(found);
                App.focusAfter.restore(focusTok, editorTitleEl_);
                if (extraFailed) {
                  // The staged change is still on its section (patched in place, or handed
                  // to the rebuilt mount after a rename): name the row, keep Save enabled.
                  var failText = extra_.showFailures(extraResult, extrasOnly ? '' : 'Saved the agent; ');
                  checkDirty();
                  setEditorError_(failText);
                }
                if (!(extrasOnly && extraFailed)) showFlash('Agent saved');
                // Rewrite the URL so refresh / back-button targets the
                // new agent name (the area's URL keys on
                // _selectedAgent.name; writeUrl_ re-serializes).
                if (typeof writeUrl_ === 'function') writeUrl_();
              } else {
                // Save→delete race (F1 debrief): a concurrent DELETE removed
                // this agent between the PUT resolving and loadAll(). Without
                // this fallback the block silently no-ops, stranding a stale
                // editor for a now-gone agent. Like a delete (M25 F3 L3, DD8),
                // it lands on the Agents root, never on another agent.
                self._selectedAgent = null;
                discardOpen_();
                replaceWithAgentsRoot_();
              }
            });
          })
          .catch(function (err) {
            onSaveError_(err, slot.isCurrent(saveSlotTok));
            App.focusAfter.restore(focusTok, saveBtnEl_);
          })
          .then(function () {
            saveInFlight = false;
            pendingStaged_ = null; // never left for an unrelated later mount
          });
      }
    }

    // ── Helpers ──────────────────────────────────────────────────────

    var showFlash = function (msg) { App.ui.flash(msg); };

    // The open editor follows a fresh agents list for its NOTICES only (sortie 07 L05,
    // DD2/AC2): the studio `agents` subscription passes the selected agent's notices,
    // never any form value, so an unsaved edit is kept.
    function setNotices_(name, notices) {
      var d = currentData_();
      if (!d || !d.handle || !d.handle.setNotices) return;
      if (d.handle.agentName !== name) return;
      d.handle.setNotices(notices || []);
    }

    return {
      setNotices: setNotices_,
      renderEditor: renderEditor,
      setActiveTab: setActiveTab,
      deactivateSelfConfig: deactivateSelfConfig,
      activateSelfConfig: activateSelfConfig,
      activateRoutines: activateRoutines,
      deactivateRoutines: deactivateRoutines,
      destroyEditor: destroyEditor,
      onSelfConfigChanged: onSelfConfigChanged,
      shell: shell,
      toolsTab: toolsTab_,
      mcpsTab: mcpsTab_,
      connectorsSection: connectorsSection_,
      subagentsSection: subagentsSection_
    };
  }

  window.App.studio.agentEditorController = { create: create };
})();
