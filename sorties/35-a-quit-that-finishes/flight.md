# Sortie: A quit that finishes

**Status**: in-flight

## Charter

### Outcome
When the user quits the app, it is gone within seconds, on every system.

### Why Now
Sortie 34's package checks found two quits that do not finish: squawk 0545 (Windows, about a minute) and squawk 0546 (Linux, the process can stay for good). Both are in the published v1.6.0. The operator asked for both to be fixed (2026-12-23).

### Success Criteria
- [ ] **A stuck connection does not hold the quit.** With a connection the server never sees closed, the server stops waiting after 5 seconds and the app's own shutdown steps still run.
- [ ] **A leftover thread does not keep the app alive.** (Linux only since the Windows run; see DD2.) With a window-library thread that never ends, the process is gone within 5 seconds of the server stopping.
- [ ] **An ordinary quit is unchanged.** It takes no longer, ends with the same exit code and runs the same steps.
- [ ] **The packaged app passes.** The Linux window check passes 12 of 12 runs, and the Windows lifecycle check passes.

### Constraints
- No lost data: the shutdown steps (index flush, database close) keep the time they have today.
- No change to `pywebview` or `uvicorn` themselves.

---

## Pre-Flight

### Objective
Put a limit on the two waits that have none: the server's wait for open connections, and Python's wait for leftover threads at exit.

### Open Questions
- [x] Does the limit cut off a reply that is still being written? No more than today. A chat turn runs in its own task (`_spawn_web_message`), the server does not wait for it, and shutdown cancels it. See DD1.
- [x] One fix or two? Two. In 0545 the server never finishes; in 0546 it has finished and Python waits for a thread.

### Design Decisions

**DD1. The server waits at most 5 seconds for open connections.** `timeout_graceful_shutdown=5` goes to `uvicorn.Config` in `desktop/shell.py` and to `uvicorn.run` for `the-one serve` in `main.py`, from one shared constant. After it, `uvicorn` cancels the open requests and runs the lifespan shutdown.
- Why 5: `_graceful_shutdown` allows 60 seconds for everything. The shutdown steps are usually short, but their worst case (indexing alone can take 40) already exceeds 60, and a longer wait here would eat into it. The 60-second join, the 75-second takeover wait and the installers' waits do not change.
- What it cuts: a plain HTTP request still running 5 seconds after the quit. Examples: an Ollama model download, a provider or MCP connection test, an OAuth callback, a key rotation (repaired at the next start), a knowledge base delete that waits for indexing. Today such a request blocks the quit for up to 60 seconds, and then the app exits **without** its shutdown steps. So this is safer, not only faster.
- Accepted: `uvicorn` cancels those requests but does not wait for them. Database writes roll back on cancel (`db/_write_lock.py`). Work already in a thread runs on, so a knowledge base delete cancelled in mid-change could meet the closing index flush. That needs a delete still running 5 seconds after a quit; the index can be rebuilt.
- `the-one serve` has the same wait with no limit at all, so it gets the same one.
- The browser-fallback branch of `run()` joins the server thread with no timeout; the same setting bounds it.

**DD2. On Linux, a timer ends the process if Python cannot.** *Changed after Windows run 51460140227: the timer was first armed on every system. There it fired on all 6 ordinary quits with no thread left over, and `quit --wait` took 10.3 s instead of 5.3 to 6.9. Why is not proven. The hang was only ever seen on Linux, so Windows and macOS now exit as they did before. The same `pywebview` thread exists on Windows, so a hang there is possible from the source, but no run has shown one.* After the desktop session has ended, the app starts a daemon thread and then exits the normal way. If the process still exists 3 seconds later, the timer logs the names of the threads left over, flushes the logs and calls `os._exit` with the exit code the process was ending with.
- An ordinary exit wins the race, so exit hooks still run and nothing changes for it.
- Not chosen: looking for leftover threads and exiting at once. Idle thread-pool workers are non-daemon too, so ordinary quits would be cut short.
- Not chosen: making `pywebview`'s thread a daemon. It would patch the library and cover one thread; `pywebview` starts non-daemon threads in at least six places.
- It is armed in `main.py`'s `app` branch, not in `run_desktop`. `tests/test_desktop_hidden_start.py` runs that branch in-process, so `conftest.py` stubs the arming for every in-process test; otherwise the timer would end the test worker, with exit code 0.
- It is armed when the session raises too. The traceback prints as today, and the exit code matches what Python would give: `SystemExit` with no code 0, with a number that number, with text 1; `KeyboardInterrupt` 130; any other exception 1.
- Before `os._exit` it flushes stdout and stderr as well as the log handlers. Logging and flushing get 1 second on a helper thread, so a hung thread that holds a log lock cannot block the exit.
- When the server had not finished within its 60 seconds, the timer waits 60 seconds instead of 3 (review finding). Python joins that server's worker threads at exit, and one of them may be saving a search index. Today that wait has no limit at all.
- It lives in a new small module under `interfaces/desktop/`, because `shell.py` is close to its size limit. macOS path S keeps its own exit.
- It is not used for `serve` or the CLI, which have no window library.

**DD3. Proof does not rest on luck.** The Linux hang shows in about 3 of 10 runs, so 8 clean runs would pass by chance about 1 time in 17 with no fix. So:
- each bug gets a test that forces the stuck state, and fails without the fix. The thread test runs a real child process through `main.py`, with a clean end and with an exception;
- the stuck-connection test needs `loop="asyncio"`, so a second test asserts that both real call sites pass the shared constant;
- `gtk-smoke.sh` runs 12 times on the new `.deb` (about 1 in 70 by chance), and the log is searched for the timer's line, which shows the fix acting on the real case.
- The Windows state cannot be produced on demand. The test forces the same stuck count on Python's own event loop, and the Windows build shows that nothing else broke.

### Citation Audit
Checked 2026-12-23 at `03101b59`.

| Claim | Status |
|---|---|
| `uvicorn` 0.58 `Server.shutdown` puts `_wait_tasks_to_complete`, `wait_closed()` included, under `asyncio.timeout(timeout_graceful_shutdown)`, then runs `lifespan.shutdown()` | verified by reading |
| Stuck server count: no limit, not finished after 8 s and no lifespan shutdown; limit 2 s, finished in 2.2 s with it | verified by probe (`loop="asyncio"`) |
| A streaming response: the same two results | verified by probe |
| Leftover semaphore thread: the process hangs today; the timer ends it; a clean exit, an idle thread pool and an exception behave as before | verified by probe on Linux |
| Shutdown steps: routines 5 s, sub-agents about 9, watchers 5, indexing 20 + 20, MCP pool 10 to 20, and some with no limit | verified (Architect, by reading) |
| All packaged entry points and the console script reach `main.py`'s `app` branch through `cli_entry` | verified (Architect) |
| No thread that Python waits for is still doing useful work after the drain | true only when the drain finished. **Corrected by the review**: after a drain that timed out, Python still joins executor workers, daemon ones included; DD2 now allows for it |
| The timer runs on Windows with `pythonnet` loaded | verified, and harmful: it fired on every ordinary quit (run 51460140227). Not armed there any more |

### Prerequisites
- [x] The Linux build image and `m32/ubuntu-26.04:baseline` are on this host.
- [ ] A pushed branch, for the Windows build (existing workflow, `lifecycle` mode).

---

## In-Flight

### Technical Approach
One leg: both limits, their tests and docs, then the Linux package check. Then review, push, the Windows build and the PR.

No page, label or setting changes, so there is no mockup, no app guide edit and no guided check for the operator.

### Legs

- [ ] `bound-both-waits` - DD1, DD2, DD3 and docs. Closes on the standard gate.

---

## Post-Flight

### Verification
- The two forced-state tests fail without their fix and pass with it.
- `gtk-smoke.sh` 12 of 12 on the new `.deb`; the Windows lifecycle check passes.
- Squawks 0545 and 0546 are closed with a link here.
