# Leg: change-selector

**Status**: completed
**Flight**: [Run What the Change Touches](../flight.md)

## Objective

Build the selector. Given a change (the working tree, or a commit range), it produces the
browser test files and smoke node ids to run, with a reason for each, from Leg 1's usage map
and the flight's hand rules. Running the selection is Leg 3 (`selected-runs`).

## Context

- Flight design decisions this leg implements:
  - DD1: line resolution, the hand-rules table, precedence and the unmapped rule;
  - DD3: file-level selection;
  - DD5: smoke node-id emission. The tags themselves are Leg 3;
  - DD6: the fail-safes, what counts as the change, staleness and reasons;
  - DD11: module-size guard extension.
- Split from the original `change-selector` leg at design review (2026-12-07). The running
  side (the `run-tests.sh --select` mode, smoke tags, per-lane WebKit, `make gate-changed`, a
  real selected run) moved to Leg 3, `selected-runs`. The two legs share only the selection
  file format fixed in criterion 6.
- Leg 1 outcomes (flight log, "usage-recording"):
  - The map is read through `scripts/test_map/store.py` (`read_map`, `python_lines`,
    `js_function_users`, `map_path`). Its shape is in that module's docstring.
  - JS entries are `[start, end, [test ids]]`, 1-based and inclusive. They come from V8 plus a
    tree-sitter static parse, so functions that never ran are present with an empty id list.
    The entry spanning the whole file is the top level.
  - The measured sets are `python_files` (all `the_one/**/*.py`) and `js_files` (all static
    `*.js`).
  - `not_instrumented` has 4 files. Durations are flagged `inflated`; the overhead ratio is
    1.13.
- **Measured precision** (design review, real map):
  - **`api.py`:** 186 of 252 test files run it. Its 184 functions have a median of 5.5
    test-file users and a p90 of 157. 21 functions were never run.
  - **`menu.js`:** leaf functions have 4 to 42 users; the big closure has 145 and the top level
    245.
  - **Module level:** 944 of `api.py`'s 5048 lines are module-level, mostly blank gaps between
    functions. That is why the pure-insertion rule below matters.
- **Until Leg 1's harness files are committed** (the flight's end), a working-tree selection
  on the real tree is `FULL`: `Makefile`, `pyproject.toml`, `uv.lock` and `scripts/test_map/`
  are modified. That is correct behavior, not a bug. Hand-made checks use `--range`.
- Leg 4 (backtest) replays historical ranges through `select --range … --json`.

## Inputs

- `scripts/test_map/` (Leg 1); the stored map `.git/the-one-test-map/map.json.gz` (commit
  `73ee740a`).
- `scripts/run-tests.sh --lane <lane> --list` prints a lane's files. It is used to map files to
  lanes and for lane-naming rules.
- `tests/test_python_module_size.py`: `PACKAGE = …/the_one` (:23). `ALLOWANCE` is keyed
  relative to `the_one/`.
- Non-Python files under `the_one/` outside `static/`:
  - `agents.md`, `connectors/README.md`, `mcp/README.md`;
  - `gleepglorp/guide/*.md` (15);
  - `embeddings/data/potion-retrieval-32M/*` (5);
  - `visuals/fonts/*` (3);
  - `llm/data/model_catalog.json`.
- Non-JS/CSS files under `static/`: `index.html`, `brand/*` (13), `fonts/*` (3).

## Outputs

- `scripts/test_map/` gains `select.py` plus `rules.py` and `diff.py` (or another split that
  keeps every module under 800 lines). Together they hold:
  - the selector;
  - the hand rules as data, in precedence order;
  - the change and line-translation logic.
- A `select` subcommand on `python -m scripts.test_map`:
  - the working tree by default, or `--range A..B`;
  - `--map PATH`;
  - `--output FILE`;
  - `--explain`;
  - `--json`.
- New unit tests: `tests/test_test_map_select.py`, plus helpers if needed. Each test builds a
  small throwaway git repo under `tmp_path` with a hand-built map.
- `tests/test_python_module_size.py`: a second root, covering `scripts/test_map/` and
  `tests/browser/_test_map_recording.py`. The existing `the_one/` keys and ceilings are
  unchanged.
- `the_one/agents.md`: the "Test usage map (M39 F1)" section gains the selector contract:
  - inputs;
  - rules and precedence;
  - line resolution, including the pure-insertion rule;
  - the selection file format;
  - fail-safes and warnings;
  - `--explain`;
  - known blind spots.
- Flight log: the hand-made selection table (criterion 9).

## Acceptance Criteria

1. **What counts as the change (DD6).**
   - **Working-tree mode:** the diff from the merge-base of `HEAD` and the newer of `main` and
     `origin/main`, to the working tree, staged and unstaged.
     - "Newer" means: when `origin/main` exists and `main` is its ancestor, use `origin/main`;
       otherwise `main`. With only `origin/main`, use it. With neither, the result is `FULL`
       with the reason.
     - Plus untracked files under `the_one/`, `tests/` and `scripts/`.
     - Other untracked files are named in a warning and ignored.
   - **Range mode:** `--range A..B` uses `git diff A B` and no working tree.
   - Renames are treated as a delete of the old path plus an add of the new one.
   - Paths are repo-relative with forward slashes.
2. **Line resolution (DD1)** for a changed `the_one/**/*.py` or static `*.js` in the map's
   measured set.
   - **Old-side coordinates.** Modified and deleted lines are taken as they are.
   - **Pure insertions** (`@@ -a,0 +c,d @@`, inserted after old line `a`):
     - (i) If one function contains both old lines `a` and `a+1` (computed on the old-side
       file), the insertion resolves to the innermost such function.
     - (ii) Otherwise it sits at a boundary. Look at the inserted new-side text. If it parses
       as only function or class definitions, decorators, comments and blank lines, it adds
       code no recorded test ran, so it selects smoke only.
     - (iii) Otherwise it is a module-level change.
     - For JS, step (ii) uses tree-sitter on the inserted text. Text that does not parse on its
       own counts as module level.
   - **Translation to the map commit.** Old-side lines translate through
     `git diff -U0 <base> <map commit> -- <file>`, an identity when the base is the map commit.
     A line inside a hunk that changed between the two commits is untranslatable and selects
     every test that ran any line of the file.
   - **Python:** use the `ast` of the file at the map commit (`git show <commit>:<path>`). A
     line in a `def` or `async def`, including its decorators and signature, selects the test
     files whose executed lines intersect the innermost function's body lines (from
     `body[0].lineno` to `end_lineno`). A line in no function selects every test file that ran
     any line of the file.
   - **JS:** the innermost map range containing the line, excluding the whole-file entry,
     selects its test ids. A top-level-only line selects the top-level entry's ids.
   - A function no test ran selects smoke only. This is a known blind spot and is documented:
     a path the recording missed, not necessarily dead code.
   - **Files:**
     - A deleted measured file selects every test that ran it.
     - A new `*.py` or static `*.js` not in the measured set selects smoke.
3. **Hand rules (DD1 table), applied in this precedence:** the full-suite list first, then the
   rows top to bottom, then recorded usage. The rules:
   - **Full suite (harness):**
     - `tests/browser/conftest.py`, `tests/conftest.py`, `tests/browser/_ui_engines.py`;
     - `tests/browser/_test_map_recording.py`, `tests/browser/_test_map_coverage.rc`;
     - `scripts/run-tests.sh`, `scripts/test_map/**`;
     - `Makefile`, `pyproject.toml`, `uv.lock`.
   - **CSS:**
     - `static/css/{components,base,tokens,fonts}.css` select smoke, every file of the
       contracts lanes (`contracts-*`) and `layout`;
     - `static/css/{chat,studio,admin}.css` select smoke plus every test file that ran any
       function in `static/js/areas/<area>/**` or `static/js/areas/<area>.js`;
     - `static/css/gleepglorp-drawer.css` selects smoke plus the users of
       `static/js/gleepglorp-drawer/**`.
   - **Shell and assets:**
     - `static/index.html` selects smoke, `routing` and `layout`;
     - `static/brand/**` and `static/fonts/**` select smoke and `layout`.
   - **Widgets:** `static/js/ui/widget-frame.js` selects its line-resolved users plus every
     file of `chats-widgets`, `contracts-widget` and `contracts-widget-lifecycle`.
   - **Data under `the_one/`:**
     - `the_one/gleepglorp/guide/*.md` selects smoke;
     - `the_one/visuals/fonts/**` selects smoke plus every test file that ran any line under
       `the_one/visuals/`;
     - `the_one/embeddings/data/**` selects smoke and `knowledge`;
     - `the_one/llm/data/model_catalog.json` selects smoke and `providers`.
   - **No browser tests:**
     - `the_one/agents.md`, `the_one/**/README.md`;
     - `docs/**`, `missions/**`, `sorties/**`, `squawks/**`, `maintenance/**`,
       `service-reports/**`;
     - `.flightops/**`, `.claude/**`, root `*.md`, `evals/**`;
     - `packaging/**`, `ci/**`, `.github/**`, `.pre-commit-config.yaml`, `.env.example`;
     - `tests/**` unit-tier files: anything under `tests/` that is not under `tests/browser/`
       and not `tests/conftest.py`, `tests/_*.py` or `tests/fixtures/**`.
   - **Test helpers:**
     - `tests/browser/_*.py` (other than the harness list), `tests/browser/seeders.py` and
       `tests/_*.py` select the browser test files that import them, directly or through
       another helper (a static `ast` import scan);
     - `tests/fixtures/**` selects the browser test files whose source contains the fixture's
       path relative to `tests/fixtures/`, or its file name.
   - **Test files:** a changed or new `tests/browser/test_*.py` selects itself.
   - **Unmapped:** anything else that is not in a measured set selects the full suite.
   - Lane-named rules resolve to files through `run-tests.sh --lane <lane> --list`, called once
     per lane and cached for the run. Each rule has a unit test.
4. **Always-selected, fail-safes and warnings (DD6).**
   - **Always selected:**
     - browser test files absent from the map's `tests`;
     - files in the map's `incomplete`;
     - `not_instrumented` files, whenever a static `*.js` or `index.html` changed.
   - **Full suite, with the reason:**
     - a missing or unreadable map;
     - a schema the selector does not know;
     - any exception inside the selector, caught at the top.
   - **Warnings, without failing:**
     - the map commit is not an ancestor of the base;
     - the base is more than 200 commits ahead of the map commit;
     - the map's `harness_dirty` is non-empty;
     - untracked files are being ignored.
5. **Smoke node ids (DD5).** Smoke is added whenever recorded usage or a rule that names smoke
   fires. The smoke tests are the tests carrying `@pytest.mark.smoke`, found by an `ast` scan
   of `tests/browser/test_*.py` (decorators and module or class `pytestmark`). They are emitted
   as node ids (`path::name`, or `path::Class::name`, with no parametrize brackets), leaving
   out those whose file is already selected in full. With no tags yet (Leg 3 adds them), smoke
   is empty and `--explain` says so. Tests cover the scan and the de-duplication.
6. **Selection file format** (Leg 3 consumes it):
   - UTF-8, one entry per line;
   - a test file path (repo-relative), or a node id;
   - or a single line `FULL <reason>`;
   - an optional `# comment` header.
   **Output:**
   - `--explain` prints each entry with every reason: the rule name, or
     `path:line -> function (n tests)`.
   - `--json` gives `{full, reason, files: {path: [reasons]}, smoke: [node ids], lanes: {lane:
     {files, est_seconds}}, est_browser_seconds, warnings, map: {commit, inflated}}`.
   - The estimate: per lane, the sum of the selected files' durations, divided by 1.13 when the
     map is flagged `inflated` (and said so). Smoke node ids count as their file's duration
     times the share of that file's tests selected. The lanes are scheduled longest-first over
     3 workers.
7. **Module-size guard (DD11).** `tests/test_python_module_size.py` also checks
   `scripts/test_map/*.py` and `tests/browser/_test_map_recording.py` against 800 lines, with
   no allowance entries for them.
8. **Docs.** The agents.md section described in Outputs.
9. **Hand-made selections, recorded in the flight log.**
   - Make throwaway commits in a scratch worktree under the session scratchpad
     (`git worktree add <scratchpad>/wt-sel HEAD`). Its commits share the object store, so the
     main tree can run `select --range <base>..<commit>`. Remove the worktree at the end.
   - Run each of these against `73ee740a`:
     - (a) one route-handler body line in `api.py` (e.g. inside `update_provider`);
     - (b) one leaf function in `static/js/ui/menu.js`;
     - (c) one function in a `static/js/areas/studio/` file;
     - (d) a new top-level function added between two functions in `api.py`;
     - (e) a module-level import change in `api.py`;
     - (f) a `components.css` change;
     - (g) a docs-only change;
     - (h) a `tests/browser/conftest.py` change.
   - Record for each: files, node ids, lanes, estimated browser time and the top reasons.
   - Expected:
     - (a), (b) and (c) select well under the full suite;
     - (d) selects smoke only (no tags yet, so nothing);
     - (g) selects nothing;
     - (h) selects `FULL`.
10. **No regressions.** `THE_ONE_TEST_NETNS=1 make test-unit` passes, including the new tests
    and the extended size guard. ruff check and format are clean.

## Verification Steps

- Criteria 1 to 7: `tests/test_test_map_select.py`. Each rule, each fail-safe, each warning and
  each insertion case (i), (ii) and (iii) has a named test.
- Criterion 9: the table in the flight log.
- Criterion 10: command outputs reported.

## Implementation Guidance

1. **Diff module first, with tests.**
   - Use `git diff -U0 --no-renames <base>` (working tree) or `<A> <B>` for the hunks, plus
     `--name-status -M` for rename pairs.
   - Parse `@@ -a,b +c,d @@`; `b == 0` is a pure insertion after old line `a`.
   - Read new-side text from the working tree or from `git show B:path`.
2. **Resolution.**
   - **Python:** collect `FunctionDef`/`AsyncFunctionDef` spans. The start is
     `min(lineno, decorator linenos)`, the end `end_lineno`. The innermost span is the smallest
     one containing the line. Cache by (commit, path).
   - **JS:** use the map ranges directly.
   - **Insertion step (ii):** for Python, `ast.parse` the dedented inserted text and check that
     every top-level node is a `FunctionDef`, `AsyncFunctionDef` or `ClassDef`. For JS, use
     tree-sitter (Leg 1's `static_js.py`): every top-level node must be a function or class
     declaration, or a comment.
3. **Rules as data:** an ordered list of `(name, glob, action)`. The actions are: `full`,
   `none`, `smoke`, `lanes:[…]`, `js-users:[globs]`, `py-users:[globs]`, `importers`,
   `fixture-refs` and `self`.
4. **Assembly:** union the selected files, add the always-selected files, add smoke node ids,
   then compute estimates. Wrap everything in one try/except that turns an error into
   `FULL selector error: …`.
5. **Docs and the size guard last.**

## Edge Cases

- **Binary files in the diff** (fonts, brand images): name-only; the rules handle them.
- **A change to `scripts/test_map/` itself:** `FULL` (harness).
- **A detached HEAD:** merge-base still works.
- **A map commit not in local history:** every changed measured file falls back to file level,
  with the warning.
- **Whitespace-only and comment-only changes:** resolved normally. Not worth special-casing.
- **A deleted file in `--range` mode:** the old side exists at `A`; resolution uses the map
  commit's copy.
- **A test file both changed and deleted across a range:** a deleted test file is not
  selected. Nothing is left to run.

## Citation Audit

Checked on the working tree at Leg 2 design (2026-12-07, base `73ee740a` plus Leg 1):
- `scripts/test_map/store.py`: the API and docstring shape;
- `tests/test_python_module_size.py:23` `PACKAGE`;
- `scripts/run-tests.sh --lane … --list`;
- the non-Python file inventory under `the_one/` and `static/`.

Precision figures are from the design review's read of the real map.
