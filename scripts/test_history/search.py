"""Search the catalog by meaning, and check the ranking (M40 F2 DD8, DD9).

``search`` embeds each collected function's description (``describe.embed_text``) with the
bundled static model, ranks by cosine and joins seconds and score. Nothing here uses the network:
the model loads from the package, forced offline. ``check`` replays recorded catches as queries
and reports where their tests rank; no result fails it (operator: no bar).
"""

from __future__ import annotations

import json
import re
import statistics
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from scripts.test_history import (
    aliases,
    cases,
    catalog,
    classify,
    describe,
    freshness,
    record,
    report,
    store,
    vectors,
)

KS = (10, 25, 100)
BACKTEST = Path("scripts/test_map/backtest_cases.json")
BACKTEST_KINDS = ("recorded", "derived")
TITLE_LABELS = ("Mission", "Sortie", "Flight")
SMALL_N = 5
_COMMIT_LABEL = re.compile(r"^flight/\d+(\s+leg \d+)?: ")


def _default_backend() -> Any:
    from the_one.embeddings.local import LocalStaticBackend

    return LocalStaticBackend.load()


LOAD_BACKEND: Callable[[], Any] = _default_backend  # the one model seam; unit tests replace it


class SearchError(Exception):
    """A message for the user; the command exits 1."""


@dataclass
class Prepared:
    result: catalog.SyncResult
    fresh: freshness.Result | None
    directory: Path | None
    records: list[dict[str, Any]]  # the collected functions, sorted by id


def prepare(
    repo: Path, directory: Path | None, *, result: catalog.SyncResult | None = None
) -> Prepared:
    """Sync (collecting) and annotate freshness; a caller's *result* is reused, not synced
    again."""
    result = result if result is not None else catalog.sync(repo, directory)
    fresh = freshness.annotate(repo, result, directory)
    records = catalog.collected_records(result.catalog)
    if not records:
        raise SearchError(result.collect_error or "the catalog has no collected tests")
    resolved = (directory or store.store_dir(repo=repo)) if catalog.history_on() else None
    return Prepared(result, fresh, resolved, records)


def load_backend() -> Any:
    try:
        return LOAD_BACKEND()
    except Exception as exc:
        raise SearchError(f"the embedding model failed to load: {exc}") from exc


def matrix(prep: Prepared, backend: Any, repo: Path) -> np.ndarray:
    """One unit float32 row per collected record (in ``prep.records`` order), through the cache."""
    texts = {describe.description_sha(r): describe.embed_text(r) for r in prep.records}
    keep = {describe.description_sha(r) for r in prep.result.catalog.records.values()}
    own = (
        catalog.catalog_path(prep.directory, catalog.worktree_of(repo))
        if prep.directory is not None
        else None
    )
    by_sha = vectors.vectors_for(texts, backend, prep.directory, keep=keep, own_catalog=own)
    return np.stack([by_sha[describe.description_sha(r)] for r in prep.records])


def embed_query(backend: Any, query: str) -> np.ndarray:
    vec = np.asarray(backend.embed([query]).vectors, dtype=np.float32)[0]
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 0 else vec


def rank(prep: Prepared, vecs: np.ndarray, query_vec: np.ndarray) -> list[tuple[dict, float]]:
    """Every collected record with its cosine, best first (ties: test id ascending)."""
    return _ranked(prep.records, vecs, query_vec)


def _ranked(
    records: list[dict[str, Any]], vecs: np.ndarray, query_vec: np.ndarray
) -> list[tuple[dict, float]]:
    sims = vecs @ query_vec
    pairs = [(rec, float(s)) for rec, s in zip(records, sims)]
    return sorted(pairs, key=lambda p: (-round(p[1], 6), p[0]["test"]))


class Session:
    """One search session for a caller that ranks many queries (the cap stage, ``check``): the
    sync, the model and the matrix are each built once, lazily, in today's error order (a sync
    or empty-catalog error first, then a backend load error). Errors are ``SearchError``."""

    def __init__(
        self, repo: Path, directory: Path | None, *, prepared: Prepared | None = None
    ) -> None:
        self.repo = repo
        self.directory = directory
        self._prep = prepared
        self._backend: Any = None
        self._vecs: np.ndarray | None = None

    @property
    def prepared(self) -> Prepared:
        if self._prep is None:
            self._prep = prepare(self.repo, self.directory)
        return self._prep

    def ensure(self) -> Prepared:
        """Sync, load the model and build the matrix now (each only once)."""
        prep = self.prepared
        if self._backend is None:
            self._backend = load_backend()
        if self._vecs is None:
            self._vecs = matrix(prep, self._backend, self.repo)
        return prep

    def rank(self, query: str, candidates: Iterable[str] | None = None) -> list[tuple[dict, float]]:
        """The records with their cosine to *query*, best first (the order and tie-break of
        ``rank``): all collected records, or only those whose ``test`` id is in *candidates*."""
        prep = self.ensure()
        assert self._vecs is not None
        query_vec = embed_query(self._backend, query)
        if candidates is None:
            return _ranked(prep.records, self._vecs, query_vec)
        wanted = set(candidates)
        rows = [i for i, rec in enumerate(prep.records) if rec["test"] in wanted]
        return _ranked([prep.records[i] for i in rows], self._vecs[rows], query_vec)

    def rank_files(
        self, query: str, candidates: Iterable[str] | None = None
    ) -> list[dict[str, Any]]:
        return rank_files(self.rank(query, candidates))


def rank_files(ranked: list[tuple[dict, float]]) -> list[dict[str, Any]]:
    """Roll a function ranking up to files by their best function (ties: path ascending)."""
    best: dict[str, dict[str, Any]] = {}
    for rec, sim in ranked:
        row = best.get(rec["file"])
        if row is None:
            best[rec["file"]] = {
                "file": rec["file"],
                "similarity": sim,
                "lane": rec.get("lane"),
                "functions": 1,
            }
        else:
            row["functions"] += 1
    out = sorted(best.values(), key=lambda r: (-round(r["similarity"], 6), r["file"]))
    for i, row in enumerate(out, 1):
        row["rank"] = i
    return out


def function_rows(
    repo: Path, prep: Prepared, ranked: list[tuple[dict, float]], k: int
) -> list[dict[str, Any]]:
    """The top *k* functions with lane, code status, seconds and score."""
    top = ranked[:k]
    stored = aliases.store_aliases(store.read_all(prep.directory))
    index = aliases.build_index([*stored, *prep.result.aliases])
    live = {r["test"] for r in prep.records}
    durations = record.read_durations(prep.directory)
    data = report.build(
        repo,
        prep.directory,
        universe=catalog.universe_of(prep.result.catalog),
        aliases=prep.result.aliases,
        use_git_history=False,
    )
    scores = {r["test"]: r["score"] for r in data["tests"]}
    out = []
    for i, (rec, sim) in enumerate(top, 1):
        seconds = catalog.durations_by_engine(rec, durations, index, live)
        out.append(
            {
                "rank": i,
                "similarity": round(sim, 4),
                "test": rec["test"],
                "lane": rec.get("lane"),
                "code": rec.get(freshness.CODE_FIELD),
                "seconds": round(sum(seconds.values()), 1),
                "score": scores.get(rec["test"], 0),
            }
        )
    return out


def _json(value: Any) -> str:
    return json.dumps(value, indent=1) + "\n"


# --- the ranking check ----------------------------------------------------------------------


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


def history_queries(cases_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The history catches grouped by fixing commit: the subject is the query; the targets are
    the cases' current functions (``current`` else ``node``) and their files."""
    grouped: dict[str, dict[str, Any]] = {}
    for case in cases_list:
        group = grouped.setdefault(
            case["fixing_commit"],
            {
                "id": case["fixing_commit"][:9],
                "query": case.get("subject") or "",
                "functions": set(),
            },
        )
        group["functions"].add(classify.base_of(case.get("current") or case["node"]))
    out = []
    for group in grouped.values():
        group["files"] = {classify.file_of(f) for f in group["functions"]}
        out.append(group)
    return sorted(out, key=lambda g: g["id"])


def backtest_queries(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for i, case in enumerate(data.get("cases", [])):
        if case.get("kind") not in BACKTEST_KINDS:
            continue
        files = {f["now"] for f in case.get("failing", []) if f.get("now")}
        out.append(
            {
                "id": str(case.get("id") or case.get("title") or i),
                "query": strip_title(case.get("title") or ""),
                "functions": set(),
                "files": files,
            }
        )
    return out


def score_case(
    case: dict[str, Any],
    ranked: list[tuple[dict, float]],
    files: list[dict[str, Any]],
    *,
    functions: bool,
) -> dict[str, Any]:
    """The metrics of one case: the rank of its first target file, file recall at each k and, for
    the history set, function recall at 100. A target absent from the ranking is a miss that
    stays in the denominator."""
    targets = case["files"]
    rank_of = {row["file"]: row["rank"] for row in files}
    ranks = sorted(rank_of[t] for t in targets if t in rank_of)
    out: dict[str, Any] = {
        "id": case["id"],
        "query": case["query"],
        "targets": len(targets),
        "first_rank": ranks[0] if ranks else None,
        "recall": {
            k: sum(1 for t in targets if rank_of.get(t, 10**9) <= k) / len(targets) for k in KS
        },
    }
    if functions:
        fn_rank = {rec["test"]: i for i, (rec, _s) in enumerate(ranked, 1)}
        fn = case["functions"]
        out["function_targets"] = len(fn)
        out["function_recall_100"] = sum(1 for t in fn if fn_rank.get(t, 10**9) <= 100) / len(fn)
    return out


def summarize(scored: list[dict[str, Any]], skipped: list[str], *, functions: bool) -> dict:
    found = [s["first_rank"] for s in scored if s["first_rank"] is not None]
    summary: dict[str, Any] = {
        "n": len(scored),
        "skipped": skipped,
        "mean_recall": {
            k: (statistics.fmean(s["recall"][k] for s in scored) if scored else None) for k in KS
        },
        "median_first_rank": statistics.median(found) if found else None,
        "not_found": len(scored) - len(found),
        "too_small": len(scored) < SMALL_N,
    }
    if functions:
        summary["mean_function_recall_100"] = (
            statistics.fmean(s["function_recall_100"] for s in scored) if scored else None
        )
    return summary


def check(repo: Path, directory: Path | None) -> dict[str, Any]:
    """Run both case sets; ``{"history": {...}, "backtest": {...}, "title_rule": str}``."""
    session = Session(repo, directory)
    prep = session.ensure()
    universe = catalog.universe_of(prep.result.catalog)
    history_cases = cases.build(
        repo, prep.directory, universe=universe, aliases=prep.result.aliases
    )
    sets = {
        "history": (history_queries(history_cases), True),
        "backtest": (backtest_queries(repo / BACKTEST), False),
    }
    out: dict[str, Any] = {"title_rule": TITLE_RULE}
    for name, (queries, with_functions) in sets.items():
        scored: list[dict[str, Any]] = []
        skipped: list[str] = []
        for case in queries:
            if not case["files"] or not case["query"].strip():
                skipped.append(case["id"])
                continue
            ranked = session.rank(case["query"])
            scored.append(score_case(case, ranked, rank_files(ranked), functions=with_functions))
        out[name] = {"cases": scored, **summarize(scored, skipped, functions=with_functions)}
    return out


TITLE_RULE = (
    "backtest query = title with a leading 'Mission|Sortie|Flight ...: ' label removed "
    "(up to the first ': ', only when the title starts with one of those words)"
)
_NOTE = {
    "history": "History catches: one query per fixing commit (its subject line).",
    "backtest": (
        "Backtest cases (recorded and derived): written in hindsight, titles often name what "
        "broke, so this set flatters search."
    ),
}


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.0f}%"


def render_check(data: dict[str, Any]) -> str:
    lines = [TITLE_RULE]
    for name in ("history", "backtest"):
        block = data[name]
        lines += ["", _NOTE[name]]
        for c in block["cases"]:
            recalls = " ".join(f"r@{k} {_pct(c['recall'][k])}" for k in KS)
            fn = (
                f" fn r@100 {_pct(c['function_recall_100'])} ({c['function_targets']} functions)"
                if "function_recall_100" in c
                else ""
            )
            first = c["first_rank"] if c["first_rank"] is not None else "not found"
            lines.append(
                f"  first file rank {first}; {recalls}{fn}; {c['targets']} file(s)  "
                f"{c['query'][:70]}"
            )
        lines += [f"  skipped (no targets): {s}" for s in block["skipped"]]
        mean = " ".join(f"r@{k} {_pct(block['mean_recall'][k])}" for k in KS)
        fn = (
            f"; mean fn r@100 {_pct(block['mean_function_recall_100'])}"
            if "mean_function_recall_100" in block
            else ""
        )
        median = block["median_first_rank"]
        lines.append(
            f"  N {block['n']} scored, {len(block['skipped'])} skipped; mean {mean}{fn}; "
            f"median first rank {'-' if median is None else median}; "
            f"not found {block['not_found']}"
        )
        if block["too_small"]:
            lines.append(f"  N is under {SMALL_N}: too small to compare")
    return "\n".join(lines) + "\n"


def run_check(repo: Path, directory: Path | None, *, as_json: bool) -> tuple[int, str, str]:
    try:
        data = check(repo, directory)
    except SearchError as exc:
        return 1, "", f"search-check: {exc}\n"
    return 0, _json(data) if as_json else render_check(data), ""


# --- the search command -----------------------------------------------------------------------


def render_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"{r['rank']:>3} {r['similarity']:.2f} {r['test']}  {r['lane'] or '-'}  "
        f"{r['code'] or '-'}  {r['seconds']:.1f}s  score {r['score']}\n"
        for r in rows
    )


def render_files(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"{r['rank']:>3} {r['similarity']:.2f} {r['file']}  {r['lane'] or '-'}  "
        f"{r['functions']} function(s)\n"
        for r in rows
    )


def run_search(
    repo: Path,
    directory: Path | None,
    query: str,
    *,
    k: int = 25,
    files: bool = False,
    as_json: bool = False,
) -> tuple[int, str, str]:
    """``(exit code, stdout text, stderr text)`` of one ``search``."""
    if not query.strip():
        return 2, "", "search needs a non-empty query\n"
    session = Session(repo, directory)
    try:
        prep = session.ensure()
    except SearchError as exc:
        return 1, "", f"search: {exc}\n"
    warning = f"{prep.fresh.warning}\n" if prep.fresh is not None and prep.fresh.warning else ""
    ranked = session.rank(query)
    if files:
        rows = rank_files(ranked)[:k]
        rows = [{**r, "similarity": round(r["similarity"], 4)} for r in rows]
        return 0, _json(rows) if as_json else render_files(rows), warning
    rows = function_rows(repo, prep, ranked, k)
    return 0, _json(rows) if as_json else render_rows(rows), warning
