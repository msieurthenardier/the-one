# Sortie: Leaner gates, picked by doodlebug

**Status**: completed

## Charter

### Outcome
A change is checked by the standard gate alone, with doodlebug choosing its browser tests, and the full suite runs in one place only.

### Why Now
doodlebug 0.2.0 is installed on the development host, and since commit `e060aa96` the test runner records every run with it. Mission 41 Flight 1 (2026-12-17) showed two costs of the gates as they are:
- Every one of its standard gates was saturated at 100 browser tests ("change 44 … left out: change 754 of 798"), and leg 3's gate left out `tests/browser/test_studio_mcps_tab.py`, a test the leg's own change made stale. It was caught one leg late.
  - **Corrected 2026-12-18 (design review).** The charter first said that doodlebug ranks that file first of 261 for a one-sentence description of the change. That sentence was written by the Flight Director after the miss was known. For the query the leg's Developer really gave the gate, doodlebug ranks the file 12th (keyword 7, semantic 40), and first is a 33-test file about another section. So this miss is not evidence that doodlebug would have caught it; no case is on record yet where doodlebug's picks catch what the gate missed. The operator's decision to let doodlebug rank at the same gate size stands on other grounds (one ranker, kept by its own project, whose records will show what it catches).
- One edit to `tests/conftest.py` made every later standard gate on the branch end by asking for the full gate, a run of an hour or more.

Operator decisions that shape this sortie (2026-12-17): doodlebug ranks and the gate keeps its size; the Flight Director never runs a gate; `make gate-full` and `make gate-release` overlap and should be simplified; flights and sorties should skip the full gate; the release gate can probably be loosened.

### Success Criteria
- [ ] **doodlebug picks.** The standard gate's 30 query slots and the order of its test-map candidates come from doodlebug. The cap stays at 100. If doodlebug is not installed, the gate still runs and says which picker it used.
- [ ] **One full-suite target.** `make gate-full` and `make gate-release` become one target, and the docs say exactly when it runs.
- [ ] **Flights and sorties close on the standard gate.** Its last line no longer sends a flight or sortie to a second, full gate. The design settles what the gate runs on a harness change instead.
- [ ] **A Developer runs every gate.** The crew rules say the Flight Director runs none.

### Constraints
- The cap of 100 browser tests is not lowered in this sortie.
- doodlebug itself is not changed here. Anything it lacks goes to the operator as a request for that project.
- No app code under `the_one/` changes (`the_one/agents.md` is documentation and does change).
- The gate keeps printing its `capped:` and `left out:` lines and keeps writing doodlebug records.
- Built on its own branch from `main` after the Mission 41 Flight 1 pull request is up. Designed on that flight's working tree, artifacts only.

---

## Pre-Flight

### Objective
Make doodlebug the standard gate's only ranker (it chooses the files for the query slots and orders the test-map candidates), remove the repo's own test search, let a harness change close on the gate's capped set, fold `make gate-full` into `make gate-release` (which then runs only before a release), and write into the crew rules that a Developer runs every gate.

### Open Questions
- [x] What does doodlebug do in the gate? → it ranks, the gate keeps its size (operator, 2026-12-17; DD1 to DD3)
- [x] What does the gate do on a harness change? → the capped set only (operator, 2026-12-17; DD7)
- [x] How loose is the one full-suite target? → whole (every lane, both engines), run only before a release (operator, 2026-12-17; DD8)
- [x] What happens to the built-in search? → retired now (operator, 2026-12-17; DD5)
- [x] Who runs gates? → a Developer, always (operator, 2026-12-17; DD9)
- [x] **Which tests inside a file?** → a quota that shrinks with rank (operator, 2026-12-18, second ruling; DD2). History: the operator first chose deep fill on 2026-12-18. That choice was made on the Flight Director's statement that deep fill would have caught the Mission 41 leg 3 miss, and the design review showed the statement was wrong (see the charter's correction): with the leg's real query the right file is 12th, and deep fill would have given all 30 slots to one wrong 33-test file. The question was put again with both rules of DD2 (deep fill, and a quota that shrinks with rank, the Architect's and the Flight Director's recommendation), and the operator chose the shrinking quota.
- [x] Is the selector's own change gated by the old rule or the new? → its legs close on the gate as the tree has it, and a Developer runs `make gate-release` once at the end, because this sortie changes how everything else is gated (Flight Director; DD12)
- [x] The survey tool and the legacy rule (`python -m scripts.test_history survey`, `cap.rank(inp, [])`) → both stay in this sortie; the survey is the measure for DD3 (Flight Director, design review issues 2, 4 and 5; DD3, DD5, DD10)
- [x] Under `--range A..B`, which tree does doodlebug rank? → revision `B` (Flight Director, design review issue 6; DD1)

### Design Decisions

**DD1. The cap stage asks doodlebug once per gate, with everything pinned, and treats the answer as data.**
- Where: one new small module under `scripts/test_history/` with no other job (the name is the Developer's), called from `cap.inputs` (which already does the I/O: the catalog sync, the store, the scores). `cap_rule.rank` stays pure.
- The call: `<dbug> query --repo <repo> --config <repo>/doodlebug.toml --budget 100% --shape a --refresh-budget <N> [--rev <B>] -- <QUERY>`.
  - `--shape a` (one query): the default splits diff-shaped text into one query per changed file, and a gate sentence that happens to look like a diff must not be split.
  - The child gets `stdin=DEVNULL`: a query of exactly `-` makes doodlebug read standard input, and `--` does not prevent that.
  - `HF_HUB_OFFLINE=1` is set in the child's environment, so a gate never downloads a model (doodlebug sets it for its background index only).
  - `DOODLEBUG_CACHE` is inherited on purpose: it names the host's index.
  - `<dbug>` is `DBUG` if set, else `dbug` (the runner's convention since `e060aa96`).
  - `--repo` and `--config` are given explicitly, and `DOODLEBUG_CONFIG` is removed from the child's environment, so a shell setting cannot point the gate at another config.
  - `DOODLEBUG_AUTO_INDEX=0` is set in the child's environment: with it at 1 a query starts a detached `dbug index` on half the cores, which would run under the gate's browser lanes.
  - `--refresh-budget` is given explicitly (the value is set at leg design, large enough to embed a change's edited test files inside the call, and always below the 60-second limit).
  - `--` comes before the text: it is positional, and a query that starts with `-` would be read as an option.
  - Under `GATE_SELECT_ARGS="--range A..B"` the call passes `--rev B`, the change's new revision. Without a range it ranks the working tree.
- The version comes from a second, cheap call (`<dbug> --version`, about 0.07 s): the query's JSON carries no version. It must be 0.2.0 or later, and the answer's `schema` must be `doodlebug.query/1`.
- Bounded: a time limit of 60 seconds by default, in its own environment variable (not the runner's `DOODLEBUG_TIMEOUT`, which bounds cheap calls at 30); on timeout the child's process group is killed. Exit 2, a non-JSON answer, a wrong schema or a wrong shape all mean "no ranking". The module validates the answer and never raises into the cap stage.
- What is read: each test's `id.path`, `rank`, `score`, and `passage.start_line` and `passage.end_line` when present; `query.mode`, `index.vectors` (as built: `index.without_vectors`, the key doodlebug 0.2.0's answer carries; corrected at the flight review) and `notes`. A path that is not one of the gate's collected browser test files is dropped. The passage text is never used or printed (doodlebug's README: it is the repository's own content and untrusted).
- What doodlebug gives, measured (design review): with `--budget 100%` every file in scope is ranked (259 to 261), in 3.7 to 4.9 seconds, about 640 MB of memory and a 210 KB answer. **Passages come for the first 50 files only**, and about half of those are the file's opening docstring. So "which function inside the file" is known for few files; DD2 and DD3 do not depend on it.
- How the rule receives it: two new explicit fields on the cap stage's inputs, a file rank per path and (where the passage falls inside one test function) that function's id. The existing `similarity` map (function id to cosine) is not reused: doodlebug's scores tie at six decimals, and faking floats would bend `_query_order`'s tie-breaks and print a meaningless `/0.03` in every reason.
- With no `QUERY`, or when the change triggers nothing, the gate makes no call. The picker line then says `picker: none (no query)` or `picker: none (nothing to rank)`.
- The answer is kept in memory per (query, revision) inside the module, because `replay` and the survey call the cap stage many times in one process.
- The gate prints one new line after `query:`: `standard gate: picker: doodlebug <version> (<mode>), <N> files ranked, <M> without vectors`, or `standard gate: picker: none (<reason>)`.
- The ranking depends on the device doodlebug's model runs on (its `docs/interface.md`: the top-ten order is not stable when the device changes). The docs say so: two hosts can pick different query tests for the same change.
- Rationale: one query call keeps the cost at about 4 seconds; pinning removes every input the gate does not own; treating the answer as data keeps the M40 rule that a selector proposes and this repo clamps.

**DD2. How the query slots are spent across doodlebug's files: a quota that shrinks with rank (Rule B; operator, 2026-12-18).** Rule A is kept below as the rejected alternative.
- Common to both rules:
  - The reserve stays as it is: `min(30, free - edited)` items, filled only when a ranking exists and the change triggers anything, with the existing give-back of unused slots and `QUERY_MAX_ITEMS` 40 as its ceiling.
  - Files are visited in doodlebug's rank order.
  - Inside a file the order is: functions the per-test store measured as running the changed code (function-level evidence, then file-level), then the passage function when there is one, then the gate's existing no-query order (score, duration, id).
  - Under both engines a function costs two items, so the reserve holds half as many functions.
  - Today's code is `cap._query_order`, `_query_picks` and `_infile_picks`, which `cap_rule.rank` calls; the new rule replaces those calls in `cap_rule.rank` only (item 4 below).
- **Rule A, deep fill** (not chosen; the operator's first choice of 2026-12-18, made on a wrong statement and withdrawn): each file is taken whole before the next one starts. Browser files hold a median of 10 test functions (75th percentile 17, 90th 29, maximum 73), so the slots usually cover one to three files. When the first file is right, most of its tests run. When it is wrong, most or all of the slots are spent on it: for Mission 41 leg 3's real query, all 30 on one 33-test file.
- **Rule B, a quota that shrinks with rank** (**chosen**; recommended by the Architect and the Flight Director): the first file gets up to 8 functions, then 6, 4, 3, 2, 2, and 1 each after that, until the reserve is full (about ten files in Chromium). Unused quota from a small file passes down the list.
  - It keeps most of deep fill's weight on the best file without betting the whole reserve on it.
  - **The rule in full (design review cycle 2; the Flight Director's settings, all implementation detail under the operator's ruling):**
    1. **Units.** A quota counts test functions. The reserve and `QUERY_MAX_ITEMS` stay in items. One engine: 8, 6, 4, 3, 2, 2, then 1 for every later file. Both engines (`len(inp.engines) == 2`, a function costing two items): each quota halved and rounded up, so 4, 3, 2, 2, 1, 1, then 1 for every later file. The tail is never 0. A function that does not fit the items left is skipped and the next one tried; the existing stranding of an odd reserve under both engines stays as it is (its test stays).
    2. **Positions and carry.** Positions are counted over files that still have a function to give. A file with none (all of its functions already picked by an earlier step, or not collected) takes no position and no quota. When a file gives fewer functions than its quota, the unused part is added to the next file's quota and keeps passing down until spent.
    3. **The second pass after the give-back** (up to `QUERY_MAX_ITEMS`) resumes where the reserve stopped: the same sequence, each file's unspent allowance, no restart from the first file.
    4. **Where the code lives.** Rule B is new code in `cap_rule`, with the quota sequence a `cap` constant read at call time and printed among the gate's settings as `CAP` is. It is **not** written into `cap._query_picks`, `_infile_picks` or `_query_order`: the legacy rule calls those, and the survey's "old rule" column must not change under it.
    5. **The in-file step when a ranking exists:** files in doodlebug's rank order with unranked files last, functions in the no-query order.
    6. **Reason strings.** `query:<rank>/<sim>` becomes `query:<file rank>/<hit|passage|order>` (which of the three in-file sources picked the function), and the in-file step's reason is `in-file:<file rank>`. DD12's recorded check reads them.
    7. Stated defaults: a measured function keeps its `step2_order` position inside its file; a passage span is read at the revision that was ranked; ranks are re-numbered over the files that survive DD1's filter; a file doodlebug did not rank has rank infinity and sorts after every ranked file; ties fall to the no-query order, which ends on the id, so the result is deterministic.
- Neither rule would have run the stale test of Mission 41 leg 3 for the leg's real query (the file is 12th). That miss is no longer the test of this decision.
- The durable answer is ranking below file level in doodlebug (several passages per file, or function-level ids). It goes to the operator as a request for that project; Rule B is replaced when it exists.

**DD3. doodlebug's rank orders the test-map candidates, differently in the two tiers.**
- `cap_rule.step2_order` keeps its leading keys (tier, then function-level before file-level evidence, then the one-item-per-file passes) and its grouping. The file rank joins the tail tuple:
  - broad tier: file rank first in the tail, ahead of breadth, hits, score, churn, seconds and id: `(rank, narrowest, -narrow_hits, -hits, -score, -churn, seconds, id)`;
  - narrow tier: file rank directly after `narrowest`, so the narrowest measured evidence still wins and the rank breaks every tie after it: `(narrowest, rank, -narrow_hits, -hits, -score, -churn, seconds, id)`.
  - The rank is the same for every item of a (tier, level, file) group, so the order inside a group and its pass numbers do not change; the rank only reorders files against each other within a pass.
- With no ranking the tail is exactly today's.
- Rationale: M40 found that on a narrow change the code match already finds the right tests and a query adds noise, and that the cap binds on broad changes (24 to 44 slots against about 2,000 candidates). So the rank leads only where the measured evidence is weak.
- **Measured with the survey, not with replay or backtest.** `python -m scripts.test_history survey` (M40 F4) re-ranks the cap stage's inputs for about 43 first-parent merges, each with its query, against a pinned per-test store (`--expect-store`). The leg records, per range, how many function-level narrow-tier change picks the new order displaces, and how the broad-tier picks move.
  - **The displacement figure is new survey code, defined here:** for one range, the function-level narrow-tier items the change step picks under the no-ranking order (the same tree, the same inputs, the rank fields empty) that it no longer picks under the ranked order, over the number picked under the no-ranking order. The threshold below is that ratio summed over the surveyed ranges.
  - **What the survey reads once `cap.inputs` stops calling `_similarities` (leg 1):** its query cells and `check_reserve` read the new rank fields, not `inp.similarity`; its "old rule" column is the legacy rule without a query from then on (the "before" numbers, with the old search's query column, are taken on `main` at the start of leg 1); its `QUERY_DOWN` text follows the new warning wording, as replay's does.
  - Old revisions have few vectors in the host's index, so at `--rev B` a surveyed range leans on keywords unless the refresh budget covers its changed files. The survey records the "without vectors" count per range and runs with a larger refresh budget (or a warmed cache) than the gate's; both values are recorded with the numbers.
  - `python -m scripts.test_map backtest` never runs the cap stage or a query, so its result (11 of 19) cannot move; it is not used.
  - `replay` (2 of 10) is recorded before and after as a baseline only, labelled NOT BLIND: its ten cases come from one commit pair, M40 called them spent, and doodlebug's own evaluation set includes changes from this repository.
- Divert rule (Flight Director's threshold): if the new order displaces more than one in ten of the function-level narrow-tier picks across the surveyed ranges, the leg stops before landing and the numbers go to the operator.

**DD4. Without doodlebug the gate still runs, on its no-query order, and says so.**
- Missing executable, a version below 0.2.0, a timeout, exit 2, a malformed answer or a wrong schema: the gate prints `picker: none (<reason>)` and uses the order it uses today when no query is given. It never fails for this alone.
- A keyword-only answer (no model on the host) is used as it is; the picker line says `keyword`.
- Rationale: the charter's first criterion; and CI, a fresh machine or a broken install must not stop a gate.

**DD5. The built-in test search is removed, in leg 2.** *(Operator, 2026-12-17.)*
- Removed: the `search` and `search-check` subcommands of `python -m scripts.test_history`; `scripts/test_history/search.py` and `vectors.py`; the code that reads and writes the `vectors.npz` store (a file already on a host is left where it is; the docs say it can be deleted by hand); `cap._similarities`; the `similarity` input **together with its last readers**, the legacy rule's query paths in `cap._query_picks`, `_infile_picks` and `_query_order`, so that from leg 2 the legacy rule ranks without a query (the survey's "old rule" column has been the no-query rule since leg 1, DD3); `tests/test_test_history_search.py` (27 tests), `tests/test_test_history_search_model.py` and `tests/test_test_history_vectors.py` (corrected at design review cycle 2: these are test files, not helpers), and the `tests.test_test_history_search_model` entry of `tests/conftest.py`'s `_EMBEDDING_REAL_LOAD_MODULES`; the `FakeSession` in `tests/test_test_history_cap.py`; `cap.HISTORY_OFF_WARNING`'s cold-embed wording; the `--query` help text in `scripts/test_map/__main__.py` that describes the search fallback.
- Kept, and why:
  - `describe.py`: the catalog calls `describe_tree`, `description_sha` and `DESCRIPTION_VERSION` (`description_sha` is the hash of `embed_text`).
  - `replay` and the survey: both import `search` only for `search.strip_title`. `strip_title` and its label patterns move to a kept module first, and both tools import it from there. `replay`'s `SEARCH_DOWN` text and its `search_unavailable` output follow the new warning wording.
  - The catalog, the per-test store and `make test-map-per-test`, the failure history and `report`, `cases`, the floor.
  - The legacy rule (`cap.rank(inp, [])`, `LEGACY_STEPS`, the `params=None` paths): the survey's "old rule" column uses it (DD10).
- Leg 2 starts with a fresh grep for importers of `search`, `vectors` and `similarity` across `scripts/`, `tests/` and the Makefile. A test-only consumer missing from the list above is removed or repointed with the rest and reported; only a consumer outside the tests and these tools stops the leg (Adaptation Criteria).
- Nothing under `the_one/` or `evals/` imports these modules, and no make target uses them (design review). The product's bundled embedding model is untouched: the knowledge bases use it.
- Doc pins move with it: `tests/test_test_history_search.py::test_every_command_in_the_usage_text_is_in_the_agents_md_section` is replaced by an equivalent pin in a kept test file; `the_one/agents.md` "Test catalog and search (M40 F2)", its "Per-test store upkeep" and survey lines, and the `CLAUDE.md` sentences that name `search` and `search-check`.
- Why leg 2: the removal's docs sit in the same `CLAUDE.md` and `the_one/agents.md` sections leg 2 rewrites, and "before" numbers are taken in leg 1 while the old ranker still exists.

**DD6. A gate's record says it was a gate.**
- The standard gate's doodlebug record carries its kind, cap and query beside the engines the runner already passes (`--selection=gate=standard`, `--selection=cap=100`, `--selection=query=<text>`). The release gate's carries `gate=release`.
- Mechanism (corrected at design review cycle 2):
  - The **kind** comes from one environment variable that `scripts/standard_gate.sh` sets to `standard` and the release recipe sets to `release`. It is not read from the file: a hand-made `select --cap` file run through `--select` must not be recorded as a gate.
  - The **cap** and the **query** come from the capped file's own header. `cap_render.capped_text` gains a `# cap: N` line beside its `# query:` line, and the header reader `parse_capped` (which today reads only the engines, the floor cases and the child lines; `parse_selection` skips every `#` line) learns the two. No separator has to be invented for a query that can hold any character.
  - With the variable unset the runner behaves as today.
- Two doodlebug limits, accepted and documented: a selection value is clipped at 200 characters, and a value that holds `..` or starts with `/` or `~` is stored as `<outside>`, so such a query is not kept in the record.
- Rationale: doodlebug's next mission learns from records; a capped run that looks like a plain run teaches it the wrong thing. This repo's runner changes, doodlebug does not.

**DD7. A harness change closes on the capped set; a selector that fails does not pass.** *(Operator, 2026-12-17, for the first half.)*
- On a FULL change the gate runs what it runs today (every area's floor tests, the security floor, the query picks and the scored tests, at most 100, in the engines the selection names) and stops there. The engines are **not** always both: `_engines` asks for both only when an engine-harness path changed, so a FULL change from `tests/conftest.py`, an unmapped path or `scripts/test_map/**` runs Chromium alone. The last line prints the engines from the selection and is worded from the cause, since FULL has several:
  - a harness or build file changed, or a path no rule covers: `standard gate: FULL change (<reason>): ran the capped set in <engines>; the full suite next runs at the release gate`;
  - no usable map (missing, unreadable, wrong schema): `standard gate: FULL change (<reason>): ran the capped set in <engines>`, with nothing appended, because the selector's reason already ends "(make test-map builds one)". The gate still passes on its capped set.
- **The cause is carried as data, not read from the reason's words:** the selector's JSON gains a `full_kind` (`harness`, `unmapped`, `map`, `change` for `change.full_reason`, `error`), and the gate script switches on it.
- Nothing asks for another gate.
- A FULL change that selects no browser test still fails the gate (exit 1), as today.
- **A selector that fails no longer passes.** Two cases, one ending:
  - a crash of the selector or the cap stage: the gate runs the floor alone, as today;
  - the selector's own `selector error: …` reason (`select.py::set_full`, `full_kind` `error`), which today closes quietly as a FULL change: the gate runs the capped set the selector still gave (the Flight Director's choice at design review cycle 2: more signal for the same exit).
  - In both the gate exits non-zero whatever ran: the runner's exit code when a test failed, otherwise 1. Last line: `standard gate: the selector failed (<reason>): what ran does not gate this change; fix the selector and run the gate again`.
- Rule-table entries (`scripts/test_map/rules.py`):
  - `.doodlebug/**`: no browser test depends on it. Today a committed results record matches no rule and makes the change FULL (an untracked one is ignored with a warning).
  - `doodlebug.toml`: harness. It sets the picker's scope.
  - `scripts/test_history/**`: harness, except its offline tools (`replay*`, `survey*`, `squawks`, `catalog_cli`, `__main__`), which stay as "no browser test depends on it". Today the whole directory is classed as "the gate imports none of it", which stopped being true when `select --cap` began importing `cap`: the gate now imports 23 of its 31 modules (`code_match`, `freshness`, `catalog`, `report`, `store` and others, design review cycle 2), and a change to any of them would select no browser test. Rules are first-match, so the exceptions and the new harness rule sit before the existing `test-history` rule, which is then removed or left as the exceptions' home. Since a FULL change no longer asks for a second gate, the wider class costs one capped run.
- A cheap guard on the accepted risk, in leg 2: the catalog sync already collects the browser tests, so when the count of collected browser items falls against the previous catalog the gate prints a warning line with both numbers. This is the realistic miss of a capped close: a `conftest.py`, `pyproject.toml` or `uv.lock` change that silently skips or deselects tests outside the capped set. A warning, not a failure (tests are deleted on purpose too). It may be dropped to a squawk if it turns out not to be small.
- This reverses the "run `make gate-full` before merge" half of M40 F3 DD12; the other half (the standard gate never runs the full suite by itself) stands.
- Accepted risk, stated: with CI's browser job down since about 4 December, a harness fault that breaks tests outside the capped set is found at the next release gate, not before merge.

**DD8. One full-suite target: `make gate-release`, whole, before a release only.** *(Operator, 2026-12-17.)*
- `make gate-release` keeps its recipe: the unit tier, then every browser lane in Chromium and WebKit.
- `make gate-full` becomes a stub that prints `gate-full is now gate-release (sortie 31)` and exits 2, so an old habit or script fails loudly instead of running something else. The stub is removed in a later cleanup.
- When it runs: before a release tag. **Not** at a mission's last flight, which closes on the standard gate like any flight.
- Consequences of a release-only full run, recorded as accepted with the ruling:
  - lane budget readings and the debrief's full-suite metrics are taken at release gates only; a flight debrief between releases reports them as not measured;
  - the test history's full-run scores (`report`) grow only at releases, so its deletion candidates move slowly;
  - doodlebug's `--complete` records come only from release gates and whole both-engine `--lane` runs.
- The lane-budget rule's "quiet host" wording is left as the docs have it today; it is not restated here (M40's open action item on loaded readings is not this sortie's).
- The "both engines for now (DD10)" wording of Mission 39 goes from every copy: there is no Chromium-only full run to return to.
- `tests/test_standard_gate.py::test_the_full_and_release_gates_run_every_browser_lane` pins the release target alone, and gains a pin on the stub; `test_gate_help_text_describes_the_capped_gate` stops requiring "gate-full" in the gate's help line; `test_selector_crash_runs_the_floor_alone` flips to the new exit code and line.

**DD9. A Developer runs every gate.** *(Operator, 2026-12-17.)*
- `.flightops/agent-crews/leg-execution.md` "Gate tiers" says:
  - a leg and a fix pass close on the standard gate run by their Developer;
  - the last leg's gate, and the last fix pass's, carries a **flight-level sentence** that the Flight Director writes into the spawn prompt, because under DD3 the query orders every candidate of the flight's whole diff;
  - a flight or sortie closes on that gate when nothing changed after it. "Nothing changed" is defined: no change outside `missions/**`, `sorties/**`, `squawks/**` and `.doodlebug/**` since the gate, shown by the `git status --short` the Developer records at gate time against the one at commit time. A root document (`CLAUDE.md`, `the_one/agents.md`, `README.md`) counts as a change: unit doc pins read them;
    - *Amended at the flight review, 2026-12-18 (Flight Director; the definition stands, its evidence changes):* `git status --short` shows a path's state, not its content, so a second edit to an already-modified file is invisible to it. The evidence is a **tree fingerprint**: one hash over the diff against `HEAD` and the contents of the untracked files, both outside the four excluded directories. The Developer who runs a gate records it; the Developer who commits recomputes it before staging anything and does not commit on a mismatch.
  - otherwise a Developer is spawned to run the gate; the release gate is likewise run by a Developer spawned for it;
  - the Flight Director starts no gate and no test run; it reads the result.
- A short "Developer: Run Gate" prompt is added to the crew file for the spawned cases, with the standing hygiene rules.
- `CLAUDE.md`'s Flight Director paragraph gains one clause. `.flightops/agent-crews/flight-debrief.md`'s test-metrics rule names the two gates that remain.
- The crew file is project configuration, edited by the Developer in this sortie; the plugin's own skill text is not touched (it does not say who runs a gate).

**DD10. `cap.py`'s recorded debt: the mechanical part only, first, in leg 1.**
- Done: a `cap_types.py` for the shared types, and complete test stubs in place of the `getattr` shims (M40 debrief recommendation 4), with a byte-identical proof of the cap stage's output on the recorded cases before the ranking changes (M40's pattern).
- Not done here: retiring `params=None`, `STEPS` and the legacy rule. The survey's old-rule column depends on them, and the survey is this sortie's measure (DD3). That part of the debt stays recorded.
- If even the mechanical part needs a behaviour change, the leg drops it and reports; the ranking change does not wait on it.

**DD11. Every copy of the gate rules changes together, and two stale facts are corrected with them.**
- The copies: `CLAUDE.md` (the three command lines, "Gates (M39, M40)", "Optional test search", the test-history line that names `search`), `the_one/agents.md` ("Gate tiers (M39 F1)", "Capped gate (M40 F3)", "Test catalog and search (M40 F2)", the host-policy lines), `.flightops/agent-crews/leg-execution.md` and `flight-debrief.md`, `README.md`, `CONTRIBUTING.md`, `.github/pull_request_template.md`, `ci/README.md`, the `Makefile` help strings, `scripts/run-tests.sh --help`. The design review confirmed these are all the readers of `gate-full`, with `scripts/standard_gate.sh` and `tests/test_standard_gate.py`.
- Corrected: `ci/README.md` and `the_one/agents.md` say the browser suite runs on every push to `main`; they will say CI has been down since about 4 December by the operator's choice and that the release gate is the only full run until it returns. Squawk 0505 (the expected unit skip count under `THE_ONE_TEST_NETNS=1` is 17, not 16) is completed as it asks: the fifth skip is named from a `-rs` run, and the number follows.
- `CLAUDE.md` must not grow: each edit replaces text.
- The branch is cut after Mission 41 Flight 1's pull request merges or is rebased over it: both edit `CLAUDE.md` and `the_one/agents.md`.

**DD12. This sortie's own gates.**
- Leg 1 closes on `make gate` as leg 1's tree defines it: a FULL change in both engines, ending on today's line. Two rules for that one gate: its request to run `make gate-full` is not acted on (the release gate below replaces it), and any `selector failed` line fails the leg even though today's script would let the floor's pass stand.
- Leg 2 closes on `make gate` with the new endings live.
- After the last leg and its review, a Developer runs `make gate-release` once. This is the one exception to DD8's "before a release only", taken because this sortie changes what every later gate runs.
- Recorded check, select-only, no browser run and no pass bar: `python -m scripts.test_map select --cap 100 --range A..B --source-only --query='<leg 3's gate query, word for word from the Mission 41 flight log>' --explain`, where `A..B` is Mission 41 Flight 1's commit. Run on `main` (before) and on the leg 1 tree (after), with doodlebug at `--rev B` and the per-test store's hash recorded. The log records the step and reason of every `tests/browser/test_studio_mcps_tab.py` pick in both. The check is NOT BLIND, and the expectation is stated honestly (corrected at design review cycle 2): that file is 12th for that query. `--source-only` drops every changed path under `tests/` (`select.py`: "`if not f.path.startswith("tests/")`"), so in this check the commit's `tests/conftest.py` does **not** make the selection FULL and the edited step can **not** pick the file: whatever picks it is the ranker alone, which is why the flag is kept. Under Rule B a 12th file's quota is one function, so at most one of its tests is expected, and it need not be the stale one.

### Citation Audit
Checked 2026-12-17 and 2026-12-18 by the Flight Director's survey (a read-only Sonnet agent, rows marked S), by the Flight Director directly (F) and by the Architect's design review (A), against the tree at `e060aa96` plus Mission 41 Flight 1's work (which touches none of these files except `CLAUDE.md` and `the_one/agents.md`).

- `Makefile` `gate-full`, `gate-release` - identical recipes (`$(MAKE) test-unit`; `$(MAKE) test-browser THE_ONE_TEST_ENGINES=chromium,webkit`); `gate` runs `test-unit` then `scripts/standard_gate.sh` with `QUERY` and `GATE_SELECT_ARGS` (S) - verified
- `scripts/standard_gate.sh` - calls `python -m scripts.test_map select --cap 100 --output … --json [--query=…]` once per gate; prints `capped:`, `left out:`, `engines:`, `query:`; FULL prints its line before and last; a selector crash runs `python -m scripts.test_map floor` then the runner with `THE_ONE_FLOOR_CASES=1` under both engines and exits with the runner's code (lines 84 to 89) (S, A) - verified
- `scripts/test_map/select.py` - `set_full` clears `files` (lines 56 to 59) and is also called with `selector error: …` (line 113); an unmapped path is FULL (line 355) (A) - verified
- `scripts/test_map/diff.py` - untracked files outside `UNTRACKED_ROOTS` (lines 118 to 122) are ignored with a warning, so an untracked `.doodlebug/` does not make a change FULL and a committed record does (A) - verified
- `scripts/test_map/__main__.py` - `--range` works with `--cap` and `--query` (lines 143 to 172); `--query` needs `--cap`; `--source-only` exists (A) - verified
- `scripts/test_history/cap.py` - `inputs()` does the I/O; `_similarities` builds `scripts.test_history.search.Session`; `Inputs.similarity` is `dict[str, float]`, function id to cosine; `PARAMS`, `QUERY_PER_FILE` 3 and `QUERY_MAX_ITEMS` 40 live here and `cap_rule` re-exports them; `_query_order`, `_query_picks` and `_infile_picks` hold the query-slot rule; the legacy rule is "kept for the survey's comparison" (lines 20 to 21); `getattr` shims at lines 552, 667, 669, 671 (S, A) - verified
- `scripts/test_history/cap_rule.py` - `rank` is pure; the reserve opens on `if inp.similarity and inp.triggered` (line 196); `step2_order`'s tail tuple is at lines 86 to 94; step 2 never reads similarity (S, A) - verified
- `scripts/test_history/replay.py:24` and `survey.py:27` - import `search` for `strip_title` only; `survey.py` calls `cap.rank(inp, [])` at lines 191 and 401 (A) - verified
- `scripts/test_history/describe.py:10` - "`description_sha` is always the hash of `embed_text`"; the catalog imports `describe_tree`, `description_sha`, `DESCRIPTION_VERSION` (A) - verified
- `scripts/test_map/backtest.py` - imports `build, causes, diff, select, store, testfiles, tree_check, tuning`; no cap stage, no query (A) - verified
- `scripts/test_map/rules.py` - `HARNESS` lists the conftest files, the app spawn and pool helpers, `_ui_engines.py`, `scripts/run-tests.sh`, `scripts/standard_gate.sh`, `scripts/test_map/**`, `Makefile`, `pyproject.toml`, `uv.lock`; `scripts/test_history/**` has its own non-FULL rule with the comment "the gate imports none of it" (lines 206 to 208); no rule names `doodlebug.toml` or `.doodlebug/**` (S, A) - verified
- `scripts/run-tests.sh` (since `e060aa96`) - `dbug begin --out-state` before pytest, `dbug record … --label … [--selection=--engines=<list>] [--state …] [--complete]` after; `DBUG`, `DOODLEBUG_RECORD`, `DOODLEBUG_RUN_LABEL`, `DOODLEBUG_TIMEOUT`; `--complete` only for whole both-engine runs (lines 1121, 1313); it names `gate-release` and not `gate-full` (S, A) - verified
- doodlebug `query` - `--budget N|P%`, `--compact`, `--shape`, `--keyword-only`, `--rev`, `--repo`, `--config`, `--refresh-budget`; the text is positional; ids are `{"path": …, "case": null}`; with `--budget 100%` all 259 to 261 files are ranked and passages are returned "for the first 50 tests only"; a file with no vectors has `ranks.semantic: null` and keeps a rank; the JSON has no version key (F, A, by running it) - verified
- doodlebug at `e060aa96` for Mission 41 leg 3's real gate query (flight log, "Gate query: 'a new Sub-agents section on the agent Tools tab with a switch and a limit field, saved by its own PUT …'") - `tests/browser/test_studio_mcps_tab.py` is rank 12 (keyword 7, semantic 40), passage lines 1 to 37; rank 1 is `test_flow_connectors_agent_section.py` (33 test functions); the stale test `test_tools_tab_holds_built_in_and_mcp_sections_in_order` starts at line 1332 of a 32-test file (F, A, each by running it) - verified
- doodlebug `docs/interface.md` - within a schema major version keys may be added and are never changed or removed; "Ranking is per file for now"; records are not read by ranking yet; the top-ten order is not stable when the device changes; a `--selection` value with `..` or a leading `/` or `~` is stored as `<outside>` (lines 477 to 479) (S, A) - verified
- Browser test files at `HEAD` - 259 files, 3,363 test functions; per file min 1, median 10, 75th percentile 17, 90th 29, max 73 (A) - verified
- `tests/test_standard_gate.py` - 20 test functions with a stubbed python and runner, including `test_the_full_and_release_gates_run_every_browser_lane`, `test_gate_help_text_describes_the_capped_gate` (requires "gate-full" in the help line) and `test_selector_crash_runs_the_floor_alone` (asserts exit 0 and "make gate-full") (S, A) - verified
- `tests/test_test_history_search.py::test_every_command_in_the_usage_text_is_in_the_agents_md_section` - pins the command list against `the_one/agents.md` and `CLAUDE.md`; the file has 27 tests (S, A) - verified
- `.flightops/agent-crews/leg-execution.md` "Gate tiers", item 1 - "(the Flight Director's flight gate writes it from the legs' objectives)", the only statement of who runs a flight's gate (S, F) - verified
- `missions/39-a-ten-minute-gate/mission-debrief.md` - CI down since about 4 December, by the operator's choice; `missions/40-the-hundred-that-matter/` debriefs - replay 2 of 10 ("spent and serve only as a baseline"), backtest 11 of 19, recommendations 1 to 4 (S, A) - verified

### Prerequisites
- [x] Mission 41 Flight 1's pull request (#443) is merged, or the sortie branch is rebased over it; the branch is cut from current `main` after a fetch (merged 2026-12-18 as `8cec1e34`; branch `sortie/31-leaner-gates-picked-by-doodlebug` cut from it)
- [x] doodlebug 0.2.0 or later answers on the host with a usable model (`doodlebug status`: `model.usable` true); `dbug index` has been run (re-verified at each leg: the index belongs to the host, not the repo) (2026-12-18: 0.2.0, model usable, 261 tests in scope, 256 with vectors, 5 without)
- [x] The test map and the per-test store are usable on the host (the selector prints no "no usage map" line); their freshness is read at leg 1 and the store's hash recorded for the survey and DD12's check. No rebuild is planned, since this sortie changes tooling only; a stale-store warning is recorded, not acted on (2026-12-18: both files present; per-test store sha256 `a38ac264…e03d6`, the Mission 40 pin; the selector's own lines are read at leg 1's first command)
- [x] Host quiet before any gate (one gate at a time, at most 3 lanes); re-checked at each leg (the load before each gate is in the flight log; other projects' sessions loaded the host, so no run of this sortie is a lane budget reading)

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Prerequisites verified
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
Two legs. Leg 1 brings doodlebug in beside the old ranker's code and measures it. Leg 2 takes the old ranker out and changes the tiers and the rules. The split follows the design review: the removal's docs live in the sections leg 2 rewrites, the "before" numbers need the old ranker present, and leg 1 as first drawn was too large.

**Leg 1 `doodlebug-picks`** — DD1 to DD4, DD6, DD10, and the rule-table entries of DD7.
- Order: `cap_types.py` and the test stubs with the byte-identical proof; the "before" numbers (the survey with the store pinned, `replay`, DD12's select-only check on `main`); the doodlebug module with its tests against a fake `dbug` (the pattern of `tests/test_run_tests_doodlebug.py`: a script named by `DBUG` that prints a canned answer); the two new input fields; the query-slot rule (DD2's Rule B, as new `cap_rule` code); the candidate order (DD3); the survey's displacement figure and its move to the rank fields (DD3); the picker line in `cap_render` and `standard_gate.sh`; the fallback; the record's selection (DD6: the kind variable, the `# cap:` header line, `parse_capped`); the rule-table entries; the "after" numbers.
- From this leg on the gate ranks with doodlebug. `cap._similarities` is no longer called by the gate; its code, `search.py` and the legacy rule's query paths stay until leg 2.
- The leg is large. Its Developer may land it as two passes without a design change: 1a (the mechanical cleanup with its byte-identical proof, and the "before" numbers) and 1b (the rest). The Flight Director decides at leg design whether to make them two legs.
- Tests: `cap_rule` cases for the query-slot rule (both quota sequences, the carry, a file with nothing left, the second pass, a function that does not fit) and the candidate order in both tiers (pure, no process); module cases for every pin in DD1 (the argument list with `--shape a`, the environment with `HF_HUB_OFFLINE` and without `DOODLEBUG_CONFIG`, closed standard input, the `--` separator, `--rev` under a range, the process-group kill) and for each fallback reason; gate-script cases for the picker line; runner cases for the extra `--selection` arguments. No test calls the real doodlebug.
- One real `make gate` on the leg's own tree, with the picker line recorded (DD12's two rules apply).

**Leg 2 `one-full-gate`** — DD5, DD7 to DD9, DD11, DD12.
- The search removal: `strip_title` moved first, then the deletions, the doc pin's replacement, the warning wording.
- `scripts/standard_gate.sh` and the selector: `full_kind` in the selector's JSON; the cause-worded FULL line with the engines from the selection; the selector-failure exit and line for both cases; the collected-count warning (its words are the Developer's: it names both counts); `Makefile`: the stub and the help strings; their tests.
- The crew files and every doc copy in one pass, from the list in DD11; squawk 0505.
- The leg's own gate with a sortie-level sentence, then (after the flight review and its fixes) the Developer-run `make gate-release`.

### Checkpoints
*(The checkpoints below use the spec's original two-leg numbering; execution split the first into `cap-cleanup-and-baselines` and `doodlebug-picks`.)*
- [x] Leg 1: the cap stage's output is byte-identical after the mechanical cleanup
- [x] Leg 1: with a fake `dbug`, the query slots follow the settled rule and the candidate order follows the ranking in both tiers; every pin of DD1 is tested; every fallback prints `picker: none (<reason>)` and the gate passes
- [x] Leg 1: the survey's displacement counts, `replay` (NOT BLIND) and the select-only check recorded before and after; a real gate shows the picker line and its record carries `gate=standard`, the cap and the query
- [x] Leg 2: `search`, `search-check`, `search.py` and `vectors.py` are gone and nothing imports them; `replay` and the survey still run; the doc pins pass
- [x] Leg 2: a FULL change ends on the reason-worded line and asks for nothing; a selector failure of either kind exits non-zero; `make gate-full` prints the pointer and exits 2; `make gate-release` runs every lane in both engines
- [x] Leg 2: no copy of the rules names `gate-full` as a gate, "DD10", or the Flight Director's flight gate; the crew file has the Run Gate prompt and the definition of "nothing changed" (its evidence became a tree fingerprint at the flight review; other flights' own DD10s in `the_one/agents.md` stay)
- [x] Flight review, fixes, then one Developer-run `make gate-release`; commit; draft PR (three review cycles, two fix passes; release gate passed, 26 lanes in both engines; commit `4d9b9957`; PR #444)

### Adaptation Criteria

**Divert if**:
- The survey shows the new order displacing more than one in ten function-level narrow-tier picks: stop before leg 1 lands and bring the numbers to the operator (DD3).
- doodlebug's answer cannot be had within the time limit on this host when the index is warm, or its JSON differs from `doodlebug.query/1` as documented: stop and report to the operator as a request for the doodlebug project (the charter forbids changing it here).
- Removing the built-in search breaks a consumer outside the tests and the test-history tools (anything under `the_one/`, `evals/`, a make target, CI): stop; the removal is re-scoped. A test-only consumer missed by the list is handled in the leg and reported (DD5).
- The mechanical `cap.py` cleanup needs behaviour changes: drop it from the leg and report (DD10).

**Acceptable variations**:
- The new module's name, the timeout variable's name and the `--refresh-budget` value.
- The exact wording of the new gate lines, as long as each names what ran and asks for no second gate.
- The stub's exit code, if `make` conventions in this repo prefer another non-zero value.
- The collected-count warning dropped to a squawk if it is not small (DD7).
- Starting the doodlebug query early in `cap.inputs` so it overlaps the catalog sync (the Architect's suggestion), if it stays simple.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `cap-cleanup-and-baselines` (landed 2026-12-18) - (split from the leg below at leg design, 2026-12-18: the flight's "pass 1a") The "before" numbers on an untouched tree (the survey, `replay`, DD12's select-only check); the mechanical `cap.py` cleanup with its byte-identical proof
- [x] `doodlebug-picks` (landed 2026-12-18, in three Developer passes) - The cap stage asks doodlebug once, pinned, and uses its ranking for the query slots and the candidate order; fallback and picker line; the record's selection; the rule-table entries; the "after" numbers
- [x] `one-full-gate` (landed 2026-12-18, in three Developer passes) - The built-in search removed; the FULL and selector-failure endings; `gate-full` folded into `gate-release`; the crew rules on who runs a gate; every doc copy; squawk 0505; the one release gate

No HAT leg: the surface is developer tooling, and its acceptance is the gates it runs. The design review agreed there is no user-facing surface and no cryptography.

**Requests for the doodlebug project** (the operator's; not built here): ranking below file level (several passages per file, or function-level ids); a version key in the query's JSON.

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged (the operator's call; PR #444)
- [x] Tests passing
- [x] Documentation updated
- [x] Squawk 0505 marked completed with this sortie's commit

### Verification
- Criterion 1: unit tests with a fake `dbug` show the query slots and the candidate order following the ranking, and each fallback; a real gate's output shows `picker: doodlebug …`; with `DBUG` pointed at nothing the same gate shows `picker: none (…)` and passes.
- Criterion 2: `make -n gate-release` shows the unit tier and one both-engine every-lane run; `make gate-full` exits 2 with the pointer; `grep` finds no doc that calls `gate-full` a gate.
- Criterion 3: gate-script tests show a FULL change ending on the new line with the runner's exit code and no request for another gate; the sortie's own leg 2 gate (a harness change) shows it for real.
- Criterion 4: the crew file's "Gate tiers" and its Run Gate prompt; `CLAUDE.md`'s Flight Director paragraph.
