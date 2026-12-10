"""Test-function fingerprints and extraction (M40 F2 DD4).

``body_sha`` identifies a function's decorators and body exactly (its name, arguments, docstring
and line numbers are not in it); ``minhash`` estimates the Jaccard similarity of two bodies over
their 5-token shingles. Both are pinned against the Python minor version (``ast.dump`` and
``ast.unparse`` change between minors): a change to either scheme bumps ``SCHEME_VERSION``.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import io
import tokenize
from dataclasses import dataclass, field

import numpy as np

SHINGLE = 5
SIMILARITY_THRESHOLD = 0.80
PERMUTATIONS = 64
SCHEME_VERSION = 1
PRIME = 2**61 - 1
_SEPARATOR = "\x00"
_DROPPED = {
    tokenize.NEWLINE,
    tokenize.NL,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.COMMENT,
    tokenize.ENCODING,
    tokenize.ENDMARKER,
}

# 64 fixed universal-hash permutations (a, b): a in [1, PRIME), b in [0, PRIME). Written out, never
# generated at import and never from Python's salted hash(), so a value survives a restart.
PERMS: tuple[tuple[int, int], ...] = (
    (2138434442806342134, 2278621210057058696),
    (1477094840982228174, 1059020703543006278),
    (2063405551874659123, 1796337990025001810),
    (350407818043089528, 1207754999195537964),
    (494903475900083459, 842001226322175595),
    (1774949714189081579, 2225232211246815920),
    (441036647259377218, 660306584305829945),
    (1976116291688528469, 1442035268689711432),
    (1246308558823955126, 1704797115887367606),
    (649616416165457993, 607454992349901956),
    (579948644528515432, 1943042533971338018),
    (1416942913032425341, 1183870540235111151),
    (545862712293877699, 1349069694812978282),
    (853665394184680645, 562678488687934608),
    (1781690410134197580, 276476775094610260),
    (2146145705382944003, 2182643321606404965),
    (648476376485781315, 91970738513057765),
    (876362875397159856, 1225104212180891253),
    (1718416815006722993, 1417045020767926402),
    (1713897179759033820, 1501454888681981580),
    (1259074502258304691, 1408217067140882853),
    (2004385278585425644, 1653994736759524928),
    (1747245458850172751, 1203126017500092552),
    (1331783056546880504, 968399052616386731),
    (1497461183460999189, 662233120782423055),
    (442453094017491364, 1662804638072787520),
    (2068617328541426789, 1123675912055141874),
    (1828848957345103952, 961117076271566804),
    (1434646424266068935, 827377404716054589),
    (154040662871479866, 2121201269667034005),
    (1548307563068524507, 1111055483440487063),
    (1272024754125546856, 1151320479191460081),
    (407830381665365646, 2063466577571363105),
    (476912808867369782, 176261907414665284),
    (1436397054700736610, 541196569965688975),
    (2108111752661617397, 1142376115955920333),
    (386958246226702845, 2020915692013315777),
    (2071876251956672144, 404683357421866475),
    (120458146130354212, 843347762560966066),
    (458574527601566847, 81653614393467371),
    (582274742303936668, 1196328402518563888),
    (278809140106894938, 2095278674189684867),
    (801402396474382364, 520842194851710492),
    (1285204616294679384, 851168688985638866),
    (1842785086427772204, 1163899138775898986),
    (1762794353895833670, 2176094914250516287),
    (1251383210195893324, 2146571655290224177),
    (1983826124105866876, 1794731355609397364),
    (542148614553038765, 1467799636139224455),
    (1098972723290075583, 1306020743223227971),
    (2152334826215122822, 1275183532657469291),
    (1525009231678554408, 2262900359031513886),
    (1990013643322252287, 69128915638837244),
    (859380379095575787, 1170427531414292278),
    (246688955493475323, 353507974022673395),
    (2286234671697791674, 822578430185395689),
    (902433048984407277, 1641793504234715539),
    (2272473940148507429, 1408095676037441560),
    (1198018304544515611, 440407119892498577),
    (293948607430436765, 503833409522232369),
    (1964766381001920297, 1316675322658242852),
    (2000438788790909760, 623302246835941052),
    (2177226427335036357, 701458068870549193),
    (1244058265063891607, 1356918394728207089),
)
_A = np.array([a for a, _ in PERMS], dtype=np.uint64)
_B = np.array([b for _, b in PERMS], dtype=np.uint64)
_MASK31 = np.uint64((1 << 31) - 1)
_MASK30 = np.uint64((1 << 30) - 1)
_PRIME = np.uint64(PRIME)

FunctionFn = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class FunctionInfo:
    name: str
    cls: str | None
    marks: tuple[str, ...]
    body_sha: str
    minhash: list[int] = field(default_factory=list)
    description: str = ""  # set by ``catalog._parse`` (``describe``), not by ``functions``


def _statements(fn: FunctionFn) -> ast.Module:
    """The decorators (as expression statements) then the body, docstring removed, as a module."""
    body = list(fn.body)
    first = body[0] if body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        body = body[1:] or [ast.Pass()]
    decorators = [ast.Expr(value=d) for d in fn.decorator_list]
    return ast.Module(body=[*decorators, *body], type_ignores=[])


def body_sha(fn: FunctionFn) -> str:
    dump = ast.dump(_statements(fn), include_attributes=False)
    return hashlib.blake2b(dump.encode(), digest_size=16).hexdigest()


def tokens_of(fn: FunctionFn) -> list[str]:
    text = ast.unparse(_statements(fn))
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type not in _DROPPED:
            out.append(tok.string)
    return out


def _mulmod(x: np.ndarray) -> np.ndarray:
    """``(a * x + b) mod PRIME`` for every shingle value *x* (rows) and permutation (columns).

    ``a * x`` needs 122 bits, so both are split into 31-bit halves and folded with 2**61 = 1
    (mod PRIME); every partial product fits in 64 bits."""
    a1, a0 = (_A >> np.uint64(31))[None, :], (_A & _MASK31)[None, :]
    x = x[:, None]
    x1, x0 = x >> np.uint64(31), x & _MASK31
    mid = a1 * x0 + a0 * x1  # < 2**62
    total = (
        np.uint64(2) * (a1 * x1)  # 2**62 = 2 (mod PRIME)
        + (mid >> np.uint64(30))  # mid * 2**31 = (mid >> 30) * 2**61 + (mid & mask) * 2**31
        + ((mid & _MASK30) << np.uint64(31))
        + a0 * x0
    )
    total = (total & _PRIME) + (total >> np.uint64(61))
    return (total % _PRIME + _B[None, :]) % _PRIME


def minhash_of(tokens: list[str]) -> list[int]:
    """64 minima over the 5-token shingles (all tokens as one shingle when fewer than 5)."""
    if len(tokens) < SHINGLE:
        shingles = {_SEPARATOR.join(tokens)}
    else:
        shingles = {
            _SEPARATOR.join(tokens[i : i + SHINGLE]) for i in range(len(tokens) - SHINGLE + 1)
        }
    values = np.fromiter(
        (
            int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), "big") % PRIME
            for s in shingles
        ),
        dtype=np.uint64,
        count=len(shingles),
    )
    return [int(v) for v in _mulmod(values).min(axis=0)]


def estimate(a: list[int], b: list[int]) -> float:
    """The estimated Jaccard similarity: the share of equal positions."""
    if not a or len(a) != len(b):
        return 0.0
    return sum(1 for x, y in zip(a, b) if x == y) / len(a)


def _mark_name(node: ast.expr) -> str:
    if isinstance(node, ast.Call):
        node = node.func
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    name = ".".join(reversed(parts))
    return name.removeprefix("pytest.mark.")


def module_marks(tree: ast.Module) -> list[str]:
    """The names in a module-level ``pytestmark`` (a mark, or a list/tuple of them), sorted."""
    names: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets
        ):
            value = stmt.value
            items = value.elts if isinstance(value, ast.List | ast.Tuple) else [value]
            names.update(_mark_name(i) for i in items)
    return sorted(n for n in names if n)


def _is_test(node: ast.AST) -> bool:
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(
        "test_"
    )


def _walk(tree: ast.Module):
    """``(class or None, function node)`` for module-level tests and ``Test*`` class methods."""
    for node in tree.body:
        if _is_test(node):
            yield None, node
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for sub in node.body:
                if _is_test(sub):
                    yield node.name, sub


def walk(tree: ast.Module):
    """``(class or None, function node)`` for the module's test functions."""
    return _walk(tree)


def functions(source: str, path: str, tree: ast.Module | None = None) -> dict[str, FunctionInfo]:
    """``{id: FunctionInfo}`` for the test functions in *source* (the last definition of an id
    wins, as pytest collects it). Raises ``SyntaxError`` for the caller to catch."""
    tree = tree or ast.parse(source, filename=path)
    file_marks = module_marks(tree)
    out: dict[str, FunctionInfo] = {}
    for cls, fn in _walk(tree):
        marks = sorted({*file_marks, *(_mark_name(d) for d in fn.decorator_list)} - {""})
        ident = f"{path}::{cls}::{fn.name}" if cls else f"{path}::{fn.name}"
        out[ident] = FunctionInfo(
            fn.name, cls, tuple(marks), body_sha(fn), minhash_of(tokens_of(fn))
        )
    return out


def skeleton_sha(tree: ast.Module) -> str:
    """blake2b of the module's AST with every test function's body replaced by ``pass``: what a
    collect depends on (decorators, signatures, module constants, helpers, ``pytestmark``)."""
    skeleton = copy.deepcopy(tree)
    for _cls, fn in _walk(skeleton):
        fn.body = [ast.Pass()]
    dump = ast.dump(skeleton, include_attributes=False)
    return hashlib.blake2b(dump.encode(), digest_size=16).hexdigest()
