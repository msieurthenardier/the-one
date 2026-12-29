// App.chat.transcript -- the message log: addMsg and the scroll pin, history replay, the
// model-loading line, tool bubbles, delivered tool results and the notice lines (M31 F6 L02,
// split out of areas/chat.js; M31 F6 L05c moved it onto the control library: App.ui.message
// and its attribution, App.ui.thinking and App.ui.notice).
//
// A turn's work (narration, thinking, tool calls) and its replay live in App.chat.turnWork
// (Sortie 16 L02); this module builds the reply bubble, the chart and widget draws and the
// markdown seam (renderMarkdown) it uses.
// clearLog() is the one log wipe: it drops every handle the old log held (the turn groups,
// model loading, widget cards), so no timer survives a conversation change.
(function () {
  'use strict';
  window.App = window.App || {};
  window.App.chat = window.App.chat || {};

  // The prefix the server puts on a failed turn's `system` frame (app.py).
  var AGENT_ERROR_PREFIX = 'Agent error: ';

  // An ISO timestamp as the operator-zone clock time ("3:45 PM", DD14); '' for a falsy or
  // invalid value (the attribution then renders no time).
  function fmtTs(ts) {
    if (!ts) return '';
    var d = new Date(ts);
    if (isNaN(d.getTime())) return '';
    return window.App.time.formatClock(d);
  }

  function create(ctx) {
    var state = ctx.state;
    var messagesEl = ctx.messagesEl;

    // M08 F6 L06 HAT fix: smart-scroll. Only auto-scroll to the bottom when
    // the user is already near it; if they've scrolled up to read history,
    // leave them where they are so an incoming chunk/message doesn't yank
    // them back down. Threshold is generous enough to absorb a single new
    // message bubble's height (typical ~40-80px) so a user who WAS at the
    // bottom stays pinned after an event.
    var SCROLL_PIN_THRESHOLD = 80;
    function isPinned() {
      return messagesEl.scrollHeight - messagesEl.scrollTop - messagesEl.clientHeight <= SCROLL_PIN_THRESHOLD;
    }
    function scrollToBottomIfPinned() {
      if (isPinned()) {
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }
    }
    // M35 F1 L2 (AC10): for later layout (a chart's first draw, a width change) the pinned state
    // cannot be re-measured, because the content already grew. The flag is true after content was
    // inserted while pinned and false once the reader scrolls away from the bottom.
    var pinnedFlag = true;
    // A hidden box (a narrow window showing the list pane) has no height and may report a reset
    // scroll position: that is not the reader leaving the bottom, so it never clears the flag.
    messagesEl.addEventListener('scroll', function () {
      if (!messagesEl.clientHeight) return;
      pinnedFlag = isPinned();
    });
    function onChartLayout() {
      if (pinnedFlag) messagesEl.scrollTop = messagesEl.scrollHeight;
    }
    // Sortie 21 L1: a pinned transcript stays pinned when its box reappears or resizes (the chat
    // pane shown after the list, a composer height change). Disconnected by destroy(), never by
    // clearLog (which runs on every conversation change).
    var resizeObserver = null;
    if (typeof ResizeObserver === 'function') {
      resizeObserver = new ResizeObserver(function () {
        if (messagesEl.clientHeight) onChartLayout();
      });
      resizeObserver.observe(messagesEl);
    }
    function destroy() {
      if (resizeObserver) { resizeObserver.disconnect(); resizeObserver = null; }
    }
    // The one shared role=status node the "Copy reply" confirmations announce in (it lives
    // outside the role=log message list, so the confirmation is not read as a new message).
    function liveEl() { return ctx.copyLiveEl; }
    // Code-block copy confirmations announce in the same shared node.
    // Charts draw from ```chart blocks in assistant replies only (M35 F1 L2, DD6).
    function drawChart(source, meta) {
      return App.ui.chart.block(source, { closed: meta.closed, testid: 'chat-chart', onLayout: onChartLayout });
    }

    // Widgets draw from ```widget blocks in assistant replies only (M35 F2 L6, DD1, DD7, DD9).
    // The attribution name of the reply being rendered: a history replay sets it (null for no
    // agent); live replies use the chat's agent. (Also: the sub-agent view builds its own
    // transcript over a view-only context, areas/chat/subagent-view.js.)
    var historyAgent;
    function widgetAgentName() {
      if (historyAgent !== undefined) return historyAgent;
      return state.currentAgentName || null;
    }
    // FNV-1a over UTF-16 code units, 8 hex digits: a short, stable, non-cryptographic key part.
    function fnv1a(s) {
      var h = 0x811c9dc5;
      for (var i = 0; i < s.length; i++) {
        h ^= s.charCodeAt(i);
        h = Math.imul(h, 0x01000193) >>> 0;
      }
      return ('00000000' + h.toString(16)).slice(-8);
    }
    // Every handle drawWidget returned, so clearLog can destroy a card that was built in a
    // fragment and cleared before it was ever connected (sweep() alone would miss it).
    var widgetHandles = [];
    // hash -> how many CLOSED widgets with that source this log has drawn (resets in clearLog).
    var widgetSeen = Object.create(null);
    // INVARIANT: drawWidget is never called from a render whose fragment is thrown away. Every
    // text is rendered once, by the turn-work module (narration when its group opens, the reply
    // when it lands), so the counter below stays equal between a live reply and its reload.
    function drawWidget(source, meta) {
      var hash = fnv1a(source);
      var n = widgetSeen[hash] || 0;
      var closed = meta.closed !== false;
      var sid = ctx.chatState.boundId() || ctx.chatState.activeId() || '';
      var handle = App.ui.widget({
        source: source,
        closed: closed,
        agentName: widgetAgentName(),
        testid: 'chat-widget',
        key: sid + ':' + hash + ':' + n
      });
      if (closed) widgetSeen[hash] = n + 1;
      if (!handle) return null;
      widgetHandles.push(handle);
      return handle.el;
    }
    // An `image` fence whose body is exactly one stored-image id draws the preview card (docs/
    // image-format.md); any other body, or a fence that never closed, stays a code well (null).
    var IMAGE_ID_RE = /^img_[0-9a-f]{16}$/;
    function drawImage(source, meta) {
      if (meta && meta.closed === false) return null;
      var id = String(source == null ? '' : source).trim();
      if (!IMAGE_ID_RE.test(id)) return null;
      var sid = ctx.chatState.boundId() || ctx.chatState.activeId() || '';
      return App.ui.toolImage({ sessionId: sid, imageId: id, testid: 'chat-image',
        onLayout: onChartLayout }).el;
    }
    function mdOpts() {
      return {
        copyLiveEl: ctx.copyLiveEl,
        codeBlockRenderers: { chart: drawChart, widget: drawWidget, image: drawImage }
      };
    }
    // The markdown fragment for a turn's narration (charts and widgets draw through the
    // transcript, so the widget key counter stays here).
    function renderMarkdown(text) {
      return App.markdown.render(text, mdOpts());
    }

    // The side of a bubble's attribution: a peer-attributed user bubble aligns left (M11 F06
    // L04), an operator-typed one right, every other bubble left.
    function sideFor(role, opts) {
      if (opts.peerName) return 'peer';
      return role === 'user' ? 'you' : 'agent';
    }

    // addMsg(cls, text, attribution, opts): `cls` is the role, optionally followed by 'api'
    // (an API-injected user message) or 'error' (a failed tool result), as the callers have
    // always spelled it. opts: ts, visibility, peerName, suffix (App.ui.message.attribution's).
    function addMsg(cls, text, attribution, opts) {
      App.perf.mark('addMsg:start');
      // Sampled BEFORE the insert: a chart can add more than the pin threshold at once.
      var wasPinned = isPinned();
      opts = opts || {};
      var tokens = cls.split(' ');
      var role = tokens[0];
      var msg = App.ui.message({
        role: role,
        source: tokens.indexOf('api') !== -1 ? 'api' : null,
        tone: tokens.indexOf('error') !== -1 ? 'error' : null,
        body: role === 'assistant' ? App.markdown.render(text, mdOpts()) : null,
        text: role === 'assistant' ? null : text,
        visibility: opts.visibility,
        visibilityStyle: App.ui.message.visibilityStyles.chip,
        peerName: opts.peerName,
        marker: opts.marker || null,
        testid: 'message'
      });
      if (opts.routineId) msg.el.setAttribute('data-routine-id', String(opts.routineId));
      // The proposal cards stop their placement walk at a user bubble (M36 F2 L6).
      if (role === 'user') msg.el.setAttribute('data-role', 'user');
      if (role === 'user') dropContinue();
      // M36 F3 L4: the page line is a sibling above the bubble, never inside it.
      if (opts.pageLine) addPageChip(null, opts.pageLine);
      messagesEl.appendChild(msg.el);
      if (attribution) {
        var ts = Object.prototype.hasOwnProperty.call(opts, 'ts') ? opts.ts : new Date().toISOString();
        var attr = App.ui.message.attribution({
          side: sideFor(role, opts),
          name: attribution,
          ts: ts,
          timeLabel: fmtTs(ts),
          suffix: opts.suffix,
          // F1: a finished agent reply copies its stored content (an empty reply has none).
          copyText: role === 'assistant' && text ? text : null,
          liveEl: liveEl(),
          copyTestid: 'message-copy'
        });
        messagesEl.appendChild(attr.el);
      }
      if (wasPinned) messagesEl.scrollTop = messagesEl.scrollHeight;
      else scrollToBottomIfPinned();
      App.perf.mark('addMsg:end');
      App.perf.measure('addMsg', 'addMsg:start', 'addMsg:end');
      return msg.el;
    }

    // The quiet page line (App.ui.message.context). With a `bubble` already in the log it goes
    // right before it (the sender's own bubble, whose line the server sends back as
    // `page_line`); with none it is appended (addMsg then appends the bubble after it).
    // M36 F4 L1b: the stored line ends with the page's route for the model, " (#library/mcp/~new)";
    // the operator sees only the label, so the one trailing route suffix is dropped here (every
    // chip, live or replayed, is built by this function). A route holds no whitespace.
    function addPageChip(bubble, line) {
      if (typeof line !== 'string') return;
      line = line.replace(/ \(#\S*\)$/, '');
      if (!line) return;
      var chip = App.ui.message.context({ text: line, testid: 'message-context' });
      if (bubble && bubble.parentNode === messagesEl) messagesEl.insertBefore(chip.el, bubble);
      else if (!bubble) messagesEl.appendChild(chip.el);
      else return;
      scrollToBottomIfPinned();
    }

    // M41 F3 L4 (DD10): the "Sub-agent returned" / "Check-in" line. One run: its name is a button
    // that opens the run's view; several: the line names no run (the dock and the view list
    // them). `ts` is the stored time on replay and the render time live ('' draws no time).
    function addSubagentWakeLine(wake, ts) {
      var kind = wake.kind === 'checkin' ? 'checkin' : 'returned';
      var handles = Array.isArray(wake.handles) ? wake.handles : [];
      var names = Array.isArray(wake.names) ? wake.names : [];
      var n = handles.length;
      var time = fmtTs(ts);
      var suffix = time ? ' \u00b7 ' + time : '';
      var body = document.createDocumentFragment();
      if (kind === 'checkin') {
        body.appendChild(document.createTextNode('Check-in \u00b7 ' + n + ' sub-agent' + (n === 1 ? '' : 's') +
          ' still running' + suffix));
      } else {
        if (n === 1) {
          var name = String(names[0] || handles[0]);
          body.appendChild(document.createTextNode('Sub-agent returned: '));
          body.appendChild(App.ui.button({
            variant: 'ghost',
            size: 'sm',
            label: name,
            ariaLabel: 'Open ' + name,
            className: 'ui-message-subagent-open',
            onClick: function () { if (ctx.subagents) ctx.subagents.openHandle(handles[0], name); }
          }));
          body.lastChild.setAttribute('data-handle', handles[0]);
          if (suffix) body.appendChild(document.createTextNode(suffix));
        } else {
          body.appendChild(document.createTextNode(n + ' sub-agents returned' + suffix));
        }
      }
      dropContinue();
      var line = App.ui.notice({ tone: 'muted', body: body, testid: 'chat-subagent-wake-line' });
      line.el.setAttribute('data-kind', kind);
      line.el.classList.add('ui-notice--wake');
      messagesEl.appendChild(line.el);
      scrollToBottomIfPinned();
    }

    // The one place a user event becomes a bubble (live frame and history replay). A routine
    // run's message is the routine's: its name as the attribution, a "Routine" chip, no
    // source prefix. Any other non-web source keeps the "[source] " prefix.
    function addUserEvent(ev, extra) {
      extra = extra || {};
      var opts = { ts: extra.ts, visibility: ev.visibility, peerName: ev.peer_name };
      if (ev.page && typeof ev.page.line === 'string') opts.pageLine = ev.page.line;
      if (!Object.prototype.hasOwnProperty.call(extra, 'ts')) delete opts.ts;
      // M41 F3 L4 (DD10): a sub-agent wake or check-in is a quiet line, never a bubble (the text
      // the model sees is not shown). Keyed on the mark, not the source, so a replayed event
      // (`source: "restored"`) draws the same line. Checked before everything below.
      if (ev.subagent_wake && typeof ev.subagent_wake === 'object') {
        addSubagentWakeLine(ev.subagent_wake, Object.prototype.hasOwnProperty.call(extra, 'ts') ? extra.ts : new Date());
        return;
      }
      // M36 F2 L6 (DD8, board option B): an approval is the quiet line, never a bubble (the text
      // the model sees is not shown); a dismissal draws nothing (the card's Dismissed line says
      // it). Checked before the routine marker.
      if (ev.proposal_event) {
        if (ev.proposal_event === 'dismissed') return;
        dropContinue();
        messagesEl.appendChild(App.ui.notice({
          tone: 'muted',
          body: ev.proposal_event === 'approved'
            ? 'You approved this change. GleepGlorp is continuing.'
            : 'You approved this change.',
          testid: 'chat-approval-line'
        }).el);
        scrollToBottomIfPinned();
        return;
      }
      if (ev.routine_name) {
        opts.marker = { label: 'Routine' };
        opts.routineId = ev.routine_id;
        addMsg('user', ev.content, String(ev.routine_name), opts);
        return;
      }
      var cls = ev.source === 'api' ? 'user api' : 'user';
      var prefixed = ev.source && ev.source !== 'web' && !(extra.history && ev.source === 'restored') &&
        ev.proposal_id == null;
      addMsg(cls, (prefixed ? '[' + ev.source + '] ' : '') + ev.content, ev.peer_name || 'You', opts);
    }

    // The one log wipe (DD11 4): every handle the old log held is dropped, then the log is
    // emptied. The three wipe sites (a pending chat, a deleted chat, a history replay) call it.
    function clearLog() {
      state.pendingPageBubble = null;
      state.pendingCutOff = null;
      dropContinue();
      dropModelLoading();
      if (ctx.turnWork) ctx.turnWork.reset();
      // The proposal cards go with the log; their state stays for redraw() (M36 F2 L6).
      if (ctx.proposalCards) ctx.proposalCards.clear();
      if (ctx.fillReceipts) ctx.fillReceipts.clear();
      pinnedFlag = true;
      // Widgets (M35 F2 L6, DD7): destroy every card this log drew, then wipe, then sweep as a
      // backstop for a card that was connected once and detached by something else.
      var cards = widgetHandles;
      widgetHandles = [];
      widgetSeen = Object.create(null);
      for (var w = 0; w < cards.length; w++) {
        try { cards[w].destroy(); } catch (e) { /* defensive: one card never blocks the wipe */ }
      }
      messagesEl.replaceChildren();
      App.ui.widget.sweep();
    }

    // `opts.trailing` ('closed' default, 'working' or 'sign-in') says how the last turn
    // renders (App.chat.turnWork.replay); the turn grouping lives there.
    function renderHistory(history, agentName, opts) {
      messagesEl.setAttribute('aria-busy', 'true');
      // The turn groups and the model-loading line from the conversation the log showed
      // before are dropped with the wipe.
      clearLog();
      var agentLabel = agentName || 'agent';
      historyAgent = agentName || null;
      try {
        ctx.turnWork.replay(history, agentLabel, {
          trailing: opts && opts.trailing,
          agentName: agentName
        });
      } finally { historyAgent = undefined; }
      // The proposal cards the chat already holds are drawn again, in place (M36 F2 L6).
      if (ctx.proposalCards) ctx.proposalCards.redraw();
      if (ctx.fillReceipts) ctx.fillReceipts.redraw();
      messagesEl.removeAttribute('aria-busy');
    }

    // The "Loading model" line: a system-toned thinking handle kept here, settled in place by
    // "Model loaded." (never found by a class query) and dropped on any log wipe or turn end.
    var loadingHandle = null;
    function showModelLoading() {
      // An empty running work line gives way to this line (a group with items stays).
      ctx.turnWork.hideForLoading();
      dropModelLoading();
      loadingHandle = App.ui.thinking({ label: 'Loading model', tone: 'system', testid: 'model-loading' });
      messagesEl.appendChild(loadingHandle.el);
      scrollToBottomIfPinned();
    }

    // Settles the loading line to `text`; false when there is none (the caller adds a line).
    function settleModelLoading(text) {
      if (!loadingHandle) return false;
      loadingHandle.settle(text);
      loadingHandle = null;
      return true;
    }

    // Stops the loading line's timer and removes it (a wipe, an error, a turn's end).
    function dropModelLoading() {
      if (!loadingHandle) return;
      loadingHandle.destroy();
      if (loadingHandle.el.parentNode) loadingHandle.el.parentNode.removeChild(loadingHandle.el);
      loadingHandle = null;
    }

    function cssEscape(s) {
      // Minimal subset of CSS.escape — escape quotes + backslashes so the
      // attribute selector parses cleanly. source_ids are always slugs (no
      // whitespace) per L0/L1 validation, so this is sufficient.
      return String(s).replace(/(["\\])/g, '\\$1');
    }

    // M10 F05 L05: ``opts`` forwards visibility from the source event dict
    // (history-replay ``ev.visibility`` or live ``data.visibility``). Tool bubbles inherit the
    // persisted visibility tag so operator-only tool events render with the marker on replay.
    // Returns the bubble's element.
    function startBody(start) {
      var body = document.createDocumentFragment();
      body.appendChild(document.createTextNode(start.before));
      body.appendChild(App.ui.button({
        variant: 'ghost',
        size: 'sm',
        label: start.name,
        ariaLabel: 'Open sub-agent ' + start.name,
        className: 'ui-message-subagent-open',
        testid: 'subagent-tool-open',
        onClick: function () { if (ctx.subagents) ctx.subagents.openHandle(start.handle, start.name); }
      }));
      body.lastChild.setAttribute('data-handle', start.handle);
      body.appendChild(document.createTextNode(start.after));
      return body;
    }

    function buildToolMsg(text, isError, toolCallId, opts) {
      opts = opts || {};
      // M41 F2 L4 (DD8): a sub-agent start's result `Started s1 "{name}" on ...` shows the name as a
      // button that opens the sub-agent (matched by the handle in the text, never by the tool
      // call id, which repeats). Only the Chats profile has sub-agents (ctx.subagents), and the
      // sub-agent view's own transcript has none. The rest of the line's text is unchanged.
      var start = !isError && ctx.subagents && App.chat.subagents ? App.chat.subagents.parseStart(text) : null;
      var msg = App.ui.message({
        role: 'tool',
        tone: isError ? 'error' : null,
        text: start ? null : text,
        body: start ? startBody(start) : null,
        visibility: opts.visibility,
        visibilityStyle: App.ui.message.visibilityStyles.chip,
        testid: 'message'
      });
      if (toolCallId) msg.el.dataset.toolCallId = toolCallId;
      return msg.el;
    }

    // M23 F02 L03 (behavior-test fix): a tool_result event is "delivered"
    // (peer-visible, e.g. a successful send_to_platform_channel result) when
    // the session is connector-attached AND the event carries no
    // operator-only tag. Gated on `currentSessionPlatform` — a plain
    // (non-connector) chat session's tool results carry no `visibility` key
    // either, but there's no peer to have seen them, so they must keep
    // collapsing into the turn's work group like before. Excludes
    // error results defensively (an error never actually reached a
    // platform-send success, but the visibility tag alone shouldn't be the
    // only guard against surfacing an error as if it were delivered).
    function isDeliveredToolResult(ev) {
      return !!state.currentSessionPlatform && !ev.is_error && ev.visibility !== 'operator';
    }

    // Renders a delivered (peer-visible) tool-result as a top-level bubble
    // — outside the turn's work group — with the same agent
    // attribution row an ordinary assistant reply gets (without a Copy: F1 is agent replies
    // only), so it reads as "this reached the peer" rather than as leftover tool debug chatter.
    // `ts` mirrors addMsg's own default: history replay passes the stored timestamp (may be
    // undefined — renders unsuffixed); the live handler passes the render-time Date.
    function appendDeliveredToolMsg(ev, agentLabel, ts) {
      messagesEl.appendChild(buildToolMsg(ev.content, ev.is_error, ev.tool_call_id, { visibility: ev.visibility }));
      messagesEl.appendChild(App.ui.message.attribution({
        side: 'agent',
        name: agentLabel,
        ts: ts,
        timeLabel: fmtTs(ts)
      }).el);
    }

    // A4: an agent error (a `system` frame whose content starts "Agent error: ") is a danger
    // notice with a fixed headline and the raw text under a collapsed "Technical details".
    function isAgentError(content) {
      return typeof content === 'string' && content.indexOf(AGENT_ERROR_PREFIX) === 0;
    }

    function addAgentError(content) {
      var details = App.ui.disclosure({
        variant: 'plain',
        summary: 'Technical details',
        testid: 'chat-agent-error-details'
      });
      details.body.appendChild(document.createTextNode(content.slice(AGENT_ERROR_PREFIX.length)));
      var body = document.createDocumentFragment();
      body.appendChild(document.createTextNode("The agent couldn't finish this reply."));
      body.appendChild(details.el);
      var notice = App.ui.notice({ tone: 'danger', body: body, testid: 'chat-agent-error' });
      messagesEl.appendChild(notice.el);
      scrollToBottomIfPinned();
    }

    // B9: a muted line in the log ("Stopped.", "Queued message discarded."). Never stored, so
    // a re-join shows neither.
    function addStoppedNotice() {
      messagesEl.appendChild(App.ui.notice({ tone: 'muted', body: 'Stopped.', testid: 'chat-stopped' }).el);
      scrollToBottomIfPinned();
    }

    // Sortie 40 DD2: a sign-in finished for a wait the chat had already moved past.
    function addWaitEndedNotice() {
      messagesEl.appendChild(App.ui.notice({
        tone: 'muted',
        body: 'The sign-in worked, but this chat moved on while it waited, so the paused step ' +
          'was not run. Send a message to continue.',
        testid: 'chat-wait-ended'
      }).el);
      scrollToBottomIfPinned();
    }

    function addDiscardedNotice(n) {
      messagesEl.appendChild(App.ui.notice({
        tone: 'muted',
        body: n > 1 ? n + ' queued messages discarded.' : 'Queued message discarded.',
        testid: 'chat-discarded'
      }).el);
      scrollToBottomIfPinned();
    }

    // DD8 F2: the agent ran out of steps. A muted line after the turn, drawn live from the
    // `step_limit` frame and on replay from the stored `step_limit` event (sortie 39 DD4).
    // "Max iterations" links to the agent's settings only when the agent has a stored record
    // (the default agent and a deleted agent get plain text).
    // L10d: a live Continue button follows the notice (web chats only) unless the composer is
    // blocked or the hold queue is non-empty (it drains at once). One live handle at a time.
    var liveContinue = null;
    function dropContinue() {
      if (liveContinue && liveContinue.wrap.parentNode) liveContinue.wrap.parentNode.removeChild(liveContinue.wrap);
      liveContinue = null;
    }
    function setContinueEnabled(enabled) {
      if (!liveContinue || liveContinue.busy) return;
      liveContinue.btn.disabled = !enabled;
      // The step-limit notice's sentence follows its button (never "Click Continue" beside a
      // disabled one).
      if (liveContinue.settle) liveContinue.settle(enabled);
    }
    // Sortie 30: the step-limit notice and the cut-off notice each offer one Continue.
    // `cutOff` picks the cut-off notice's testid and wrapper class; each id stays a literal in
    // its own object so the testid guard (tests/test_ui_guards.py) can see it.
    function buildContinue(cutOff) {
      var wrap = document.createElement('span');
      wrap.className = cutOff ? 'chat-cut-off-actions' : 'chat-step-limit-actions';
      var ids = cutOff ? { testid: 'chat-cut-off-continue' } : { testid: 'chat-step-limit-continue' };
      var btn = App.ui.button(Object.assign({}, ids, {
        variant: 'secondary', size: 'sm', label: 'Continue',
        onClick: function () {
          if (!liveContinue || liveContinue.busy) return;
          var mine = liveContinue;
          mine.busy = true;
          btn.disabled = true;
          var ok = ctx.send.sendText('continue');
          if (ok) {
            if (liveContinue === mine) dropContinue();
            ctx.composer.focus();
          } else {
            mine.busy = false;
            btn.disabled = !!(state.bannerActive || ctx.composer.input.disabled);
          }
        }
      }));
      wrap.appendChild(btn);
      liveContinue = { wrap: wrap, btn: btn, busy: false };
      return wrap;
    }

    // The words "max iterations": a link to the agent's settings when it has a stored record.
    // A replay can run before the agents list has loaded; the words are then plain text and
    // become the link if the list, once read, names a stored agent.
    function maxIterationsWords(agentName) {
      function linkFor(info) {
        if (info.kind !== 'agent' && info.kind !== 'gleepglorp') return null;
        var link = document.createElement('a');
        link.href = info.settingsHref;
        link.textContent = 'max iterations';
        link.setAttribute('data-testid', 'chat-step-limit-link');
        return link;
      }
      // M36 F1 L04: through App.chat.agentKind; GleepGlorp's link goes to its settings page.
      var info = agentName ? App.chat.agentKind(agentName) : { kind: 'unknown' };
      var link = linkFor(info);
      if (link) return link;
      var words = document.createTextNode('max iterations');
      if (info.kind === 'loading') {
        App.store.get('agents').then(function () {
          if (!words.isConnected) return;
          var late = linkFor(App.chat.agentKind(agentName));
          if (late) words.replaceWith(late);
        }, function () { /* the words stay plain text */ });
      }
      return words;
    }

    // `opts.replay` draws the notice from a stored event: on the chat's latest turn
    // (`opts.latest`) Continue is built ungated, as the cut-off notice's is, and
    // setContinueEnabled settles the button and the sentence once the composer state is
    // applied; an older turn states the stop with no button and no instruction.
    function addStepLimitNotice(steps, agentName, opts) {
      opts = opts || {};
      dropContinue();
      var n = Number(steps);
      var used = n >= 1 ? 'used its ' + n + ' steps' : 'reached its step limit';
      var stopped = 'Stopped: this agent ' + used + ' for this message.';
      var body = document.createDocumentFragment();
      if (opts.replay && !opts.latest) {
        body.appendChild(document.createTextNode(stopped));
      } else {
        var canContinue = opts.replay ? !opts.noContinue : canContinueNow();
        var sentence = function (enabled) {
          return stopped +
            (enabled ? ' Click Continue or raise ' : ' Send another message to continue, or raise ');
        };
        var lead = document.createTextNode(sentence(canContinue));
        body.appendChild(lead);
        body.appendChild(maxIterationsWords(agentName));
        body.appendChild(document.createTextNode(' in its settings.'));
        if (canContinue) {
          body.appendChild(buildContinue(false));
          liveContinue.settle = function (enabled) { lead.nodeValue = sentence(enabled); };
        }
      }
      messagesEl.appendChild(App.ui.notice({ tone: 'muted', body: body, testid: 'chat-step-limit' }).el);
      scrollToBottomIfPinned();
    }

    function canContinueNow() {
      var sid = ctx.chatState.activeId();
      return !state.bannerActive && !ctx.composer.input.disabled && !!sid &&
        ctx.holdQueue.count(sid) === 0;
    }

    // Sortie 30 DD5: the reply ran out of room. A framed row under the turn's reply (or its
    // work group when it had no text) with Continue at the right. Never stored: drawn live at
    // `done` from the `cut_off` frame, and on replay from the stored `cut_off` event.
    // opts.withContinue offers Continue (the chat's latest turn only); opts.gated also applies
    // the live-send test (composer free, nothing held), as the step-limit notice does. A replay
    // builds it ungated: setContinueEnabled settles it once the composer state is applied.
    function addCutOffNotice(reason, outputTokens, opts) {
      opts = opts || {};
      dropContinue();
      var text = 'The reply ran out of room before it finished: ';
      if (reason === 'context_window') {
        text += "the conversation filled the model's context window.";
      } else if (typeof outputTokens === 'number') {
        text += 'it used all ' + String(outputTokens).replace(/\B(?=(\d{3})+(?!\d))/g, ',') + ' output tokens it was allowed.';
      } else {
        text += 'it used all the output tokens it was allowed.';
      }
      var action = null;
      if (opts.withContinue && (!opts.gated || canContinueNow())) {
        action = buildContinue(true);
      }
      messagesEl.appendChild(App.ui.notice({
        tone: 'muted', framed: true, body: text, action: action, testid: 'chat-cut-off'
      }).el);
      scrollToBottomIfPinned();
    }

    return {
      SCROLL_PIN_THRESHOLD: SCROLL_PIN_THRESHOLD,
      addMsg: addMsg,
      addPageChip: addPageChip,
      addUserEvent: addUserEvent,
      scrollToBottomIfPinned: scrollToBottomIfPinned,
      clearLog: clearLog,
      destroy: destroy,
      renderHistory: renderHistory,
      renderMarkdown: renderMarkdown,
      showModelLoading: showModelLoading,
      settleModelLoading: settleModelLoading,
      dropModelLoading: dropModelLoading,
      buildToolMsg: buildToolMsg,
      isDeliveredToolResult: isDeliveredToolResult,
      appendDeliveredToolMsg: appendDeliveredToolMsg,
      isAgentError: isAgentError,
      addAgentError: addAgentError,
      addStoppedNotice: addStoppedNotice,
      addDiscardedNotice: addDiscardedNotice,
      addWaitEndedNotice: addWaitEndedNotice,
      addStepLimitNotice: addStepLimitNotice,
      addCutOffNotice: addCutOffNotice,
      setContinueEnabled: setContinueEnabled,
      cssEscape: cssEscape
    };
  }

  window.App.chat.transcript = { create: create };
})();
