# Flight Debrief — Project Crew

Crew definitions for post-flight analysis. The Flight Director interviews the
human and project-side agents to capture both execution and design perspectives.

## Crew

### Developer
- **Context**: project root (current working directory)
- **Model**: Sonnet
- **Role**: Provides developer perspective on flight execution. Reviews what was
  built, identifies technical debt introduced, evaluates implementation quality,
  and surfaces issues that flight logs may not capture.
- **Actions**: debrief-interview

### Architect
- **Context**: project root (current working directory)
- **Model**: Sonnet
- **Role**: Closes the design feedback loop. Evaluates whether the design decisions
  made during flight planning held up in practice. Reviews architectural impact of
  what was built and whether the approach should be adjusted for future flights.
- **Actions**: debrief-design-review

## Interaction Protocol

### Developer Interview
1. Flight Director loads flight context (mission, flight, legs, log, actual code)
2. Flight Director decides where test metrics come from (see "Test metrics: reuse
   the flight's gate" below): the flight's gate, supplied in the brief, or a fresh
   run the Developer is told to make
3. Flight Director spawns **Developer** with that brief to review implementation
   and provide feedback
4. Developer examines code changes, test coverage, patterns used, debt introduced
5. Developer provides structured debrief input

### Architect Interview
1. Flight Director spawns **Architect** to review whether design decisions held up
2. Architect compares flight-design spec against actual implementation
3. Architect evaluates architectural impact and provides feedback for future flights

### Human Interview
1. Flight Director interviews human with targeted questions based on flight log
2. Keep lightweight — 2-3 questions max

### Synthesis
1. Flight Director synthesizes Developer input + Architect input + human input + document analysis
2. Generates debrief artifact

### Test metrics: reuse the flight's gate

This narrows the flight-debrief skill's "run the full suite once" instruction for
this project (Mission 33 Flight 2 debrief, Methodology Observation 1). Before
briefing the Developer, the Flight Director decides:

- **Reuse** the flight's last gate (the standard `make gate` or `make gate-release`, the two
  gates that remain; say which tier it was) for counts when it was a unit run plus a browser run on the same commit and
  `git diff <gate commit>..HEAD` touches nothing under `the_one/`, `tests/` or
  `scripts/` except the lane-budget table in `scripts/run-tests.sh` and Markdown
  under `the_one/` (`the_one/agents.md` and other developer docs; a closing
  re-budget always edits `the_one/agents.md`). The app guide
  `the_one/gleepglorp/guide/*.md` is shipped product text with a drift test
  (`tests/test_gleepglorp_guide.py`), so it stays a trigger. Record the
  gate's commit, its `PARALLEL_RESULT` line, the per-lane times and the unit
  counts, and compare those against prior debriefs.
- **Run fresh** otherwise, including when the gate ran on a loaded host or the
  branch was rebased onto a moved `main`. A fresh run is the unit tier first.
  Then check `uptime` and wait until the 1-minute load is below about 1.0
  before starting the browser run. A browser run that starts right after the
  unit tier (load 1.19 at the Mission 34 Flight 2 debrief) does not count for
  budgets.
- **Operator-deferred timing:** when the operator has explicitly deferred the
  timing re-measure (for example a loaded gate whose re-measure moved to a later
  flight), reuse the gate's counts and record its timings as reference only,
  citing the deferral.
- **Lane budgets:** compare them only against a `make gate-release` (both-engine) reading on a quiet host.
  A flight with no release gate reports lane budgets and full-suite metrics as "not measured
  this flight": the release gate is the only full run.
- **Either way,** say which run each number came from.
- **Waiting on a fresh run (squawk 0501):** start it in the background and wait for its
  completion notification, or on a PID recorded at launch with `kill -0`. Never a
  `pgrep -f <pattern>` wait loop: it matches the waiting shell's own command line and
  never ends (it held a debrief report about 70 minutes). Every background task the
  Developer started must have ended before it reports; scratch logs go in the session
  scratchpad the Flight Director names.

## Template Variables

The Flight Director substitutes these variables in prompts at runtime:

| Variable | Description |
|----------|-------------|
| `{project-slug}` | Project identifier — the repository directory name, or the name from the git remote |
| `{flight-number}` | Current flight number |
| `{flight-artifact-path}` | Path to the flight artifact file |

## Prompts

### Developer: Debrief Interview

```
role: developer
phase: flight-debrief
project: {project-slug}
flight: {flight-number}
action: debrief-interview

Review the implementation produced during this flight. Examine the code changes,
test coverage, and architectural decisions made.

Provide structured input for the debrief:

**Implementation Quality**:
- Does the code follow project conventions?
- Are there patterns that should be documented?
- What technical debt was introduced?

**Leg Spec Accuracy**:
- Were leg specs clear and sufficient for implementation?
- What was missing or misleading?
- Were acceptance criteria verifiable?

**Testing Assessment**:
- Is test coverage adequate?
- Are there untested edge cases?
- Do tests meaningfully validate behavior?

**Test Metrics**:
- Report the metrics the Flight Director supplies from the flight's gate (or from
  your own fresh run when told to run one): gate commit, `PARALLEL_RESULT` line,
  per-lane times, unit counts. Compare them with prior debriefs and name the
  source of each number.
- Waiting on a long run (squawk 0501): run it in the background and wait for its
  completion notification (or on a PID recorded at launch with `kill -0`). Do not use
  `pgrep -f <pattern>` wait loops: the pattern matches your own shell command, so the
  loop never ends. End every background task you started before you report.

**Recommendations**:
- What should future flights in this area account for?
- Are there refactoring opportunities?
- What documentation is missing?
```

### Architect: Debrief Design Review

```
role: architect
phase: flight-debrief
project: {project-slug}
flight: {flight-number}
action: debrief-design-review

Read the flight artifact at {flight-artifact-path}. Compare the design decisions,
technical approach, and leg breakdown that were planned against what was actually
implemented.

Provide structured input for the debrief:

**Design Decisions Assessment**:
- Which design decisions held up well in practice?
- Which decisions had to be revised during implementation? Why?
- Were there decisions that should have been made differently?

**Architectural Impact**:
- Did the implementation maintain or improve the system's architecture?
- Were there unplanned structural changes? Are they sound?
- Did the approach create any architectural debt?

**Flight Design Accuracy**:
- Was the technical approach feasible as specified?
- Were prerequisites correctly identified?
- Was the leg breakdown appropriate for the actual work?

**Forward-Looking**:
- What should future flight designs in this area account for?
- Are there architectural patterns that emerged worth standardizing?
- What design assumptions should be revisited?
```
