"""Static guards on how Claude and OpenAI SDK clients are built (sortie 33 DD3a, DD6).

1. Under ``the_one/`` a client is constructed only through ``build_client``
   (``the_one/llm/_sdk_clients.py``), which drops the SDKs' custom-header environment variables.
2. No SDK client is copied: ``.copy(`` and ``.with_options(`` read those variables again.
3. No ``httpx`` object is handed to an SDK: they run on ``httpx2``. openai 3.x still accepts a
   legacy ``httpx.AsyncClient``, so an unconverted fake would keep passing on the wrong library.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_CLIENTS = frozenset({"AsyncAnthropic", "AsyncOpenAI", "Anthropic", "OpenAI"})
_HELPER = REPO / "the_one" / "llm" / "_sdk_clients.py"


def _name(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _calls(tree: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)]


def _direct_constructions(source: str) -> list[int]:
    return [c.lineno for c in _calls(ast.parse(source)) if _name(c.func) in _CLIENTS]


def _client_copies(source: str) -> list[int]:
    return [
        c.lineno
        for c in _calls(ast.parse(source))
        if isinstance(c.func, ast.Attribute)
        and c.func.attr in ("copy", "with_options")
        and _name(c.func.value).endswith("client")
    ]


def _uses_httpx(node: ast.AST, names: set[str]) -> bool:
    return any(isinstance(n, ast.Name) and n.id in names | {"httpx"} for n in ast.walk(node))


def _httpx_into_sdk(source: str) -> list[int]:
    tree = ast.parse(source)
    defs = (ast.FunctionDef, ast.AsyncFunctionDef)
    hits: set[int] = set()
    # One scope per function (plus the whole module for top-level code), so a name bound
    # from ``httpx`` in one test does not taint the same name in another.
    top = ast.Module([s for s in tree.body if not isinstance(s, (*defs, ast.ClassDef))], [])
    for scope in [top, *(n for n in ast.walk(tree) if isinstance(n, defs))]:
        from_httpx: set[str] = set()
        for node in ast.walk(scope):
            if isinstance(node, ast.Assign) and _uses_httpx(node.value, from_httpx):
                from_httpx.update(t.id for t in node.targets if isinstance(t, ast.Name))
        for call in _calls(scope):
            builds = _name(call.func) in _CLIENTS or _name(call.func) == "build_client"
            if builds and any(_uses_httpx(k.value, from_httpx) for k in call.keywords):
                hits.add(call.lineno)
    return sorted(hits)


def _offenders(roots: tuple[str, ...], check) -> dict[str, list[int]]:
    files = [p for root in roots for p in sorted((REPO / root).rglob("*.py"))]
    assert files
    found = {}
    for path in files:
        if path != _HELPER and (hits := check(path.read_text(encoding="utf-8"))):
            found[str(path.relative_to(REPO))] = hits
    return found


def test_the_detectors() -> None:
    assert _direct_constructions("c = openai.AsyncOpenAI(api_key='k')") == [1]
    assert _direct_constructions("c = AsyncAnthropic()") == [1]
    assert _direct_constructions("c = build_client(openai.AsyncOpenAI, api_key='k')") == []
    assert _client_copies("x = self.client.with_options(timeout=1)") == [1]
    assert _client_copies("x = client.copy()") == [1]
    assert _client_copies("x = payload.copy()") == []
    assert _httpx_into_sdk("AsyncOpenAI(http_client=httpx.AsyncClient())") == [1]
    assert _httpx_into_sdk("t = httpx.Timeout(1)\nAsyncAnthropic(timeout=t)") == [2]
    assert _httpx_into_sdk("c = httpx.AsyncClient()\nbuild_client(F, http_client=c)") == [2]
    assert _httpx_into_sdk("AsyncOpenAI(http_client=httpx2.AsyncClient())") == []


def test_the_one_builds_sdk_clients_only_through_the_helper() -> None:
    assert _offenders(("the_one",), _direct_constructions) == {}


def test_the_one_never_copies_an_sdk_client() -> None:
    assert _offenders(("the_one",), _client_copies) == {}


def test_no_httpx_object_is_handed_to_an_sdk() -> None:
    assert _offenders(("the_one", "evals", "tests"), _httpx_into_sdk) == {}
