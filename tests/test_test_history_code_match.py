"""The code match (M40 F3 L1, DD4): freshness precedence over the resolver's hits, on synthetic
hits, a synthetic universe and a hand-built freshness result."""

from __future__ import annotations

from scripts.test_history import aliases, code_match, freshness
from scripts.test_map.per_test_resolve import Hits

T = "tests/browser/test_a.py"


def fn(name: str) -> str:
    return f"{T}::test_{name}"


UNIVERSE = {
    fn("fresh"): [f"{fn('fresh')}[chromium]", f"{fn('fresh')}[webkit]"],
    fn("stale"): [fn("stale")],
    fn("missing"): [fn("missing")],
    fn("shared"): [fn("shared")],
    fn("unknown"): [fn("unknown")],
    fn("renamed_new"): [fn("renamed_new")],
}
STATUSES = {
    fn("fresh"): freshness.FRESH,
    fn("stale"): freshness.STALE,
    fn("missing"): freshness.MISSING,
    fn("shared"): freshness.SHARED,
    fn("unknown"): freshness.UNKNOWN,
    fn("renamed_new"): freshness.FRESH,
}
NO_ALIASES = aliases.build_index([])


def result(statuses=None, **kw) -> freshness.Result:
    statuses = STATUSES if statuses is None else statuses
    counts = {s: 0 for s in freshness.STATUSES}
    for s in statuses.values():
        counts[s] += 1
    return freshness.Result(dict(statuses), counts, **kw)


def test_a_fresh_function_keeps_its_hits_and_the_rest_keep_none() -> None:
    hits = Hits(
        function={
            f"{fn('fresh')}[chromium]": 2,
            fn("stale"): 1,
            fn("missing"): 1,
            fn("shared"): 3,
            fn("unknown"): 1,
        },
        file={f"{fn('fresh')}[webkit]": 1, fn("stale"): 1},
    )
    got = code_match.measured(hits, result(), UNIVERSE, NO_ALIASES)
    assert got.function_hits == {f"{fn('fresh')}[chromium]": 2}
    assert got.file_hits == {f"{fn('fresh')}[webkit]": 1}
    assert got.dropped == {"stale": 1, "shared": 1, "missing": 1, "unknown": 1}  # functions
    assert got.dropped_unmapped == 0 and got.warnings == [] and got.hits is hits


def test_a_store_newer_than_the_base_turns_precedence_off_with_a_warning() -> None:
    every_unknown = {f: freshness.UNKNOWN for f in UNIVERSE}
    fresh = result(every_unknown, store_newer=True)
    hits = Hits(function={fn("stale"): 1, f"{fn('fresh')}[chromium]": 1})
    got = code_match.measured(hits, fresh, UNIVERSE, NO_ALIASES)
    assert set(got.function_hits) == {fn("stale"), f"{fn('fresh')}[chromium]"}
    assert got.dropped == {}
    assert got.warnings == ["per-test store is newer than the base: freshness ignored"]
    plain = result(every_unknown)  # unknown for another reason: nothing is kept
    assert code_match.measured(hits, plain, UNIVERSE, NO_ALIASES).function_hits == {}


def test_an_alias_rename_maps_the_stored_function_to_the_current_one() -> None:
    index = aliases.build_index(
        [{"id": "a1", "old": fn("renamed_old"), "new": fn("renamed_new"), "ts": "2026-01-01"}]
    )
    hits = Hits(function={fn("renamed_old"): 2})
    got = code_match.measured(hits, result(), UNIVERSE, index)
    assert got.function_hits == {fn("renamed_new"): 2}
    assert code_match.measured(hits, result(), UNIVERSE, NO_ALIASES).dropped_unmapped == 1


def test_a_parametrize_suffix_maps_to_its_own_catalog_item() -> None:
    hits = Hits(function={f"{fn('fresh')}[webkit]": 1}, file={f"{fn('fresh')}[chromium]": 4})
    got = code_match.measured(hits, result(), UNIVERSE, NO_ALIASES)
    assert got.function_hits == {f"{fn('fresh')}[webkit]": 1}
    assert got.file_hits == {f"{fn('fresh')}[chromium]": 4}


def test_a_vanished_case_falls_back_to_the_representative_item() -> None:
    hits = Hits(function={f"{fn('fresh')}[firefox]": 1, fn("fresh"): 2})  # no such catalog item
    got = code_match.measured(hits, result(), UNIVERSE, NO_ALIASES)
    assert got.function_hits == {f"{fn('fresh')}[chromium]": 3}  # the first collected item


def test_store_items_of_one_function_stay_on_their_own_catalog_items() -> None:
    hits = Hits(function={f"{fn('fresh')}[webkit]": 1, f"{fn('fresh')}[chromium]": 1})
    got = code_match.measured(hits, result(), UNIVERSE, NO_ALIASES)
    assert got.function_hits == {f"{fn('fresh')}[webkit]": 1, f"{fn('fresh')}[chromium]": 1}


def test_a_function_that_maps_to_nothing_current_is_dropped_and_counted() -> None:
    hits = Hits(function={fn("gone"): 1, fn("gone2"): 1}, file={fn("gone"): 1})
    got = code_match.measured(hits, result(), UNIVERSE, NO_ALIASES)
    assert got.function_hits == got.file_hits == {}
    assert got.dropped_unmapped == 2  # distinct store items, not hits


def test_no_freshness_result_keeps_nothing() -> None:
    hits = Hits(function={f"{fn('fresh')}[chromium]": 1})
    got = code_match.measured(hits, None, UNIVERSE, NO_ALIASES)
    assert got.function_hits == {} and got.dropped == {"unknown": 1}


def test_the_universe_helper_reads_the_collected_items_of_a_catalog() -> None:
    from scripts.test_history import catalog

    def record(test: str, items: list[str], collected: bool) -> dict:
        return {"test": test, "items": items, "collected": collected}

    cat = catalog.Catalog.__new__(catalog.Catalog)
    cat.records = {
        "a": record("a", ["a[1]", "a[2]"], True),
        "b": record("b", [], False),
    }
    assert code_match.universe_items(cat) == {"a": ["a[1]", "a[2]"]}
