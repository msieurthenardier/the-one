"""Fingerprints of test functions (M40 F2 DD4): ``body_sha``, ``minhash`` and the skeleton."""

from __future__ import annotations

import ast
import random
import sys

import numpy as np
import pytest

from scripts.test_history import bodies

PATH = "tests/browser/test_p.py"

PINNED_SOURCE = '''import pytest


@pytest.mark.smoke
def test_pinned(page):
    """A docstring."""
    total = 0
    for n in range(3):
        total += n * 2
    assert total == 6, "sum"
'''
PINNED_SHA = "d7f0081967847d3b4c159f103a7a2a35"
PINNED_MINHASH = [
    18522080265186499,
    26130471022136989,
    123818486910726865,
    282957165347781728,
    178353199520668567,
    282800215500552922,
    26371153088988267,
    88735260151323150,
    34489520784718127,
    74368345824944667,
    287337625247313231,
    68738410385200848,
    117336723711111457,
    79445804653894659,
    138418682492234125,
    2738515838063650,
    105468180190364784,
    5536878238527061,
    26220978255653053,
    32700658446453260,
    85019078272770107,
    134323451159790812,
    116709419445620636,
    24417781835127154,
    11125090987011746,
    125802390312545038,
    30282096509719152,
    2944177895633119,
    342333343529139355,
    79089218465482476,
    34766349970463669,
    143130727314383328,
    70586662537624195,
    92099495158476862,
    26026503118463225,
    10956562587556984,
    264617726685172,
    192365953272765324,
    159639848276983743,
    100382599402768454,
    86768470012716741,
    23656044197044151,
    45948282712888845,
    107727215972565045,
    25605782213766692,
    62703106453566527,
    17056838928397891,
    29759948211310236,
    84479793352388704,
    118878871082067015,
    89654422983400109,
    88899842264742540,
    173717956952648309,
    379589203140370817,
    313139831542799237,
    23635986417649470,
    372824153086577436,
    102418080663838346,
    128272113495523281,
    96232877900295931,
    80607456643020573,
    62032436557007325,
    6898156672179386,
    149131777981007399,
]


def one(source: str, name: str = "test_f") -> bodies.FunctionInfo:
    return bodies.functions(source, PATH)[f"{PATH}::{name}"]


BASE = '''
import pytest


@pytest.mark.smoke
def test_f(page):
    """doc"""
    x = 1
    assert x == 1
'''


def test_constants():
    assert (bodies.SHINGLE, bodies.PERMUTATIONS, bodies.SCHEME_VERSION) == (5, 64, 1)
    assert len(bodies.PERMS) == bodies.PERMUTATIONS


def test_body_sha_ignores_name_arguments_lines_and_docstring():
    base = one(BASE).body_sha
    assert one(BASE.replace("test_f", "test_renamed"), "test_renamed").body_sha == base
    assert one(BASE.replace("(page)", "(page, other)")).body_sha == base
    assert one("\n\n\n" + BASE.replace('"""doc"""', '"""other docs"""')).body_sha == base
    no_doc = BASE.replace('    """doc"""\n', "")
    assert one(no_doc).body_sha == base
    # the same function in another file
    moved = bodies.functions(BASE, "tests/browser/test_other.py")
    assert moved["tests/browser/test_other.py::test_f"].body_sha == base


def test_body_sha_changes_with_a_statement_or_a_decorator():
    base = one(BASE).body_sha
    assert one(BASE.replace("x = 1", "x = 2")).body_sha != base
    assert one(BASE.replace("@pytest.mark.smoke", "@pytest.mark.pixel")).body_sha != base
    assert one(BASE.replace("@pytest.mark.smoke\n", "")).body_sha != base


def test_a_docstring_only_body_keeps_a_pass():
    only_doc = 'def test_f():\n    """x"""\n'
    assert one(only_doc).body_sha == one("def test_f():\n    pass\n").body_sha


def test_pinned_literals():
    if sys.version_info[:2] != (3, 12):
        pytest.skip("ast.dump/ast.unparse differ across Python minors; pins are for 3.12")
    info = one(PINNED_SOURCE, "test_pinned")
    assert info.body_sha == PINNED_SHA
    assert info.minhash == PINNED_MINHASH


def test_the_universal_hash_matches_plain_integer_arithmetic():
    rng = random.Random(7)
    xs = [rng.randrange(bodies.PRIME) for _ in range(40)] + [0, bodies.PRIME - 1]
    got = bodies._mulmod(np.array(xs, dtype=np.uint64))
    for i, x in enumerate(xs):
        for j, (a, b) in enumerate(bodies.PERMS):
            assert int(got[i, j]) == (a * x + b) % bodies.PRIME


def test_minhash_has_64_values_and_identical_bodies_estimate_one():
    a = one(BASE).minhash
    assert len(a) == bodies.PERMUTATIONS
    assert bodies.estimate(a, one(BASE.replace("test_f", "test_g"), "test_g").minhash) == 1.0
    assert bodies.estimate(a, []) == 0.0


def test_minhash_estimate_tracks_similarity():
    long_body = "\n".join(f"    value_{i} = helper_{i}(page, {i})" for i in range(60))
    src = f"def test_f(page):\n{long_body}\n"
    edited = src.replace("helper_3(page, 3)", "helper_3(page, 99)")
    unrelated = "def test_f(page):\n" + "\n".join(
        f"    other_{i} = call_{i * 7}('s{i}')" for i in range(60)
    )
    near = bodies.estimate(one(src).minhash, one(edited).minhash)
    far = bodies.estimate(one(src).minhash, one(unrelated + "\n").minhash)
    assert near >= 0.8
    assert far < 0.2


def test_a_body_under_five_tokens_is_one_shingle():
    tiny = one("def test_f():\n    pass\n")
    assert len(tiny.minhash) == bodies.PERMUTATIONS
    assert bodies.estimate(tiny.minhash, one("def test_g():\n    pass\n", "test_g").minhash) == 1.0


def test_marks_and_classes():
    src = """
import pytest

pytestmark = [pytest.mark.browser, requires_thing]


@pytest.mark.parametrize("v", [1, 2])
@pytest.mark.smoke
@requires_chat_search
def test_a(v): ...


class TestGroup:
    def test_m(self): ...

    def helper(self): ...


async def test_async(): ...
"""
    found = bodies.functions(src, PATH)
    assert set(found) == {f"{PATH}::test_a", f"{PATH}::TestGroup::test_m", f"{PATH}::test_async"}
    assert found[f"{PATH}::test_a"].marks == (
        "browser",
        "parametrize",
        "requires_chat_search",
        "requires_thing",
        "smoke",
    )
    method = found[f"{PATH}::TestGroup::test_m"]
    assert (method.cls, method.name) == ("TestGroup", "test_m")


def test_the_last_definition_of_a_name_wins():
    src = "def test_a():\n    x = 1\n\n\ndef test_a():\n    x = 2\n"
    assert one(src, "test_a").body_sha == one("def test_a():\n    x = 2\n", "test_a").body_sha


def test_a_syntax_error_raises():
    with pytest.raises(SyntaxError):
        bodies.functions("def test_a(:\n", PATH)


def skeleton(src: str) -> str:
    return bodies.skeleton_sha(ast.parse(src))


def test_skeleton_ignores_test_bodies_but_not_the_rest():
    base = skeleton(BASE)
    assert skeleton(BASE.replace("x = 1", "x = 2\n    y = 3")) == base
    assert skeleton(BASE.replace('"""doc"""', '"""other"""')) == base
    assert skeleton(BASE.replace("@pytest.mark.smoke", "@pytest.mark.pixel")) != base
    assert skeleton(BASE.replace("(page)", "(page, other)")) != base
    assert skeleton(BASE + "\nLIMIT = 3\n") != base
    assert skeleton(BASE + "\n\ndef test_new(): ...\n") != base
    assert skeleton(BASE.replace("test_f", "test_g")) != base
    assert skeleton(BASE + "\n\ndef _helper():\n    return 1\n") != skeleton(
        BASE + "\n\ndef _helper():\n    return 2\n"
    )
    assert skeleton("pytestmark = pytest.mark.a\n" + BASE) != skeleton(
        "pytestmark = pytest.mark.b\n" + BASE
    )
