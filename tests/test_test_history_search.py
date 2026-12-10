"""``search`` and ``search-check`` (M40 F2 Leg 5, DD8/DD9): ranking, the files roll-up, JSON, the
empty query, the model seam, and the check's metrics on a tiny synthetic case set. A fake backend
everywhere except the one test that loads the bundled model."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from scripts.test_history import __main__ as cli
from scripts.test_history import catalog, search, vectors
from tests._history_fixtures import commit, make_repo
from tests.test_test_history_vectors import FakeBackend

ENGINES = ("chromium", "webkit")
CHAT = "tests/browser/test_flow_chat.py"
SIDE = "tests/browser/test_flow_sidebar.py"
SOURCE_CHAT = '''"""Chat flows."""


def test_composer_sends_a_message():
    pass


def test_composer_clears_after_send():
    pass


def test_message_log_has_a_live_region():
    pass
'''
SOURCE_SIDE = '''"""Sidebar."""


def test_sidebar_lists_the_agents():
    pass


def test_sidebar_collapses_on_a_narrow_window():
    pass
'''


class Collect:
    def __init__(self, repo: Path):
        self.repo = repo

    def __call__(self, repo, timeout=300):
        from scripts.test_history import bodies

        ids = []
        for path in sorted((self.repo / "tests" / "browser").glob("test_*.py")):
            rel = path.relative_to(self.repo).as_posix()
            ids += [f"{i}[{e}]" for i in bodies.functions(path.read_text(), rel) for e in ENGINES]
        return ids, set(), None


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    root = make_repo(tmp_path)
    (root / "tests" / "browser" / "test_a.py").unlink()  # the shared fixture's own file
    (root / CHAT).write_text(SOURCE_CHAT)
    (root / SIDE).write_text(SOURCE_SIDE)
    (root / "scripts").mkdir()
    (root / "scripts" / "run-tests.sh").write_text("#!/bin/sh\n")  # lanes come from the seam
    commit(root, "tests")
    monkeypatch.setattr(catalog, "COLLECT", Collect(root))
    monkeypatch.setattr(catalog, "FILE_LANES", lambda _repo: {CHAT: "chats", SIDE: "shell"})
    return root


@pytest.fixture
def hist(tmp_path):
    return tmp_path / "hist"


@pytest.fixture
def backend(tmp_path, monkeypatch):
    fake = FakeBackend(tmp_path)
    monkeypatch.setattr(search, "LOAD_BACKEND", lambda: fake)
    return fake


def _run(repo, hist, query, **kw):
    code, out, err = search.run_search(repo, hist, query, **kw)
    return code, out, err


def test_search_ranks_by_similarity_with_every_column(repo, hist, backend):
    (hist).mkdir()
    (hist / "durations.json").write_text(
        json.dumps({f"{CHAT}::test_composer_sends_a_message[chromium]": 2.0})
    )
    code, out, _err = _run(repo, hist, "composer sends a message", k=3)
    assert code == 0
    lines = out.splitlines()
    assert len(lines) == 3
    first = lines[0].split()
    assert first[0] == "1" and f"{CHAT}::test_composer_sends_a_message" == first[2]
    assert first[3] == "chats"
    assert "2.0s" in lines[0] and "score 0" in lines[0]
    sims = [float(ln.split()[1]) for ln in lines]
    assert sims == sorted(sims, reverse=True)


def test_search_json_has_the_same_rows(repo, hist, backend):
    code, out, _ = _run(repo, hist, "sidebar lists the agents", k=2, as_json=True)
    rows = json.loads(out)
    assert code == 0 and [r["rank"] for r in rows] == [1, 2]
    assert rows[0]["test"] == f"{SIDE}::test_sidebar_lists_the_agents"
    assert set(rows[0]) == {"rank", "similarity", "test", "lane", "code", "seconds", "score"}
    assert rows[0]["lane"] == "shell"


def test_files_roll_up_to_the_best_function_with_the_function_count(repo, hist, backend):
    code, out, _ = _run(repo, hist, "the sidebar lists the agents", files=True, as_json=True)
    rows = json.loads(out)
    assert code == 0 and [r["file"] for r in rows] == [SIDE, CHAT]
    assert [r["functions"] for r in rows] == [2, 3] and rows[0]["rank"] == 1
    text = _run(repo, hist, "the sidebar lists the agents", files=True)[1]
    assert text.splitlines()[0].split()[2] == SIDE and "2 function(s)" in text


def test_ties_sort_by_test_id(repo, hist, backend):
    code, out, _ = _run(repo, hist, "zzz nothing in common", k=50, as_json=True)
    rows = json.loads(out)
    tied = [r["test"] for r in rows if r["similarity"] == rows[0]["similarity"]]
    assert code == 0 and tied == sorted(tied) and len(rows) == 5


def test_an_empty_query_exits_2_before_the_model_loads(repo, hist, monkeypatch):
    def boom():
        raise AssertionError("the model must not load")

    monkeypatch.setattr(search, "LOAD_BACKEND", boom)
    for query in ("", "   \n"):
        code, out, err = _run(repo, hist, query)
        assert (code, out) == (2, "") and "non-empty" in err


def test_a_model_that_fails_to_load_exits_1_with_the_error(repo, hist, monkeypatch):
    def boom():
        raise RuntimeError("weights corrupt")

    monkeypatch.setattr(search, "LOAD_BACKEND", boom)
    code, out, err = _run(repo, hist, "anything")
    assert code == 1 and out == "" and "weights corrupt" in err


def test_search_does_not_import_catalog_cli():
    import ast

    tree = ast.parse(Path(search.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names |= {node.module or ""} | {f"{node.module}.{a.name}" for a in node.names}
    assert not [n for n in names if n.endswith("catalog_cli")]


def test_session_ranks_like_rank_over_all_or_over_candidates(repo, hist, backend):
    session = search.Session(repo, hist)
    prep = session.ensure()
    vecs = search.matrix(prep, backend, repo)
    qvec = search.embed_query(backend, "composer sends a message")
    expected = search.rank(prep, vecs, qvec)
    got = session.rank("composer sends a message")
    assert [(r["test"], s) for r, s in got] == [(r["test"], s) for r, s in expected]
    wanted = {f"{SIDE}::test_sidebar_lists_the_agents", f"{CHAT}::test_composer_sends_a_message"}
    some = session.rank("composer sends a message", wanted)
    assert [r["test"] for r, _ in some] == [r["test"] for r, _ in expected if r["test"] in wanted]
    assert (
        len(some) == 2
        and some[0][1] == dict((r["test"], s) for r, s in expected)[some[0][0]["test"]]
    )
    assert session.rank("anything", set()) == []
    assert [r["file"] for r in session.rank_files("composer", wanted)] == [CHAT, SIDE]


def test_session_loads_the_model_once_and_builds_one_matrix(repo, hist, backend):
    loads = []
    real = search.LOAD_BACKEND
    search.LOAD_BACKEND = lambda: loads.append(1) or real()
    try:
        session = search.Session(repo, hist)
        session.rank("one")
        session.rank("two")
    finally:
        search.LOAD_BACKEND = real
    assert loads == [1]


def test_session_reuses_a_prepared_result_and_keeps_the_error_order(repo, hist, monkeypatch):
    def boom():
        raise RuntimeError("weights corrupt")

    monkeypatch.setattr(search, "LOAD_BACKEND", boom)
    prep = search.prepare(repo, hist)
    reused = search.prepare(repo, hist, result=prep.result)
    assert reused.result is prep.result
    session = search.Session(repo, hist, prepared=prep)
    with pytest.raises(search.SearchError, match="weights corrupt"):
        session.rank("x")
    # an empty catalog is reported before the model is even loaded
    monkeypatch.setattr(catalog, "COLLECT", lambda repo, timeout=300: ([], set(), "no pytest"))
    with pytest.raises(search.SearchError, match="no collected tests"):
        search.Session(repo, hist.parent / "hist2").rank("x")


def test_the_warning_goes_to_stderr_and_the_vectors_are_cached_next_to_the_catalog(
    repo, hist, backend, monkeypatch
):
    from scripts.test_history import freshness

    class Fresh:
        warning = "per-test store: stale"

    monkeypatch.setattr(search.freshness, "annotate", lambda *a, **k: Fresh())
    code, out, err = _run(repo, hist, "composer")
    assert code == 0 and err == "per-test store: stale\n" and out
    assert vectors.vectors_path(hist).is_file()
    assert freshness  # the formatter's home module, imported for the contract
    seen = len(backend.seen)
    _run(repo, hist, "composer")
    assert len(backend.seen) == seen + 1  # only the query is embedded the second time


def test_history_off_writes_no_vectors_and_no_catalog(repo, hist, backend, monkeypatch):
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    code, out, _ = _run(repo, hist, "composer sends")
    assert code == 0 and out
    assert not hist.exists()


def test_an_uncollected_function_is_not_ranked(repo, hist, backend, monkeypatch):
    class Half(Collect):
        def __call__(self, repo, timeout=300):
            ids, errored, why = super().__call__(repo, timeout)
            return [i for i in ids if "test_composer_clears" not in i], errored, why

    monkeypatch.setattr(catalog, "COLLECT", Half(repo))
    code, out, _ = _run(repo, hist, "composer clears after send", k=50, as_json=True)
    assert code == 0 and all("test_composer_clears" not in r["test"] for r in json.loads(out))


def test_the_cli_prints_rows_to_stdout_and_exits_with_the_code(
    repo, hist, backend, monkeypatch, capsys
):
    monkeypatch.setattr(cli.store, "REPO", repo)
    monkeypatch.setenv("THE_ONE_TEST_HISTORY_DIR", str(hist))
    assert cli.main(["search", "composer sends a message", "-k", "2"]) == 0
    assert capsys.readouterr().out.count("\n") == 2
    assert cli.main(["search", "  "]) == 2
    assert "non-empty" in capsys.readouterr().err
    assert cli.main(["search-check"]) == 0
    assert "History catches" in capsys.readouterr().out
    assert "search" in cli.__doc__ and "search-check" in cli.__doc__


# search-check


def _case(cid, query, files, functions=()):
    return {"id": cid, "query": query, "files": set(files), "functions": set(functions)}


def _ranked(repo, hist, backend, query):
    prep = search.prepare(repo, hist)
    vecs = search.matrix(prep, backend, repo)
    return search.rank(prep, vecs, search.embed_query(backend, query))


def test_score_case_ranks_recalls_and_keeps_misses_in_the_denominator(repo, hist, backend):
    ranked = _ranked(repo, hist, backend, "the sidebar lists the agents")
    files = search.rank_files(ranked)
    one = search.score_case(
        _case("c", "q", [SIDE, "tests/browser/test_gone.py"]), ranked, files, functions=False
    )
    assert one["first_rank"] == 1 and one["targets"] == 2
    assert one["recall"] == {10: 0.5, 25: 0.5, 100: 0.5}  # the deleted file stays in the divisor
    other = search.score_case(_case("c", "q", [CHAT]), ranked, files, functions=False)
    assert other["first_rank"] == 2 and other["recall"][10] == 1.0
    fn = f"{SIDE}::test_sidebar_lists_the_agents"
    miss = f"{SIDE}::test_removed"
    scored = search.score_case(_case("c", "q", [SIDE], [fn, miss]), ranked, files, functions=True)
    assert scored["function_targets"] == 2 and scored["function_recall_100"] == 0.5
    gone = search.score_case(_case("c", "q", ["x.py"]), ranked, files, functions=False)
    assert gone["first_rank"] is None and gone["recall"] == {10: 0.0, 25: 0.0, 100: 0.0}


def test_summarize_counts_and_medians():
    scored = [
        {"first_rank": 1, "recall": {10: 1.0, 25: 1.0, 100: 1.0}},
        {"first_rank": 5, "recall": {10: 0.5, 25: 1.0, 100: 1.0}},
        {"first_rank": None, "recall": {10: 0.0, 25: 0.0, 100: 0.0}},
    ]
    s = search.summarize(scored, ["skipped-one"], functions=False)
    assert s["n"] == 3 and s["skipped"] == ["skipped-one"] and s["too_small"] is True
    assert s["median_first_rank"] == 3 and s["not_found"] == 1
    assert s["mean_recall"][10] == pytest.approx(0.5)
    assert search.summarize([], [], functions=True)["median_first_rank"] is None


def test_strip_title_rule():
    assert search.strip_title("Mission 38 Flight 2 leg 3: the note: changed") == "the note: changed"
    assert search.strip_title("Sortie 10 leg 3 part A: a fifth group") == "a fifth group"
    assert search.strip_title("Flight 2: x") == "x"
    assert search.strip_title("flight/3: batch A — chat factory") == "batch A — chat factory"
    assert search.strip_title("flight/12 leg 4: the drawer: kept") == "the drawer: kept"
    assert search.strip_title("flight/x: not a label") == "flight/x: not a label"
    assert search.strip_title("Plain title: kept whole") == "Plain title: kept whole"
    assert search.strip_title("Mission without a colon") == "Mission without a colon"


def test_backtest_queries_use_recorded_and_derived_and_null_targets(tmp_path):
    path = tmp_path / "backtest.json"
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "a",
                        "kind": "recorded",
                        "title": "Mission 1: sidebar",
                        "failing": [{"file": "f", "now": SIDE}, {"file": "g", "now": None}],
                    },
                    {"id": "b", "kind": "derived", "title": "x", "failing": [{"now": None}]},
                    {"id": "c", "kind": "excluded", "title": "y", "failing": [{"now": CHAT}]},
                    {"id": "d", "kind": "unreplayable", "title": "z"},
                ]
            }
        )
    )
    got = search.backtest_queries(path)
    assert [(c["id"], c["query"], c["files"]) for c in got] == [
        ("a", "sidebar", {SIDE}),
        ("b", "x", set()),
    ]
    assert search.backtest_queries(tmp_path / "missing.json") == []


def test_history_queries_group_by_fixing_commit_and_reduce_to_functions():
    cases = [
        {
            "fixing_commit": "abc1234567",
            "subject": "fix the thing",
            "node": f"{CHAT}::test_a[chromium]",
        },
        {
            "fixing_commit": "abc1234567",
            "subject": "fix the thing",
            "node": f"{CHAT}::test_old[chromium]",
            "current": f"{SIDE}::test_new[webkit]",
        },
        {"fixing_commit": "def0000000", "subject": "other", "node": f"{SIDE}::test_b"},
    ]
    got = search.history_queries(cases)
    assert [g["id"] for g in got] == ["abc123456", "def000000"]
    assert got[0]["functions"] == {f"{CHAT}::test_a", f"{SIDE}::test_new"}
    assert got[0]["files"] == {CHAT, SIDE} and got[0]["query"] == "fix the thing"


def test_check_runs_both_sets_and_reports_without_a_bar(repo, hist, backend, monkeypatch):
    (repo / "scripts" / "test_map").mkdir(parents=True)
    (repo / search.BACKTEST).write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "a",
                        "kind": "recorded",
                        "title": "Mission 1: sidebar lists agents",
                        "failing": [{"now": SIDE}],
                    },
                    {
                        "id": "b",
                        "kind": "derived",
                        "title": "nothing left",
                        "failing": [{"now": None}],
                    },
                ]
            }
        )
    )
    hist_case = {
        "fixing_commit": "abc1234567",
        "subject": "composer sends a message",
        "node": f"{CHAT}::test_composer_sends_a_message[chromium]",
    }
    monkeypatch.setattr(search.cases, "build", lambda *a, **k: [hist_case])
    code, out, err = search.run_check(repo, hist, as_json=False)
    assert code == 0 and err == ""
    assert "History catches" in out and "hindsight" in out and "flatters search" in out
    assert "N 1 scored, 0 skipped" in out and "N 1 scored, 1 skipped" in out
    assert out.count("too small to compare") == 2 and "skipped (no targets): b" in out
    data = json.loads(search.run_check(repo, hist, as_json=True)[1])
    assert data["history"]["cases"][0]["first_rank"] == 1
    assert data["history"]["cases"][0]["function_recall_100"] == 1.0
    assert (
        data["backtest"]["cases"][0]["first_rank"] == 1
        and "Mission|Sortie|Flight" in data["title_rule"]
    )


def test_search_imports_no_network_client():
    source = (Path(search.__file__)).read_text()
    for banned in ("import requests", "import httpx", "import urllib", "import socket", "aiohttp"):
        assert banned not in source
    assert "scripts.test_history.search" in sys.modules


def test_every_command_in_the_usage_text_is_in_the_agents_md_section():
    import re

    root = Path(__file__).resolve().parents[1]
    text = (root / "the_one" / "agents.md").read_text(encoding="utf-8")
    section = text.split("## Test catalog and search (M40 F2)", 1)[1].split("\n## ", 1)[0]
    names = re.findall(r"^([a-z][a-z-]+)\s", cli.__doc__, flags=re.M)
    assert {"search", "search-check", "catalog", "report"} <= set(names)
    for name in names:
        assert name in section, name
    for sub in ("catalog show", "catalog sync [--collect]", "search-check [--json]"):
        assert sub in section, sub
    claude = (root / "CLAUDE.md").read_text(encoding="utf-8")
    assert '"Test catalog and search (M40 F2)"' in claude and "`search-check`" in claude
