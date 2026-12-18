"""Test-function descriptions, from the code alone (M40 F2 DD7).

One deterministic string per function, built from the AST (no LLM, no network). Each part is
included only when present and the parts are joined with ``". "``: the readable name (with its
class), the docstring's first paragraph, the module docstring's first sentence, ``_nav`` route
literals, test-id literals, ``/api/`` paths, assertion messages and parametrize ids. The text is
capped at ``CAP`` characters on a word boundary.

The lane is not in the stored description: ``embed_text`` appends it, so a lane refresh only
re-hashes. ``description_sha`` is always the hash of ``embed_text``.
"""

from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from scripts.test_history import bodies

# Bumped whenever an extractor or the format changes; a catalog of another version is
# re-described by the next sync.
DESCRIPTION_VERSION = 1
CAP = 1000
ROUTE_HELPERS = {"goto", "goto_settled", "open_destination"}
_ROUTE_ARG = {"goto": (2, "route"), "goto_settled": (2, "route"), "open_destination": (1, "name")}
_TESTID = re.compile(r"""data-testid=["']?([\w-]+)""")
_API = re.compile(r"/api/[\w\-/.]*")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
TITLE_LABELS = ("Mission", "Sortie", "Flight")
_COMMIT_LABEL = re.compile(r"^flight/\d+(\s+leg \d+)?: ")


def strip_title(title: str) -> str:
    """A title without its leading ``Mission|Sortie|Flight ...: `` label (up to the first
    ``": "``, only when the title starts with one of those words) or its ``flight/N: `` /
    ``flight/N leg M: `` commit-subject label (frozen for the replay, M40 F3 DD14)."""
    commit_label = _COMMIT_LABEL.match(title)
    if commit_label:
        return title[commit_label.end() :].strip()
    words = title.split(None, 1)
    if words and words[0] in TITLE_LABELS and ": " in title:
        return title.split(": ", 1)[1].strip()
    return title.strip()


@dataclass
class ModuleContext:
    """What a function's description takes from its module."""

    doc: str = ""  # the module docstring's first sentence
    consts: dict[str, str] = field(default_factory=dict)  # ``NAME = "<str>"`` at module level


def readable(name: str, cls: str | None = None) -> str:
    """``test_foo_bar`` -> ``foo bar``; a class ``TestChatList`` -> ``chat list`` before it."""
    words = name.removeprefix("test_").replace("_", " ").split()
    if cls:
        head = _CAMEL.sub(" ", cls.removeprefix("Test").replace("_", " ")).lower().split()
        words = [*head, *words]
    return " ".join(words)


def _clean(text: str) -> str:
    return " ".join(text.split())


def _first_paragraph(doc: str | None) -> str:
    if not doc:
        return ""
    return _clean(doc.strip().split("\n\n", 1)[0])


def _first_sentence(doc: str | None) -> str:
    text = _first_paragraph(doc)
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0].rstrip(".") if text else ""


def module_context(tree: ast.Module) -> ModuleContext:
    consts: dict[str, str] = {}
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            consts[stmt.targets[0].id] = stmt.value.value
    return ModuleContext(_first_sentence(ast.get_docstring(tree)), consts)


def _body_nodes(fn: bodies.FunctionFn) -> list[ast.stmt]:
    """The body without its docstring statement."""
    body = list(fn.body)
    first = body[0] if body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        return body[1:]
    return body


def _walk(nodes: list[Any]):
    for node in nodes:
        yield from ast.walk(node)


def _call_name(call: ast.Call) -> tuple[str | None, str | None]:
    """``(function name, receiver name)`` of a call: ``goto`` -> (goto, None);
    ``_nav.goto`` -> (goto, _nav); ``page.goto`` -> (goto, page)."""
    func = call.func
    if isinstance(func, ast.Name):
        return func.id, None
    if isinstance(func, ast.Attribute):
        receiver = func.value.id if isinstance(func.value, ast.Name) else None
        return func.attr, receiver
    return None, None


def _route_literal(node: ast.expr) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)
        )
    return ""


def _route_of(call: ast.Call, name: str) -> str:
    index, keyword = _ROUTE_ARG[name]
    if len(call.args) > index:
        return _route_literal(call.args[index])
    for kw in call.keywords:
        if kw.arg == keyword:
            return _route_literal(kw.value)
    return ""


def routes(nodes: list[Any]) -> list[str]:
    out: list[str] = []
    for node in _walk(nodes):
        if not isinstance(node, ast.Call):
            continue
        name, receiver = _call_name(node)
        if name not in ROUTE_HELPERS or receiver not in (None, "_nav"):
            continue
        route = _route_of(node, name)
        if route:
            out.append(route)
    return out


def strings(nodes: list[Any]) -> list[str]:
    return [
        n.value for n in _walk(nodes) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def test_ids(nodes: list[Any], ctx: ModuleContext) -> list[str]:
    out: list[str] = []
    for node in _walk(nodes):
        if isinstance(node, ast.Call) and _call_name(node)[0] == "get_by_test_id" and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                out.append(arg.value)
    for text in strings(nodes):
        out += _TESTID.findall(text)
    for node in _walk(nodes):
        if isinstance(node, ast.Name) and node.id in ctx.consts:
            out += _TESTID.findall(ctx.consts[node.id])
    return out


def api_paths(nodes: list[Any]) -> list[str]:
    out: list[str] = []
    for text in strings(nodes):
        out += _API.findall(text)
    return out


def assertion_messages(nodes: list[Any]) -> list[str]:
    out: list[str] = []
    for node in _walk(nodes):
        if (
            isinstance(node, ast.Assert)
            and isinstance(node.msg, ast.Constant)
            and isinstance(node.msg.value, str)
        ):
            out.append(_clean(node.msg.value))
    return out


def parametrize_ids(fn: bodies.FunctionFn) -> list[str]:
    out: list[str] = []
    for node in _walk(list(fn.decorator_list)):
        if not isinstance(node, ast.Call):
            continue
        name, _ = _call_name(node)
        if name == "parametrize":
            for kw in node.keywords:
                if kw.arg == "ids" and isinstance(kw.value, ast.List | ast.Tuple):
                    out += [
                        e.value
                        for e in kw.value.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str)
                    ]
        elif name == "param":
            out += [
                kw.value.value
                for kw in node.keywords
                if kw.arg == "id"
                and isinstance(kw.value, ast.Constant)
                and isinstance(kw.value.value, str)
            ]
    return out


def _unique(items: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for item in items:
        item = item.strip()
        if item:
            seen.setdefault(item)
    return list(seen)


def cap(text: str, limit: int = CAP) -> str:
    """*text* cut to *limit* characters on a word boundary."""
    if len(text) <= limit:
        return text
    cut = text[: limit + 1]
    head = cut[: cut.rfind(" ")] if " " in cut else cut[:limit]
    return head.rstrip(" .,;:")


def describe(fn: bodies.FunctionFn, cls: str | None, ctx: ModuleContext) -> str:
    """The description of one test function (without the lane)."""
    nodes = _body_nodes(fn)
    parts = [
        readable(fn.name, cls),
        _first_paragraph(ast.get_docstring(fn)).rstrip("."),
        ctx.doc,
    ]
    for label, items in (
        ("routes", routes(nodes)),
        ("test ids", test_ids(nodes, ctx)),
        ("api", api_paths(nodes)),
        ("asserts", assertion_messages(nodes)),
        ("cases", parametrize_ids(fn)),
    ):
        unique = _unique(items)
        if unique:
            parts.append(f"{label} " + ", ".join(unique))
    return cap(". ".join(p for p in parts if p))


def describe_tree(tree: ast.Module, path: str) -> dict[str, str]:
    """``{id: description}`` for the test functions of a parsed module (ids as
    ``bodies.functions`` makes them)."""
    ctx = module_context(tree)
    out: dict[str, str] = {}
    for cls, fn in bodies.walk(tree):
        ident = f"{path}::{cls}::{fn.name}" if cls else f"{path}::{fn.name}"
        out[ident] = describe(fn, cls, ctx)
    return out


def embed_text(rec: dict[str, Any]) -> str:
    """What is embedded for a record: its description (its readable name when it has none), then
    ``lane: <name>`` when the lane is set."""
    text = rec.get("description") or readable(rec.get("name") or "", rec.get("class"))
    lane = rec.get("lane")
    return f"{text}. lane: {lane}" if lane else text


def sha_of(text: str) -> str:
    return hashlib.blake2b(text.encode(), digest_size=16).hexdigest()


def description_sha(rec: dict[str, Any]) -> str:
    return sha_of(embed_text(rec))
