#!/usr/bin/env python3
"""Chat search timing (Mission 38 Flight 2, Legs 2 and 5): a developer measurement, not a test.

Builds ``1,000 * --scale`` realistic chats in a scratch data directory (4-40 messages typical, a
tail of long chats up to a few thousand messages and a few MB, about 30% of turns with tool
output), through the real codec and repository on ``get_connection``'s connection, backfills the
index in batches (as after the upgrade) and reports:

* the build and backfill time;
* ``search`` p50 and p95 over a query set, and the route's p95 through an in-process app client;
* the save cost (append and full re-index) on a typical chat, and ``mark_read`` for every chat;
* the erasure cost, each destructive scenario on its own copy of the database file, before and
  after a background merge, with every write-lock hold recorded (the script wraps
  ``write_transaction`` inside this process only): the retention sweep over a third of the first
  1,000 chats and ``delete_all_for_agent`` and an agent delete over a third and a sixth of them
  (chunk count, max and p95 hold), a single forget and a full re-index of the median and the
  largest chat, and the merge itself (total time, steps, max step hold, ``usermerge`` used).

    .venv/bin/python scripts/chat_search_timing.py --dir <fresh scratch directory> [--scale 10]

Refuses the default data directory, any path inside or containing it, any data directory named
in the environment or the repo's ``.env``, and a directory inside the repo (the safety helpers of
``scripts/ui_capture.py``). Never touches port 8484 or 8485: it opens no socket.

``settings`` is resolved lazily at its first access, so ``THE_ONE_DATA_DIR`` must be set before
``the_one`` is imported. This script sets it itself and then verifies, before any database call,
that ``settings.data_dir`` and the database path resolve inside ``--dir``; a caller that imported
``the_one`` first is refused, not followed (the 2026-12-06 incident).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import importlib.util
import os
import random
import shutil
import statistics
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SEED = 38
CHATS = 1000
REPEATS = 10
# The destructive groups come from the first CHATS chats at every scale, so their size is the
# same at 1x and 10x and only the index around them grows (the cost that matters).
SWEEP_AGENT, BULK_AGENT, AGENT_AGENT, KEEP_AGENT = (
    "timing-sweep",
    "timing-bulk",
    "timing-agent",
    "timing-keep",
)
SWEEP_CUTOFF = "2021-01-01T00:00:00+00:00"
OLD_STAMP = "2020-06-01T00:00:00.000000+00:00"


def _load_capture():
    spec = importlib.util.spec_from_file_location(
        "ui_capture", REPO_ROOT / "scripts" / "ui_capture.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ui_capture"] = mod  # dataclasses resolve their module by name
    spec.loader.exec_module(mod)
    return mod


def check_safe_dir(data_dir: Path, environ: dict[str, str] | None = None) -> Path:
    """Return the resolved scratch directory or raise ``SystemExit`` with the refusal."""
    cap = _load_capture()
    resolved = data_dir.expanduser().resolve()
    try:
        cap.check_capture_safety(
            cap.MIN_PORT,
            resolved,
            resolved,
            cap.default_data_dir(),
            cap.collect_env_data_dirs(dict(os.environ if environ is None else environ), REPO_ROOT),
            REPO_ROOT,
        )
    except cap.CaptureError as exc:
        raise SystemExit(f"refused: {exc}") from exc
    return resolved


# --- data -------------------------------------------------------------------------------------

_COMMON = (
    "the project plan report data file code test model agent tool chat search index budget team "
    "review update change version release build deploy server client config error log session "
    "user message reply answer question issue ticket schedule meeting notes draft summary result "
    "value query table column import export format layout style theme color button page route"
).split()
_RARE = [f"zorblat{i:03d}" for i in range(40)]
_PHRASES = ["quarterly budget review", "release candidate notes", "migration rollback plan"]


def _sentence(rng: random.Random, words: int) -> str:
    out = [rng.choice(_COMMON) for _ in range(words)]
    if rng.random() < 0.02:
        out.insert(rng.randrange(len(out) + 1), rng.choice(_RARE))
    if rng.random() < 0.01:
        out.insert(rng.randrange(len(out) + 1), "café")
    if rng.random() < 0.02:
        out.insert(rng.randrange(len(out) + 1), rng.choice(_PHRASES))
    return " ".join(out)


def _messages(rng: random.Random, count: int):
    from the_one.llm.base import Message, Role, ToolCall, ToolResult

    msgs = []
    for i in range(count):
        if i % 2 == 0:
            msgs.append(Message(role=Role.USER, content=_sentence(rng, rng.randint(5, 60))))
        else:
            calls = []
            if rng.random() < 0.3:
                calls = [ToolCall(id=f"t{i}", name="read_file", arguments={"path": "a.txt"})]
            msgs.append(
                Message(
                    role=Role.ASSISTANT,
                    content=_sentence(rng, rng.randint(20, 200)),
                    tool_calls=calls,
                )
            )
            if calls:
                big = _sentence(rng, rng.randint(100, 600))
                msgs.append(
                    Message(
                        role=Role.TOOL,
                        content=big,
                        tool_result=ToolResult(tool_call_id=f"t{i}", content=big),
                    )
                )
    return msgs


def _chat_length(rng: random.Random) -> int:
    roll = rng.random()
    if roll < 0.01:
        return rng.randint(1500, 3000)  # the long tail: MBs of text
    if roll < 0.06:
        return rng.randint(60, 400)
    return rng.randint(4, 40)


def _pct(samples: list[float], p: float) -> float:
    ordered = sorted(samples)
    return ordered[max(0, min(len(ordered) - 1, int(round(p * len(ordered))) - 1))]


def _ms(seconds: float) -> str:
    return f"{seconds * 1000:8.1f} ms"


def _group(i: int) -> tuple[str, bool]:
    """``(agent, old)`` for chat *i*: a third sweepable, a third bulk, a sixth agent, rest kept."""
    if i >= CHATS:
        return KEEP_AGENT, False
    slot = i % 6
    if slot in (0, 3):
        return SWEEP_AGENT, True
    if slot in (1, 4):
        return BULK_AGENT, False
    if slot == 2:
        return AGENT_AGENT, False
    return KEEP_AGENT, False


# --- the run ----------------------------------------------------------------------------------

QUERIES = {
    "common word": ["project", "budget", "server", "update"],
    "rare word": ["zorblat007", "zorblat031", "zorblat012"],
    "3-char prefix": ["pro", "rep", "ses"],
    "phrase": ["quarterly budget review", "migration rollback plan", "release candidate"],
    "accented": ["café", "cafe"],
}


class Holds:
    """Records how long each ``write_transaction`` block holds the global write lock.

    Wraps ``write_transaction`` in this process only (each module imported it by name), from the
    moment the lock is acquired to the moment it is released (commit included).
    """

    def __init__(self) -> None:
        self.samples: list[float] = []
        self.chats: list[int] = []  # chats deleted inside each recorded transaction

    def install(self) -> None:
        from the_one.db import (
            _chat_chunks,
            _chat_search_backfill,
            _read_state,
            _write_lock,
            repositories,
        )

        original = _write_lock.write_transaction
        original_delete_one = _chat_chunks._delete_one
        samples, chats = self.samples, self.chats
        counter = [0]

        async def counting(*args, **kwargs):
            counter[0] += 1
            return await original_delete_one(*args, **kwargs)

        _chat_chunks._delete_one = counting

        @contextlib.asynccontextmanager
        async def timed(conn):
            async with original(conn):
                started = time.perf_counter()
                before = counter[0]
                yield
            samples.append(time.perf_counter() - started)
            chats.append(counter[0] - before)

        for module in (repositories, _chat_chunks, _chat_search_backfill, _read_state):
            if hasattr(module, "write_transaction"):
                module.write_transaction = timed

    def clear(self) -> None:
        self.samples.clear()
        self.chats.clear()


def _hold_line(label: str, rec: Holds, wall: float, extra: str = "") -> str:
    holds = rec.samples
    if not holds:
        return f"  {label:34s} no write transaction ran {extra}"
    line = (
        f"  {label:34s} holds {len(holds):4d}  max {_ms(max(holds))}  p95 "
        f"{_ms(_pct(holds, 0.95))}  sum {_ms(sum(holds))}  wall {_ms(wall)} {extra}"
    )
    multi = [h for h, n in zip(holds, rec.chats, strict=True) if n >= 2]
    single = [h for h, n in zip(holds, rec.chats, strict=True) if n == 1]
    if multi or single:  # a chunked delete: the budget governs multi-chat chunks only
        multi_max = _ms(max(multi)).strip() if multi else "-"
        line += (
            f"\n    chunks of 2+ chats: {len(multi)}, max {multi_max};"
            f" single-chat chunks: {len(single)}, max "
            f"{_ms(max(single)).strip() if single else '-'}, p95 "
            f"{_ms(_pct(single, 0.95)).strip() if single else '-'}"
        )
    return line


async def _open_copy(data_dir: Path, source: Path):
    """Replace the live database with a fresh copy of *source* and open it."""
    from the_one.config import settings
    from the_one.db import connection

    await connection.close_connection()
    target = Path(settings.db_path).resolve()
    assert target.parent == data_dir.resolve(), f"refusing to replace {target}"
    for suffix in ("", "-wal", "-shm"):
        Path(str(target) + suffix).unlink(missing_ok=True)
    shutil.copyfile(source, target)
    return await connection.get_connection()


async def _fts_segments(conn) -> tuple[int, int]:
    async with conn.execute(
        "SELECT count(*), coalesce(sum(length(block)), 0) FROM chat_search_fts_data"
    ) as cur:
        row = await cur.fetchone()
    return row[0], row[1]


async def _checkpoint(conn) -> None:
    async with conn.execute("PRAGMA wal_checkpoint(TRUNCATE)") as cur:
        await cur.fetchall()


async def run(scale: int, data_dir: Path, build_only: bool = False) -> None:
    from cryptography.fernet import Fernet
    from httpx import ASGITransport, AsyncClient

    from the_one.agent.config import AgentConfig  # first: the repositories import cycle
    from the_one.config import settings
    from the_one.db import _chat_search, _chat_search_backfill, connection
    from the_one.db._read_state import mark_read
    from the_one.db.codec import encode_messages
    from the_one.db.connection import get_connection, init_db
    from the_one.db.models import ChatSession
    from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
    from the_one.encryption import Encryptor

    # The settings were verified before this point; a second, cheap check at the database.
    assert Path(settings.db_path).resolve().parent == data_dir.resolve()
    holds = Holds()
    holds.install()
    total_chats = CHATS * scale
    live_db = Path(settings.db_path)

    await init_db()
    conn = await get_connection()
    repo = ChatSessionRepository(conn)
    key = Fernet.generate_key()
    store = SQLiteAgentStore(conn, Encryptor(key, key_path=data_dir / "timing.key"))
    await store.save(AgentConfig(name=AGENT_AGENT))
    rng = random.Random(SEED)

    # Built with the index off (as the chats of an upgraded install are): deleting a built index
    # with secure-delete takes minutes at 10x and measures nothing we ship.
    _chat_search._turn_off(conn, "timing build")
    built = time.perf_counter()
    total_bytes = 0
    ids = []
    for i in range(total_chats):
        encoded = encode_messages(_messages(rng, _chat_length(rng)))
        total_bytes += len(encoded)
        sid = f"timing-{i:05d}"
        ids.append(sid)
        agent, old = _group(i)
        stamp = f"2026-01-01T{(i // 3600) % 24:02d}:{(i // 60) % 60:02d}:{i % 60:02d}.000000+00:00"
        if old:
            stamp = OLD_STAMP
        await repo.create(
            ChatSession(
                id=sid, agent_name=agent, messages=encoded, created_at=stamp, updated_at=stamp
            )
        )
    print(
        f"built {total_chats} chats (scale {scale}), {total_bytes / 1e6:.1f} MB of messages JSON, "
        f"not indexed, in {time.perf_counter() - built:.1f} s"
    )

    # Backfill, as after the upgrade: the chats exist with no index rows; time the background
    # pass that indexes them (in batches, so the index gets many segments).
    _chat_search.reset_state(conn)
    started = time.perf_counter()
    indexed = await _chat_search_backfill.backfill(conn)
    print(f"backfill: {indexed} chats indexed in {time.perf_counter() - started:.2f} s")
    segments, nbytes = await _fts_segments(conn)
    print(f"index after backfill: {segments} chat_search_fts_data rows, {nbytes / 1e6:.1f} MB")

    # search p50/p95.
    print("\nsearch (warm, {} repeats per query):".format(REPEATS))
    every: list[float] = []
    for kind, queries in QUERIES.items():
        samples: list[float] = []
        hits = 0
        for q in queries:
            await _chat_search.search(conn, q)  # warm
            for _ in range(REPEATS):
                t0 = time.perf_counter()
                found = await _chat_search.search(conn, q)
                samples.append(time.perf_counter() - t0)
            hits = max(hits, len(found.results))
        every += samples
        print(
            f"  {kind:14s} p50 {_ms(statistics.median(samples))}  p95 "
            f"{_ms(_pct(samples, 0.95))}  (max hits {hits})"
        )
    print(f"  {'ALL':14s} p50 {_ms(statistics.median(every))}  p95 {_ms(_pct(every, 0.95))}")

    # The route, in process.
    from fastapi import FastAPI

    from the_one.interfaces.web.api import router

    app = FastAPI()
    app.include_router(router)
    route: list[float] = []
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for queries in QUERIES.values():
            for q in queries:
                await client.get("/api/chat/search", params={"q": q})  # warm
                for _ in range(REPEATS):
                    t0 = time.perf_counter()
                    r = await client.get("/api/chat/search", params={"q": q})
                    route.append(time.perf_counter() - t0)
                    assert r.status_code == 200
    print(
        f"\nroute GET /api/chat/search: p50 {_ms(statistics.median(route))}  p95 "
        f"{_ms(_pct(route, 0.95))}  (target p95 under 300 ms at 1x)"
    )

    # Save cost on a typical chat (about 28 KB of text).
    typical = [m for m in _messages(random.Random(SEED + 1), 60)]
    base = encode_messages(typical)
    await repo.create(ChatSession(id="typical", agent_name=KEEP_AGENT, messages=base))
    appended: list[float] = []
    full: list[float] = []
    current = list(typical)
    from the_one.llm.base import Message, Role

    for n in range(20):
        current = current + [Message(role=Role.USER, content=f"follow up {n} on the plan")]
        encoded = encode_messages(current)
        t0 = time.perf_counter()
        await repo.update(ChatSession(id="typical", messages=encoded))
        appended.append(time.perf_counter() - t0)
    for n in range(20):
        edited = list(current)
        edited[0] = Message(role=Role.USER, content=f"rewritten opening {n} {rng.random()}")
        current = edited
        encoded = encode_messages(current)
        t0 = time.perf_counter()
        await repo.update(ChatSession(id="typical", messages=encoded))
        full.append(time.perf_counter() - t0)
    print(
        f"\nsave of a {len(base) / 1024:.0f} KB chat: append p50 "
        f"{_ms(statistics.median(appended))} p95 {_ms(_pct(appended, 0.95))} (target about 2 ms "
        f"at 1x); full re-index p50 {_ms(statistics.median(full))} p95 {_ms(_pct(full, 0.95))}"
    )

    # mark_read for every unread chat (one write transaction: its time is the lock's hold).
    await conn.execute("UPDATE chat_sessions SET reply_seq = 1 WHERE platform IS NULL")
    await conn.commit()
    t0 = time.perf_counter()
    marked = await mark_read(conn, [(sid, 1) for sid in ids])
    held = time.perf_counter() - t0
    print(
        f"mark_read of {len(ids)} unread chats: marked {marked} in {_ms(held).strip()} "
        "(one write transaction: the write lock is held for this long)"
    )

    # --- erasure cost: each destructive scenario on its own copy of the database file ----------
    async with conn.execute(
        "SELECT id FROM chat_sessions WHERE agent_name = ? ORDER BY length(messages), id",
        (KEEP_AGENT,),
    ) as cur:
        keep_ids = [row[0] for row in await cur.fetchall()]
    median_id, largest_id = keep_ids[len(keep_ids) // 2], keep_ids[-1]
    async with conn.execute(
        "SELECT id, length(messages) FROM chat_sessions WHERE id IN (?, ?)",
        (median_id, largest_id),
    ) as cur:
        sizes = {row[0]: row[1] for row in await cur.fetchall()}
    await _checkpoint(conn)
    await connection.close_connection()
    master = data_dir / "master.db"
    shutil.copyfile(live_db, master)
    merged_master = data_dir / "master-merged.db"
    if build_only:
        print(f"build only: left {master} for probes")
        return

    print(
        f"\nerasure cost (index {nbytes / 1e6:.0f} MB; median chat "
        f"{sizes[median_id] / 1024:.0f} KB, largest {sizes[largest_id] / 1024:.0f} KB; "
        f"chunk budget {_budget_text()})"
    )

    # The merge: its own copy, timed step by step.
    conn = await _open_copy(data_dir, master)
    holds.clear()
    before_rows, before_bytes = await _fts_segments(conn)
    t0 = time.perf_counter()
    steps = await _chat_search_backfill.merge_index(conn)
    wall = time.perf_counter() - t0
    after_rows, after_bytes = await _fts_segments(conn)
    print(
        _hold_line(
            "merge (background)",
            holds,
            wall,
            f"steps {steps}  N={_chat_search.MERGE_PAGES}  usermerge={_chat_search.USERMERGE}",
        )
    )
    print(
        f"    chat_search_fts_data rows {before_rows} -> {after_rows}, "
        f"{before_bytes / 1e6:.1f} -> {after_bytes / 1e6:.1f} MB"
    )
    await _checkpoint(conn)
    await connection.close_connection()
    shutil.copyfile(live_db, merged_master)

    for variant, source in (("before merge", master), ("after merge", merged_master)):
        print(f"\n  -- {variant} --")

        async def timed(label: str, body, source=source):
            conn_ = await _open_copy(data_dir, source)
            holds.clear()
            t0_ = time.perf_counter()
            result = await body(conn_)
            wall_ = time.perf_counter() - t0_
            print(_hold_line(label, holds, wall_, result or ""))
            await connection.close_connection()

        async def sweep(c):
            deleted = await ChatSessionRepository(c).delete_older_than(SWEEP_AGENT, SWEEP_CUTOFF)
            return f"({len(deleted)} chats)"

        async def bulk(c):
            deleted = await ChatSessionRepository(c).delete_all_for_agent(BULK_AGENT)
            return f"({deleted} chats)"

        async def agent(c):
            enc = Encryptor(Fernet.generate_key(), key_path=data_dir / "timing.key")
            deleted = await SQLiteAgentStore(c, enc).delete(AGENT_AGENT)
            return f"({len(deleted)} chats)"

        def forget(chat_id):
            async def body(c):
                await ChatSessionRepository(c).delete(chat_id)

            return body

        def reindex(chat_id):
            async def body(c):
                import json

                async with c.execute(
                    "SELECT title, messages FROM chat_sessions WHERE id = ?", (chat_id,)
                ) as cur:
                    row = await cur.fetchone()
                data = json.loads(row[1])
                data[0]["content"] = f"rewritten opening {rng.random()}"
                await ChatSessionRepository(c).update(
                    ChatSession(id=chat_id, title=row[0], messages=json.dumps(data))
                )

            return body

        async def appends(c):
            import json

            async with c.execute(
                "SELECT title, messages FROM chat_sessions WHERE id = 'typical'"
            ) as cur:
                row = await cur.fetchone()
            data = json.loads(row[1])
            took: list[float] = []
            for n in range(20):
                data.append({"role": "user", "content": f"follow up {n} on the plan"})
                t0_ = time.perf_counter()
                await ChatSessionRepository(c).update(
                    ChatSession(id="typical", title=row[0], messages=json.dumps(data))
                )
                took.append(time.perf_counter() - t0_)
            p50, p95 = _ms(statistics.median(took)).strip(), _ms(_pct(took, 0.95)).strip()
            return f"(save p50 {p50}, p95 {p95})"

        await timed("append to a typical chat (x20)", appends)
        await timed("retention sweep (a third)", sweep)
        await timed("delete_all_for_agent (a third)", bulk)
        await timed("agent delete (a sixth)", agent)
        await timed("forget, median chat", forget(median_id))
        await timed("forget, largest chat", forget(largest_id))
        await timed("full re-index, median chat", reindex(median_id))
        await timed("full re-index, largest chat", reindex(largest_id))

    await connection.close_connection()
    for path in (master, merged_master):
        path.unlink(missing_ok=True)


def _budget_text() -> str:
    from the_one.db import _chat_chunks

    return f"{_chat_chunks.CHUNK_BUDGET_S * 1000:.0f} ms / {_chat_chunks.CHUNK_MAX_CHATS} chats"


def verify_resolved_settings(data_dir: Path) -> None:
    """Exit non-zero unless ``the_one``'s resolved settings point inside *data_dir*.

    ``settings`` is built lazily at its first access (``the_one.config.__getattr__``), which any
    module that reads it does at import, so ``THE_ONE_DATA_DIR`` must be set before ``the_one`` is
    imported. A caller that loaded ``the_one`` first (the 2026-12-06 incident: a wrapper did, and
    the run wrote 1,001 chats into the default data directory) is refused here, before
    ``init_db`` or any other database call, and never followed.
    """
    from the_one.config import settings

    root = data_dir.resolve()
    for label, path in (("data_dir", settings.data_dir), ("database", settings.db_path)):
        resolved = Path(path).expanduser().resolve()
        if resolved != root and root not in resolved.parents:
            raise SystemExit(
                f"refused: the_one resolved its {label} to {resolved}, outside {root}. "
                "settings is resolved at its first access; set THE_ONE_DATA_DIR before "
                "anything imports it (this script sets it, but cannot undo an earlier import)."
            )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dir", required=True, type=Path, help="scratch data directory to create")
    parser.add_argument(
        "--scale", type=int, default=1, help="1 = 1,000 chats, 10 = 10,000 (default 1)"
    )
    parser.add_argument(
        "--build-only",
        action="store_true",
        help="build and index the corpus, leave master.db for probes and stop",
    )
    args = parser.parse_args(argv)
    if args.scale < 1:
        raise SystemExit("refused: --scale must be at least 1.")
    data_dir = check_safe_dir(args.dir)
    if data_dir.exists() and any(data_dir.iterdir()):
        raise SystemExit(f"refused: {data_dir} is not empty; give a fresh directory.")
    os.environ["THE_ONE_DATA_DIR"] = str(data_dir)
    os.environ.setdefault("THE_ONE_DEV_MODE", "false")
    sys.path.insert(0, str(REPO_ROOT))
    verify_resolved_settings(data_dir)  # before the directory or any database exists
    data_dir.mkdir(parents=True, exist_ok=True)
    print(f"scratch data directory: {data_dir}")
    asyncio.run(run(args.scale, data_dir, args.build_only))


if __name__ == "__main__":
    main()
