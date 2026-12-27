# Leg: hat-and-alignment

**Status**: aborted (skipped by the operator before any step ran, 2026-12-26; no criterion below was checked by hand)
**Sortie**: [Claude keeps its train of thought](../flight.md)

## Objective
The operator sees the fix work in a scratch copy of the app: a stuck chat recovers, and chats carry on after a tool search, a restart and edits.

## Context
- This leg is interactive. The Flight Director guides, and spawns a Developer only for setup and for fixes.
- **Cost:** it makes real Claude calls on Sonnet 5.6. The operator approved up to 40 requests and about $1 (2026-12-26).
- **Credential:** the operator enters the key or signs in themselves, in the scratch app. Nobody else handles it.
- Not proven live before this leg: the Claude Plan route, connector chats, and the web resync rebuild.

## Acceptance Criteria
- [ ] **Setup.** The scratch app runs on port 8490 or higher with a data directory and a working directory under `$HOME`. It has one agent on Sonnet 5.6 with Extended thinking on, and a small stub MCP server whose tools are found only by searching.
- [ ] **Stuck chat recovers.** A chat that shows the operator's error in v1.7.1 answers its next message in the new version, with no error, and so does the message after that.
- [ ] **Tool search.** In a new chat, Claude finds a tool, uses it, and answers three more messages with no error.
- [ ] **Reopening.** After the app restarts, with a note added in between, the same chat answers, knows the note, and can still use the found tool. The log has no recovery warning, and no `[Update: …]` text shows in the chat.
- [ ] **Edits still apply.** After a change to the agent's instructions, the reopened chat follows the new ones. After the found tool is turned off, Claude no longer uses it there. After a note is deleted, the reopened chat no longer has it, unless it was said in the chat itself.
- [ ] **Claude Plan** (if the operator uses one): a tool search and a reopen work with a plan sign-in, or the plan's refusal of the model is recorded as such.
- [ ] The operator's own app and data were not touched. The scratch app is stopped by its recorded PID and its directory removed.

## Verification Steps
1. **Setup, no credential needed (Developer).** Create the scratch directories. Make a worktree of `v1.7.1` and start it on the scratch data. Print its data directory from `/proc/<pid>/environ` to confirm it is not the default one.
2. **Old version (operator).** Add the Claude provider and agent. In a chat, ask for something that makes Claude search for a tool, then send another message. The "different conversation" error appears. If it does not, restart the old version and send one more message.
3. **New version, same data.** Stop the old version, start this branch, open the stuck chat, and send two messages.
4. **Tool search and reopening, one batch.** New chat, tool search, three more messages. Add a note, restart, reopen, ask about the note, use the tool again.
5. **Edits, one batch.** Change the instructions, reopen and ask something that shows it. Turn the tool off, reopen and ask for it. Delete the note, reopen and ask for it.
6. **Claude Plan**, if used: repeat the tool search and one reopen.
7. After each batch, the Flight Director checks the log for recovery warnings. Only step 3 may have one.

## Implementation Guidance
- The error happens only when Claude's earlier reply held thinking, so step 2 needs a question that takes some reasoning.
- The old version must never open the scratch data again after step 3.
- Look-and-feel fixes ride along. New behavior goes through a scoped design review first.

## Post-Completion
- [ ] Leg `completed`, results in the flight log
- [ ] Flight-level updates: success criteria, leg list, sortie `landed`
- [ ] Commit, push, and mark the draft PR ready for review
