"""The hand rules of the change selector, as data in precedence order (M39 F1 L2, DD1).

``match(path)`` returns the first rule whose patterns match (and whose excludes do not). A rule
is a name, glob patterns, optional excludes and a tuple of actions. Anything no rule claims
falls through to recorded usage (measured ``*.py`` / static ``*.js``) and then to "unmapped",
which selects the full suite.

Actions:
  ("full",)                  the whole suite
  ("none",)                  no browser test (the change cannot move one)
  ("smoke",)                 the floor trigger (the capped gate runs the floor; no test is picked)
  ("lanes", [names])         every file of these lanes (a name may be a glob: ``contracts-*``)
  ("js-users", [globs])      test files that ran any function of the matching static scripts
  ("py-users", [globs])      test files that ran any line of the matching measured python files
  ("usage",)                 continue with line-resolved recorded usage
  ("importers",)             test files that import this helper, directly or through another
  ("refs",)                  test files (and helpers) whose source names this file
  ("fixture-refs",)          like refs, for tests/fixtures/** (path under fixtures, or name)
  ("script-refs",)           browser tests (and helpers) that name a developer script (file name
                             or module stem); a script nothing names selects nothing
  ("self",)                  the file itself, when it is a browser test file
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

STATIC = "the_one/interfaces/web/static"

Action = tuple


@dataclass(frozen=True)
class Rule:
    name: str
    patterns: tuple[str, ...]
    actions: tuple[Action, ...]
    exclude: tuple[str, ...] = field(default=())


def glob_regex(pattern: str) -> re.Pattern[str]:
    """``**`` crosses directories, ``*`` and ``?`` stay inside one path segment."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
        i += 1
    return re.compile("".join(out) + r"\Z")


def glob_match(pattern: str, path: str) -> bool:
    return glob_regex(pattern).match(path) is not None


def _css(*names: str) -> tuple[str, ...]:
    return tuple(f"{STATIC}/css/{n}.css" for n in names)


_CONTRACTS_AND_LAYOUT = ("lanes", ["contracts-*", "layout"])


def _area_css(area: str) -> Rule:
    return Rule(
        f"css-{area}",
        _css(area),
        (
            ("smoke",),
            ("js-users", [f"{STATIC}/js/areas/{area}/**", f"{STATIC}/js/areas/{area}.js"]),
            # The layout lane asserts geometry across areas (narrow window, rail, shell), so area
            # CSS can move it. Not the contracts lanes: those pin overlay, widget and control
            # behavior that only the shared (global) stylesheets reach, not one area's own CSS.
            ("lanes", ["layout"]),
        ),
    )


HARNESS = (
    "tests/browser/conftest.py",
    "tests/conftest.py",
    "tests/browser/_ui_engines.py",
    "tests/browser/_harness_doc.py",
    "tests/browser/_test_map_recording.py",
    "tests/browser/_test_map_coverage.rc",
    "tests/browser/_app_spawn.py",
    "tests/browser/_app_pool.py",
    "scripts/run-tests.sh",
    "scripts/standard_gate.sh",
    "scripts/test_map/**",
    # The cap stage (sortie 31 DD7): `select --cap` imports most of this directory and
    # `doodlebug.toml` sets the picker's scope, so a change to either shapes every gate.
    "scripts/test_history/**",
    "doodlebug.toml",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
)

# The offline tools of the history directory: the gate imports none of them, so they stay out
# of HARNESS (the harness rule's `exclude`) and fall through to the "test-history" rule.
OFFLINE_TOOLS = (
    "scripts/test_history/replay*.py",
    "scripts/test_history/survey*.py",
    "scripts/test_history/squawks.py",
    "scripts/test_history/catalog_cli.py",
    "scripts/test_history/__main__.py",
)

# The engine harness (M39 F4 DD9): paths whose change can break WebKit with nothing in a
# Chromium-only gate to see it, so the selector asks for both engines. Not a rule (the rule loop
# returns early); `select()` makes a separate path-only pass over the unfiltered change. Most
# entries are also in HARNESS (FULL); `scripts/setup-webkit-userland.sh` and the widget sink
# (`tests/browser/_widget_sink.py`, `scripts/widget_sink.py`, which serve the combined harness
# document the WebKit escape battery loads) are the exceptions, so they give both engines over
# an ordinary selection. A Playwright bump (pyproject.toml, uv.lock) is
# the likeliest WebKit breaker. Not `ci/tasks/browser.yml`: a local WebKit run does not
# exercise it. Every non-glob entry must exist on disk (tests/test_test_map_engines.py).
ENGINE_HARNESS = (
    "tests/browser/_ui_engines.py",
    "tests/browser/_harness_doc.py",
    "tests/browser/_widget_sink.py",
    "scripts/widget_sink.py",
    "tests/browser/conftest.py",
    "scripts/setup-webkit-userland.sh",
    "scripts/run-tests.sh",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
)


def engine_harness_match(path: str) -> bool:
    return any(glob_match(g, path) for g in ENGINE_HARNESS)


RULES: tuple[Rule, ...] = (
    Rule("full-suite-harness", HARNESS, (("full",),), exclude=OFFLINE_TOOLS),
    Rule(
        "css-global",
        _css("components", "base", "tokens", "fonts"),
        (("smoke",), _CONTRACTS_AND_LAYOUT),
    ),
    _area_css("chat"),
    _area_css("studio"),
    _area_css("admin"),
    Rule(
        "css-gleepglorp-drawer",
        _css("gleepglorp-drawer"),
        (("smoke",), ("js-users", [f"{STATIC}/js/gleepglorp-drawer/**"])),
    ),
    Rule(
        "shell-index-html",
        (f"{STATIC}/index.html",),
        (("smoke",), ("lanes", ["routing", "layout"])),
    ),
    Rule(
        "assets-brand-fonts",
        (f"{STATIC}/brand/**", f"{STATIC}/fonts/**"),
        (("smoke",), ("lanes", ["layout"])),
    ),
    Rule(
        "widget-frame",
        (f"{STATIC}/js/ui/widget-frame.js",),
        (
            ("usage",),
            ("lanes", ["chats-widgets", "contracts-widget", "contracts-widget-lifecycle"]),
        ),
    ),
    Rule("data-guide", ("the_one/gleepglorp/guide/*.md",), (("smoke",),)),
    Rule(
        "data-visual-fonts",
        ("the_one/visuals/fonts/**",),
        (("smoke",), ("py-users", ["the_one/visuals/**"])),
    ),
    Rule(
        "data-embeddings", ("the_one/embeddings/data/**",), (("smoke",), ("lanes", ["knowledge"]))
    ),
    Rule(
        "data-model-catalog",
        ("the_one/llm/data/model_catalog.json",),
        (("smoke",), ("lanes", ["providers"])),
    ),
    Rule(
        "no-browser-docs",
        (
            "the_one/agents.md",
            "the_one/**/README.md",
            "docs/**",
            "missions/**",
            "sorties/**",
            "squawks/**",
            "maintenance/**",
            "service-reports/**",
            ".flightops/**",
            ".claude/**",
            "*.md",
            "evals/**",
            "packaging/**",
            "ci/**",
            ".github/**",
            ".pre-commit-config.yaml",
            ".env.example",
        ),
        (("none",),),
    ),
    # The offline history tools (M40): no browser test runs them (the rest of the directory is
    # HARNESS since sortie 31, as is ``scripts/test_map``). The doodlebug records are data the
    # runner writes: no browser test depends on them.
    Rule("test-history", OFFLINE_TOOLS, (("none",),)),
    Rule("doodlebug-records", (".doodlebug/**",), (("none",),)),
    Rule(
        "dev-scripts",
        ("scripts/*.py", "scripts/*.sh", "scripts/probe/**"),
        (("script-refs",),),
    ),
    Rule("test-file", ("tests/browser/test_*.py",), (("self",),)),
    Rule("helper-browser", ("tests/browser/*.py",), (("importers",),)),
    Rule("helper-browser-asset", ("tests/browser/_*.js",), (("refs",),)),
    Rule("helper-tests", ("tests/_*.py",), (("importers",),)),
    Rule("fixtures", ("tests/fixtures/**",), (("fixture-refs",),)),
    Rule(
        "no-browser-unit-tier",
        ("tests/**",),
        (("none",),),
        exclude=("tests/browser/**", "tests/conftest.py", "tests/_*.py", "tests/fixtures/**"),
    ),
)

_COMPILED = [
    (r, [glob_regex(p) for p in r.patterns], [glob_regex(p) for p in r.exclude]) for r in RULES
]


def match(path: str) -> Rule | None:
    for rule, pats, excl in _COMPILED:
        if any(p.match(path) for p in pats) and not any(e.match(path) for e in excl):
            return rule
    return None


def is_python_source(path: str) -> bool:
    return glob_match("the_one/**/*.py", path)


def is_static_js(path: str) -> bool:
    return glob_match(f"{STATIC}/**/*.js", path)


def is_measured_kind(path: str) -> bool:
    return is_python_source(path) or is_static_js(path)
