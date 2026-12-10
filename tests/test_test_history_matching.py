"""Rename matching in the catalog sync (M40 F2 Leg 2): the matcher, tombstones, the branch-switch
rule, the bootstrap and the ``alias`` records, on synthetic scratch repos with a fake collect."""

from __future__ import annotations

import gzip
import json
import os
import random
from pathlib import Path

import pytest

from scripts.test_history import bodies, catalog, catalog_cli, common, matching, store
from tests._history_fixtures import TEST_FILE, commit, git, make_repo
from tests.test_test_history_catalog import SECOND, FakeCollect

DAY0 = "2026-12-01T10:00:00Z"
A, B, C = (f"{TEST_FILE}::test_{n}" for n in "abc")


# --- the matcher ------------------------------------------------------------------------------


def cand(ident: str, sha: str = "s", minhash: list[int] | None = None) -> dict:
    return {"id": ident, "file": ident.split("::")[0], "body_sha": sha, "minhash": minhash or []}


def test_identical_bodies_pair_one_to_one_same_file_first():
    old = [cand("f.py::test_one", "S"), cand("g.py::test_one", "S")]
    new = [cand("g.py::test_two", "S"), cand("f.py::test_two", "S")]
    got = matching.match(old, new, similar=False)
    assert got == [
        ("f.py::test_one", "f.py::test_two", "same-body", 1.0),
        ("g.py::test_one", "g.py::test_two", "same-body", 1.0),
    ]


def test_the_closest_name_wins_when_the_file_does_not_decide():
    old = [cand("a.py::test_login_page", "S")]
    new = [cand("b.py::test_zzz", "S"), cand("c.py::test_login_view", "S")]
    assert matching.match(old, new, False) == [
        ("a.py::test_login_page", "c.py::test_login_view", "same-body", 1.0)
    ]


def test_two_functions_with_one_hash_pair_with_at_most_one_each():
    old = [cand("a.py::test_x", "S"), cand("a.py::test_y", "S")]
    new = [cand("a.py::test_z", "S")]
    got = matching.match(old, new, False)
    assert got == [("a.py::test_x", "a.py::test_z", "same-body", 1.0)]  # lower old id wins


def test_the_result_does_not_depend_on_the_input_order():
    old = [cand(f"{f}.py::test_{n}", "S") for f in "ab" for n in ("p", "q")]
    new = [cand(f"{f}.py::test_{n}2", "S") for f in "ab" for n in ("p", "q")]
    want = matching.match(old, new, False)
    rng = random.Random(7)
    for _ in range(20):
        a, b = old[:], new[:]
        rng.shuffle(a)
        rng.shuffle(b)
        assert matching.match(a, b, False) == want
        assert matching.match(iter(a), iter(b), False) == want


def mh(equal: int) -> list[int]:
    return list(range(equal)) + [1000 + i for i in range(64 - equal)]


def test_similar_matching_needs_the_flag_and_the_threshold():
    base = list(range(64))
    old = [cand("a.py::test_x", "S1", base)]
    close = [cand("a.py::test_y", "S2", mh(52))]  # 52 / 64 = 0.8125
    far = [cand("a.py::test_y", "S2", mh(51))]  # 51 / 64 = 0.797
    assert matching.match(old, close, similar=False) == []
    assert matching.match(old, close, similar=True) == [
        ("a.py::test_x", "a.py::test_y", "similar", 0.812)
    ]
    assert matching.match(old, far, similar=True) == []


def test_similar_ties_go_to_the_same_file_then_the_lower_ids():
    old = [cand("a.py::test_x", "S1", list(range(64)))]
    new = [cand("b.py::test_n", "S2", mh(60)), cand("a.py::test_z", "S3", mh(60))]
    assert matching.match(old, new, True)[0][1] == "a.py::test_z"
    new = [cand("b.py::test_n", "S2", mh(60)), cand("b.py::test_m", "S3", mh(60))]
    assert matching.match(old, new, True)[0][1] == "b.py::test_m"


def test_an_identical_body_is_taken_before_a_closer_estimate():
    old = [cand("a.py::test_x", "S1", list(range(64))), cand("a.py::test_y", "S2", mh(0))]
    new = [cand("a.py::test_n", "S1", list(range(64))), cand("a.py::test_m", "S9", mh(60))]
    got = matching.match(old, new, True)
    assert ("a.py::test_x", "a.py::test_n", "same-body", 1.0) in got
    assert len(got) == 1  # test_y (all different) matches nothing


# --- sync fixtures ----------------------------------------------------------------------------


def body(tag: str, n: int = 6, tweak: int | None = None) -> str:
    """A mid-length body (about 96 tokens) with a string literal; *tweak* changes one literal."""
    rows = []
    for i in range(n):
        sel = f"{tag}{i}x" if i == tweak else f"{tag}{i}"
        rows.append(
            f"    value{i} = page.locator('#{sel}').text_content()\n"
            f"    assert value{i} == '{tag}{i}'\n"
        )
    return "".join(rows)


def src(**funcs: str) -> str:
    return "\n\n".join(f"def {name}(page):\n{text}" for name, text in funcs.items())


def put(repo: Path, rel: str, text: str) -> None:
    (repo / rel).write_text(text)


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = DAY0

        def at(self, day: int, hms: str = "10:00:00") -> None:
            self.now = f"2026-12-{day:02d}T{hms}Z"

    c = Clock()
    monkeypatch.setattr(common, "now_iso", lambda: c.now)
    return c


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    r = make_repo(tmp_path)
    put(r, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_c=body("c")))
    commit(r, "distinct bodies")
    return r


@pytest.fixture(autouse=True)
def fake(repo, monkeypatch):
    collect = FakeCollect(repo)
    monkeypatch.setattr(catalog, "COLLECT", collect)
    monkeypatch.setattr(catalog, "FILE_LANES", lambda _repo: {TEST_FILE: "chats", SECOND: "agents"})
    return collect


@pytest.fixture
def hist(tmp_path):
    return tmp_path / "hist"


def aliases(hist: Path) -> list[dict]:
    return [r for r in store.read_all(hist) if r["kind"] == "alias"]


def pairs(res) -> list[tuple]:
    return [(a["old"], a["new"], a["how"]) for a in res.aliases]


def sync_on(repo, hist):
    """First sync of the committed tree (a no-op bootstrap), so a later edit is a real change."""
    res = catalog.sync(repo, hist)
    assert res.aliases == []
    return res


# --- what is matched --------------------------------------------------------------------------


def test_a_rename_in_the_same_file_mints_a_same_body_alias(repo, hist, clock):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    clock.at(2)
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(C, f"{TEST_FILE}::test_cc", "same-body")]
    (rec,) = aliases(hist)
    assert (rec["old"], rec["new"], rec["how"], rec["similarity"]) == (
        C,
        f"{TEST_FILE}::test_cc",
        "same-body",
        1.0,
    )
    state = common.repo_state(repo)
    assert (rec["worktree"], rec["branch"], rec["commit"]) == (
        state["worktree"],
        "main",
        state["commit"],
    )
    assert rec["ts"] == "2026-12-02T10:00:00Z" and len(rec["id"]) == 16
    assert res.catalog.header["minted"] == [
        {"old": C, "new": f"{TEST_FILE}::test_cc", "how": "same-body", "similarity": 1.0}
    ]
    assert res.catalog.header["tombstones"] == []
    assert f"{TEST_FILE}::test_cc" in res.catalog.records and C not in res.catalog.records


def test_a_move_to_another_file_mints_a_same_body_alias(repo, hist):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b")))
    put(repo, SECOND, src(test_c=body("c")))
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(C, f"{SECOND}::test_c", "same-body")]


def test_a_rename_with_a_small_edit_mints_a_similar_alias(repo, hist):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c", tweak=3)))
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(C, f"{TEST_FILE}::test_cc", "similar")]
    (rec,) = aliases(hist)
    assert 0.8 <= rec["similarity"] < 1.0
    tokens = bodies.tokens_of(__import__("ast").parse(src(test_cc=body("c", tweak=3))).body[0])
    assert 60 <= len(tokens) <= 200


def test_a_surviving_id_is_never_matched_whatever_its_body(repo, hist):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("b"), test_b=body("a"), test_c=body("c")))  # swapped
    res = catalog.sync(repo, hist)
    assert res.aliases == [] and aliases(hist) == []


def test_a_split_move_is_matched_from_the_tombstone_across_two_syncs(repo, hist, clock):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b")))
    clock.at(2)
    first = catalog.sync(repo, hist)
    assert first.aliases == []
    (tomb,) = first.catalog.header["tombstones"]
    assert tomb["test"] == C and tomb["gone"] == "2026-12-02T10:00:00Z"
    assert set(tomb) == {"test", "file", "body_sha", "minhash", "items", "gone"}
    put(repo, SECOND, src(test_c=body("c")))
    clock.at(5)
    second = catalog.sync(repo, hist)
    assert pairs(second) == [(C, f"{SECOND}::test_c", "same-body")]
    (rec,) = aliases(hist)
    assert rec["gone"] == "2026-12-02T10:00:00Z" and rec["ts"] == "2026-12-05T10:00:00Z"
    assert second.catalog.header["tombstones"] == []


@pytest.mark.parametrize(("later", "minted"), [(13, True), (15, False)])
def test_tombstones_expire_after_fourteen_days(repo, hist, clock, later, minted):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b")))
    clock.now = "2026-12-01T10:00:00Z"
    catalog.sync(repo, hist)
    put(repo, SECOND, src(test_c=body("c")))
    clock.at(1 + later)
    res = catalog.sync(repo, hist)
    assert bool(res.aliases) is minted
    assert res.catalog.header["tombstones"] == []


def test_a_restored_tombstone_is_not_the_target_of_another_alias(repo, hist):
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_c=body("b", tweak=2)))
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a")))
    gone = catalog.sync(repo, hist)
    assert {t["test"] for t in gone.catalog.header["tombstones"]} == {B, C}
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b")))  # b is restored
    res = catalog.sync(repo, hist)
    assert res.aliases == [] and aliases(hist) == []
    assert [t["test"] for t in res.catalog.header["tombstones"]] == [C]


def test_a_reappearing_id_drops_its_tombstone(repo, hist):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b")))
    catalog.sync(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_c=body("c")))
    res = catalog.sync(repo, hist)
    assert res.aliases == [] and res.catalog.header["tombstones"] == []


def test_a_file_that_failed_to_parse_keeps_its_functions_and_a_split_move_is_not_followed(
    repo, hist
):
    put(repo, SECOND, src(test_m=body("m")))
    catalog.sync(repo, hist)
    put(repo, SECOND, "def test_m(:\n")  # unparsable: its old records stay
    put(
        repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_c=body("c"), test_m=body("m"))
    )
    first = catalog.sync(repo, hist)
    assert first.aliases == [] and f"{SECOND}::test_m" in first.catalog.records
    put(repo, SECOND, src(test_other=body("o")))  # now parsed: test_m is gone from it
    second = catalog.sync(repo, hist)
    assert second.aliases == []  # the move is not followed (stated limit)
    assert [t["test"] for t in second.catalog.header["tombstones"]] == [f"{SECOND}::test_m"]


# --- the branch-switch rule -------------------------------------------------------------------


def branch_with_extra_test(repo, hist) -> str:
    """Sync on main, then on a branch that adds ``test_q``; return the branch's name."""
    sync_on(repo, hist)
    git(repo, "checkout", "-q", "-b", "other")
    put(
        repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_c=body("c"), test_q=body("q"))
    )
    commit(repo, "q")
    res = catalog.sync(repo, hist)
    assert res.aliases == []
    return "other"


def test_a_switch_drops_tombstones_creates_none_and_the_next_sync_mints_nothing(repo, hist):
    branch_with_extra_test(repo, hist)
    git(repo, "checkout", "-q", "main")
    res = catalog.sync(repo, hist)  # a switch: test_q only exists on the other branch
    assert res.aliases == [] and res.catalog.header["tombstones"] == []
    assert any("branch switch" in n for n in res.notes)
    assert set(res.catalog.records) == {A, B, C}
    # a new test close to the other branch's function must not pair with it afterwards
    put(
        repo,
        TEST_FILE,
        src(test_a=body("a"), test_b=body("b"), test_c=body("c"), test_r=body("q", tweak=1)),
    )
    nxt = catalog.sync(repo, hist)
    assert nxt.aliases == [] and aliases(hist) == []


def test_a_switch_matches_identical_bodies_only(repo, hist):
    branch_with_extra_test(repo, hist)
    git(repo, "checkout", "-q", "main")
    put(
        repo,
        TEST_FILE,
        src(test_a=body("a"), test_b=body("b"), test_c=body("c"), test_r=body("q", tweak=1)),
    )
    res = catalog.sync(repo, hist)
    assert res.aliases == [] and res.catalog.header["tombstones"] == []  # similar, but a switch


def test_a_switch_sync_still_matches_an_identical_body(repo, hist):
    branch_with_extra_test(repo, hist)
    git(repo, "checkout", "-q", "main")
    put(
        repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_c=body("c"), test_s=body("q"))
    )
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(f"{TEST_FILE}::test_q", f"{TEST_FILE}::test_s", "same-body")]


def test_a_fast_forward_allows_similarity(repo, hist):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c", tweak=2)))
    commit(repo, "rename and edit")
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(C, f"{TEST_FILE}::test_cc", "similar")]


def test_an_unreadable_previous_head_is_a_switch(repo, hist):
    sync_on(repo, hist)
    path = catalog.catalog_path(hist, catalog.worktree_of(repo))
    data = json.loads(gzip.decompress(path.read_bytes()))
    data["header"]["head"] = "0" * 40
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c", tweak=2)))
    res = catalog.sync(repo, hist)
    assert res.aliases == [] and any("branch switch" in n for n in res.notes)


# --- duplicates, directions, modes ------------------------------------------------------------


def test_a_pair_is_not_minted_twice_when_the_catalog_is_lost(repo, hist):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    catalog.sync(repo, hist)
    catalog.catalog_path(hist, catalog.worktree_of(repo)).unlink()
    again = catalog.sync(repo, hist)  # the bootstrap finds the same rename again
    assert again.aliases == [] and len(aliases(hist)) == 1


def test_an_undo_and_a_redo_are_minted_so_the_latest_alias_points_the_current_way(
    repo, hist, clock
):
    sync_on(repo, hist)
    cc = f"{TEST_FILE}::test_cc"
    renamed = src(test_a=body("a"), test_b=body("b"), test_cc=body("c"))
    original = src(test_a=body("a"), test_b=body("b"), test_c=body("c"))
    steps = [(renamed, (C, cc)), (original, (cc, C)), (renamed, (C, cc))]
    for text, want in steps:
        put(repo, TEST_FILE, text)
        res = catalog.sync(repo, hist)  # all in one second: file order breaks the tie
        assert [(a["old"], a["new"]) for a in res.aliases] == [want]
    assert [(r["old"], r["new"]) for r in aliases(hist)] == [(C, cc), (cc, C), (C, cc)]
    assert catalog.sync(repo, hist).aliases == []  # nothing changed


def test_collect_free_mode_mints_too(repo, hist, fake):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    fake.calls = 0
    res = catalog.sync(repo, hist, collect=False)
    assert fake.calls == 0 and len(res.aliases) == 1 and len(aliases(hist)) == 1
    assert res.catalog.header["collect_pending"] is True


def test_history_off_appends_nothing_and_returns_the_aliases(repo, hist, monkeypatch):
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(C, f"{TEST_FILE}::test_cc", "same-body")]
    assert not res.wrote and not hist.exists()
    assert res.catalog.header["minted"][0]["old"] == C


def test_history_off_without_a_catalog_and_without_collect_returns_no_aliases(
    repo, hist, monkeypatch
):
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    res = catalog.sync(repo, hist, collect=False)
    assert res.aliases == [] and not hist.exists()


def test_a_failed_append_is_noted_and_the_match_is_kept(repo, hist, monkeypatch):
    sync_on(repo, hist)

    def boom(*_a, **_k):
        raise OSError("disk")

    monkeypatch.setattr(store, "append", boom)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    res = catalog.sync(repo, hist)
    assert len(res.aliases) == 1 and any("alias not written" in n for n in res.notes)
    assert res.wrote


def test_a_detached_head_records_a_null_branch(repo, hist):
    sync_on(repo, hist)
    git(repo, "checkout", "-q", "--detach")
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    catalog.sync(repo, hist)
    (rec,) = aliases(hist)
    assert rec["branch"] is None


def test_a_version_guard_sync_mints_only_for_ids_the_old_catalog_held(repo, hist):
    sync_on(repo, hist)
    path = catalog.catalog_path(hist, catalog.worktree_of(repo))
    data = json.loads(gzip.decompress(path.read_bytes()))
    data["header"]["scheme"] = 0
    old_ids = set(data["records"])
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(C, f"{TEST_FILE}::test_cc", "same-body")]
    assert {a["old"] for a in res.aliases} <= old_ids


# --- the bootstrap ----------------------------------------------------------------------------


def test_the_bootstrap_matches_a_rename_committed_on_the_branch(repo, hist, clock):
    git(repo, "checkout", "-q", "-b", "feature")
    (repo / "scripts").mkdir()
    put(repo, "scripts/run-tests.sh", "#!/bin/sh\n")  # lanes come through the FILE_LANES seam
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    commit(repo, "rename")
    clock.at(3)
    res = catalog.sync(repo, hist)
    assert pairs(res) == [(C, f"{TEST_FILE}::test_cc", "same-body")]
    (rec,) = aliases(hist)
    assert rec["gone"] == rec["ts"] == "2026-12-03T10:00:00Z"
    assert res.catalog.records[A]["lane"] == "chats"  # lanes are set after a bootstrap
    assert any("bootstrapped" in n for n in res.notes)
    assert res.collected and res.catalog.records[A]["collected"]


def test_the_bootstrap_on_a_clean_main_matches_nothing(repo, hist):
    res = catalog.sync(repo, hist)
    assert res.aliases == [] and res.catalog.header["tombstones"] == []
    assert set(res.catalog.records) == {A, B, C}
    assert res.catalog.header["head"] == git(repo, "rev-parse", "HEAD")


def test_the_bootstrap_also_matches_a_rename_in_the_working_tree(repo, hist):
    git(repo, "checkout", "-q", "-b", "feature")
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    res = catalog.sync(repo, hist)
    assert len(res.aliases) == 1


def test_a_base_file_that_does_not_parse_is_read_from_the_working_tree(repo, hist):
    put(repo, SECOND, "def test_m(:\n")
    commit(repo, "broken")
    put(repo, SECOND, src(test_m=body("m")))
    res = catalog.sync(repo, hist)
    assert f"{SECOND}::test_m" in res.catalog.records and res.aliases == []
    assert res.catalog.header["inputs"][SECOND] == git(repo, "hash-object", SECOND)


def test_an_unreadable_base_falls_back_to_a_plain_first_sync(repo, hist, monkeypatch):
    monkeypatch.setattr(catalog, "_read_tree", lambda *_a: None)
    res = catalog.sync(repo, hist)
    assert set(res.catalog.records) == {A, B, C} and res.aliases == []
    assert any("bootstrap base unreadable" in n for n in res.notes)


def test_a_collect_free_sync_never_bootstraps(repo, hist):
    res = catalog.sync(repo, hist, collect=False)
    assert res.catalog.records == {} and not hist.exists()


# --- unreadable is not removed ----------------------------------------------------------------


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
def test_an_unreadable_test_file_and_helper_keep_their_state(repo, hist):
    first = sync_on(repo, hist)
    put(repo, SECOND, src(test_n=body("n")))
    catalog.sync(repo, hist)
    before = catalog.load(catalog.catalog_path(hist, catalog.worktree_of(repo)))
    for rel in (TEST_FILE, "tests/conftest.py"):
        os.chmod(repo / rel, 0)
    try:
        put(repo, SECOND, src(test_n=body("n"), test_o=body("o")))
        res = catalog.sync(repo, hist, collect=False)  # the fake collect would read the files
    finally:
        for rel in (TEST_FILE, "tests/conftest.py"):
            os.chmod(repo / rel, 0o644)
    after = res.catalog
    assert set(after.records) >= set(first.catalog.records)  # no record of the file was lost
    assert after.header["inputs"][TEST_FILE] == before.header["inputs"][TEST_FILE]
    assert (
        after.header["inputs"]["tests/conftest.py"] == before.header["inputs"]["tests/conftest.py"]
    )
    assert f"{SECOND}::test_o" in after.records and res.aliases == []
    assert sum("could not be read" in n for n in res.notes) == 2


# --- summary ----------------------------------------------------------------------------------


def test_the_summary_shows_minted_aliases_and_tombstones(repo, hist):
    sync_on(repo, hist)
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b"), test_cc=body("c")))
    text = catalog_cli.render_summary(catalog.sync(repo, hist))
    assert "aliases minted by the last minting sync: 1" in text
    assert f"  {C} -> {TEST_FILE}::test_cc  same-body  1.0" in text
    assert "tombstones held: 0" in text
    put(repo, TEST_FILE, src(test_a=body("a"), test_b=body("b")))
    text = catalog_cli.render_summary(catalog.sync(repo, hist))
    assert "tombstones held: 1" in text and "minted by the last minting sync: 1" in text


def test_the_summary_caps_the_listed_aliases():
    minted = [
        {"old": f"o{i}", "new": f"n{i}", "how": "same-body", "similarity": 1.0} for i in range(25)
    ]
    header = {"minted": minted}
    res = catalog.SyncResult(catalog.Catalog(header, {}))
    text = catalog_cli.render_summary(res)
    assert text.count(" -> ") == 20 and "and 5 more" in text
