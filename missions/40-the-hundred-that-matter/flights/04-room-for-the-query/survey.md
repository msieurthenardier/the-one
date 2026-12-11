# Survey: step 2 across the survey ranges (Mission 40, Flight 4, Leg 1b)

**Status**: approved (the Leg 1b checkpoint, DD6, 2026-12-10). No replay result is shown or used
here.

- **Per-test store pin:** `per-test.json.gz`, sha256
  `a38ac264bf4a15690f9938b1172f541e66fe87d0c7e40e67211f8f99565e03d6`, 2,492 passed records
  (commit `835178a6`). Every percentage below is of the 2,492. The survey refused to run on any
  other hash (`--expect-store`).
- **Snapshot data pin** (the frozen history snapshot, run on a fresh scratch copy):
  `16474a795e624757cf0c297ea56f23685b068c8e997831ab5d839966ab8ea532` (the sha256 of the manifest
  lines without `catalog/` and `vectors.npz`).
- **Command:** `python -m scripts.test_history survey --history-dir <scratch copy of the snapshot>
  --expect-store a38ac264bf4a15690f9938b1172f541e66fe87d0c7e40e67211f8f99565e03d6 --output
  <scratch>/survey.md` (default `--top 835178a6`, `--engines chromium`). Runtime 2 min 38 s; no
  range over 15 s warm (slowest 3.7 s, median 1.9 s).
- **Ranges:** 43 first-parent merges, `a2546415` up to `835178a6`, minus `e6e57c49` and
  `af60ecfa`; `f1607fc4` is never in the set. The survey never reads the replay or backtest
  cases (a guard test pins it).
- **Settings:** Chromium only (forced, even where the selector asks for both engines); the query
  is `strip_title` of the merge subject; each range is `<merge>^1..<merge>` with its cutoff at the
  merge's committer date; the base and `new_rev` are the selection's own and automatic.
- **Bias (DD1), stated.** Every survey range predates the store, so on the survey freshness is
  off and every mapped hit counts. A real gate on a fresh store has freshness on, with almost
  every record fresh. The survey usually overstates pools slightly. It can also understate them
  where the line translation drops a changed hunk.

## Operator approval

| Parameter | Rule-derived | Approved |
|---|---|---|
| `EDITED_MAX` | 20 | 20 |
| `QUERY_RESERVE` | 25 or 30 (operator's choice) | 30 |
| `BROAD_LINE` | 50 (at either reserve) | 50 |
| `CHANGE_PER_FILE` | 1 or 2 (operator's choice) | 1 |

Approved: by the operator, 2026-12-10, at the Leg 1b checkpoint. Shown: this survey and its
samples. No replay result was shown. The step-2 budget is 100 - 26 - 20 - 30 = 24 items, at the
divert floor of 20 or above.

## Summary (DD6's rules, computed)

- **Full floor:** 26 items under Chromium (the most over ranges where the floors trigger).
- **EDITED_MAX = 20**: ranges admitting every edited function, out of 11 ranges with edits (10:
  8, 15: 8, 20: 8); the rule wants at least 4/5 (9 of 11), so no candidate meets it and the rule
  takes the largest.
- **BROAD_LINE = 50 at QUERY_RESERVE 25** (2.0% of passed records): step-2 budget 100 - 26 - 20 -
  25 = 29 items. The median narrow tier at 50 is 37, above 29, so no candidate fits and the rule
  takes the smallest (the narrow tier then overflows and DD3's order inside it decides).
- **BROAD_LINE = 50 at QUERY_RESERVE 30** (2.0% of passed records): step-2 budget 100 - 26 - 20 -
  30 = 24 items. Same outcome.

Median narrow-tier size over the 15 ranges that overflow under the old rule, with each line as a
share of the store:

| line (store items) | of passed records | median narrow tier |
| --- | --- | --- |
| 50 | 2.0% | 37.0 |
| 100 | 4.0% | 74.0 |
| 200 | 8.0% | 90.0 |
| 500 | 20.1% | 112.0 |

### For the operator's choices

- **QUERY_RESERVE 25 against 30** (median step-2 picks over overflowing ranges with a query, at
  EDITED_MAX 20, each reserve's own BROAD_LINE, CHANGE_PER_FILE 1): the old rule 74.0; reserve
  25: 49.0; reserve 30: 44.0.
- **CHANGE_PER_FILE 1** (reserve 30): median 18.0 distinct files among the step-2 picks; the
  largest file's median share 13.2%.
- **CHANGE_PER_FILE 2** (reserve 30): median 16.0 distinct files among the step-2 picks; the
  largest file's median share 15.1%.

## Timing

Over 15 s warm: none. Slowest 3.7s; median 1.9s.

## Per range

Cap-stage seconds are warm, timed around `inputs` plus the rank (one untimed warm-up first).

| commit | subject | FULL | s | step 2 f/F | overflow | narrow@50 (2.0%) | narrow@100 (4.0%) | narrow@200 (8.0%) | narrow@500 (20.1%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 835178a6 | squawk: turnaround 2026-12-10 (0501, 0502) ~ |  | 0.7 | 0/0 |  | 0 | 0 | 0 | 0 |
| acfb490b | sortie/26: flight debrief (#430) |  | 0.8 | 0/0 |  | 0 | 0 | 0 | 0 |
| 8ec3df76 | flight/3: Picking and running the hundred (~ | yes | 2.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| 3b405ade | sortie/26: An About page in Settings (#428) |  | 2.1 | 2249/0 | yes | 0 | 0 | 0 | 666 |
| 8d2555d2 | flight/2: The test catalog and search (Miss~ | yes | 1.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 2383852d | flight/1: Failure history (Mission 40) (#42~ | yes | 1.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 53b87875 | Mission 39: Flight 4 and mission debriefs (~ |  | 0.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 0dac6795 | flight/4: Leaner full runs (Mission 39) (#4~ | yes | 1.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 1e6f00c7 | Merge PR #423: flight/3: Cheaper startup (M~ | yes | 1.8 | 0/0 |  | 0 | 0 | 0 | 0 |
| 8203c985 | flight/2: Less dead weight (Mission 39) (#4~ | yes | 1.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 45270558 | Merge pull request #421 from msieurthenardi~ | yes | 1.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 73ee740a | release: v1.3.0 — Chats you can keep up wit~ |  | 0.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 19fa99cb | squawk/0479: prompt boxes sized for long pr~ |  | 2.0 | 610/0 | yes | 64 | 64 | 64 | 64 |
| 862017b3 | flight/3: Alignment (Mission 38) (#418) |  | 1.9 | 1994/0 | yes | 5 | 5 | 5 | 5 |
| ec6f8cfb | squawk/0471: raise filelock and lxml-html-c~ | yes | 2.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| aefe859a | release: v1.2.2 — Long replies reach Discor~ |  | 1.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| 9989900a | squawk: turnaround 2026-11-29 (#413) |  | 2.1 | 49/0 |  | 49 | 49 | 49 | 49 |
| d1955c75 | sortie/24: completed; squawks 0460-0462 log~ |  | 1.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| f9911dcd | release: v1.2.1 — Add bots by id (#411) |  | 1.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| ee7a7b58 | sortie/24: Add bots by id (#410) |  | 3.2 | 1749/0 | yes | 111 | 133 | 206 | 206 |
| 06b86f61 | squawk/0459: inbound connector messages log~ |  | 2.1 | 0/78 | yes | 0 | 78 | 78 | 78 |
| 183e8d70 | release: v1.2.0 — Connectors per agent (#40~ |  | 0.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| c25e7321 | squawk: turnaround 2026-11-29 (#407) |  | 2.0 | 686/0 | yes | 74 | 74 | 242 | 242 |
| e1742f5e | sortie/23: Connectors per agent (#406) | yes | 3.7 | 2223/0 | yes | 126 | 351 | 595 | 595 |
| 1aeec56d | sortie/22: MCP sign-in never leaves a chat ~ |  | 2.8 | 9/0 | yes | 9 | 9 | 9 | 9 |
| a02c80f6 | squawk/0444: MCP OAuth refreshes expired st~ |  | 2.1 | 0/0 |  | 0 | 0 | 0 | 0 |
| 78b4b079 | release: v1.1.0 — Small windows (#403) |  | 0.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| d073132b | sortie/21: usable at the smallest window (#~ |  | 2.1 | 2200/0 | yes | 125 | 456 | 653 | 964 |
| e3140b24 | squawk/0440: contributing guide requires th~ |  | 1.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| 858c3a63 | squawk/0439: self-config surface ready wait~ |  | 0.8 | 0/0 |  | 0 | 0 | 0 | 0 |
| 5746508a | docs: record the operator's ATC authority r~ |  | 1.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| 7211f991 | squawk/0438: browser app-spawn ready wait 1~ | yes | 1.9 | 0/0 |  | 0 | 0 | 0 | 0 |
| 8bb28a47 | squawk/0428: browser tests open the app thr~ |  | 2.1 | 0/0 |  | 0 | 0 | 0 | 0 |
| 03fd2075 | squawk: turnaround 2026-11-26 (#396) | yes | 2.1 | 1388/0 | yes | 0 | 0 | 0 | 0 |
| 85cac974 | mission/37: debrief; completed (#395) |  | 1.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| be54bb4f | Merge pull request #394 from msieurthenardi~ |  | 3.1 | 2196/0 | yes | 161 | 183 | 183 | 347 |
| cbba1a73 | Merge pull request #392 from msieurthenardi~ |  | 2.9 | 2012/99 | yes | 37 | 37 | 37 | 37 |
| 7518aefa | squawk: turnaround 2026-11-25-2 (#391) | yes | 1.9 | 0/112 | yes | 0 | 0 | 112 | 112 |
| 9f5cbb1d | Mission 37 Flight 1: Unit-tier runtime III ~ | yes | 2.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| c3df3d73 | squawk: turnaround 2026-11-25 (#389) |  | 2.4 | 369/1907 | yes | 83 | 83 | 193 | 369 |
| cc8da538 | squawk: turnaround 2026-11-24 (#388) |  | 2.1 | 2/88 | yes | 2 | 90 | 90 | 90 |
| ab41a3f0 | release: v1.0.0 — GleepGlorp, the built-in ~ |  | 1.0 | 0/0 |  | 0 | 0 | 0 | 0 |
| a2546415 | mission/36: debrief; mission completed (#38~ |  | 0.8 | 0/0 |  | 0 | 0 | 0 | 0 |

Several FULL ranges show 0/0 for step 2 and the old rule's change picks: a FULL change resolves
no measured hits.

### Edited functions and the reserve

Change and query picks at EDITED_MAX 20, each reserve's BROAD_LINE, CHANGE_PER_FILE 1. `old` is
the old rule (no query / with the query).

| commit | edited fn | edited items | admitted by | change old | change R25 | change R30 | 3b R25 | 3b R30 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 835178a6 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| acfb490b | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| 8ec3df76 | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 3b405ade | 8 | 8 | 10 | 74/74 | 41 | 36 | 25 | 30 |
| 8d2555d2 | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 2383852d | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 53b87875 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| 0dac6795 | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 1e6f00c7 | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 8203c985 | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 45270558 | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 73ee740a | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| 19fa99cb | 3 | 3 | 10 | 74/74 | 61 | 56 | 25 | 30 |
| 862017b3 | 3 | 3 | 10 | 74/74 | 46 | 41 | 25 | 30 |
| ec6f8cfb | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| aefe859a | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| 9989900a | 0 | 0 | - | 49/49 | 49 | 44 | 25 | 30 |
| d1955c75 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| f9911dcd | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| ee7a7b58 | 6 | 6 | 10 | 74/74 | 43 | 38 | 25 | 30 |
| 06b86f61 | 0 | 0 | - | 74/74 | 64 | 59 | 25 | 30 |
| 183e8d70 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| c25e7321 | 6 | 6 | 10 | 74/74 | 56 | 51 | 25 | 30 |
| e1742f5e | 0 | 0 | - | 74/74 | 49 | 44 | 25 | 30 |
| 1aeec56d | 0 | 0 | - | 8/8 | 8 | 8 | 25 | 30 |
| a02c80f6 | 0 | 0 | - | 0/0 | 0 | 0 | 25 | 30 |
| 78b4b079 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| d073132b | 98 | 98 | - | 74/74 | 29 | 24 | 25 | 30 |
| e3140b24 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| 858c3a63 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| 5746508a | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| 7211f991 | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| 8bb28a47 | 86 | 86 | - | 0/0 | 0 | 0 | 25 | 30 |
| 03fd2075 | 0 | 0 | - | 74/74 | 49 | 44 | 25 | 30 |
| 85cac974 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| be54bb4f | 6 | 6 | 10 | 74/74 | 44 | 39 | 25 | 30 |
| cbba1a73 | 22 | 22 | - | 74/74 | 29 | 24 | 25 | 30 |
| 7518aefa | 0 | 0 | - | 74/74 | 49 | 44 | 25 | 30 |
| 9f5cbb1d | 0 | 0 | - | 0/0 | 0 | 0 | 40 | 40 |
| c3df3d73 | 6 | 6 | 10 | 74/74 | 58 | 53 | 25 | 30 |
| cc8da538 | 2 | 2 | 10 | 74/74 | 62 | 57 | 25 | 30 |
| ab41a3f0 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |
| a2546415 | 0 | 0 | - | 0/0 | 0 | 0 | 0 | 0 |

### Areas, specificity and spread

Areas run at each line (of the 13), at EDITED_MAX 20, reserve 30, CHANGE_PER_FILE 1; the median
narrowest breadth of the picked step-2 items (old rule with the query / new rule, reserve 30);
the distinct files and the largest file's share of the step-2 picks at CHANGE_PER_FILE 1 and 2.

| commit | areas@50 | areas@100 | areas@200 | areas@500 | all-areas | narrowest old | narrowest new | files C1 | share C1 | files C2 | share C2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 835178a6 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| acfb490b | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 8ec3df76 | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 3b405ade | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 396.0 | 306.0 | 36 | 3% | 24 | 6% |
| 8d2555d2 | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 2383852d | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 53b87875 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 0dac6795 | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 1e6f00c7 | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 8203c985 | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 45270558 | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 73ee740a | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 19fa99cb | 0/13 | 0/13 | 0/13 | 0/13 |  | 39.0 | 39.0 | 5 | 54% | 5 | 54% |
| 862017b3 | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 611.0 | 611.0 | 39 | 7% | 27 | 7% |
| ec6f8cfb | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| aefe859a | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 9989900a | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 49.0 | 49.0 | 11 | 41% | 11 | 41% |
| d1955c75 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| f9911dcd | - | - | - | - |  | - | - | 0 | - | 0 | - |
| ee7a7b58 | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 28.0 | 14.0 | 15 | 13% | 15 | 16% |
| 06b86f61 | 0/13 | 1/13 | 1/13 | 1/13 |  | 78.0 | 78.0 | 7 | 24% | 7 | 24% |
| 183e8d70 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| c25e7321 | 2/13 | 2/13 | 2/13 | 2/13 |  | 34.0 | 14.0 | 14 | 22% | 14 | 22% |
| e1742f5e | 13/13 | 13/13 | 13/13 | 13/13 | full | 89.0 | 14.0 | 24 | 7% | 24 | 9% |
| 1aeec56d | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 8.0 | 8.0 | 6 | 38% | 6 | 38% |
| a02c80f6 | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | - | - | 0 | - | 0 | - |
| 78b4b079 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| d073132b | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 76.0 | 8.5 | 22 | 8% | 15 | 8% |
| e3140b24 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 858c3a63 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 5746508a | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 7211f991 | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| 8bb28a47 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| 03fd2075 | 13/13 | 13/13 | 13/13 | 13/13 | full | 1,388.0 | 1,388.0 | 44 | 2% | 27 | 5% |
| 85cac974 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| be54bb4f | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 37.0 | 21.0 | 39 | 3% | 23 | 5% |
| cbba1a73 | 13/13 | 13/13 | 13/13 | 13/13 | unmeasured | 610.0 | 12.0 | 16 | 17% | 16 | 17% |
| 7518aefa | 13/13 | 13/13 | 13/13 | 13/13 | full | 112.0 | 112.0 | 29 | 5% | 27 | 5% |
| 9f5cbb1d | 13/13 | 13/13 | 13/13 | 13/13 | full | - | - | 0 | - | 0 | - |
| c3df3d73 | 0/13 | 0/13 | 0/13 | 2/13 |  | 111.0 | 18.0 | 18 | 15% | 18 | 15% |
| cc8da538 | 0/13 | 0/13 | 0/13 | 0/13 |  | 88.0 | 88.0 | 9 | 16% | 9 | 18% |
| ab41a3f0 | - | - | - | - |  | - | - | 0 | - | 0 | - |
| a2546415 | - | - | - | - |  | - | - | 0 | - | 0 | - |

Reading the area columns: a range shows `13/13` when every area runs because the gate cannot tell
(`full`, `unmeasured`), whatever the line; only a measured change with no unmeasured trigger is
decided by the line (`19fa99cb`, `06b86f61`, `c25e7321`, `c3df3d73`, `cc8da538`). The
`unmeasured` reason fires on 9 of the 43 ranges (all non-FULL; the FULL ones are 13 more): a
resolver `added` or `unmeasured` path, or a rule's smoke action, is common in this history.

### Top 5 changed units by breadth (store items)

- `835178a6`: none
- `acfb490b`: none
- `8ec3df76`: none
- `3b405ade`: the_one/interfaces/web/api.py:5049 -> module level (2196 te~ (function) 2,196; the_one/interfaces/web/static/js/areas/admin.js:209 -> func~ (function) 396; the_one/interfaces/web/static/js/areas/admin/system-page.js~ (function) 396; the_one/gleepglorp/page.py:50 -> module level (306 tests) (function) 306
- `8d2555d2`: none
- `2383852d`: none
- `53b87875`: none
- `0dac6795`: none
- `1e6f00c7`: none
- `8203c985`: none
- `45270558`: none
- `73ee740a`: none
- `19fa99cb`: the_one/interfaces/web/static/js/areas/studio/general-tab.j~ (function) 610; the_one/interfaces/web/static/js/areas/studio/routines-row-~ (function) 47; the_one/interfaces/web/static/js/areas/studio/routines-form~ (function) 39; the_one/interfaces/web/static/js/areas/studio/routines-row-~ (function) 7
- `862017b3`: the_one/interfaces/web/static/js/ui/list-pane.js:286 -> fun~ (function) 1,994; the_one/interfaces/web/static/js/areas/chat/chats-list.js:2~ (function) 611; the_one/interfaces/web/static/js/areas/studio/agent-delete-~ (function) 5; the_one/interfaces/web/static/js/areas/studio/agent-delete-~ (function) 5
- `ec6f8cfb`: none
- `aefe859a`: none
- `9989900a`: the_one/connectors/discord/plugin.py:46 -> module level (49~ (function) 49
- `d1955c75`: none
- `f9911dcd`: none
- `ee7a7b58`: the_one/interfaces/web/connectors_api.py:406 -> module leve~ (function) 1,445; the_one/interfaces/web/static/js/areas/studio/agent-connect~ (function) 610; the_one/db/connector_entries.py:36 -> module level (521 tes~ (function) 521; the_one/db/connector_entries.py:188 -> ConnectorEntryReposi~ (function) 192; the_one/connectors/channel_lookup.py:1 -> module level (133~ (function) 133
- `06b86f61`: the_one/connectors/inbound.py -> line 405 changed since the~ (file) 78
- `183e8d70`: none
- `c25e7321`: the_one/interfaces/web/static/js/areas/studio/agent-connect~ (function) 610; the_one/interfaces/web/static/js/areas/studio/agent-connect~ (function) 132; the_one/interfaces/web/static/js/areas/studio/agent-connect~ (function) 126; the_one/interfaces/web/static/js/areas/studio/connector-add~ (function) 110; the_one/interfaces/web/static/js/areas/studio/agent-connect~ (function) 34
- `e1742f5e`: the_one/interfaces/web/api.py:257 -> module level (2196 tes~ (function) 2,196; the_one/db/repositories.py -> line 451 changed since the ma~ (file) 2,071; the_one/db/models.py:284 -> module level (1542 tests) (function) 1,542; the_one/interfaces/web/static/js/areas/studio.js:230 -> fun~ (function) 1,487; the_one/interfaces/web/static/js/areas/studio/agent-data.js~ (function) 1,487
- `1aeec56d`: the_one/interfaces/web/mcp_connection_flow.py:63 -> module ~ (function) 8; the_one/interfaces/web/api.py:3416 -> oauth_callback (1 tes~ (function) 1
- `a02c80f6`: none
- `78b4b079`: none
- `d073132b`: the_one/interfaces/web/static/js/ui/menu.js -> line 10 chan~ (file) 1,464; the_one/interfaces/web/static/js/ui/editor.js:169 -> functi~ (function) 1,457; the_one/interfaces/web/static/js/router.js:384 -> function ~ (function) 1,147; the_one/interfaces/web/static/js/router.js:811 -> function ~ (function) 1,003; the_one/interfaces/web/static/js/router.js:790 -> function ~ (function) 999
- `e3140b24`: none
- `858c3a63`: none
- `5746508a`: none
- `7211f991`: none
- `8bb28a47`: none
- `03fd2075`: the_one/agent/service.py:48 -> module level (1388 tests) (function) 1,388
- `85cac974`: none
- `be54bb4f`: the_one/interfaces/web/api.py:1205 -> module level (2196 te~ (function) 2,196; the_one/llm/provider_service.py:53 -> module level (1439 te~ (function) 1,439; the_one/llm/provider_service.py:319 -> create_provider (143~ (function) 1,439; the_one/agent/service.py -> line 94 changed since the map, ~ (file) 1,388; the_one/knowledge/service.py:41 -> module level (211 tests) (function) 211
- `cbba1a73`: the_one/db/repositories.py -> line 448 changed since the ma~ (file) 2,071; the_one/interfaces/web/static/js/areas/studio/agent-editor-~ (function) 1,487; the_one/interfaces/web/app.py:1727 -> module level (1130 te~ (function) 1,130; the_one/interfaces/web/app.py:4111 -> _websocket_loop (715 ~ (function) 715; the_one/interfaces/web/static/js/areas/studio/general-tab.j~ (function) 610
- `7518aefa`: the_one/mcp/_pool.py -> line 206 changed since the map, fil~ (file) 112
- `9f5cbb1d`: none
- `c3df3d73`: the_one/interfaces/web/api.py -> line 3251 changed since th~ (file) 2,196; the_one/interfaces/web/static/js/gleepglorp-drawer/shell.js~ (file) 1,805; the_one/gleepglorp/page.py:27 -> module level (306 tests) (function) 306; the_one/gleepglorp/page.py:316 -> resolve_page (111 tests) (function) 111; the_one/interfaces/web/static/js/areas/chat/proposal-cards.~ (function) 39
- `cc8da538`: the_one/interfaces/web/static/js/gleepglorp-drawer/fill.js ~ (file) 88; the_one/gleepglorp/proposals/tool.py:174 -> ProposeChangeTo~ (function) 2
- `ab41a3f0`: none
- `a2546415`: none

## Samples

Three ranges, chosen by rule, ranked under EDITED_MAX 20, QUERY_RESERVE 30, BROAD_LINE 50,
CHANGE_PER_FILE 1 (the rule-derived E and L with R=30 and C=1). The `left out:` line is DD8's text
as the pure formatter builds it (Leg 2b wires it into the gate). The full pick lists of the
first and third samples are in the survey's scratch output; here the first sample keeps its floor
and edited head and a few change and query picks, and the two others show their `left out:` line,
area reasons and per-step counts. Nothing is cut from the rule's behaviour, only from this
document.

### overflowing range with the most edited functions

`d073132b` sortie/21: usable at the smallest window (#402)

- `left out: change 2,176 of 2,200, edited 78 of 98, in-file 3,019 of 3,019, query 30 of reserve 30`
- area reasons: all 13 areas, each `floor:area:<name>:unmeasured` (agents, api-errors, chart-corpus, chats, connectors, gleepglorp, knowledge, library, mcp, providers, settings, shell, ui-contracts)

Picks: 26 floor items, 20 edited items (the first 20 of the 98 edited functions, in file order,
`edited:<file>`), 24 change items, 30 query items; 100 in all. The first change picks, with the
tier letter and narrowest breadth in the reason:

```
change change:0/29f/n1 tests/browser/test_flow_narrow_header_actions.py::test_widening_brings_the_chat_button_back_and_narrowing_the_menu
change change:0/14f/n1 tests/browser/test_flow_chat_instance_factory.py::test_a_second_instance_leaves_chats_untouched_and_a_third_destroys_cleanly
change change:0/11f/n1 tests/browser/test_flow_narrow_panels.py::test_agent_panel_fills_the_pane_and_closes_with_focus_back[chromium-key-btn]
change change:0/24f/n2 tests/browser/test_flow_narrow_tabs_menu.py::test_agent_tabs_are_a_menu_button_that_routes
change change:0/5f/n2 tests/browser/test_flow_narrow_layout.py::test_hook_unsubscribes_and_a_throwing_subscriber_breaks_nothing
change change:0/36f/n3 tests/browser/test_agents_chat_action.py::test_chat_from_a_dirty_editor_asks_once_stay_then_continue
change change:0/19f/n5 tests/browser/test_flow_admin_tools_grid_library.py::test_keyboard_tab_switch_closes_the_editor_like_a_click
```

A few of its query picks (reserve 30, `query:<file rank>/<similarity>`):

```
query query:1/0.38 tests/browser/test_flow_narrow_rail_badge.py::test_the_99_plus_badge_fits_the_item_and_the_scrolling_rail_at_the_smallest_window
query query:2/0.28 tests/browser/test_flow_narrow_layout.py::test_wide_layout_shows_both_panes_at_todays_widths[chromium-1024-768]
query query:3/0.28 tests/browser/test_flow_narrow_panels.py::test_narrow_open_state_is_session_only_and_never_stored
```

Of its floor picks, the area floor (`floor:area:<name>:unmeasured`) is 15 items over 13 names and
the security floor 11 items over 5 names (26 in all).

### range with the largest step 2

`c3df3d73` squawk: turnaround 2026-11-25 (#389); 369 function-level and 1,907 file-level step-2
items.

- `left out: change 2,223 of 2,276, in-file 2,988 of 2,988, query 30 of reserve 30, area floor 13 of 13 not reached`
- area reasons: none (a measured change; no floor test reached at or below 50; the security floor ran, 11 items)

Picks: 11 security-floor items, 6 edited, 53 change (the narrow tier first, narrowest 12 up to
39, spread over files), 30 query; 100 in all.

### a FULL range

`8ec3df76` flight/3: Picking and running the hundred (Mission 40) (#429)

- `left out: query 40 of reserve 30`
- area reasons: all 13 areas, each `floor:area:<name>:full`

Picks: 26 floor items, 40 query items, 9 score items (a FULL gate has no change or edited
picks); 75 in all.

## Notes for the reader

- The `left out:` line prints `query N of reserve R` whenever a reserve was set, even when the
  query met it. DD8 gives the form; whether to print it only on a shortfall is a Leg 2b choice.
- **Where this leaves the four values under DD6's rules:** `EDITED_MAX` 20 (no candidate admits 9
  of the 11 ranges with edits); `BROAD_LINE` 50 at either reserve (the narrow tier at 50 already
  overflows its 24 or 29 slots: the median is 37); `QUERY_RESERVE` and `CHANGE_PER_FILE` are the
  operator's choices from the tables above.
