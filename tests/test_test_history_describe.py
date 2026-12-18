"""Test-function descriptions (M40 F2 Leg 5, DD7): the extractors, the order, the cap, the version
pin and the shas, on a real-shaped synthetic source."""

from __future__ import annotations

import ast

from scripts.test_history import bodies, catalog, describe

SOURCE = '''"""Chat flows. A second sentence that must not appear."""

import pytest

from tests.browser import _nav

COMPOSER = '[data-testid="composer-box"] .x'
PLAIN = "no test id here"


def test_alpha_beta(page, base):
    """Opens the chat.

    More detail that is not the first paragraph.
    """
    _nav.goto(page, base, "agents/list")
    _nav.goto_settled(page, base, route=f"chats/{_nav.seg(1)}")
    goto(page, base, "settings")
    _nav.open_destination(page, "library")
    _nav.goto(page, base, route_variable)
    page.goto("http://example.invalid/not-a-route")
    page.get_by_test_id("chat-input").fill("x")
    p.get_by_test_id("send-button").click()
    page.locator(COMPOSER).click()
    page.locator(PLAIN).click()
    page.request.get("/api/sessions")
    assert page.ok, "the page loads"
    assert page.ok, "the page loads"


@pytest.mark.parametrize("v", [1, 2], ids=["one", "two"])
def test_with_ids(v):
    pass


@pytest.mark.parametrize("v", [pytest.param(1, id="first"), pytest.param(2, id="second")])
def test_with_params(v):
    pass


class TestChatList:
    def test_filter_keystroke(self):
        pass
'''


def _by_name(source: str = SOURCE) -> dict[str, str]:
    out = describe.describe_tree(ast.parse(source), "tests/browser/test_x.py")
    return {i.split("::")[-1]: text for i, text in out.items()}


def test_every_part_in_its_order():
    text = _by_name()["test_alpha_beta"]
    parts = text.split(". ")
    assert parts[0] == "alpha beta"
    assert parts[1] == "Opens the chat"  # the docstring's first paragraph only
    assert parts[2] == "Chat flows"  # the module docstring's first sentence only
    assert "More detail" not in text and "second sentence" not in text
    assert parts[3] == "routes agents/list, chats/, settings, library"
    assert parts[4] == "test ids chat-input, send-button, composer-box"
    assert parts[5] == "api /api/sessions"
    assert parts[6] == "asserts the page loads"  # de-duplicated
    assert len(parts) == 7


def test_routes_skip_page_goto_and_variables():
    text = _by_name()["test_alpha_beta"]
    assert "example.invalid" not in text and "route_variable" not in text


def test_a_data_testid_in_a_module_constant_the_body_names_counts_but_other_constants_do_not():
    text = _by_name()["test_alpha_beta"]
    assert "composer-box" in text and "no test id here" not in text


def test_parametrize_ids_and_pytest_param_ids():
    names = _by_name()
    assert names["test_with_ids"].endswith("cases one, two")
    assert names["test_with_params"].endswith("cases first, second")


def test_a_class_is_read_with_the_name_and_a_part_is_omitted_when_absent():
    text = _by_name()["test_filter_keystroke"]
    assert text == "chat list filter keystroke. Chat flows"


def test_readable_names():
    assert describe.readable("test_a_b_c") == "a b c"
    assert describe.readable("test_x", "TestChatListPane") == "chat list pane x"
    assert describe.readable("test_x", "Test_Foo") == "foo x"


def test_the_docstring_node_is_not_scanned_for_literals():
    src = '''def test_x():
    """Mentions data-testid="in-doc" and /api/in-doc here."""
    pass
'''
    assert _by_name(src)["test_x"] == 'x. Mentions data-testid="in-doc" and /api/in-doc here'


def test_the_cap_cuts_on_a_word_boundary():
    words = " ".join(f"word{i}" for i in range(400))
    src = f'def test_x():\n    """{words}"""\n'
    text = _by_name(src)["test_x"]
    assert len(text) <= describe.CAP
    assert text.split(" ")[-1].startswith("word") and text.split(" ")[-1] in words.split()
    assert describe.cap("a b c", 3) == "a b"
    assert describe.cap("short") == "short"


def test_descriptions_are_deterministic():
    assert _by_name() == _by_name()


def test_the_version_is_pinned_against_a_fixed_sources_output():
    """Change an extractor or the format: bump DESCRIPTION_VERSION and update this pin."""
    src = (
        '"""Mod doc. More."""\n'
        "def test_a_b():\n"
        '    """Doc."""\n'
        '    _nav.goto(page, base, "x/y")\n'
        '    page.get_by_test_id("t1")\n'
        '    assert 1, "m"\n'
    )
    assert describe.DESCRIPTION_VERSION == 1
    assert _by_name(src)["test_a_b"] == "a b. Doc. Mod doc. routes x/y. test ids t1. asserts m"


def test_embed_text_appends_the_lane_and_falls_back_to_the_name():
    rec = {"description": "a b. Doc", "lane": "chats", "name": "test_a_b", "class": None}
    assert describe.embed_text(rec) == "a b. Doc. lane: chats"
    assert describe.embed_text({**rec, "lane": None}) == "a b. Doc"
    bare = {"description": None, "name": "test_filter_x", "class": "TestChatList", "lane": "chats"}
    assert describe.embed_text(bare) == "chat list filter x. lane: chats"
    assert describe.description_sha(bare) == describe.sha_of("chat list filter x. lane: chats")
    assert len(describe.description_sha(bare)) == 32


def test_strip_title_rule():
    assert (
        describe.strip_title("Mission 38 Flight 2 leg 3: the note: changed") == "the note: changed"
    )
    assert describe.strip_title("Sortie 10 leg 3 part A: a fifth group") == "a fifth group"
    assert describe.strip_title("Flight 2: x") == "x"
    assert describe.strip_title("flight/3: batch A — chat factory") == "batch A — chat factory"
    assert describe.strip_title("flight/12 leg 4: the drawer: kept") == "the drawer: kept"
    assert describe.strip_title("flight/x: not a label") == "flight/x: not a label"
    assert describe.strip_title("Plain title: kept whole") == "Plain title: kept whole"
    assert describe.strip_title("Mission without a colon") == "Mission without a colon"


def test_the_ids_match_the_bodies_ids():
    tree = ast.parse(SOURCE)
    assert set(describe.describe_tree(tree, "p.py")) == set(bodies.functions(SOURCE, "p.py", tree))


def test_parse_carries_the_description_to_the_record():
    funcs, _ = catalog._parse("tests/browser/test_x.py", SOURCE.encode())
    ident = "tests/browser/test_x.py::test_with_ids"
    assert funcs[ident].description.startswith("with ids")
    rec = catalog._record("tests/browser/test_x.py", ident, funcs[ident], None)
    assert rec["description"] == funcs[ident].description
    assert rec["description_sha"] == describe.description_sha(rec)
